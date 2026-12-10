"""Helpers for tests of the photo routes: images to upload and the photo requests."""

import io
from typing import Any

import httpx
from PIL import Image

from tests.conftest import bearer
from tests.items import ITEM, new_id, put_item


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
