"""Item photos: their thumbnails, and the store that holds the photos.

A photo is stored under `<account id>/<random name>.<ext>`, and no part of the path comes from
the client. `PhotoStore` is the interface, and `DirectoryPhotoStore` keeps the photos as files in
`photos/` of the data directory. Pillow and the file access run in a worker thread, so they
never block the event loop. The name keeps the extension of the photo's type.

A photo that no row names any more is deleted after the commit that let go of it, on a best
effort: what a failure leaves waits for the sweep at the next start (app/catalog/photo_sweep.py).
"""

import io
import json
import logging
import os
import secrets
import shutil
import uuid
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Annotated, Protocol

from anyio import to_thread
from fastapi import Depends, Request
from PIL import Image, ImageOps

from app.errors import ApiError

# Image.open() reads only the header, so the limit applies before any pixel is decoded. It also
# stops decompression bombs.
MAX_PHOTO_PIXELS = 25_000_000
# As resizeImage(photo, THUMBNAIL_IMAGE_SIZE) in the frontend
THUMBNAIL_SIZE = 256
THUMBNAIL_QUALITY = 80

# The extension for each type that read_image() accepts
_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
_TOO_MANY_PIXELS = f"The image has more than {MAX_PHOTO_PIXELS} pixels."
# The suffix of a photo while it is written, which a write that stopped halfway leaves
TEMPORARY_SUFFIX = ".tmp"

logger = logging.getLogger(__name__)


async def make_thumbnail(data: bytes) -> bytes:
    """A JPEG of the image, upright as its EXIF orientation says, fitted into THUMBNAIL_SIZE
    pixels without enlarging it.

    An image over the pixel limit gets 413, and one that Pillow cannot decode gets 415.
    """
    return await to_thread.run_sync(_make_thumbnail, data)


def _make_thumbnail(data: bytes) -> bytes:
    try:
        image = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError:
        raise ApiError("image_too_large", _TOO_MANY_PIXELS) from None
    except Exception:
        raise _undecodable() from None
    if image.width * image.height > MAX_PHOTO_PIXELS:
        raise ApiError("image_too_large", _TOO_MANY_PIXELS)
    try:
        thumbnail = ImageOps.exif_transpose(image).convert("RGB")
    except Exception:
        raise _undecodable() from None
    thumbnail.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
    output = io.BytesIO()
    thumbnail.save(output, "JPEG", quality=THUMBNAIL_QUALITY)
    return output.getvalue()


def _undecodable() -> ApiError:
    # Pillow raises many exception types for broken files, as its own fuzzers note, so any
    # exception from decoding counts.
    return ApiError("unsupported_image", "The image cannot be decoded.")


class PhotoStore(Protocol):
    """Where the photos live. Every operation is on one account's photos, and a store never
    reaches another account's."""

    async def write(self, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        """Store a photo under a new random name, and return the name."""

    async def read(self, account_id: uuid.UUID, name: str) -> bytes:
        """The photo's bytes."""

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        """Delete a photo. A missing one is no error."""

    async def delete_account(self, account_id: uuid.UUID) -> None:
        """Delete every photo of the account. An account without photos is no error."""


def new_name(mime_type: str) -> str:
    """A random name with the extension of `mime_type`."""
    return f"{secrets.token_hex(16)}.{_EXTENSIONS[mime_type]}"


class DirectoryPhotoStore:
    """The photos as files in `photo_dir/<account id>/`."""

    def __init__(self, photo_dir: Path) -> None:
        self._photo_dir = photo_dir

    async def write(self, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        directory = self._account_dir(account_id)
        name = new_name(mime_type)
        await _in_thread(lambda: _write(directory, name, data))
        return name

    async def read(self, account_id: uuid.UUID, name: str) -> bytes:
        path = self._account_dir(account_id) / name
        return await _in_thread(path.read_bytes)

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        path = self._account_dir(account_id) / name
        await _in_thread(lambda: path.unlink(missing_ok=True))

    async def delete_account(self, account_id: uuid.UUID) -> None:
        # A missing directory is no error: an account without photos never got one.
        directory = self._account_dir(account_id)
        await _in_thread(lambda: shutil.rmtree(directory) if directory.is_dir() else None)

    def _account_dir(self, account_id: uuid.UUID) -> Path:
        return self._photo_dir / str(account_id)


async def discard_photos(photos: PhotoStore, account_id: uuid.UUID, names: Iterable[str]) -> None:
    """Delete the account's photos that a committed transaction let go of. It never raises, so
    the request that committed still answers: a failure is logged by its type alone, because a
    message can hold the path, and the path the account ID, and the file waits for the sweep."""
    errors: list[str] = []
    for name in names:
        try:
            await photos.delete(account_id, name)
        except Exception as error:
            errors.append(type(error).__name__)
    _log_failures(errors)


async def discard_account_photos(photos: PhotoStore, account_id: uuid.UUID) -> None:
    """Delete the folder of an account whose deletion was committed, as `discard_photos()`
    deletes photos."""
    try:
        await photos.delete_account(account_id)
    except Exception as error:
        _log_failures([type(error).__name__])


def _log_failures(errors: list[str]) -> None:
    if errors:
        logger.warning(
            "photo deletion %s", json.dumps({"failed": len(errors), "errors": sorted(set(errors))})
        )


def _write(directory: Path, name: str, data: bytes) -> None:
    """Write a photo so that it outlives a power cut: the row that names it is committed after
    this returns, and the database syncs its commits, so the file and its name are synced first."""
    is_new = not directory.is_dir()
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"{name}{TEMPORARY_SUFFIX}"
    final = directory / name
    try:
        with temporary.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        # The rename is atomic, so a file under its final name is always complete.
        temporary.replace(final)
        _sync_directory(directory)
        if is_new:
            _sync_directory(directory.parent)
    except OSError:
        temporary.unlink(missing_ok=True)
        # The caller never learns the name of a write that failed.
        final.unlink(missing_ok=True)
        raise


def _sync_directory(directory: Path) -> None:
    """Sync a directory's entries, a new file's name among them."""
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


async def _in_thread[T](operation: Callable[[], T]) -> T:
    """Run a file operation in a worker thread.

    An OSError's message holds the path, which holds the account ID, and the server logs the
    message of an unhandled exception. The error is raised again without the path.
    """
    try:
        return await to_thread.run_sync(operation)
    except OSError as error:
        raise OSError(error.errno, error.strerror) from None


def get_photo_store(request: Request) -> PhotoStore:
    """The store that the lifespan in `app/main.py` built."""
    return request.app.state.photos


PhotoStoreDep = Annotated[PhotoStore, Depends(get_photo_store)]
