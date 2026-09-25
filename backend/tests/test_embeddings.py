"""The embeddings for search, against a mocked OpenRouter."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
import respx

from app.config import Settings
from app.errors import ApiError
from app.llm import embeddings
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, OpenRouterEmbeddings
from app.llm.model_catalog import EMBEDDING_MODELS
from app.schemas import Usage
from tests.conftest import TEST_API_KEY

pytestmark = pytest.mark.anyio

EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"
MODEL = "voyageai/voyage-4-lite"
DIMENSION = EMBEDDING_MODELS[MODEL].dimension
USAGE = {"prompt_tokens": 12, "total_tokens": 12, "cost": 0.00000024}
TEXTS = ["Red wool scarf", "USB-C charging cable"]


def vector(marker: float, dimension: int = DIMENSION) -> list[float]:
    """A vector that its first value tells apart."""
    return [marker] + [0.0] * (dimension - 1)


def embeddings_body(*vectors: list[float], usage: object = USAGE) -> dict[str, Any]:
    body: dict[str, Any] = {
        "object": "list",
        "model": MODEL,
        "data": [
            {"object": "embedding", "index": index, "embedding": values}
            for index, values in enumerate(vectors)
        ],
    }
    if usage is not None:
        body["usage"] = usage
    return body


def sent(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    # Recognition's timeout, as on the app's client
    async with httpx.AsyncClient(timeout=60) as client:
        yield client


@pytest.fixture
def embedder(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> OpenRouterEmbeddings:
    return OpenRouterEmbeddings(http_client, make_settings())


async def test_request_sends_the_texts_with_the_key_and_the_app_title(
    embedder: OpenRouterEmbeddings,
) -> None:
    with respx.mock:
        route = respx.post(EMBEDDINGS_URL).respond(json=embeddings_body(vector(1), vector(2)))
        vectors, _ = await embedder.embed(TEXTS, input_type="document")

    assert vectors == [vector(1), vector(2)]
    request = route.calls.last.request
    assert sent(request) == {"model": MODEL, "input": TEXTS, "input_type": "document"}
    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.headers["x-openrouter-title"] == "Saccus"
    assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 15)


async def test_request_goes_to_the_configured_base_url(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings(openrouter_base_url="https://proxy.example/v1/")

    with respx.mock:
        route = respx.post("https://proxy.example/v1/embeddings").respond(
            json=embeddings_body(vector(1))
        )
        await OpenRouterEmbeddings(http_client, settings).embed(TEXTS[:1], input_type="query")

    assert route.call_count == 1


async def test_vectors_follow_the_order_of_the_texts(embedder: OpenRouterEmbeddings) -> None:
    body = embeddings_body(vector(1), vector(2))
    body["data"].reverse()

    with respx.mock:
        respx.post(EMBEDDINGS_URL).respond(json=body)
        vectors, _ = await embedder.embed(TEXTS, input_type="document")

    assert vectors == [vector(1), vector(2)]


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        (
            USAGE,
            Usage(
                model=MODEL,
                prompt_tokens=12,
                completion_tokens=0,
                total_tokens=12,
                cost_cents=0.000024,
            ),
        ),
        (
            {"prompt_tokens": 12, "total_tokens": 12},
            Usage(
                model=MODEL, prompt_tokens=12, completion_tokens=0, total_tokens=12, cost_cents=0
            ),
        ),
        (None, None),
    ],
    ids=["billed", "no-cost", "no-usage"],
)
async def test_usage_comes_with_the_vectors(
    embedder: OpenRouterEmbeddings, usage: object, expected: Usage | None
) -> None:
    with respx.mock:
        respx.post(EMBEDDINGS_URL).respond(json=embeddings_body(vector(1), usage=usage))
        _, result = await embedder.embed(TEXTS[:1], input_type="query")

    assert result == expected


async def test_documents_go_in_requests_of_at_most_the_limit(
    embedder: OpenRouterEmbeddings,
) -> None:
    def answer(request: httpx.Request) -> httpx.Response:
        texts = sent(request)["input"]
        return httpx.Response(200, json=embeddings_body(*(vector(float(text)) for text in texts)))

    texts = [str(number) for number in range(MAX_TEXTS_PER_REQUEST + 50)]
    with respx.mock:
        route = respx.post(EMBEDDINGS_URL).mock(side_effect=answer)
        vectors = await embedder.aembed_documents(texts)

    assert [values[0] for values in vectors] == [float(text) for text in texts]
    assert [len(sent(call.request)["input"]) for call in route.calls] == [100, 50]
    assert {sent(call.request)["input_type"] for call in route.calls} == {"document"}


async def test_a_query_is_embedded_as_a_query(embedder: OpenRouterEmbeddings) -> None:
    with respx.mock:
        route = respx.post(EMBEDDINGS_URL).respond(json=embeddings_body(vector(1)))
        values = await embedder.aembed_query("Where is my Kindle?")

    assert values == vector(1)
    assert sent(route.calls.last.request)["input"] == ["Where is my Kindle?"]
    assert sent(route.calls.last.request)["input_type"] == "query"


@pytest.mark.parametrize(
    ("answer", "code", "message"),
    [
        (
            httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}}),
            "provider_error",
            "OpenRouter returned HTTP 502: Upstream is down",
        ),
        (
            httpx.ConnectError("refused"),
            "provider_error",
            "Could not reach OpenRouter (ConnectError).",
        ),
        (
            httpx.ReadTimeout("slow"),
            "provider_timeout",
            "OpenRouter did not answer within 15 seconds.",
        ),
        (
            httpx.Response(200, text="not JSON"),
            "provider_error",
            "OpenRouter returned unreadable JSON.",
        ),
    ],
    ids=["server-error", "connection", "timeout", "not-json"],
)
async def test_failures_are_provider_errors_without_a_retry(
    embedder: OpenRouterEmbeddings, answer: httpx.Response | Exception, code: str, message: str
) -> None:
    with respx.mock:
        route = respx.post(EMBEDDINGS_URL).mock(side_effect=[answer])
        with pytest.raises(ApiError) as error:
            await embedder.embed(TEXTS, input_type="document")

    assert route.call_count == 1
    assert (error.value.code, error.value.message, error.value.usage) == (code, message, None)


async def test_upstream_error_hides_the_key(embedder: OpenRouterEmbeddings) -> None:
    detail = f"Key {TEST_API_KEY} is invalid."
    with respx.mock:
        respx.post(EMBEDDINGS_URL).respond(401, json={"error": {"code": 401, "message": detail}})
        with pytest.raises(ApiError) as error:
            await embedder.embed(TEXTS, input_type="document")

    assert error.value.message == "OpenRouter returned HTTP 401: Key <api key> is invalid."


async def test_slow_answer_hits_the_total_deadline(
    embedder: OpenRouterEmbeddings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(embeddings, "EMBEDDING_TIMEOUT_SECONDS", 0.05)

    async def answer_late(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json=embeddings_body(vector(1), vector(2)))

    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=answer_late)
        with pytest.raises(ApiError) as error:
            await embedder.embed(TEXTS, input_type="document")

    assert error.value.code == "provider_timeout"
    assert error.value.message == "OpenRouter did not answer within 0.05 seconds."


def _with_data(data: object) -> dict[str, Any]:
    body = embeddings_body()
    body["data"] = data
    return body


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (embeddings_body(vector(1)), "OpenRouter returned 1 embeddings for 2 texts."),
        (
            embeddings_body(vector(1), vector(2, DIMENSION // 2)),
            f"OpenRouter returned an embedding of {DIMENSION // 2} dimensions, not {DIMENSION}.",
        ),
        (
            _with_data(
                [{"index": 0, "embedding": vector(1)}, {"index": 0, "embedding": vector(2)}]
            ),
            "OpenRouter returned unexpected indexes.",
        ),
        (_with_data([{"index": 0}, {"index": 1}]), "OpenRouter returned unreadable embeddings."),
        (_with_data(None), "OpenRouter returned unreadable embeddings."),
    ],
    ids=["count", "dimension", "indexes", "no-embedding", "no-data"],
)
async def test_unusable_embeddings_are_provider_errors_and_billed(
    embedder: OpenRouterEmbeddings, body: dict[str, Any], message: str
) -> None:
    with respx.mock:
        respx.post(EMBEDDINGS_URL).respond(json=body)
        with pytest.raises(ApiError) as error:
            await embedder.embed(TEXTS, input_type="document")

    assert (error.value.code, error.value.message) == ("provider_error", message)
    assert error.value.usage is not None
    assert error.value.usage.total_tokens == 12


async def test_a_value_that_pgvector_rejects_is_unreadable(embedder: OpenRouterEmbeddings) -> None:
    content = json.dumps(embeddings_body(vector(0.5))).replace("0.5", "NaN")

    with respx.mock:
        respx.post(EMBEDDINGS_URL).respond(content=content)
        with pytest.raises(ApiError) as error:
            await embedder.embed(TEXTS[:1], input_type="query")

    assert error.value.message == "OpenRouter returned unreadable embeddings."


@pytest.mark.parametrize("api_key", [None, ""], ids=["unset", "empty"])
async def test_a_missing_key_is_not_configured_and_calls_nobody(
    http_client: httpx.AsyncClient, make_settings: Callable[..., Settings], api_key: str | None
) -> None:
    embedder = OpenRouterEmbeddings(http_client, make_settings(openrouter_api_key=api_key))

    # respx fails any request, because no route is mocked.
    with respx.mock, pytest.raises(ApiError) as error:
        await embedder.embed(TEXTS, input_type="document")

    assert error.value.code == "not_configured"


@pytest.mark.parametrize("count", [0, MAX_TEXTS_PER_REQUEST + 1])
async def test_one_request_takes_1_to_100_texts(embedder: OpenRouterEmbeddings, count: int) -> None:
    with pytest.raises(ValueError, match="takes 1 to 100 texts"):
        await embedder.embed(["text"] * count, input_type="document")


async def test_the_sync_methods_are_not_available(embedder: OpenRouterEmbeddings) -> None:
    with pytest.raises(NotImplementedError):
        embedder.embed_documents(TEXTS)
    with pytest.raises(NotImplementedError):
        embedder.embed_query(TEXTS[0])
