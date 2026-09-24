"""Image uploads and the checks that every one gets."""

from typing import Annotated

from fastapi import File, UploadFile

from app.errors import ApiError

ImageUpload = Annotated[
    UploadFile,
    File(description="The photo as JPEG, PNG, WebP or GIF. The declared type is ignored."),
]


def detect_image_type(data: bytes) -> str | None:
    """The MIME type that the file's magic bytes show, if it is a supported image."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_image(
    upload: UploadFile, max_bytes: int, log: dict[str, object]
) -> tuple[bytes, str]:
    """The uploaded image and its MIME type, after the checks that every image upload gets.

    The declared type is ignored. The size goes into the request log.
    """
    # Reading one byte past the limit tells a file at the limit from a larger one.
    data = await upload.read(max_bytes + 1)
    log["image_bytes"] = len(data)
    if not data:
        raise ApiError("invalid_request", "The image file is empty.")
    if len(data) > max_bytes:
        raise ApiError("image_too_large", f"The image is larger than {max_bytes} bytes.")
    mime_type = detect_image_type(data)
    if mime_type is None:
        raise ApiError("unsupported_image", "The image is not a JPEG, PNG, WebP or GIF file.")
    return data, mime_type
