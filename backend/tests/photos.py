"""Helpers for tests of the photo routes: images to upload, the photo requests, and the stored
photos opened."""

import io
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from app.catalog.photos import photo_place
from app.crypto import unseal
from tests.conftest import bearer
from tests.items import ITEM, new_id, put_item
from tests.vectors import KeyedAccount


def encode(image: Image.Image, image_format: str = "JPEG", **params: Any) -> bytes:
    output = io.BytesIO()
    image.save(output, image_format, **params)
    return output.getvalue()


def jpeg(width: int, height: int, **params: Any) -> bytes:
    return encode(Image.new("RGB", (width, height), "teal"), **params)


async def create_item(api: httpx.AsyncClient, token: str) -> tuple[str, dict[str, Any]]:
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM)
    assert response.status_code == 201
    return item_id, response.json()


async def put_photo(
    api: httpx.AsyncClient, token: str, item_id: str, content: bytes
) -> httpx.Response:
    return await api.put(
        f"/api/items/{item_id}/photo",
        files={"image": ("photo", content, "application/octet-stream")},
        headers=bearer(token),
    )


async def get_photo(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}/photo", headers=bearer(token))


async def get_thumbnail(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}/thumbnail", headers=bearer(token))


def open_photo(account: KeyedAccount, name: str, sealed: bytes) -> bytes:
    """A photo as a store holds it, `sealed`, opened with the account's key under its name."""
    return unseal(account.key, sealed, photo_place(account.id, name))


def open_photo_file(account: KeyedAccount, file: Path) -> bytes:
    """A file of the directory store, opened."""
    return open_photo(account, file.name, file.read_bytes())
