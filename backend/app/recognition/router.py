from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Header, Request, UploadFile

from app.config import Settings
from app.recognition.schemas import ERROR_STATUS, ErrorResponse, RecognizeResponse
from app.recognition.service import RecognitionError, recognize_image
from app.responses import AsciiJSONResponse

CLIENT_HEADER_VALUE = "saccus"

router = APIRouter()


def _error_responses() -> dict[int | str, dict[str, Any]]:
    codes_by_status: dict[int, list[str]] = {}
    for code, status in ERROR_STATUS.items():
        codes_by_status.setdefault(status, []).append(code)
    return {
        status: {"model": ErrorResponse, "description": ", ".join(codes)}
        for status, codes in sorted(codes_by_status.items())
    }


def require_client_header(
    x_requested_with: Annotated[
        str | None,
        Header(description=f"Must be `{CLIENT_HEADER_VALUE}`. Requests without it get 403."),
    ] = None,
) -> None:
    # A custom header makes the browser send a CORS preflight, which the allowlist rejects,
    # so other sites cannot post forms here and spend the OpenRouter credits.
    if x_requested_with != CLIENT_HEADER_VALUE:
        raise RecognitionError(
            "forbidden", f"Send the X-Requested-With: {CLIENT_HEADER_VALUE} header."
        )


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


@router.post(
    "/api/recognize",
    response_class=AsciiJSONResponse,
    responses=_error_responses(),
    dependencies=[Depends(require_client_header)],
)
async def recognize(
    request: Request,
    image: Annotated[
        UploadFile,
        File(description="The photo as JPEG, PNG, WebP or GIF. The declared type is ignored."),
    ],
) -> RecognizeResponse:
    """Recognize the belongings in a photo."""
    settings: Settings = request.app.state.settings
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.recognition_model

    # Reading one byte past the limit tells a file at the limit from a larger one.
    data = await image.read(settings.max_upload_bytes + 1)
    log["image_bytes"] = len(data)
    if not data:
        raise RecognitionError("invalid_request", "The image file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise RecognitionError(
            "image_too_large", f"The image is larger than {settings.max_upload_bytes} bytes."
        )
    mime_type = detect_image_type(data)
    if mime_type is None:
        raise RecognitionError(
            "unsupported_image", "The image is not a JPEG, PNG, WebP or GIF file."
        )

    return await recognize_image(request.app.state.http_client, settings, data, mime_type, log)
