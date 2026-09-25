"""The chat model for search, against a mocked OpenRouter."""

import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import respx
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, ConfigDict

from app.config import Settings
from app.errors import ApiError
from app.llm.chat import build_chat_model, read_usage
from app.schemas import Usage
from tests.conftest import TEST_API_KEY
from tests.helpers import OPENROUTER_URL, USAGE

pytestmark = pytest.mark.anyio

CHAT_MODEL = "openai/gpt-5.6-luna"


class Answer(BaseModel):
    # Strict structured output needs additionalProperties: false, which this adds to the schema.
    model_config = ConfigDict(extra="forbid")

    word: str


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


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    # Recognition's timeout, as on the app's client
    async with httpx.AsyncClient(timeout=60) as client:
        yield client


async def ask(
    http_client: httpx.AsyncClient, settings: Settings, response: httpx.Response
) -> tuple[dict[str, Any], httpx.Request]:
    model = build_chat_model(http_client, settings, timeout_seconds=10)
    structured = model.with_structured_output(
        Answer, method="json_schema", strict=True, include_raw=True
    )
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(return_value=response)
        result = await structured.ainvoke("Name one e-reader.")
    return result, route.calls.last.request


async def test_request_asks_for_strict_output_at_the_lowest_effort(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    result, request = await ask(http_client, make_settings(), response)

    assert result["parsed"] == Answer(word="kindle")
    body = json.loads(request.content)
    assert body["model"] == CHAT_MODEL
    assert body["reasoning"] == {"effort": "none"}
    assert body["provider"] == {"require_parameters": True}
    assert body["stream"] is False
    # luna does not accept a temperature.
    assert "temperature" not in body
    assert body["response_format"]["type"] == "json_schema"
    json_schema = body["response_format"]["json_schema"]
    assert json_schema["strict"] is True
    assert json_schema["schema"]["additionalProperties"] is False


async def test_request_carries_the_key_the_app_title_and_its_own_timeout(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    _, request = await ask(http_client, make_settings(), response)

    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.headers["x-openrouter-title"] == "Saccus"
    assert "http-referer" not in request.headers
    assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 10)


async def test_request_goes_to_the_configured_base_url(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings(openrouter_base_url="https://proxy.example/v1/")
    model = build_chat_model(http_client, settings, timeout_seconds=10)

    with respx.mock:
        route = respx.post("https://proxy.example/v1/chat/completions").respond(
            json=chat_completion("An e-reader.")
        )
        await model.ainvoke("Name one e-reader.")

    assert route.call_count == 1


@pytest.mark.parametrize(
    ("failure", "error_type"),
    [
        (
            httpx.Response(502, json={"error": {"code": 502, "message": "Bad gateway"}}),
            OpenRouterError,
        ),
        (httpx.ConnectError("refused"), httpx.ConnectError),
        (httpx.ReadTimeout("slow"), httpx.ReadTimeout),
    ],
    ids=["server-error", "connection", "timeout"],
)
async def test_failures_are_not_retried(
    http_client: httpx.AsyncClient,
    make_settings: Callable[..., Settings],
    failure: httpx.Response | Exception,
    error_type: type[Exception],
) -> None:
    model = build_chat_model(http_client, make_settings(), timeout_seconds=10)

    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(side_effect=[failure])
        with pytest.raises(error_type):
            await model.ainvoke("Name one e-reader.")

    assert route.call_count == 1


async def test_usage_comes_from_the_raw_message(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    result, _ = await ask(http_client, make_settings(), response)

    assert read_usage(result["raw"], CHAT_MODEL) == Usage(
        model=CHAT_MODEL,
        prompt_tokens=1850,
        completion_tokens=420,
        total_tokens=2270,
        cost_cents=0.0321,
    )


async def test_a_response_without_usage_has_none(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}', usage=None))

    result, _ = await ask(http_client, make_settings(), response)

    assert read_usage(result["raw"], CHAT_MODEL) is None


async def test_a_missing_cost_counts_as_zero(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    counts = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}', usage=counts))

    result, _ = await ask(http_client, make_settings(), response)

    usage = read_usage(result["raw"], CHAT_MODEL)
    assert usage is not None
    assert (usage.total_tokens, usage.cost_cents) == (12, 0)


async def test_a_missing_key_is_not_configured(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    with pytest.raises(ApiError) as error:
        build_chat_model(http_client, make_settings(openrouter_api_key=None), timeout_seconds=10)

    assert error.value.code == "not_configured"
