from typing import Annotated

from fastapi import APIRouter, Depends, File, Request, UploadFile

from app.config import Settings
from app.dependencies import current_account, require_client_header
from app.errors import error_responses
from app.recognition.schemas import RecognizeResponse
from app.recognition.service import recognize_image
from app.responses import AsciiJSONResponse
from app.uploads import read_image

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
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    return await recognize_image(
        request.app.state.http_client, settings, settings.recognition_model, data, mime_type, log
    )
