"""The routes of the background blur (app/background_blur/router.py), over the real worker on a
stand-in of the model: a photo blurred and given back, with its box, an item's photo blurred and
restored, nothing found, the refusals, a photo replaced meanwhile, and the setting off."""

import io
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from PIL import ExifTags, Image

from app.background_blur.blur import BACKGROUND_LIGHTEN, Blurred, Box
from app.background_blur.service import BackgroundBlur, get_background_blur
from app.config import Settings
from tests.background_blur import (
    LEFT_BOX,
    LEFT_THING,
    PHOTO_SIZE,
    RIGHT_THING,
    middle,
    two_things,
    worker_command,
    write_model_files,
)
from tests.conftest import bearer, create_account
from tests.items import get_item
from tests.photos import (
    MARKER,
    SRGB_PROFILE,
    create_item,
    encode,
    get_photo,
    get_thumbnail,
    put_photo,
)
from tests.test_photos import photo_files
from tests.transactions import transactions

pytestmark = pytest.mark.anyio

BLUR = "/api/background-blur"
PHOTO = encode(two_things(), "PNG")
CORNER = (2, 2)
LIGHTENED_BLACK = int(255 * BACKGROUND_LIGHTEN)


@pytest.fixture
def settings_overrides() -> dict[str, object]:
    """The settings that a test changes, through `pytest.mark.parametrize`."""
    return {}


@pytest.fixture
def app_settings(
    make_settings: Callable[..., Settings], settings_overrides: dict[str, object]
) -> Settings:
    return make_settings(**settings_overrides)


class WatchedBlur(BackgroundBlur):
    """The background blur, which fails the test when a transaction of the app is open while it
    blurs, and runs `meanwhile` while the worker works."""

    meanwhile: Callable[[], Awaitable[None]] | None = None

    async def blur(self, photo: bytes, box: Box | None, client_left: Any = None) -> Blurred | None:
        transactions.check("background blur")
        result = await super().blur(photo, box, client_left)
        if self.meanwhile is not None:
            await self.meanwhile()
        return result


@pytest.fixture
async def background_blur(app: FastAPI, tmp_path: Path) -> AsyncIterator[WatchedBlur]:
    """The app's background blur on the stand-in of the model."""
    blur = WatchedBlur("isnet-768", write_model_files(tmp_path / "models"), worker_command())
    app.dependency_overrides[get_background_blur] = lambda: blur
    yield blur
    await blur.close()


def image_of(response: httpx.Response) -> Image.Image:
    return Image.open(io.BytesIO(response.content))


async def post_blur(
    api: httpx.AsyncClient,
    token: str,
    content: bytes = PHOTO,
    box: list[str] | None = None,
) -> httpx.Response:
    return await api.post(
        BLUR,
        files={"image": ("photo", content, "application/octet-stream")},
        data=None if box is None else {"box": box},
        headers=bearer(token),
    )


async def blur_item(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.post(f"/api/items/{item_id}/photo/background-blur", headers=bearer(token))


async def restore_item(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.delete(f"/api/items/{item_id}/photo/background-blur", headers=bearer(token))


async def get_original(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}/original-photo", headers=bearer(token))


def error_of(response: httpx.Response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


# A photo of the capture review


async def test_a_photo_comes_back_blurred_and_nothing_is_stored(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)

    response = await post_blur(api, token)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "no-store"
    result = image_of(response)
    photo = two_things()
    assert (result.format, result.mode, result.size) == ("PNG", "RGB", PHOTO_SIZE)
    for thing in (LEFT_THING, RIGHT_THING):
        assert result.getpixel(middle(thing)) == photo.getpixel(middle(thing))
    assert result.getpixel(CORNER) == (LIGHTENED_BLACK,) * 3
    assert photo_files(tmp_path) == []


async def test_a_box_keeps_only_its_thing_sharp(
    api: httpx.AsyncClient, background_blur: WatchedBlur
) -> None:
    token = await create_account(api)

    response = await post_blur(api, token, box=[str(side) for side in LEFT_BOX])

    assert response.status_code == 200, response.text
    result, photo = image_of(response), two_things()
    assert result.getpixel(middle(LEFT_THING)) == photo.getpixel(middle(LEFT_THING))
    assert result.getpixel(middle(RIGHT_THING)) != photo.getpixel(middle(RIGHT_THING))


async def test_a_jpeg_comes_back_upright_with_its_colour_profile_and_no_other_metadata(
    api: httpx.AsyncClient, background_blur: WatchedBlur
) -> None:
    token = await create_account(api)
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = MARKER.decode()
    exif[ExifTags.Base.Orientation] = 6
    upload = encode(
        two_things().crop((0, 0, 200, 150)),
        exif=exif,
        icc_profile=SRGB_PROFILE,
        comment=MARKER,
        quality=95,
    )

    response = await post_blur(api, token, upload)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/jpeg"
    assert MARKER not in response.content
    result = image_of(response)
    assert (result.format, result.size) == ("JPEG", (150, 200))
    assert result.info.get("icc_profile") == SRGB_PROFILE
    assert "exif" not in result.info


async def test_a_photo_of_nothing_gets_nothing_found(
    api: httpx.AsyncClient, background_blur: WatchedBlur
) -> None:
    token = await create_account(api)

    response = await post_blur(api, token, encode(Image.new("RGB", (60, 40), "teal")))

    assert error_of(response) == (422, "nothing_found")


@pytest.mark.parametrize(
    ("box", "field", "code"),
    [
        (["100", "100", "900"], "body.box", "invalid_box"),
        (["100", "100", "900", "900", "900"], "body.box", "invalid_box"),
        (["500", "100", "400", "900"], "body.box", "invalid_box"),
        (["100", "300", "900", "300"], "body.box", "invalid_box"),
        (["-1", "100", "900", "900"], "body.box", "invalid_box"),
        (["100", "100", "900", "1001"], "body.box", "invalid_box"),
        (["nan", "100", "900", "900"], "body.box", "invalid_box"),
        (["top", "100", "900", "900"], "body.box.0", "float_parsing"),
    ],
    ids=["three", "five", "upside down", "no width", "below 0", "over 1000", "nan", "a word"],
)
async def test_a_box_that_is_not_four_ordered_numbers_from_0_to_1000_is_refused(
    api: httpx.AsyncClient, background_blur: WatchedBlur, box: list[str], field: str, code: str
) -> None:
    token = await create_account(api)

    response = await post_blur(api, token, box=box)

    assert error_of(response) == (400, "invalid_request")
    assert [
        (problem["field"], problem["code"]) for problem in response.json()["error"]["details"]
    ] == [(field, code)]


async def test_an_upload_that_is_no_image_is_refused(
    api: httpx.AsyncClient, background_blur: WatchedBlur
) -> None:
    token = await create_account(api)

    response = await post_blur(api, token, b"not a photo")

    assert error_of(response) == (415, "unsupported_image")


# An item's photo


async def test_an_items_photo_is_blurred_with_its_original_kept_until_it_is_restored(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    with_photo = (await put_photo(api, token, item_id, PHOTO)).json()
    original = (await get_photo(api, token, item_id)).content
    thumbnail = (await get_thumbnail(api, token, item_id)).content

    response = await blur_item(api, token, item_id)

    assert response.status_code == 200, response.text
    blurred = response.json()
    assert blurred["photoVersion"] not in (None, with_photo["photoVersion"])
    assert blurred["originalPhotoVersion"] == with_photo["photoVersion"]
    # The other fields, lastEditedTime included, stay as they are.
    assert blurred == with_photo | {
        "photoVersion": blurred["photoVersion"],
        "originalPhotoVersion": blurred["originalPhotoVersion"],
    }
    assert (await get_item(api, token, item_id)).json() == blurred
    assert image_of(await get_photo(api, token, item_id)).getpixel(CORNER) == (LIGHTENED_BLACK,) * 3
    assert (await get_thumbnail(api, token, item_id)).content != thumbnail
    kept = await get_original(api, token, item_id)
    assert kept.status_code == 200
    assert (kept.content, kept.headers["content-type"]) == (original, "image/png")
    assert kept.headers["cache-control"] == "no-store"
    assert len(photo_files(tmp_path)) == 2

    # Blurred once is enough.
    assert (await blur_item(api, token, item_id)).json() == blurred
    assert len(photo_files(tmp_path)) == 2

    response = await restore_item(api, token, item_id)

    assert response.status_code == 200, response.text
    assert response.json() == with_photo
    assert (await get_photo(api, token, item_id)).content == original
    assert (await get_thumbnail(api, token, item_id)).content == thumbnail
    assert (await get_original(api, token, item_id)).status_code == 404
    assert len(photo_files(tmp_path)) == 1

    # A photo that is not blurred stays as it is.
    assert (await restore_item(api, token, item_id)).json() == with_photo


async def test_an_item_without_a_photo_or_of_another_account_is_not_found(
    api: httpx.AsyncClient, background_blur: WatchedBlur
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    other = await create_account(api)
    other_item, _ = await create_item(api, other)
    await put_photo(api, other, other_item, PHOTO)

    for item in (item_id, other_item, "c19ca718-802f-4d6b-92af-9fd27f7915f5"):
        assert error_of(await blur_item(api, token, item)) == (404, "not_found")
        assert error_of(await restore_item(api, token, item)) == (404, "not_found")
        assert error_of(await get_original(api, token, item)) == (404, "not_found")


async def test_an_items_photo_of_nothing_stays_as_it_is(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    with_photo = (await put_photo(api, token, item_id, encode(Image.new("RGB", (60, 40))))).json()

    response = await blur_item(api, token, item_id)

    assert error_of(response) == (422, "nothing_found")
    assert (await get_item(api, token, item_id)).json() == with_photo
    assert len(photo_files(tmp_path)) == 1


async def test_a_photo_replaced_while_it_was_blurred_stays_and_the_blurred_one_goes(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)
    replacement = encode(two_things().rotate(90))
    replaced: dict[str, Any] = {}

    async def replace() -> None:
        replaced.update((await put_photo(api, token, item_id, replacement)).json())

    background_blur.meanwhile = replace

    response = await blur_item(api, token, item_id)

    assert response.status_code == 200, response.text
    assert response.json() == replaced
    assert replaced["originalPhotoVersion"] is None
    stored = (await get_photo(api, token, item_id)).content
    assert image_of(await get_photo(api, token, item_id)).size == (200, 200)
    assert [path.read_bytes() for path in photo_files(tmp_path)] == [stored]


async def test_a_replacement_of_a_blurred_photo_takes_its_original_too(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)
    await blur_item(api, token, item_id)
    replacement = encode(two_things().rotate(90))

    response = await put_photo(api, token, item_id, replacement)

    assert response.json()["originalPhotoVersion"] is None
    stored = (await get_photo(api, token, item_id)).content
    assert [path.read_bytes() for path in photo_files(tmp_path)] == [stored]


async def test_an_item_deleted_takes_its_photo_and_its_original(
    api: httpx.AsyncClient, background_blur: WatchedBlur, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)
    await blur_item(api, token, item_id)

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert photo_files(tmp_path) == []


# What every route of the blur shares


@pytest.mark.parametrize("settings_overrides", [{"background_blur_model": "off"}])
async def test_an_instance_with_the_setting_off_answers_404(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)

    for response in (
        await post_blur(api, token),
        await blur_item(api, token, item_id),
        await restore_item(api, token, item_id),
    ):
        assert error_of(response) == (404, "not_found")
    assert len(photo_files(tmp_path)) == 1


async def test_missing_model_files_are_not_configured(
    api: httpx.AsyncClient, app: FastAPI, tmp_path: Path
) -> None:
    blur = BackgroundBlur("isnet-768", tmp_path / "no-models", worker_command())
    app.dependency_overrides[get_background_blur] = lambda: blur
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)

    for response in (await post_blur(api, token), await blur_item(api, token, item_id)):
        assert error_of(response) == (503, "not_configured")


async def test_a_worker_that_the_system_stops_answers_out_of_memory(
    api: httpx.AsyncClient, app: FastAPI, tmp_path: Path
) -> None:
    killed = "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"
    blur = BackgroundBlur(
        "isnet-768", write_model_files(tmp_path / "models"), worker_command(before=killed)
    )
    app.dependency_overrides[get_background_blur] = lambda: blur
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, PHOTO)
    try:
        for response in (await post_blur(api, token), await blur_item(api, token, item_id)):
            assert error_of(response) == (503, "out_of_memory")
    finally:
        await blur.close()

    # The photo stays as it was, with no original beside it.
    assert len(photo_files(tmp_path)) == 1
    assert blur.stop_count == 2


async def test_the_log_holds_the_time_and_no_photo(
    api: httpx.AsyncClient, background_blur: WatchedBlur, caplog: pytest.LogCaptureFixture
) -> None:
    token = await create_account(api)

    with caplog.at_level("INFO", logger="app.main"):
        await post_blur(api, token)

    [line] = [record.getMessage() for record in caplog.records if BLUR in record.getMessage()]
    assert '"blur_ms": ' in line
    assert f'"image_bytes": {len(PHOTO)}' in line
