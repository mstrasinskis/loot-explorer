from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import current_account, require_client_header
from app.dependencies import HttpClientDep, SettingsDep, UsageRecorder
from app.errors import ApiError, error_responses
from app.request_limit import within_request_limit
from app.responses import AsciiJSONResponse
from app.transcription.schemas import TranscriptionResponse
from app.transcription.service import AudioUpload, read_audio, transcribe_audio

router = APIRouter()


@router.post(
    "/api/transcribe",
    response_class=AsciiJSONResponse,
    responses=error_responses(
        "invalid_request",
        "unauthorized",
        "forbidden",
        "rate_limited",
        "unsupported_audio",
        "audio_too_large",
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
async def transcribe(
    request: Request,
    audio: AudioUpload,
    settings: SettingsDep,
    http_client: HttpClientDep,
    record_usage: UsageRecorder,
) -> TranscriptionResponse:
    """Transcribe a recorded message, which the chats put in their message field for the person
    to edit and send. Nothing stores the recording or the text.

    Each request that the provider billed, failed ones included, counts in `GET /api/usage` and
    in its `transcription` part.
    """
    log: dict[str, object] = request.state.log_fields
    log["model"] = settings.transcription_model
    data, audio_format = await read_audio(audio, log)
    try:
        response = await transcribe_audio(http_client, settings, data, audio_format, log)
    except ApiError as error:
        if error.usage is not None:
            await record_usage("transcription", error.usage, error.code)
        raise
    if response.usage is not None:
        await record_usage("transcription", response.usage, None)
    return response
