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
from app.llm.chat import build_chat_model, message_usage
from app.schemas import Usage
from tests.conftest import TEST_API_KEY
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, chat_completion

pytestmark = pytest.mark.anyio


class Answer(BaseModel):
    # Strict structured output needs additionalProperties: false, which this adds to the schema.
    model_config = ConfigDict(extra="forbid")

    word: str


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    # Recognition's timeout, as on the app's client
    async with httpx.AsyncClient(timeout=60) as client:
        yield client


async def ask(
    http_client: httpx.AsyncClient,
    settings: Settings,
    response: httpx.Response,
    reasoning_effort: str | None = "none",
) -> tuple[dict[str, Any], httpx.Request]:
    model = build_chat_model(
        http_client,
        settings,
        settings.chat_model,
        timeout_seconds=10,
        reasoning_effort=reasoning_effort,
    )
    structured = model.with_structured_output(
        Answer, method="json_schema", strict=True, include_raw=True
    )
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(return_value=response)
        result = await structured.ainvoke("Name one e-reader.")
    # With include_raw, a dict of the raw message and the parsed answer
    assert isinstance(result, dict)
    return result, route.calls.last.request


async def test_request_asks_for_strict_output_at_the_callers_effort(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    result, request = await ask(http_client, make_settings(), response)

    assert result["parsed"] == Answer(word="kindle")
    body = json.loads(request.content)
    assert body["model"] == CHAT_MODEL
    assert body["reasoning"] == {"effort": "none"}
    assert body["max_tokens"] == 8192
    assert body["provider"] == {"require_parameters": True}
    assert body["stream"] is False
    # luna does not accept a temperature.
    assert "temperature" not in body
    assert body["response_format"]["type"] == "json_schema"
    json_schema = body["response_format"]["json_schema"]
    assert json_schema["strict"] is True
    assert json_schema["schema"]["additionalProperties"] is False


async def test_the_caller_can_set_the_reasoning_effort(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    # The agent of a Before you buy session runs it at low effort.
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    _, request = await ask(http_client, make_settings(), response, reasoning_effort="low")

    assert json.loads(request.content)["reasoning"] == {"effort": "low"}


async def test_a_model_without_a_tuning_gets_no_reasoning_effort(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    # It answers at its own default, as the model list's `default_effort` says.
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    _, request = await ask(http_client, make_settings(), response, reasoning_effort=None)

    assert "reasoning" not in json.loads(request.content)


async def test_request_carries_the_key_the_app_title_and_its_own_timeout(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}'))

    _, request = await ask(http_client, make_settings(), response)

    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.headers["x-openrouter-title"] == "Loot Explorer"
    assert "http-referer" not in request.headers
    assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 10)


async def test_request_goes_to_the_configured_base_url(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings(openrouter_base_url="https://proxy.example/v1/")
    model = build_chat_model(
        http_client, settings, settings.chat_model, reasoning_effort="none", timeout_seconds=10
    )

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
    settings = make_settings()
    model = build_chat_model(
        http_client, settings, settings.chat_model, reasoning_effort="none", timeout_seconds=10
    )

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

    assert message_usage(result["raw"], CHAT_MODEL) == Usage(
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

    assert message_usage(result["raw"], CHAT_MODEL) is None


async def test_a_missing_cost_counts_as_zero(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    counts = {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12}
    response = httpx.Response(200, json=chat_completion('{"word": "kindle"}', usage=counts))

    result, _ = await ask(http_client, make_settings(), response)

    usage = message_usage(result["raw"], CHAT_MODEL)
    assert usage is not None
    assert (usage.total_tokens, usage.cost_cents) == (12, 0)


async def test_a_missing_key_is_not_configured(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    with pytest.raises(ApiError) as error:
        build_chat_model(
            http_client,
            make_settings(openrouter_api_key=None),
            CHAT_MODEL,
            reasoning_effort="none",
            timeout_seconds=10,
        )

    assert error.value.code == "not_configured"
