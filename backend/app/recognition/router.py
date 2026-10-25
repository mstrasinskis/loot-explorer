from functools import partial

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import current_account, require_client_header
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import ApiError, error_responses
from app.privacy.service import check_photo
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
        "personal_data",
        "sensitive_content",
        "low_confidence",
        "unsupported_content",
        "invalid_model_output",
        "provider_error",
        "provider_timeout",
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
    """Recognize the belongings in a photo, after its privacy check.

    A photo that shows personal data gets 422 `personal_data`, with the categories found in the
    error's `categories`, and goes to no other model. Each request that the provider billed,
    the check's and the recognition's, failed ones included, counts in `GET /api/usage`, the
    check's in its `privacy` part too.
    """
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.recognition_model
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    privacy_usage = await check_photo(
        http_client, settings, data, mime_type, log, partial(record_usage, "privacy")
    )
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
    return RecognizeResponse(
        items=recognition.items, usage=recognition.usage, privacy_usage=privacy_usage
    )
