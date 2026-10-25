"""Item photos: their thumbnails, and the stores that hold the photos.

A photo is stored under `<account id>/<random name>.<ext>`, and no part of the path comes from
the client. `PhotoStore` is the interface. `DirectoryPhotoStore` keeps the photos as files in
`PHOTO_DIR`, for development and the tests, and `SupabasePhotoStore` as objects in a private
bucket of Supabase Storage, for the cloud. `build_photo_store()` builds the one that `PHOTO_STORE`
names. Pillow and the file access run in a worker thread, so they never block the event loop.

A store seals each photo with the account's key under its path, and opens it as it reads it
(ADR-0028), so the files and the objects hold no image, and the bucket gets every object as
`application/octet-stream`. The name keeps the extension of the photo's type.
"""

import io
import secrets
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Protocol

import httpx
from anyio import to_thread
from fastapi import Depends, Request
from PIL import Image, ImageOps

from app.config import Settings
from app.crypto import Key, place, seal, unseal
from app.errors import ApiError

# Image.open() reads only the header, so the limit applies before any pixel is decoded. It also
# stops decompression bombs.
MAX_PHOTO_PIXELS = 25_000_000
# As resizeImage(photo, THUMBNAIL_IMAGE_SIZE) in the frontend
THUMBNAIL_SIZE = 256
THUMBNAIL_QUALITY = 80
# How many of an account's photos one listing of Supabase Storage returns
LIST_PAGE_SIZE = 100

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


class PhotoStoreError(Exception):
    """A failed operation of a photo store. The message names the status and the operation,
    never the path, which holds the account ID, nor the response body, which can quote it."""


class PhotoStore(Protocol):
    """Where the photos live. Every operation is on one account's photos, and a store never
    reaches another account's."""

    async def write(self, key: Key, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        """Store a photo, sealed with `key`, under a new random name, and return the name."""

    async def read(self, key: Key, account_id: uuid.UUID, name: str) -> bytes:
        """The photo's bytes, opened with `key`. Raises SealError."""

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        """Delete a photo. A missing one is no error."""

    async def delete_account(self, account_id: uuid.UUID) -> None:
        """Delete every photo of the account. An account without photos is no error."""


def new_name(mime_type: str) -> str:
    """A random name with the extension of `mime_type`."""
    return f"{secrets.token_hex(16)}.{_EXTENSIONS[mime_type]}"


def photo_place(account_id: uuid.UUID, name: str) -> bytes:
    """Where a photo is sealed: its path in the store."""
    return place("photos", "photo", f"{account_id}/{name}")


class DirectoryPhotoStore:
    """The photos as files in `photo_dir/<account id>/`, for development and the tests."""

    def __init__(self, photo_dir: Path) -> None:
        self._photo_dir = photo_dir

    async def write(self, key: Key, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        directory = self._account_dir(account_id)
        name = new_name(mime_type)
        sealed = seal(key, data, photo_place(account_id, name))
        await _in_thread(lambda: _write(directory, name, sealed))
        return name

    async def read(self, key: Key, account_id: uuid.UUID, name: str) -> bytes:
        path = self._account_dir(account_id) / name
        return unseal(key, await _in_thread(path.read_bytes), photo_place(account_id, name))

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        path = self._account_dir(account_id) / name
        await _in_thread(lambda: path.unlink(missing_ok=True))

    async def delete_account(self, account_id: uuid.UUID) -> None:
        # A missing directory is no error: an account without photos never got one.
        directory = self._account_dir(account_id)
        await _in_thread(lambda: shutil.rmtree(directory) if directory.is_dir() else None)

    def _account_dir(self, account_id: uuid.UUID) -> Path:
        return self._photo_dir / str(account_id)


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


class SupabasePhotoStore:
    """The photos as objects in a private bucket of Supabase Storage, through its REST API on
    the app's HTTP client, for the cloud.

    The key goes in the `apikey` header, and as the bearer token, as supabase-js sends it.
    Supabase takes a secret key as the bearer token only when it equals the `apikey` header.
    An error status raises `PhotoStoreError`.
    """

    def __init__(self, client: httpx.AsyncClient, url: str, secret_key: str, bucket: str) -> None:
        self._client = client
        self._objects = f"{url}/storage/v1/object"
        self._bucket = bucket
        self._headers = {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}

    async def write(self, key: Key, account_id: uuid.UUID, data: bytes, mime_type: str) -> str:
        name = new_name(mime_type)
        response = await self._client.post(
            self._object_url(account_id, name),
            content=seal(key, data, photo_place(account_id, name)),
            headers={**self._headers, "Content-Type": "application/octet-stream"},
        )
        _check(response, "upload")
        return name

    async def read(self, key: Key, account_id: uuid.UUID, name: str) -> bytes:
        response = await self._client.get(self._object_url(account_id, name), headers=self._headers)
        _check(response, "download")
        return unseal(key, response.content, photo_place(account_id, name))

    async def delete(self, account_id: uuid.UUID, name: str) -> None:
        # The deletion of a list answers 200 with what it deleted, an empty list for a missing
        # object, where the deletion of one object answers 404.
        await self._delete([f"{account_id}/{name}"])

    async def delete_account(self, account_id: uuid.UUID) -> None:
        # Each page is deleted before the next one is listed, so every listing starts at the
        # first object that is left. A page that is listed again after its deletion would
        # otherwise loop forever.
        deleted: list[str] = []
        while paths := await self._list(str(account_id)):
            if paths == deleted:
                raise PhotoStoreError("Supabase Storage still lists the photos that it deleted.")
            await self._delete(paths)
            deleted = paths

    async def _list(self, prefix: str) -> list[str]:
        """The paths of the first LIST_PAGE_SIZE objects under `prefix`, in name order."""
        response = await self._client.post(
            f"{self._objects}/list/{self._bucket}",
            json={
                "prefix": prefix,
                "limit": LIST_PAGE_SIZE,
                "offset": 0,
                "sortBy": {"column": "name", "order": "asc"},
            },
            headers=self._headers,
        )
        _check(response, "listing")
        # The names come without the prefix.
        return [f"{prefix}/{entry['name']}" for entry in response.json()]

    async def _delete(self, paths: list[str]) -> None:
        response = await self._client.request(
            "DELETE",
            f"{self._objects}/{self._bucket}",
            json={"prefixes": paths},
            headers=self._headers,
        )
        _check(response, "deletion")

    def _object_url(self, account_id: uuid.UUID, name: str) -> str:
        return f"{self._objects}/{self._bucket}/{account_id}/{name}"


def _check(response: httpx.Response, operation: str) -> None:
    if not response.is_success:
        raise PhotoStoreError(
            f"Supabase Storage answered {response.status_code} to the {operation} of a photo."
        )


def build_photo_store(settings: Settings, client: httpx.AsyncClient) -> PhotoStore:
    """The store that `PHOTO_STORE` names."""
    if settings.photo_store == "directory":
        return DirectoryPhotoStore(settings.photo_dir)
    if settings.supabase_url is None or settings.supabase_secret_key is None:
        raise RuntimeError("PHOTO_STORE=supabase needs SUPABASE_URL and SUPABASE_SECRET_KEY.")
    return SupabasePhotoStore(
        client,
        settings.supabase_url,
        settings.supabase_secret_key.get_secret_value(),
        settings.supabase_storage_bucket,
    )


def get_photo_store(request: Request) -> PhotoStore:
    """The store that the lifespan in `app/main.py` built."""
    return request.app.state.photos


PhotoStoreDep = Annotated[PhotoStore, Depends(get_photo_store)]
