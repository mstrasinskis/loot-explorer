"""POST /api/transcribe against a mocked OpenRouter: the upload checks, the request it sends, the
text it returns, the error codes, the cleanup of the upload and the request log."""

import base64
import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from app.config import Settings
from app.main import create_app
from app.transcription.service import MAX_AUDIO_BYTES, MAX_AUDIO_SECONDS
from tests.conftest import TEST_API_KEY, without_accounts
from tests.helpers import (
    CLIENT_HEADERS,
    LOCAL_URL,
    PNG_BYTES,
    TRANSCRIPTION_MODEL,
    TRANSCRIPTIONS_URL,
    WEBM_BYTES,
    post_audio,
    transcription,
)
from tests.recordings import mp4, ogg, webm

EXPECTED_USAGE = {
    "model": TRANSCRIPTION_MODEL,
    "promptTokens": 70,
    "completionTokens": 12,
    "totalTokens": 82,
    "costCents": 0.0148,
}


def answer_with(body: dict[str, Any], status: int = 200) -> respx.Route:
    return respx.post(TRANSCRIPTIONS_URL).mock(return_value=httpx.Response(status, json=body))


def sent_body(route: respx.Route) -> dict[str, Any]:
    return json.loads(route.calls.last.request.content)


def error(code: str, message: str, usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {"code": code, "message": message, "details": None},
        "usage": usage,
    }


def test_recording_returns_its_text_trimmed_and_the_usage(client: TestClient) -> None:
    with respx.mock:
        route = answer_with(transcription("  Где мой зонт? Check the backpack.\n"))
        response = post_audio(client)

    assert response.status_code == 200
    assert response.json() == {
        "text": "Где мой зонт? Check the backpack.",
        "usage": EXPECTED_USAGE,
    }
    # No language, so that the model keeps the one spoken, and no translation.
    assert sent_body(route) == {
        "model": TRANSCRIPTION_MODEL,
        "input_audio": {"data": base64.b64encode(WEBM_BYTES).decode(), "format": "webm"},
    }


@pytest.mark.parametrize(
    ("content", "audio_format"),
    [
        (WEBM_BYTES, "webm"),
        (ogg(), "ogg"),
        (mp4(), "m4a"),
    ],
    ids=["webm", "ogg", "mp4"],
)
def test_format_comes_from_the_magic_bytes(
    client: TestClient, content: bytes, audio_format: str
) -> None:
    with respx.mock:
        route = answer_with(transcription("Hello"))
        # The declared type is ignored.
        response = post_audio(client, content, content_type="application/octet-stream")

    assert response.status_code == 200
    assert sent_body(route)["input_audio"] == {
        "data": base64.b64encode(content).decode(),
        "format": audio_format,
    }


@pytest.mark.parametrize(
    "content",
    [
        b"plain text, not a recording",
        PNG_BYTES,
        b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(16),
        b"ID3\x04\x00" + bytes(20),
        b"\x1a\x45\xdf",
    ],
    ids=["text", "png", "wav", "mp3", "truncated_webm_signature"],
)
def test_file_that_is_not_a_supported_recording_is_rejected(
    client: TestClient, content: bytes
) -> None:
    with respx.mock:
        response = post_audio(client, content)

    assert response.status_code == 415
    assert response.json() == error(
        "unsupported_audio", "The recording is not WebM, Ogg or MP4 audio."
    )


@pytest.mark.parametrize(
    ("request_options", "message"),
    [
        pytest.param(
            {"files": {"recording": ("recording", WEBM_BYTES, "audio/webm")}},
            "body.audio: Field required",
            id="missing_field",
        ),
        pytest.param(
            {"files": {"audio": ("recording", b"", "audio/webm")}},
            "The recording is empty.",
            id="empty_file",
        ),
        pytest.param(
            {"data": {"audio": "text-instead-of-a-file"}},
            "body.audio: Value error, Expected UploadFile, received: <class 'str'>",
            id="text_field",
        ),
    ],
)
def test_invalid_request_is_rejected_before_the_provider_call(
    client: TestClient, request_options: dict[str, Any], message: str
) -> None:
    with respx.mock:
        response = client.post("/api/transcribe", headers=CLIENT_HEADERS, **request_options)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["message"] == message


def test_request_without_the_client_header_is_forbidden(client: TestClient) -> None:
    with respx.mock:
        response = post_audio(client, headers={})

    assert response.status_code == 403
    assert response.json() == error("forbidden", "Send the X-Requested-With: loot-explorer header.")


@pytest.mark.parametrize(
    "content",
    [webm(codecs=(b"A_VORBIS",)), ogg(head=b"\x01vorbis" + bytes(22)), mp4(tracks=2)],
    ids=["vorbis_in_webm", "vorbis_in_ogg", "two_tracks_in_mp4"],
)
def test_recording_whose_audio_cannot_be_counted_is_rejected_before_the_call(
    client: TestClient, content: bytes
) -> None:
    with respx.mock:
        response = post_audio(client, content)

    assert response.status_code == 415
    assert response.json() == error(
        "unsupported_audio",
        "The recording is not Opus in WebM or Ogg, or AAC in MP4, in one track.",
    )


@pytest.mark.parametrize(
    "content",
    [
        webm(MAX_AUDIO_SECONDS + 1),
        ogg(MAX_AUDIO_SECONDS + 1),
        mp4(MAX_AUDIO_SECONDS + 1, fragments=4),
        # The header's length is not what the provider bills.
        webm(MAX_AUDIO_SECONDS + 1, stated_seconds=30),
        # At a bitrate this low, an hour takes the bytes of a minute at 64 kbps.
        webm(3600, packet=bytes([31 << 3 | 3, 6]), packet_seconds=0.12),
    ],
    ids=["webm", "ogg", "fragmented_mp4", "shorter_stated_length", "an_hour_at_a_low_bitrate"],
)
def test_recording_longer_than_the_limit_is_rejected_before_the_call(
    client: TestClient, content: bytes
) -> None:
    assert len(content) < MAX_AUDIO_BYTES
    with respx.mock:
        response = post_audio(client, content)

    assert response.status_code == 413
    assert response.json() == error(
        "audio_too_large", f"The recording is longer than {MAX_AUDIO_SECONDS} seconds."
    )


def test_recording_of_the_longest_length_is_accepted(client: TestClient) -> None:
    with respx.mock:
        answer_with(transcription("Hello"))
        response = post_audio(client, webm(MAX_AUDIO_SECONDS))

    assert response.status_code == 200


def test_recording_over_the_limit_is_rejected(client: TestClient) -> None:
    content = WEBM_BYTES + bytes(MAX_AUDIO_BYTES + 1 - len(WEBM_BYTES))
    with respx.mock:
        response = post_audio(client, content)

    assert response.status_code == 413
    assert response.json() == error(
        "audio_too_large", f"The recording is larger than {MAX_AUDIO_BYTES} bytes."
    )


def test_recording_at_the_limit_is_accepted(client: TestClient) -> None:
    content = webm(size=MAX_AUDIO_BYTES)
    assert len(content) == MAX_AUDIO_BYTES
    with respx.mock:
        route = answer_with(transcription("Hello"))
        response = post_audio(client, content)

    assert response.status_code == 200
    assert base64.b64decode(sent_body(route)["input_audio"]["data"]) == content


def test_missing_key_is_not_configured_and_calls_nobody(
    make_settings: Callable[..., Settings],
) -> None:
    app = without_accounts(create_app(make_settings(openrouter_api_key=None)))
    with TestClient(app, base_url=LOCAL_URL) as client, respx.mock:
        response = post_audio(client)

    assert response.status_code == 503
    assert response.json() == error("not_configured", "OPENROUTER_API_KEY is not set.")


def test_upstream_error_is_provider_error(client: TestClient) -> None:
    with respx.mock:
        answer_with({"error": {"code": 400, "message": "Unsupported audio format"}}, 400)
        response = post_audio(client)

    assert response.status_code == 502
    assert response.json() == error(
        "provider_error", "OpenRouter returned HTTP 400: Unsupported audio format"
    )


def test_timeout_is_provider_timeout(client: TestClient) -> None:
    with respx.mock:
        respx.post(TRANSCRIPTIONS_URL).mock(side_effect=httpx.ReadTimeout("slow"))
        response = post_audio(client)

    assert response.status_code == 504
    assert response.json() == error(
        "provider_timeout", "OpenRouter did not answer within 60 seconds."
    )


def test_answer_without_text_is_provider_error_and_billed(client: TestClient) -> None:
    with respx.mock:
        answer_with(transcription(None))
        response = post_audio(client)

    assert response.status_code == 502
    assert response.json() == error(
        "provider_error", "OpenRouter returned no text.", EXPECTED_USAGE
    )


def test_recording_without_speech_returns_an_empty_text(client: TestClient) -> None:
    with respx.mock:
        answer_with(transcription(" \n", usage=None))
        response = post_audio(client)

    assert response.status_code == 200
    assert response.json() == {"text": "", "usage": None}


@pytest.mark.parametrize("upstream_status", [200, 500], ids=["success", "provider_error"])
def test_the_upload_is_closed_after_the_request(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, upstream_status: int
) -> None:
    # The parser makes Starlette's uploads, whose files spill to disk beyond 1 MB.
    closed: list[str | None] = []
    close = UploadFile.close

    async def record_close(upload: UploadFile) -> None:
        closed.append(upload.filename)
        await close(upload)

    monkeypatch.setattr(UploadFile, "close", record_close)
    with respx.mock:
        answer_with(transcription("Hello"), upstream_status)
        post_audio(client)

    assert closed == ["recording"]


def logged_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    [record] = [record for record in caplog.records if record.name == "app.main"]
    return json.loads(record.getMessage().removeprefix("request "))


def test_request_log_has_the_usage_and_neither_the_recording_nor_the_text(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    text = "Where is my umbrella"
    with caplog.at_level(logging.INFO, logger="app"), respx.mock:
        answer_with(transcription(text))
        response = post_audio(client)

    fields = logged_fields(caplog)
    assert fields == {
        "request_id": response.headers["x-request-id"],
        "method": "POST",
        "path": "/api/transcribe",
        "status": 200,
        "latency_ms": fields["latency_ms"],
        "model": TRANSCRIPTION_MODEL,
        "audio_bytes": len(WEBM_BYTES),
        "audio_format": "webm",
        "audio_seconds": 1.0,
        "upstream_status": 200,
        "prompt_tokens": 70,
        "completion_tokens": 12,
        "total_tokens": 82,
        "cost_cents": 0.0148,
        "output_chars": len(text),
    }
    assert TEST_API_KEY not in caplog.text
    assert base64.b64encode(WEBM_BYTES).decode() not in caplog.text
    assert text not in caplog.text
