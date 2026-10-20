"""The checks of a recorded message and the OpenRouter call behind POST /api/transcribe."""

import base64
from typing import Annotated

import httpx
from fastapi import File, UploadFile

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import post, read_usage
from app.transcription.duration import audio_seconds
from app.transcription.schemas import TranscriptionResponse

# The frontend stops a recording after a minute, which it asks the browser to record at 64 kbps,
# under 500 KB. The limit leaves room for a browser that records at 256 kbps.
MAX_AUDIO_BYTES = 2 * 1024 * 1024
# The minute and the moment that the frontend's stop takes to land. The provider bills by the
# length, which the size does not bound: a low bitrate fits an hour in the bytes of a minute.
MAX_AUDIO_SECONDS = 65

AudioUpload = Annotated[
    UploadFile,
    File(
        description="The recording as Opus in WebM or Ogg, or AAC in MP4, the formats that "
        f"browsers record, of up to {MAX_AUDIO_SECONDS} seconds. The declared type is ignored."
    ),
]


def detect_audio_format(data: bytes) -> str | None:
    """The OpenRouter format of the file by its magic bytes, if it is a supported container."""
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if data.startswith(b"OggS"):
        return "ogg"
    if data[4:8] == b"ftyp":
        return "m4a"
    return None


async def read_audio(upload: UploadFile, log: dict[str, object]) -> tuple[bytes, str]:
    """The uploaded recording and its format. The declared type is ignored, and the length is
    counted from the audio itself. The size, the format and the length go into the request log."""
    # Reading one byte past the limit tells a file at the limit from a larger one.
    data = await upload.read(MAX_AUDIO_BYTES + 1)
    log["audio_bytes"] = len(data)
    if not data:
        raise ApiError("invalid_request", "The recording is empty.")
    if len(data) > MAX_AUDIO_BYTES:
        raise ApiError("audio_too_large", f"The recording is larger than {MAX_AUDIO_BYTES} bytes.")
    audio_format = detect_audio_format(data)
    if audio_format is None:
        raise ApiError("unsupported_audio", "The recording is not WebM, Ogg or MP4 audio.")
    log["audio_format"] = audio_format
    seconds = audio_seconds(data, audio_format)
    if seconds is None:
        raise ApiError(
            "unsupported_audio",
            "The recording is not Opus in WebM or Ogg, or AAC in MP4, in one track.",
        )
    log["audio_seconds"] = round(seconds, 1)
    if seconds > MAX_AUDIO_SECONDS:
        raise ApiError(
            "audio_too_large", f"The recording is longer than {MAX_AUDIO_SECONDS} seconds."
        )
    return data, audio_format


async def transcribe_audio(
    client: httpx.AsyncClient,
    settings: Settings,
    audio: bytes,
    audio_format: str,
    log: dict[str, object],
) -> TranscriptionResponse:
    """Send the recording to TRANSCRIPTION_MODEL and return what it heard. Raises ApiError. Fills
    `log` with what the request log line reports."""
    model = settings.transcription_model
    payload = await post(
        client,
        settings,
        "audio/transcriptions",
        # Without a language the model detects it, so the text stays in the language spoken,
        # a mix of languages too.
        {
            "model": model,
            "input_audio": {
                "data": base64.b64encode(audio).decode("ascii"),
                "format": audio_format,
            },
        },
        timeout=settings.openrouter_timeout_seconds,
        log=log,
    )
    usage = read_usage(payload, model)
    if usage is not None:
        log.update(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost_cents=usage.cost_cents,
        )
    text = payload.get("text")
    if not isinstance(text, str):
        raise ApiError("provider_error", "OpenRouter returned no text.", usage)
    text = text.strip()
    # Never log the text itself.
    log["output_chars"] = len(text)
    return TranscriptionResponse(text=text, usage=usage)
