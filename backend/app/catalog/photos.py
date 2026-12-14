"""Item photos: their thumbnails, and the store that holds the photos.

A photo is stored under `<account id>/<random name>.<ext>`, and no part of the path comes from
the client. `PhotoStore` keeps the photos as files in `photos/` of the data directory. Pillow and
the file access run in a worker thread, so they never block the event loop. The name keeps the
extension of the photo's type.

A photo is stored as `prepare_photo()` encodes it again, upright and without its metadata, and its
thumbnail holds none either.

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
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from anyio import to_thread
from fastapi import Depends, Request
from PIL import Image, ImageOps, JpegImagePlugin

from app.errors import ApiError

# Image.open() reads only the header, so the limit applies before any pixel is decoded. It also
# stops decompression bombs.
MAX_PHOTO_PIXELS = 25_000_000
# As resizeImage(photo, THUMBNAIL_IMAGE_SIZE) in the frontend
THUMBNAIL_SIZE = 256
THUMBNAIL_QUALITY = 80
# The quality of a WebP photo encoded again. A JPEG keeps its own tables instead.
STORED_WEBP_QUALITY = 90
# What an encoder may read of an image's metadata: a GIF's or a PNG's transparent colour. Pillow
# writes a JPEG's or a GIF's comment from the rest, so the rest goes.
_KEPT_INFO = ("transparency",)

# The extension for each type that read_image() accepts, and the type of each extension
_EXTENSIONS = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
_TYPES = {extension: mime_type for mime_type, extension in _EXTENSIONS.items()}
_TOO_MANY_PIXELS = f"The image has more than {MAX_PHOTO_PIXELS} pixels."
# The suffix of a photo while it is written, which a write that stopped halfway leaves
TEMPORARY_SUFFIX = ".tmp"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreparedPhoto:
    """A photo as the store keeps it, with its thumbnail."""

    data: bytes
    thumbnail: bytes


async def prepare_photo(data: bytes, mime_type: str) -> PreparedPhoto:
    """The photo encoded again in its own type, `mime_type`, upright as its EXIF orientation said,
    with its colour profile and no other metadata: no EXIF, which can hold where and with what it
    was taken, no XMP, no comment and no text chunk. The app's canvas drops them before an upload,
    but another client sends what it likes (docs/security-review.md, O-4). A GIF keeps its first
    frame. With the photo comes its thumbnail, from the same decoding.

    An image over the pixel limit gets 413, and one that Pillow cannot decode gets 415.
    """
    return await to_thread.run_sync(_prepare_photo, data, mime_type)


async def prepare_blurred(original: bytes, mime_type: str, blurred: Image.Image) -> PreparedPhoto:
    """`blurred`, the photo `original` with its background blurred, encoded as `prepare_photo()`
    encodes the original, in its type, `mime_type`, with its colour profile and a JPEG's tables,
    with its thumbnail (docs/adr/0044-background-blur-by-a-model-in-the-image.md)."""
    return await to_thread.run_sync(_prepare_blurred, original, mime_type, blurred)


async def make_thumbnail(data: bytes) -> bytes:
    """A JPEG of the image, upright as its EXIF orientation says, fitted into THUMBNAIL_SIZE
    pixels without enlarging it, with no metadata.

    An image over the pixel limit gets 413, and one that Pillow cannot decode gets 415.
    """
    return await to_thread.run_sync(_make_thumbnail, data)


def _prepare_photo(data: bytes, mime_type: str) -> PreparedPhoto:
    image = _open(data)
    upright = _upright(image)
    try:
        encoded = _encode(image, upright, mime_type)
    except Exception:
        raise _undecodable() from None
    return PreparedPhoto(data=encoded, thumbnail=_thumbnail(upright))


def _prepare_blurred(original: bytes, mime_type: str, blurred: Image.Image) -> PreparedPhoto:
    image = _open(original)
    # A grey or CMYK JPEG keeps its mode, for which its tables were made.
    if mime_type == "image/jpeg" and image.mode in ("L", "CMYK") and blurred.mode != image.mode:
        blurred = blurred.convert(image.mode)
    try:
        encoded = _encode(image, blurred, mime_type)
    except Exception:
        raise _undecodable() from None
    return PreparedPhoto(data=encoded, thumbnail=_thumbnail(blurred))


def _make_thumbnail(data: bytes) -> bytes:
    return _thumbnail(_upright(_open(data)))


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
    except Image.DecompressionBombError:
        raise ApiError("image_too_large", _TOO_MANY_PIXELS) from None
    except Exception:
        raise _undecodable() from None
    if image.width * image.height > MAX_PHOTO_PIXELS:
        raise ApiError("image_too_large", _TOO_MANY_PIXELS)
    return image


def _upright(image: Image.Image) -> Image.Image:
    """The decoded image turned as its EXIF orientation says, with nothing of its metadata that an
    encoder would write but its transparency."""
    try:
        upright = ImageOps.exif_transpose(image)
    except Exception:
        raise _undecodable() from None
    upright.info = {key: upright.info[key] for key in _KEPT_INFO if key in upright.info}
    return upright


def _thumbnail(upright: Image.Image) -> bytes:
    try:
        thumbnail = upright.convert("RGB")
    except Exception:
        raise _undecodable() from None
    thumbnail.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE))
    output = io.BytesIO()
    thumbnail.save(output, "JPEG", quality=THUMBNAIL_QUALITY)
    return output.getvalue()


def _encode(original: Image.Image, upright: Image.Image, mime_type: str) -> bytes:
    options: dict[str, Any] = {}
    if icc_profile := original.info.get("icc_profile"):
        options["icc_profile"] = icc_profile
    output = io.BytesIO()
    if mime_type == "image/jpeg":
        if isinstance(original, JpegImagePlugin.JpegImageFile):
            # The photo's own tables and sampling, so that the second encoding loses little
            options["qtables"] = original.quantization
            sampling = JpegImagePlugin.get_sampling(original)
            if sampling != -1:
                options["subsampling"] = sampling
        upright.save(output, "JPEG", **options)
    elif mime_type == "image/png":
        upright.save(output, "PNG", **options)
    elif mime_type == "image/webp":
        upright.save(output, "WEBP", quality=STORED_WEBP_QUALITY, **options)
    else:
        upright.save(output, "GIF")
    return output.getvalue()


def _undecodable() -> ApiError:
    # Pillow raises many exception types for broken files, as its own fuzzers note, so any
    # exception from decoding counts.
    return ApiError("unsupported_image", "The image cannot be decoded.")


def new_name(mime_type: str) -> str:
    """A random name with the extension of `mime_type`."""
    return f"{secrets.token_hex(16)}.{_EXTENSIONS[mime_type]}"


def photo_type(name: str) -> str:
    """The MIME type of a photo that the store keeps, by the extension of its name."""
    return _TYPES[name.rpartition(".")[2]]


class PhotoStore:
    """Where the photos live: files in `photo_dir/<account id>/`. Every operation is on one
    account's photos, and the store never reaches another account's."""

    def __init__(self, photo_dir: Path) -> None:
        self._photo_dir = photo_dir

    async def write(self, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        """Store a photo under a new random name, and return the name."""
        directory = self._account_dir(account_id)
        name = new_name(mime_type)
        await _in_thread(lambda: _write(directory, name, data))
        return name

    async def read(self, account_id: uuid.UUID, name: str) -> bytes:
        """The photo's bytes."""
        path = self._account_dir(account_id) / name
        return await _in_thread(path.read_bytes)

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        """Delete a photo. A missing one is no error."""
        path = self._account_dir(account_id) / name
        await _in_thread(lambda: path.unlink(missing_ok=True))

    async def delete_account(self, account_id: uuid.UUID) -> None:
        """Delete every photo of the account. An account without photos, which never got a
        directory, is no error."""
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
        sync_directory(directory)
        if is_new:
            sync_directory(directory.parent)
    except OSError:
        temporary.unlink(missing_ok=True)
        # The caller never learns the name of a write that failed.
        final.unlink(missing_ok=True)
        raise


def sync_directory(directory: Path) -> None:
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
