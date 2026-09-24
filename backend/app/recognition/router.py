from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile

from app.config import Settings
from app.dependencies import current_account, require_client_header
from app.errors import ApiError, error_responses
from app.recognition.schemas import RecognizeResponse
from app.recognition.service import recognize_image
from app.responses import AsciiJSONResponse
from app.uploads import detect_image_type

router = APIRouter()


@router.post(
    "/api/recognize",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "unsupported_image",
        "image_too_large",
        "sensitive_content",
        "low_confidence",
        "unsupported_content",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
        "not_configured",
    ),
    dependencies=[Depends(require_client_header), Depends(current_account)],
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
        raise ApiError("invalid_request", "The image file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise ApiError(
            "image_too_large", f"The image is larger than {settings.max_upload_bytes} bytes."
        )
    mime_type = detect_image_type(data)
    if mime_type is None:
        raise ApiError("unsupported_image", "The image is not a JPEG, PNG, WebP or GIF file.")

    return await recognize_image(
        request.app.state.http_client, settings, settings.recognition_model, data, mime_type, log
    )
