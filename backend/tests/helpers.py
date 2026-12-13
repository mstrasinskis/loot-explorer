"""Helpers for tests that mock OpenRouter with respx: the chat completions of recognition and of
the chat model, the embeddings of search and the transcriptions of recorded messages; the
sign-in's cookie of a response; and a request over ASGI itself, for the routes that stream."""

import json
from collections.abc import MutableMapping
from http.cookies import Morsel, SimpleCookie
from typing import Any

import anyio
import httpx
import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth.cookie import SIGN_IN_COOKIE
from app.models import EMBEDDING_DIMENSION
from tests.recordings import webm

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"
TRANSCRIPTIONS_URL = "https://openrouter.ai/api/v1/audio/transcriptions"
CLIENT_HEADERS = {"X-Requested-With": "loot-explorer"}
# The address of the test clients, whose Host the API answers (HostCheck in app/main.py)
LOCAL_URL = "http://localhost"
RECOGNITION_MODEL = "google/gemini-3.5-flash-lite"
CHAT_MODEL = "openai/gpt-5.6-luna"
EMBEDDING_MODEL = "voyageai/voyage-4-lite"
TRANSCRIPTION_MODEL = "openai/gpt-4o-mini-transcribe"

# Only the magic bytes matter. The backend never decodes the image.
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + bytes(24)
JPEG_BYTES = b"\xff\xd8\xff\xe0" + bytes(24)
# A recording is counted, so it is a WebM recording of a second, built byte by byte.
WEBM_BYTES = webm()

USAGE = {"prompt_tokens": 1850, "completion_tokens": 420, "total_tokens": 2270, "cost": 0.000321}
EMBEDDING_USAGE = {"prompt_tokens": 12, "total_tokens": 12, "cost": 0.00000024}
# A transcription names its tokens as OpenAI's audio API does.
TRANSCRIPTION_USAGE = {
    "seconds": 4,
    "input_tokens": 70,
    "output_tokens": 12,
    "total_tokens": 82,
    "cost": 0.000148,
}

# The embedding requests that loading the seed sends: one for the items, and one for the
# functions of each of its 66 items, as the backfill embeds them.
SEED_EMBEDDING_REQUESTS = 1 + 66

ITEM_OUTPUT: dict[str, Any] = {
    "box_2d": [120, 80, 640, 410],
    "name": "Canvas tote bag",
    "quantity": 2,
    "notes": ["A beige canvas tote bag.", "Has two long handles.", "Used for carrying groceries."],
    "functions": ["carries groceries", "holds a laptop"],
    "category": "bags",
    "colors": ["beige"],
    "purchasePrice": 25,
}


def sign_in_cookie(response: httpx.Response) -> Morsel[str]:
    """The one `loot_sign_in` cookie that the response sets, with its attributes."""
    [header] = [
        header
        for header in response.headers.get_list("set-cookie")
        if header.startswith(f"{SIGN_IN_COOKIE}=")
    ]
    cookie: SimpleCookie = SimpleCookie()
    cookie.load(header)
    return cookie[SIGN_IN_COOKIE]


def signed_in_secret(response: httpx.Response) -> str:
    """The secret of the sign-in that the response opened, which only its cookie holds."""
    return sign_in_cookie(response).value


async def load_by_url(api: httpx.AsyncClient, url: str, secret: str) -> httpx.Response:
    """GET `url` as a browser loads an `<img>` or a download's link: with the sign-in's cookie,
    and neither the client header nor a Bearer."""
    request = api.build_request("GET", url, headers={"Cookie": f"{SIGN_IN_COOKIE}={secret}"})
    del request.headers["X-Requested-With"]
    return await api.send(request)


def post_image(
    client: TestClient,
    content: bytes = PNG_BYTES,
    *,
    content_type: str = "image/png",
    headers: dict[str, str] = CLIENT_HEADERS,
    path: str = "/api/recognize",
) -> httpx2.Response:
    return client.post(
        path,
        files={"image": ("photo", content, content_type)},
        headers=headers,
    )


def post_audio(
    client: TestClient,
    content: bytes = WEBM_BYTES,
    *,
    content_type: str = "audio/webm",
    headers: dict[str, str] = CLIENT_HEADERS,
) -> httpx2.Response:
    return client.post(
        "/api/transcribe",
        files={"audio": ("recording", content, content_type)},
        headers=headers,
    )


def transcription(text: object, *, usage: object = TRANSCRIPTION_USAGE) -> dict[str, Any]:
    """An OpenRouter transcription of a recording."""
    body: dict[str, Any] = {"text": text}
    if usage is not None:
        body["usage"] = usage
    return body


def completion(
    content: object,
    *,
    usage: object = USAGE,
    finish_reason: str = "stop",
    refusal: str | None = None,
) -> dict[str, Any]:
    """An OpenRouter chat completion. A dict or list `content` is sent as JSON text."""
    text = content if isinstance(content, str) or content is None else json.dumps(content)
    body: dict[str, Any] = {
        "id": "gen-test",
        "object": "chat.completion",
        "model": "google/gemini-3.5-flash-lite",
        "choices": [
            {
                "index": 0,
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": text, "refusal": refusal},
            }
        ],
    }
    if usage is not None:
        body["usage"] = usage
    return body


def chat_completion(content: str, *, usage: object = USAGE) -> dict[str, Any]:
    """A chat completion that the SDK accepts. It requires more fields than recognition reads."""
    body: dict[str, Any] = {
        "id": "gen-test",
        "object": "chat.completion",
        "created": 1_790_000_000,
        "model": CHAT_MODEL,
        "system_fingerprint": None,
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
    }
    if usage is not None:
        body["usage"] = usage
    return body


def model_output(*items: object, safety_block: object = None) -> dict[str, Any]:
    return {"items": list(items), "safetyBlock": safety_block}


def vector(marker: float, dimension: int = EMBEDDING_DIMENSION) -> list[float]:
    """A vector that its first value tells apart, also as the item keeps it, scaled to its largest
    value."""
    return [marker, 1.0] + [0.0] * (dimension - 2)


def direction(*values: float) -> list[float]:
    """A vector along `values`, padded with zeros."""
    return [*values, *[0.0] * (EMBEDDING_DIMENSION - len(values))]


def embeddings_body(*vectors: list[float], usage: object = EMBEDDING_USAGE) -> dict[str, Any]:
    body: dict[str, Any] = {
        "object": "list",
        "model": EMBEDDING_MODEL,
        "data": [
            {"object": "embedding", "index": index, "embedding": values}
            for index, values in enumerate(vectors)
        ],
    }
    if usage is not None:
        body["usage"] = usage
    return body


def embed_each_text(request: httpx.Request, usage: object = None) -> httpx.Response:
    """Answer an embeddings request with a vector for each text, without usage unless given."""
    texts = json.loads(request.content)["input"]
    return httpx.Response(200, json=embeddings_body(*(vector(1) for _ in texts), usage=usage))


async def stream_over_asgi(
    app: FastAPI,
    path: str,
    body: dict[str, Any] | None,
    headers: dict[str, str],
    events: list[dict[str, Any]],
    leave: anyio.Event | None = None,
    status: int = 200,
) -> None:
    """Post `body` as JSON to `path` over ASGI itself, with `headers`, appending each event's
    data to `events` as the app sends it, and leave once `leave` is set. The response's status
    must be `status`. httpx's ASGITransport
    hands the test the body only once the app has sent all of it, and tells the app of a
    disconnect only then, so it can show neither a step before the answer nor a client that
    leaves."""
    content = b"" if body is None else json.dumps(body).encode()
    scope = {
        "type": "http",
        # As uvicorn's: a server below spec 2.4 tells the app of a disconnect only on a receive.
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"localhost"),
            *([(b"content-type", b"application/json")] if body is not None else []),
            (b"content-length", str(len(content)).encode()),
            *((name.lower().encode(), value.encode()) for name, value in headers.items()),
        ],
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 80),
    }
    body_sent = False

    async def receive() -> dict[str, Any]:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": content, "more_body": False}
        await (leave or anyio.Event()).wait()
        return {"type": "http.disconnect"}

    async def send(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.start":
            assert message["status"] == status
            return
        for line in message.get("body", b"").decode().splitlines():
            if line.startswith("data: "):
                events.append(json.loads(line.removeprefix("data: ")))

    await app(scope, receive, send)
