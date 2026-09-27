"""CatalogQuery and the query analysis, against a mocked OpenRouter."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import respx
from pydantic import ValidationError

from app.config import Settings
from app.errors import ApiError
from app.recognition.constants import CATEGORIES, CATEGORY_PROMPT_HINTS, COLORS
from app.schemas import Usage
from app.search import query as query_module
from app.search.query import SYSTEM_PROMPT, CatalogQuery, QueryAnalyzer
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, chat_completion

pytestmark = pytest.mark.anyio

FIELDS = {"names", "categories", "colors", "container", "similarTo", "text"}
KINDLE: dict[str, Any] = {
    "names": ["Kindle"],
    "categories": [],
    "colors": [],
    "container": None,
    "similarTo": None,
    "text": "",
}
BILLED = Usage(
    model=CHAT_MODEL,
    prompt_tokens=1850,
    completion_tokens=420,
    total_tokens=2270,
    cost_cents=0.0321,
)


def answer(query: object) -> httpx.Response:
    return httpx.Response(200, json=chat_completion(json.dumps(query)))


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    # Recognition's timeout, as on the app's client
    async with httpx.AsyncClient(timeout=60) as client:
        yield client


@pytest.fixture
def analyzer(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> QueryAnalyzer:
    return QueryAnalyzer(http_client, make_settings())


def test_every_field_is_required_and_no_other_is_allowed() -> None:
    schema = CatalogQuery.model_json_schema()

    assert set(schema["properties"]) == set(schema["required"]) == FIELDS
    assert schema["additionalProperties"] is False


def test_the_limits_stay_out_of_the_schema() -> None:
    schema = json.dumps(CatalogQuery.model_json_schema())

    for keyword in ("maxLength", "maxItems"):
        assert keyword not in schema


def test_the_categories_are_described_by_key_and_label() -> None:
    description = CatalogQuery.model_json_schema()["properties"]["categories"]["description"]

    for key, (label, _) in CATEGORY_PROMPT_HINTS.items():
        assert f"{key} ({label})" in description


def test_a_query_at_the_limits_is_valid() -> None:
    CatalogQuery.model_validate(
        KINDLE
        | {
            "names": ["n" * 200] * 10,
            "categories": list(CATEGORIES),
            "colors": list(COLORS),
            "container": "c" * 200,
            "similarTo": "s" * 200,
            "text": "t" * 500,
        }
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"names": ["n"] * 11},
        {"names": ["n" * 201]},
        {"container": "c" * 201},
        {"similarTo": "s" * 201},
        {"text": "t" * 501},
        {"categories": [*CATEGORIES, "bags"]},
        {"colors": [*COLORS, "blue"]},
        {"text": "a\x00b"},
    ],
    ids=[
        "names",
        "name",
        "container",
        "similar-to",
        "text",
        "categories",
        "colors",
        "nul",
    ],
)
def test_a_query_beyond_the_limits_is_invalid(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        CatalogQuery.model_validate(KINDLE | fields)


async def test_the_analysis_asks_for_a_strict_catalog_query(analyzer: QueryAnalyzer) -> None:
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(return_value=answer(KINDLE))
        query, usage = await analyzer.analyze("Where is my Kindle?")

    assert query == CatalogQuery.model_validate(KINDLE)
    assert usage == BILLED
    request = route.calls.last.request
    body = json.loads(request.content)
    assert body["model"] == CHAT_MODEL
    assert body["reasoning"] == {"effort": "none"}
    assert body["provider"] == {"require_parameters": True}
    assert "temperature" not in body
    assert body["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "Where is my Kindle?"},
    ]
    json_schema = body["response_format"]["json_schema"]
    assert (json_schema["name"], json_schema["strict"]) == ("CatalogQuery", True)
    assert set(json_schema["schema"]["required"]) == FIELDS
    assert json_schema["schema"]["additionalProperties"] is False
    assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 10)


async def test_an_analysis_that_sets_nothing_gives_no_query(analyzer: QueryAnalyzer) -> None:
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(return_value=answer(KINDLE | {"names": [], "text": " "}))
        result = await analyzer.analyze("Hello")

    assert result == (None, BILLED)


@pytest.mark.parametrize(
    ("reply", "code", "usage"),
    [
        (
            httpx.Response(502, json={"error": {"code": 502, "message": "Bad gateway"}}),
            "provider_error",
            None,
        ),
        (httpx.ConnectError("refused"), "provider_error", None),
        (httpx.ReadTimeout("slow"), "provider_timeout", None),
        (
            httpx.Response(200, json=chat_completion("") | {"choices": []}),
            "provider_error",
            None,
        ),
        (httpx.Response(200, json=chat_completion("Kindle")), "invalid_model_output", BILLED),
        (answer(KINDLE | {"names": ["n"] * 11}), "invalid_model_output", BILLED),
        (answer(KINDLE | {"limit": 5}), "invalid_model_output", BILLED),
    ],
    ids=[
        "server-error",
        "connection",
        "timeout",
        "no-choices",
        "not-json",
        "beyond-limits",
        "unknown-field",
    ],
)
async def test_a_failed_analysis_raises_its_code(
    analyzer: QueryAnalyzer,
    reply: httpx.Response | Exception,
    code: str,
    usage: Usage | None,
) -> None:
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(side_effect=[reply])
        with pytest.raises(ApiError) as error:
            await analyzer.analyze("Where is my Kindle?")

    assert (error.value.code, error.value.usage) == (code, usage)
    assert route.call_count == 1


async def test_the_analysis_gives_up_at_its_deadline(
    analyzer: QueryAnalyzer, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Only the deadline of the whole call, because the client's timeout is set already.
    monkeypatch.setattr(query_module, "QUERY_ANALYSIS_TIMEOUT_SECONDS", 0.05)

    async def answer_late(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        return answer(KINDLE)

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=answer_late)
        with pytest.raises(ApiError) as error:
            await analyzer.analyze("Where is my Kindle?")

    assert error.value.code == "provider_timeout"
    assert error.value.message == "OpenRouter did not answer within 0.05 seconds."


async def test_without_a_key_the_analysis_sends_nothing(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    analyzer = QueryAnalyzer(http_client, make_settings(openrouter_api_key=None))

    # With no route mocked, any request would fail the test.
    with respx.mock, pytest.raises(ApiError) as error:
        await analyzer.analyze("Where is my Kindle?")

    assert error.value.code == "not_configured"
