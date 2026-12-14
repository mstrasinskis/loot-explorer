"""The photo routes: the stored photo and its thumbnail, the files on disk, the upload checks,
failures, the deletions after the commit, and isolation between accounts."""

import errno
import io
import os
import re
import stat
import struct
import uuid
import zlib
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from PIL import ExifTags, Image
from PIL.JpegImagePlugin import JpegImageFile
from sqlalchemy import delete, event, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.catalog.photos import PhotoStore, get_photo_store
from app.catalog.router import PICTURE_CACHE
from app.config import Settings
from app.models import Account, Item
from tests.conftest import bearer, create_account
from tests.helpers import load_by_url
from tests.items import ITEM, get_item, list_items, new_id, put_item
from tests.photos import (
    MARKER,
    SRGB_PROFILE,
    create_item,
    encode,
    get_photo,
    get_thumbnail,
    jpeg,
    put_photo,
    with_metadata,
)

pytestmark = pytest.mark.anyio

MAX_UPLOAD_BYTES: int = Settings.model_fields["max_upload_bytes"].default


def png_header(width: int, height: int) -> bytes:
    """A PNG that declares its size but holds no pixels. Pillow opens it, but cannot decode it."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        checksum = zlib.crc32(kind + data)
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    header = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b""))
        + chunk(b"IEND", b"")
    )


def truncated_jpeg() -> bytes:
    # A gradient, unlike a flat color, has enough image data to cut.
    data = encode(Image.linear_gradient("L").convert("RGB"))
    return data[: len(data) // 2]


def photo_files(tmp_path: Path) -> list[Path]:
    """The files of the photos in the test's data directory."""
    return sorted(path for path in (tmp_path / "data" / "photos").rglob("*") if path.is_file())


async def thumbnail_image(api: httpx.AsyncClient, token: str, item_id: str) -> Image.Image:
    response = await get_thumbnail(api, token, item_id)
    assert response.status_code == 200
    return Image.open(io.BytesIO(response.content))


async def test_put_photo_stores_the_upload_and_a_thumbnail(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)
    upload = jpeg(1000, 500)

    response = await put_photo(api, token, item_id, upload)

    assert response.status_code == 200
    item = response.json()
    # The photo changes no other field, lastEditedTime included.
    assert created["photoVersion"] is None
    assert item == created | {"photoVersion": item["photoVersion"]}
    assert re.fullmatch(r"[0-9a-f]{32}", item["photoVersion"])
    response = await get_thumbnail(api, token, item_id)
    assert response.headers["Content-Type"] == "image/jpeg"
    assert response.headers["Cache-Control"] == PICTURE_CACHE["Cache-Control"]
    thumbnail = Image.open(io.BytesIO(response.content))
    assert (thumbnail.format, thumbnail.mode, thumbnail.size) == ("JPEG", "RGB", (256, 128))
    # The quantization tables show the quality.
    expected = Image.open(io.BytesIO(jpeg(8, 8, quality=80)))
    assert isinstance(thumbnail, JpegImageFile) and isinstance(expected, JpegImageFile)
    assert thumbnail.quantization == expected.quantization
    assert (await get_item(api, token, item_id)).json() == item
    assert await list_items(api, token) == [item]

    photo = await get_photo(api, token, item_id)
    assert photo.status_code == 200
    assert photo.content == upload
    assert photo.headers["Content-Type"] == "image/jpeg"
    assert photo.headers["Cache-Control"] == PICTURE_CACHE["Cache-Control"]
    [file] = photo_files(tmp_path)
    assert file.read_bytes() == upload


async def test_an_img_loads_the_pictures_by_their_versions_url_and_the_browser_keeps_them(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = jpeg(1000, 500)
    version = (await put_photo(api, token, item_id, upload)).json()["photoVersion"]

    # The cookie alone, with no client header, and the server reads no version, a stale one
    # included.
    for query in (f"?v={version}", "?v=stale", ""):
        thumbnail = await load_by_url(api, f"/api/items/{item_id}/thumbnail{query}", token)
        photo = await load_by_url(api, f"/api/items/{item_id}/photo{query}", token)

        assert (thumbnail.status_code, photo.status_code) == (200, 200), query
        assert Image.open(io.BytesIO(thumbnail.content)).size == (256, 128)
        assert photo.content == upload
        for response in (thumbnail, photo):
            assert response.headers["Cache-Control"] == "private, max-age=31536000, immutable"
    # No other account's cookie loads them.
    other = await create_account(api)
    assert (await load_by_url(api, f"/api/items/{item_id}/photo", other)).status_code == 404


async def test_only_the_thumbnails_route_reads_the_column_of_the_thumbnails(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30))
    statements: list[str] = []

    def record(**event_args: object) -> None:
        statements.append(str(event_args["statement"]))

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", record, named=True)
    try:
        listed = await list_items(api, token)
        read = await get_item(api, token, item_id)
        statements_of_the_items = list(statements)
        thumbnail = await get_thumbnail(api, token, item_id)
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", record)

    assert listed == [read.json()]
    assert thumbnail.status_code == 200
    assert not any("thumbnail" in statement for statement in statements_of_the_items)
    assert any("items.thumbnail" in statement for statement in statements)


async def test_photos_live_in_their_accounts_directory_under_random_names(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    for _ in range(2):
        token = await create_account(api)
        item_id, _ = await create_item(api, token)
        assert (await put_photo(api, token, item_id, jpeg(40, 30))).status_code == 200

    account_ids = {
        str(account_id) for account_id in await db_connection.scalars(select(Account.id))
    }
    files = photo_files(tmp_path)
    assert {file.parent for file in files} == {
        tmp_path / "data" / "photos" / id for id in account_ids
    }
    assert all(re.fullmatch(r"[0-9a-f]{32}\.jpg", file.name) for file in files)
    assert len(files) == 2


@pytest.mark.parametrize(
    ("image_format", "mode", "mime_type", "suffix"),
    [
        ("JPEG", "RGB", "image/jpeg", ".jpg"),
        ("PNG", "RGBA", "image/png", ".png"),
        ("GIF", "P", "image/gif", ".gif"),
        ("WEBP", "RGBA", "image/webp", ".webp"),
    ],
)
async def test_each_image_type_is_stored_in_its_own_type_with_an_rgb_jpeg_thumbnail(
    api: httpx.AsyncClient,
    tmp_path: Path,
    image_format: str,
    mode: str,
    mime_type: str,
    suffix: str,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = encode(Image.new(mode, (40, 30)), image_format)

    response = await put_photo(api, token, item_id, upload)

    assert response.status_code == 200
    thumbnail = await thumbnail_image(api, token, item_id)
    assert (thumbnail.format, thumbnail.mode, thumbnail.size) == ("JPEG", "RGB", (40, 30))
    photo = await get_photo(api, token, item_id)
    assert photo.headers["Content-Type"] == mime_type
    stored = Image.open(io.BytesIO(photo.content))
    assert (stored.format, stored.size) == (image_format, (40, 30))
    [file] = photo_files(tmp_path)
    assert file.suffix == suffix
    assert file.read_bytes() == photo.content


@pytest.mark.parametrize(
    ("image_format", "mode"),
    [("JPEG", "RGB"), ("PNG", "RGBA"), ("WEBP", "RGB"), ("GIF", "P")],
)
async def test_the_stored_photo_and_its_thumbnail_hold_no_metadata_but_the_colour_profile(
    api: httpx.AsyncClient, image_format: str, mode: str
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)

    response = await put_photo(api, token, item_id, with_metadata(image_format, mode))

    assert response.status_code == 200
    photo = (await get_photo(api, token, item_id)).content
    thumbnail = (await get_thumbnail(api, token, item_id)).content
    # No EXIF, with its camera and place, no XMP, no comment and no text chunk
    assert MARKER not in photo
    assert MARKER not in thumbnail
    stored = Image.open(io.BytesIO(photo))
    assert (stored.format, stored.size) == (image_format, (40, 30))
    assert not {"exif", "xmp", "XML:com.adobe.xmp", "comment", "Comment"} & stored.info.keys()
    assert not stored.getexif()
    # The colours stay as the photo's profile says. A GIF has none.
    assert stored.info.get("icc_profile") == (None if image_format == "GIF" else SRGB_PROFILE)


@pytest.mark.parametrize(
    ("size", "thumbnail_size"),
    [
        ((300, 900), (85, 256)),
        ((1000, 333), (256, 85)),
        ((256, 256), (256, 256)),
        ((100, 50), (100, 50)),
    ],
)
async def test_the_thumbnail_fits_into_256_pixels_without_enlarging(
    api: httpx.AsyncClient, size: tuple[int, int], thumbnail_size: tuple[int, int]
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)

    await put_photo(api, token, item_id, jpeg(*size))

    assert (await thumbnail_image(api, token, item_id)).size == thumbnail_size


async def test_the_thumbnail_is_upright_as_the_exif_orientation_says(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = 6  # rotated 90° clockwise
    upload = jpeg(400, 200, exif=exif)

    await put_photo(api, token, item_id, upload)

    assert (await thumbnail_image(api, token, item_id)).size == (128, 256)
    # The stored photo is turned too, since it no longer says how to turn it.
    stored = Image.open(io.BytesIO((await get_photo(api, token, item_id)).content))
    assert stored.size == (200, 400)
    assert not stored.getexif()


async def test_an_image_at_the_pixel_limit_is_accepted(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)

    response = await put_photo(api, token, item_id, encode(Image.new("1", (5000, 5000)), "PNG"))

    assert response.status_code == 200
    assert (await thumbnail_image(api, token, item_id)).size == (256, 256)


@pytest.mark.parametrize(
    ("upload", "status", "code"),
    [
        pytest.param(b"", 400, "invalid_request", id="empty"),
        pytest.param(b"Not an image", 415, "unsupported_image", id="text"),
        pytest.param(b"\x89PNG\r\n\x1a\n" + bytes(24), 415, "unsupported_image", id="magic_only"),
        pytest.param(truncated_jpeg(), 415, "unsupported_image", id="truncated"),
        # Without the pixel check, this file would reach the decoder and get 415.
        pytest.param(png_header(5001, 5000), 413, "image_too_large", id="over_the_pixel_limit"),
        # Pillow itself refuses this size in Image.open().
        pytest.param(png_header(20000, 20000), 413, "image_too_large", id="decompression_bomb"),
        pytest.param(
            b"\xff\xd8\xff" + bytes(MAX_UPLOAD_BYTES - 2),
            413,
            "image_too_large",
            id="over_the_byte_limit",
        ),
    ],
)
async def test_a_rejected_upload_keeps_the_photo_as_it_was(
    api: httpx.AsyncClient, tmp_path: Path, upload: bytes, status: int, code: str
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    saved = (await put_photo(api, token, item_id, jpeg(40, 30))).json()
    files = photo_files(tmp_path)

    response = await put_photo(api, token, item_id, upload)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert (await get_item(api, token, item_id)).json() == saved
    assert photo_files(tmp_path) == files


async def test_replacing_a_photo_leaves_only_the_new_file(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    first = await put_photo(api, token, item_id, encode(Image.new("RGB", (40, 30)), "PNG"))
    assert first.is_success
    upload = jpeg(300, 900)

    response = await put_photo(api, token, item_id, upload)

    assert response.json()["photoVersion"] not in {None, first.json()["photoVersion"]}
    assert (await thumbnail_image(api, token, item_id)).size == (85, 256)
    [file] = photo_files(tmp_path)
    assert (file.suffix, file.read_bytes()) == (".jpg", upload)
    photo = await get_photo(api, token, item_id)
    assert (photo.content, photo.headers["Content-Type"]) == (upload, "image/jpeg")


async def test_a_blurred_photo_keeps_its_original_until_the_next_photo(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    blurred, original = jpeg(40, 30), jpeg(50, 30)

    response = await put_photo(api, token, item_id, blurred, original=original)

    assert response.status_code == 200, response.text
    item = response.json()
    assert item["originalPhotoVersion"] not in (None, item["photoVersion"])
    assert len(photo_files(tmp_path)) == 2
    assert (await get_photo(api, token, item_id)).content == blurred
    assert (await thumbnail_image(api, token, item_id)).size == (40, 30)
    url = f"/api/items/{item_id}/original-photo"
    kept = await api.get(url, headers=bearer(token))
    assert (kept.content, kept.headers["Content-Type"]) == (original, "image/jpeg")
    # The editor fetches it with the client header, which an <img> does not send.
    assert (await load_by_url(api, url, token)).status_code == 403

    response = await put_photo(api, token, item_id, jpeg(30, 40))

    assert response.json()["originalPhotoVersion"] is None
    assert [file.read_bytes() for file in photo_files(tmp_path)] == [jpeg(30, 40)]
    assert (await api.get(url, headers=bearer(token))).status_code == 404


async def test_an_original_that_is_no_image_is_refused_and_keeps_no_file(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)

    response = await put_photo(api, token, item_id, jpeg(40, 30), original=b"not a photo")

    assert (response.status_code, response.json()["error"]["code"]) == (415, "unsupported_image")
    assert (await get_item(api, token, item_id)).json() == created
    assert photo_files(tmp_path) == []


async def test_a_failed_commit_deletes_the_new_photo_and_its_original(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)

    async def fail(self: AsyncSession) -> None:
        raise RuntimeError("The commit failed")

    monkeypatch.setattr(AsyncSession, "commit", fail)
    with pytest.raises(RuntimeError, match="The commit failed"):
        await put_photo(api, token, item_id, jpeg(40, 30), original=jpeg(30, 40))
    monkeypatch.undo()

    assert photo_files(tmp_path) == []
    assert (await get_item(api, token, item_id)).json() == created


async def test_saving_an_item_again_keeps_its_photo(api: httpx.AsyncClient, tmp_path: Path) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = jpeg(40, 30)
    version = (await put_photo(api, token, item_id, upload)).json()["photoVersion"]
    thumbnail = (await get_thumbnail(api, token, item_id)).content
    files = photo_files(tmp_path)

    response = await put_item(api, token, item_id, ITEM | {"name": "Beach bag"})

    assert response.status_code == 200
    assert response.json()["photoVersion"] == version
    assert (await get_thumbnail(api, token, item_id)).content == thumbnail
    assert (await get_photo(api, token, item_id)).content == upload
    assert photo_files(tmp_path) == files


async def test_deleting_an_item_deletes_its_photo_and_its_original(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30), original=jpeg(30, 40))

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert photo_files(tmp_path) == []


async def test_deleting_an_item_deletes_only_its_photo(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    other_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30))
    await put_photo(api, token, other_id, jpeg(30, 40))

    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))

    assert response.status_code == 204
    assert [file.read_bytes() for file in photo_files(tmp_path)] == [jpeg(30, 40)]
    assert (await get_photo(api, token, item_id)).status_code == 404
    assert (await get_thumbnail(api, token, item_id)).status_code == 404


def fail_to_unlink(self: Path, missing_ok: bool = False) -> None:
    """A file's deletion that fails, with the path in its error, as the operating system's does."""
    raise OSError(errno.EACCES, os.strerror(errno.EACCES), str(self))


# What a failed deletion after the commit logs: the error's type, and neither the path nor the
# account ID that it holds
FAILED_DELETION = 'photo deletion {"failed": 1, "errors": ["PermissionError"]}'


def deletion_logs(caplog: pytest.LogCaptureFixture) -> list[str]:
    """What the deletions after the commit logged."""
    return [record.getMessage() for record in caplog.records if record.name == "app.catalog.photos"]


async def test_an_item_whose_photo_cannot_be_deleted_is_deleted_and_the_log_holds_no_path(
    api: httpx.AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30))
    files = photo_files(tmp_path)

    monkeypatch.setattr(Path, "unlink", fail_to_unlink)
    response = await api.delete(f"/api/items/{item_id}", headers=bearer(token))
    monkeypatch.undo()

    # The deletion stands, and the file waits for the sweep at the next start.
    assert response.status_code == 204
    assert (await get_photo(api, token, item_id)).status_code == 404
    assert photo_files(tmp_path) == files
    assert deletion_logs(caplog) == [FAILED_DELETION]


async def test_a_replaced_photo_that_cannot_be_deleted_leaves_the_new_one_in_place(
    api: httpx.AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30))
    [old_file] = photo_files(tmp_path)
    upload = jpeg(30, 40)

    monkeypatch.setattr(Path, "unlink", fail_to_unlink)
    response = await put_photo(api, token, item_id, upload)
    monkeypatch.undo()

    assert response.status_code == 200
    assert (await get_photo(api, token, item_id)).content == upload
    assert old_file in photo_files(tmp_path)
    assert len(photo_files(tmp_path)) == 2
    assert deletion_logs(caplog) == [FAILED_DELETION]


async def test_a_missing_item_or_photo_gets_404(api: httpx.AsyncClient, tmp_path: Path) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)

    upload = await put_photo(api, token, new_id(), jpeg(40, 30))
    no_item = await get_photo(api, token, new_id())
    no_photo = await get_photo(api, token, item_id)
    no_item_thumbnail = await get_thumbnail(api, token, new_id())
    no_thumbnail = await get_thumbnail(api, token, item_id)

    assert (upload.status_code, upload.json()["error"]["code"]) == (404, "not_found")
    assert (no_item.status_code, no_item.json()["error"]["code"]) == (404, "not_found")
    assert (no_photo.status_code, no_photo.json()) == (404, no_item.json())
    assert (no_item_thumbnail.status_code, no_thumbnail.status_code) == (404, 404)
    assert no_thumbnail.json() == no_item_thumbnail.json() == no_item.json()
    assert photo_files(tmp_path) == []


async def test_another_account_gets_the_404_of_a_missing_item(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    owner = await create_account(api)
    other = await create_account(api)
    item_id, _ = await create_item(api, owner)
    upload = jpeg(40, 30)
    await put_photo(api, owner, item_id, upload)
    files = photo_files(tmp_path)

    read = await get_photo(api, other, item_id)
    read_thumbnail = await get_thumbnail(api, other, item_id)
    replace = await put_photo(api, other, item_id, jpeg(30, 40))
    delete = await api.delete(f"/api/items/{item_id}", headers=bearer(other))

    assert (read.status_code, read.json()) == (404, (await get_photo(api, other, new_id())).json())
    assert (read_thumbnail.status_code, read_thumbnail.json()) == (404, read.json())
    missing = await put_photo(api, other, new_id(), jpeg(30, 40))
    assert (replace.status_code, replace.json()) == (404, missing.json())
    assert delete.status_code == 204
    assert (await get_photo(api, owner, item_id)).content == upload
    assert photo_files(tmp_path) == files


async def test_a_failed_commit_deletes_the_new_file(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    upload = jpeg(40, 30)
    saved = (await put_photo(api, token, item_id, upload)).json()
    files = photo_files(tmp_path)

    async def fail(self: AsyncSession) -> None:
        raise RuntimeError("The commit failed")

    monkeypatch.setattr(AsyncSession, "commit", fail)
    with pytest.raises(RuntimeError, match="The commit failed"):
        await put_photo(api, token, item_id, jpeg(30, 40))
    monkeypatch.undo()

    assert photo_files(tmp_path) == files
    assert (await get_item(api, token, item_id)).json() == saved
    assert (await get_photo(api, token, item_id)).content == upload


async def test_an_item_deleted_while_its_photo_is_written_gets_404_and_keeps_no_file(
    app: FastAPI, api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)

    class DeletingStore(PhotoStore):
        async def write(self, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
            name = await super().write(account_id, data, mime_type)
            # A write of another connection, which would wait on a write lock that the upload held
            await db_connection.execute(delete(Item).where(Item.id == uuid.UUID(item_id)))
            return name

    app.dependency_overrides[get_photo_store] = lambda: DeletingStore(tmp_path / "data" / "photos")
    response = await put_photo(api, token, item_id, jpeg(40, 30))

    assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")
    assert photo_files(tmp_path) == []


async def test_a_failed_write_leaves_no_file_and_no_path_in_the_error(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)

    def fail(self: Path, target: Path) -> Path:
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC), str(self))

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError) as raised:
        await put_photo(api, token, item_id, jpeg(40, 30))
    monkeypatch.undo()

    # The path holds the account ID, which the server's log must never show.
    assert str(raised.value) == f"[Errno {errno.ENOSPC}] {os.strerror(errno.ENOSPC)}"
    assert photo_files(tmp_path) == []
    assert (await get_item(api, token, item_id)).json() == created


async def test_a_photo_and_its_name_are_synced_to_the_disk_before_the_row_names_it(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    synced: list[tuple[str, bool]] = []
    fsync = os.fsync

    def record(descriptor: int) -> None:
        # What is synced, and whether a photo is already under its final name
        kind = "directory" if stat.S_ISDIR(os.fstat(descriptor).st_mode) else "file"
        named = [file for file in photo_files(tmp_path) if file.suffix != ".tmp"]
        synced.append((kind, named != []))
        fsync(descriptor)

    monkeypatch.setattr("app.catalog.photos.os.fsync", record)
    await put_photo(api, token, item_id, jpeg(40, 30))
    monkeypatch.undo()

    # The file's bytes before the rename, then the account's new directory and its parent
    assert synced == [("file", False), ("directory", True), ("directory", True)]

    synced.clear()
    monkeypatch.setattr("app.catalog.photos.os.fsync", record)
    await put_photo(api, token, item_id, jpeg(40, 30))

    # The account's directory exists by now, so its parent has nothing new
    assert [kind for kind, _ in synced] == ["file", "directory"]


async def test_a_photo_whose_directory_cannot_be_synced_leaves_no_file(
    api: httpx.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = await create_account(api)
    item_id, created = await create_item(api, token)
    fsync = os.fsync

    def fail_for_a_directory(descriptor: int) -> None:
        if stat.S_ISDIR(os.fstat(descriptor).st_mode):
            raise OSError(errno.EIO, os.strerror(errno.EIO))
        fsync(descriptor)

    monkeypatch.setattr("app.catalog.photos.os.fsync", fail_for_a_directory)
    with pytest.raises(OSError, match=os.strerror(errno.EIO)):
        await put_photo(api, token, item_id, jpeg(40, 30))
    monkeypatch.undo()

    assert photo_files(tmp_path) == []
    assert (await get_item(api, token, item_id)).json() == created


async def test_a_missing_photo_file_fails_without_the_path_in_the_error(
    api: httpx.AsyncClient, tmp_path: Path
) -> None:
    token = await create_account(api)
    item_id, _ = await create_item(api, token)
    await put_photo(api, token, item_id, jpeg(40, 30))
    [file] = photo_files(tmp_path)
    file.unlink()

    with pytest.raises(FileNotFoundError) as raised:
        await get_photo(api, token, item_id)

    assert str(raised.value) == f"[Errno {errno.ENOENT}] {os.strerror(errno.ENOENT)}"
