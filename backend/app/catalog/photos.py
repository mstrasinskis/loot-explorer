"""Item photos: their thumbnails, and every file operation, so that a move to object storage
changes only this module.

A photo lives at `PHOTO_DIR/<account id>/<random name>.<ext>`, and no part of the path comes from
the client. Pillow and the file access run in a worker thread, so they never block the event loop.
"""

import io
import secrets
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path

from anyio import to_thread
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


async def write_photo(photo_dir: Path, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
    """Write a photo under a new random name, and return the name."""
    directory = _account_dir(photo_dir, account_id)
    name = f"{secrets.token_hex(16)}.{_EXTENSIONS[mime_type]}"
    await _in_thread(lambda: _write(directory, name, data))
    return name


async def read_photo(photo_dir: Path, account_id: uuid.UUID, name: str) -> bytes:
    path = _account_dir(photo_dir, account_id) / name
    return await _in_thread(path.read_bytes)


async def delete_photo(photo_dir: Path, account_id: uuid.UUID, name: str) -> None:
    """Delete a photo. A missing file is no error."""
    path = _account_dir(photo_dir, account_id) / name
    await _in_thread(lambda: path.unlink(missing_ok=True))


async def delete_account_photos(photo_dir: Path, account_id: uuid.UUID) -> None:
    """Delete an account's directory with every photo in it. A missing directory is no error:
    an account without photos never got one."""
    directory = _account_dir(photo_dir, account_id)
    await _in_thread(lambda: shutil.rmtree(directory) if directory.is_dir() else None)


def _account_dir(photo_dir: Path, account_id: uuid.UUID) -> Path:
    return photo_dir / str(account_id)


def _write(directory: Path, name: str, data: bytes) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f"{name}.tmp"
    try:
        temporary.write_bytes(data)
        # The rename is atomic, so a file under its final name is always complete.
        temporary.replace(directory / name)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


async def _in_thread[T](operation: Callable[[], T]) -> T:
    """Run a file operation in a worker thread.

    An OSError's message holds the path, which holds the account ID, and the server logs the
    message of an unhandled exception. The error is raised again without the path.
    """
    try:
        return await to_thread.run_sync(operation)
    except OSError as error:
        raise OSError(error.errno, error.strerror) from None
