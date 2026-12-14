"""Helpers for tests of the photo routes: images to upload and the photo requests."""

import io
from typing import Any

import httpx
from PIL import ExifTags, Image, ImageCms
from PIL.PngImagePlugin import PngInfo

from tests.conftest import bearer
from tests.items import ITEM, new_id, put_item


def encode(image: Image.Image, image_format: str = "JPEG", **params: Any) -> bytes:
    output = io.BytesIO()
    image.save(output, image_format, **params)
    return output.getvalue()


def jpeg(width: int, height: int, **params: Any) -> bytes:
    return encode(Image.new("RGB", (width, height), "teal"), **params)


# What the metadata of `with_metadata()` holds in each of its places, and no pixel does
MARKER = b"loot-metadata-marker"
SRGB_PROFILE = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def with_metadata(image_format: str, mode: str = "RGB") -> bytes:
    """An image whose every kind of metadata that its format holds names MARKER: EXIF with a
    camera and a place, XMP, a comment and a text chunk, with an sRGB colour profile beside them,
    where the format has each."""
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = MARKER.decode()
    exif[ExifTags.Base.GPSInfo] = {ExifTags.GPS.GPSLatitude: (55.0, 45.0, 21.0)}
    xmp = b'<x:xmpmeta xmlns:x="adobe:ns:meta/">' + MARKER + b"</x:xmpmeta>"
    image = Image.new(mode, (40, 30), "teal" if mode != "P" else 3)
    if image_format == "JPEG":
        params = {"exif": exif, "xmp": xmp, "comment": MARKER, "icc_profile": SRGB_PROFILE}
    elif image_format == "PNG":
        text = PngInfo()
        text.add_text("Comment", MARKER.decode())
        text.add_itxt("XML:com.adobe.xmp", xmp.decode())
        params = {"pnginfo": text, "exif": exif, "icc_profile": SRGB_PROFILE}
    elif image_format == "WEBP":
        params = {"exif": exif, "xmp": xmp, "icc_profile": SRGB_PROFILE}
    else:
        params = {"comment": MARKER}
    data = encode(image, image_format, **params)
    assert MARKER in data
    return data


async def create_item(api: httpx.AsyncClient, token: str) -> tuple[str, dict[str, Any]]:
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM)
    assert response.status_code == 201
    return item_id, response.json()


async def put_photo(
    api: httpx.AsyncClient,
    token: str,
    item_id: str,
    content: bytes,
    original: bytes | None = None,
) -> httpx.Response:
    """Upload an item's photo, and with `original` the photo before its background was blurred."""
    files = {"image": ("photo", content, "application/octet-stream")}
    if original is not None:
        files["original"] = ("original", original, "application/octet-stream")
    return await api.put(f"/api/items/{item_id}/photo", files=files, headers=bearer(token))


async def get_photo(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}/photo", headers=bearer(token))


async def get_thumbnail(api: httpx.AsyncClient, token: str, item_id: str) -> httpx.Response:
    return await api.get(f"/api/items/{item_id}/thumbnail", headers=bearer(token))
