"""The record of the background blur's workers (app/background_blur/stops.py) in the database,
through the service and the app's start: a row while a worker runs, none once it ended as it
should, a stop for a worker that the system stopped or that ran when the whole server stopped, the
stops in the health check after a restart, and a record that cannot be written, which costs no
photo."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.background_blur.service import BackgroundBlur
from app.errors import ApiError
from app.models import BackgroundBlurWorker
from app.schemas import unix_ms
from tests.background_blur import two_things, worker_command, write_model_files
from tests.conftest import db_session
from tests.helpers import LOCAL_URL
from tests.photos import encode

pytestmark = pytest.mark.anyio

PHOTO = encode(two_things(), "PNG")
KILLED = "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"


@pytest.fixture
def model_dir(tmp_path: Path) -> Path:
    return write_model_files(tmp_path / "models")


@pytest.fixture
def open_session(db_connection: AsyncConnection) -> Callable:
    return partial(db_session, db_connection)


async def rows(open_session: Callable) -> list[BackgroundBlurWorker]:
    async with open_session() as session:
        return list(await session.scalars(select(BackgroundBlurWorker)))


async def add_rows(open_session: Callable, *workers: BackgroundBlurWorker) -> None:
    async with open_session() as session:
        session.add_all(workers)
        await session.commit()


def stop_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.background_blur.stops" and record.levelno == logging.ERROR
    ]


async def test_a_worker_has_a_row_while_it_runs_and_none_once_it_ended(
    model_dir: Path, open_session: Callable
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    await background_blur.keep_record(open_session)
    started = datetime.now(UTC)
    try:
        await background_blur.blur(PHOTO, None)
        [running] = await rows(open_session)
        assert (running.model, running.stopped_at, running.exit_status) == ("isnet-768", None, None)
        assert running.started_at >= started.replace(microsecond=0)
    finally:
        await background_blur.close()

    assert await rows(open_session) == []
    assert background_blur.stop_count == 0


async def test_a_worker_that_the_system_stops_keeps_its_row_as_a_stop(
    model_dir: Path, open_session: Callable
) -> None:
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command(before=KILLED))
    await background_blur.keep_record(open_session)

    with pytest.raises(ApiError, match="SIGKILL"):
        await background_blur.blur(PHOTO, None)

    [stopped] = await rows(open_session)
    assert (stopped.model, stopped.exit_status) == ("isnet-768", -9)
    assert background_blur.last_stop is not None
    assert stopped.stopped_at == background_blur.last_stop.stopped_at
    assert background_blur.stop_count == 1


async def test_a_worker_that_ran_when_the_server_stopped_is_a_stop_at_the_next_start(
    model_dir: Path, open_session: Callable, caplog: pytest.LogCaptureFixture
) -> None:
    earlier = datetime.now(UTC) - timedelta(days=1)
    await add_rows(
        open_session,
        BackgroundBlurWorker(
            model="isnet-1024", started_at=earlier, stopped_at=earlier, exit_status=-9
        ),
        # Left by a server that stopped while its worker ran
        BackgroundBlurWorker(model="isnet-1024", started_at=earlier),
    )
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())
    started = datetime.now(UTC)

    with caplog.at_level(logging.ERROR, logger="app.background_blur.stops"):
        await background_blur.keep_record(open_session)

    assert stop_lines(caplog) == [
        "The server stopped while the background blur's worker ran, as a host stops an instance "
        "that goes beyond its memory. If the memory was why, give the instance more memory, or set "
        "BACKGROUND_BLUR_MODEL to a smaller input or to off. "
        '{"model": "isnet-1024", "exit_status": null}'
    ]
    assert background_blur.stop_count == 2
    last = background_blur.last_stop
    assert last is not None
    assert (last.model, last.exit_status) == ("isnet-1024", None)
    assert last.stopped_at >= started
    assert all(row.stopped_at is not None for row in await rows(open_session))

    # The next start finds it already recorded.
    caplog.clear()
    again = BackgroundBlur("isnet-768", model_dir, worker_command())
    await again.keep_record(open_session)
    assert stop_lines(caplog) == []
    assert again.stop_count == 2


async def test_the_health_check_gives_the_stops_after_a_restart(
    app: FastAPI, open_session: Callable, caplog: pytest.LogCaptureFixture
) -> None:
    earlier = datetime.now(UTC) - timedelta(days=1)
    await add_rows(
        open_session,
        BackgroundBlurWorker(
            model="isnet-1024", started_at=earlier, stopped_at=earlier, exit_status=-9
        ),
        BackgroundBlurWorker(model="isnet-1024", started_at=earlier),
    )
    started = unix_ms(datetime.now(UTC))

    with caplog.at_level(logging.ERROR, logger="app.background_blur.stops"):
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=LOCAL_URL) as client,
        ):
            health = (await client.get("/api/health")).json()

    assert len(stop_lines(caplog)) == 1
    assert health["backgroundBlurStops"] == 2
    last = health["lastBackgroundBlurStop"]
    assert (last["model"], last["exitStatus"]) == ("isnet-1024", None)
    assert last["stoppedAt"] >= started


async def test_the_health_check_of_an_instance_without_stops_gives_none(app: FastAPI) -> None:
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=LOCAL_URL) as client,
    ):
        health = (await client.get("/api/health")).json()

    assert (health["backgroundBlurStops"], health["lastBackgroundBlurStop"]) == (0, None)


async def test_a_record_that_cannot_be_written_costs_no_photo(
    model_dir: Path,
    open_session: Callable,
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await db_connection.exec_driver_sql("DROP TABLE background_blur_workers")
    background_blur = BackgroundBlur("isnet-768", model_dir, worker_command())

    with caplog.at_level(logging.WARNING, logger="app.background_blur.stops"):
        await background_blur.keep_record(open_session)
        try:
            assert await background_blur.blur(PHOTO, None) is not None
        finally:
            await background_blur.close()

    warnings = {record.getMessage() for record in caplog.records}
    assert warnings == {'background blur stops not recorded {"error": "OperationalError"}'}
    assert background_blur.stop_count == 0
