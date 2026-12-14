"""The background blur as the app reaches it (app/background_blur/service.py), over the real worker
(app/background_blur/worker.py) on a stand-in of the model: one worker for the photos that come,
its exit after a time without work, the start of another, a worker that ends or fails, a photo
that takes too long, a client that left, and the setting off. tests/test_background_blur_stops.py
tests the record of the stops in the database."""

import asyncio
import logging
import os
import signal
from pathlib import Path

import pytest

from app.background_blur import service
from app.background_blur.service import BackgroundBlur, BlurFailed
from app.disconnect import ClientLeft
from app.errors import ApiError
from tests.background_blur import (
    LEFT_THING,
    PHOTO_SIZE,
    RIGHT_THING,
    middle,
    program,
    two_things,
    worker_command,
    write_model_files,
)
from tests.photos import encode

pytestmark = pytest.mark.anyio

PHOTO = encode(two_things(), "PNG")


@pytest.fixture
def model_dir(tmp_path: Path) -> Path:
    return write_model_files(tmp_path / "models")


async def exited(background_blur: BackgroundBlur) -> int:
    """The status of the worker, once it has exited."""
    process = background_blur._process
    assert process is not None
    return await asyncio.wait_for(process.wait(), 10)


def once_then(tmp_path: Path, first: str) -> str:
    """Python that runs `first` in the worker's first process alone."""
    marker = tmp_path / "started"
    return f"import pathlib\nif not pathlib.Path({str(marker)!r}).exists():\n    pathlib.Path({str(marker)!r}).touch()\n    {first}"


def stop_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.background_blur.stops" and record.levelno == logging.ERROR
    ]


async def test_one_worker_blurs_the_photos_and_exits_when_its_input_closes(
    model_dir: Path,
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    try:
        first = await background_blur.blur(PHOTO, None)
        process = background_blur._process
        second = await background_blur.blur(PHOTO, None)
        assert background_blur._process is process
    finally:
        await background_blur.close()

    assert first is not None and second is not None
    image = first.image()
    assert (image.mode, image.size) == ("RGB", PHOTO_SIZE)
    assert image.getpixel(middle(LEFT_THING)) == two_things().getpixel(middle(LEFT_THING))
    assert second == first
    assert process is not None and process.returncode == 0
    assert background_blur._process is None


async def test_a_box_reaches_the_worker(model_dir: Path) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    try:
        result = await background_blur.blur(PHOTO, (350.0, 100.0, 650.0, 400.0))
    finally:
        await background_blur.close()

    assert result is not None
    photo = two_things()
    assert result.image().getpixel(middle(LEFT_THING)) == photo.getpixel(middle(LEFT_THING))
    assert result.image().getpixel(middle(RIGHT_THING)) != photo.getpixel(middle(RIGHT_THING))


async def test_a_photo_of_nothing_comes_back_as_none(model_dir: Path) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    try:
        assert await background_blur.blur(encode(two_things().crop((0, 0, 10, 10))), None) is None
    finally:
        await background_blur.close()


async def test_a_worker_without_work_exits_and_the_next_photo_starts_another(
    model_dir: Path,
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command(idle_seconds=0.2))
    try:
        await background_blur.blur(PHOTO, None)
        first = background_blur._process
        assert await exited(background_blur) == 0

        assert await background_blur.blur(PHOTO, None) is not None
        assert background_blur._process is not first
    finally:
        await background_blur.close()


async def test_a_worker_that_exits_as_the_photo_comes_is_replaced_once(
    model_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    command = worker_command(before=once_then(tmp_path, "sys.exit(0)"))
    background_blur = BackgroundBlur("isnet-768", model_dir, command)
    try:
        with caplog.at_level(logging.ERROR, logger="app.background_blur.stops"):
            assert await background_blur.blur(PHOTO, None) is not None
    finally:
        await background_blur.close()

    assert stop_lines(caplog) == []
    assert background_blur.stop_count == 0


async def test_a_worker_that_ends_again_fails_the_photo(
    model_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, program("pass"))

    with (
        caplog.at_level(logging.ERROR, logger="app.background_blur.stops"),
        pytest.raises(BlurFailed, match="ended with 0"),
    ):
        await background_blur.blur(PHOTO, None)

    # A worker that exits with 0 ended as a worker may, and is no stop.
    assert stop_lines(caplog) == []
    assert background_blur.stop_count == 0
    assert background_blur._process is None


async def test_a_worker_that_the_system_stops_fails_the_photo_and_the_next_starts_another(
    model_dir: Path, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    killed = once_then(tmp_path, "import os, signal; os.kill(os.getpid(), signal.SIGKILL)")
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command(before=killed))
    try:
        with (
            caplog.at_level(logging.ERROR, logger="app.background_blur.stops"),
            pytest.raises(ApiError) as raised,
        ):
            await background_blur.blur(PHOTO, None)
        assert raised.value.code == "out_of_memory"

        # Said before the photo's failure, with what to change
        [line] = stop_lines(caplog)
        assert "stopped by SIGKILL, which Linux sends when the memory runs out" in line
        assert "set BACKGROUND_BLUR_MODEL to a smaller input or to off" in line
        assert line.endswith('{"model": "isnet-768", "exit_status": -9}')
        assert background_blur.stop_count == 1
        assert background_blur.last_stop is not None
        assert (background_blur.last_stop.model, background_blur.last_stop.exit_status) == (
            "isnet-768",
            -9,
        )

        assert await background_blur.blur(PHOTO, None) is not None
    finally:
        await background_blur.close()

    assert background_blur.stop_count == 1


async def test_a_worker_that_the_system_stops_between_photos_is_a_stop(
    model_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    with caplog.at_level(logging.ERROR, logger="app.background_blur.stops"):
        try:
            await background_blur.blur(PHOTO, None)
            process = background_blur._process
            assert process is not None
            os.kill(process.pid, signal.SIGKILL)
            assert await exited(background_blur) == -9
        finally:
            await background_blur.close()

    assert len(stop_lines(caplog)) == 1
    assert background_blur.stop_count == 1


async def test_a_worker_that_fails_is_a_stop_without_the_advice_on_memory(
    model_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, program("raise SystemExit(3)"))

    with (
        caplog.at_level(logging.ERROR, logger="app.background_blur.stops"),
        pytest.raises(BlurFailed, match="ended with 3"),
    ):
        await background_blur.blur(PHOTO, None)

    assert stop_lines(caplog) == [
        "The background blur's worker stopped unexpectedly. "
        '{"model": "isnet-768", "exit_status": 3}'
    ]
    assert background_blur.stop_count == 1


async def test_a_photo_that_the_worker_cannot_read_fails_and_the_worker_stays(
    model_dir: Path,
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    try:
        await background_blur.blur(PHOTO, None)
        process = background_blur._process

        with pytest.raises(BlurFailed, match="UnidentifiedImageError"):
            await background_blur.blur(b"no photo", None)

        assert await background_blur.blur(PHOTO, None) is not None
        assert background_blur._process is process
    finally:
        await background_blur.close()


async def test_a_photo_that_takes_too_long_stops_the_worker(
    model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "TIMEOUT_SECONDS", 0.5)
    background_blur = BackgroundBlur("isnet-768", model_dir, program("import time; time.sleep(30)"))
    started = asyncio.get_running_loop().time()

    with pytest.raises(BlurFailed, match="took longer"):
        await background_blur.blur(PHOTO, None)

    assert asyncio.get_running_loop().time() - started < 5
    assert background_blur._process is None
    # This server stopped it, which is no stop of the system.
    assert background_blur.stop_count == 0


async def test_a_blur_cut_short_stops_the_worker(model_dir: Path, tmp_path: Path) -> None:
    started = tmp_path / "running"
    sleeper = program(
        f"import pathlib, time; pathlib.Path({str(started)!r}).touch(); time.sleep(30)"
    )
    background_blur = BackgroundBlur("isnet-768", model_dir, sleeper)
    task = asyncio.create_task(background_blur.blur(PHOTO, None))
    while not started.exists():
        await asyncio.sleep(0.05)
    process = background_blur._process

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert process is not None and process.returncode == -9
    assert background_blur._process is None
    assert background_blur.stop_count == 0


async def test_the_photos_take_turns(model_dir: Path) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    try:
        results = await asyncio.gather(*(background_blur.blur(PHOTO, None) for _ in range(3)))
    finally:
        await background_blur.close()

    assert all(result is not None for result in results)


async def test_a_photo_whose_client_left_before_its_turn_starts_no_worker(model_dir: Path) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    client_left = asyncio.Event()
    client_left.set()

    with pytest.raises(ClientLeft):
        await background_blur.blur(PHOTO, None, client_left)

    assert background_blur._process is None


async def test_the_setting_off_offers_nothing(model_dir: Path) -> None:
    background_blur = BackgroundBlur("off", model_dir, worker_command())

    assert not background_blur.offered
    with pytest.raises(ApiError) as raised:
        await background_blur.blur(PHOTO, None)

    assert raised.value.code == "not_found"
    assert background_blur._process is None


@pytest.mark.parametrize("missing", ["isnet-768.onnx", "isnet.weights"])
async def test_missing_model_files_are_not_configured(model_dir: Path, missing: str) -> None:
    (model_dir / missing).unlink()
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())

    with pytest.raises(ApiError) as raised:
        await background_blur.blur(PHOTO, None)

    assert raised.value.code == "not_configured"
    assert "app.background_blur.prepare" in raised.value.message


async def test_a_graph_of_another_setting_is_not_this_ones(tmp_path: Path) -> None:
    model_dir = write_model_files(tmp_path / "models", "isnet-640")
    background_blur = BackgroundBlur("isnet-1024", model_dir, worker_command())

    with pytest.raises(ApiError) as raised:
        await background_blur.blur(PHOTO, None)

    assert raised.value.code == "not_configured"


async def test_closing_without_a_worker_does_nothing(model_dir: Path) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())

    await background_blur.close()

    assert background_blur._process is None
