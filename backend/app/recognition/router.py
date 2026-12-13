from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import current_account, require_client_header
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import ApiError, error_responses
from app.recognition.schemas import RecognizeResponse
from app.recognition.service import recognize_image
from app.request_limit import within_request_limit
from app.responses import AsciiJSONResponse
from app.uploads import ImageUpload, read_image

router = APIRouter()


@router.post(
    "/api/recognize",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "rate_limited",
        "unsupported_image",
        "image_too_large",
        "sensitive_content",
        "low_confidence",
        "unsupported_content",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
        "out_of_credit",
        "not_configured",
    ),
    dependencies=[
        Depends(require_client_header),
        Depends(current_account),
        Depends(within_request_limit),
    ],
)
async def recognize(
    request: Request,
    image: ImageUpload,
    settings: SettingsDep,
    http_client: HttpClientDep,
    record_usage: UsageRecorder,
) -> RecognizeResponse:
    """Recognize the belongings in a photo. Each request that the provider billed, a failed
    one included, counts in `GET /api/usage`."""
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.recognition_model
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    try:
        recognition = await recognize_image(
            http_client,
            settings,
            settings.recognition_model,
            data,
            mime_type,
            log,
        )
    except ApiError as error:
        if error.usage is not None:
            await record_usage("recognition", error.usage, error.code)
        raise
    if recognition.usage is not None:
        await record_usage("recognition", recognition.usage, None)
    return RecognizeResponse(items=recognition.items, usage=recognition.usage)
