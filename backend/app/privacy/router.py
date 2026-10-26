from functools import partial

from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import current_account, require_client_header
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import error_responses
from app.privacy.schemas import PhotoCheckResponse
from app.privacy.service import check_photo
from app.request_limit import within_request_limit
from app.responses import AsciiJSONResponse
from app.uploads import ImageUpload, read_image

router = APIRouter()


@router.post(
    "/api/photos/check",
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
async def check_photo_privacy(
    request: Request,
    image: ImageUpload,
    settings: SettingsDep,
    http_client: HttpClientDep,
    record_usage: UsageRecorder,
) -> PhotoCheckResponse:
    """Check a photo for personal data, as the photo editor does before it stores a new photo.
    The recognitions check their photos themselves. Nothing stores the photo.

    A photo that shows some gets 422 `personal_data`, with the categories found in the error's
    `categories`, and an answer that does not decide gets 502 `invalid_model_output`. Each
    request that the provider billed, failed ones included, counts in `GET /api/usage` and in
    its `privacy` part.
    """
    log: dict[str, object] = request.state.log_fields
    data, mime_type = await read_image(image, settings.max_upload_bytes, log)
    usage = await check_photo(
        http_client, settings, data, mime_type, log, partial(record_usage, "privacy")
    )
    return PhotoCheckResponse(usage=usage)
