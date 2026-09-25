"""Helpers for tests that mock OpenRouter with respx: the chat completions of recognition and of
the chat model, and the embeddings of search."""

import json
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.models import EMBEDDING_DIMENSION

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"
CLIENT_HEADERS = {"X-Requested-With": "saccus"}
CHAT_MODEL = "openai/gpt-5.6-luna"
EMBEDDING_MODEL = "voyageai/voyage-4-lite"

# Only the magic bytes matter. The backend never decodes the image.
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + bytes(24)
JPEG_BYTES = b"\xff\xd8\xff\xe0" + bytes(24)

USAGE = {"prompt_tokens": 1850, "completion_tokens": 420, "total_tokens": 2270, "cost": 0.000321}
EMBEDDING_USAGE = {"prompt_tokens": 12, "total_tokens": 12, "cost": 0.00000024}

ITEM_OUTPUT: dict[str, Any] = {
    "box_2d": [120, 80, 640, 410],
    "name": "Canvas tote bag",
    "description": "A beige canvas tote bag.",
    "longDescription": "A beige canvas tote bag with two long shoulder straps.",
    "category": "bags",
    "tags": ["tote", "shopping"],
    "color": "beige",
    "material": "canvas",
    "weight": 0.3,
    "size": "M",
    "purchasePrice": 25,
    "volume_estimate": {
        "dimensions_cm": {"width": 40, "height": 42, "depth": 10},
        "compressibility": "high",
        "confidence": 0.7,
    },
    "orientation": "vertical",
}


def post_image(
    client: TestClient,
    content: bytes = PNG_BYTES,
    *,
    content_type: str = "image/png",
    headers: dict[str, str] = CLIENT_HEADERS,
) -> httpx.Response:
    return client.post(
        "/api/recognize",
        files={"image": ("photo", content, content_type)},
        headers=headers,
    )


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


def model_output(*items: dict[str, Any], safety_block: object = None) -> dict[str, Any]:
    return {"items": list(items), "safetyBlock": safety_block}


def vector(marker: float, dimension: int = EMBEDDING_DIMENSION) -> list[float]:
    """A vector that its first value tells apart."""
    return [marker] + [0.0] * (dimension - 1)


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
