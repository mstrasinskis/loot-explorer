"""POST /api/search on the test database, against a mocked OpenRouter: the two model calls, the
search without them, the usage records and the log line."""

import asyncio
import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import Account, UsageRecord
from app.search.query import SYSTEM_PROMPT
from tests.conftest import bearer, create_account
from tests.helpers import (
    CHAT_MODEL,
    EMBEDDING_MODEL,
    EMBEDDING_USAGE,
    OPENROUTER_URL,
    chat_completion,
    direction,
    embeddings_body,
)
from tests.items import ITEM, new_id, put_item

pytestmark = pytest.mark.anyio

QUERY = "Where is my Kindle?"
NO_QUERY: dict[str, Any] = {
    "names": [],
    "categories": [],
    "colors": [],
    "container": None,
    "similarTo": None,
    "text": "",
}
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


def analysis(**fields: Any) -> httpx.Response:
    """The chat model's answer: a CatalogQuery that sets `fields`, by their JSON names."""
    return httpx.Response(200, json=chat_completion(json.dumps(NO_QUERY | fields)))


def analyze_as_text(request: httpx.Request) -> httpx.Response:
    """An analysis that puts the whole query in the text."""
    return analysis(text=json.loads(request.content)["messages"][-1]["content"])


def topic_vector(text: str) -> list[float]:
    """Kindles and garden hoses point opposite ways, and everything else across them."""
    if "Kindle" in text:
        return direction(1, 0)
    if "Garden hose" in text:
        return direction(-1, 0)
    return direction(0, 1)


def embed_by_topic(request: httpx.Request) -> httpx.Response:
    """A vector for each text by its topic. Only a query's embedding is billed."""
    body = json.loads(request.content)
    usage = EMBEDDING_USAGE if body["input_type"] == "query" else None
    vectors = [topic_vector(text) for text in body["input"]]
    return httpx.Response(200, json=embeddings_body(*vectors, usage=usage))


@pytest.fixture
def chat_route() -> Iterator[respx.Route]:
    """The chat model's route, beside the embeddings that `api` mocks. Each test sets its
    answers."""
    with respx.mock(assert_all_called=False) as router:
        yield router.post(OPENROUTER_URL, name="chat")


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name, **fields})
    assert response.status_code == 201
    return item_id


async def post_search(api: httpx.AsyncClient, token: str, query: str = QUERY) -> httpx.Response:
    return await api.post("/api/search", json={"query": query}, headers=bearer(token))


async def found(api: httpx.AsyncClient, token: str, query: str) -> list[str]:
    response = await post_search(api, token, query)
    assert response.status_code == 200
    return response.json()["itemIds"]


async def billed_calls(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        ).order_by(UsageRecord.id)
    )
    return [tuple(row) for row in result]


def search_log_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    """The fields of the request log line of the test's one search."""
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    [fields] = [line for line in lines if line["path"] == "/api/search"]
    return fields


async def test_a_search_applies_the_analysis(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite", category="electronics")
    # The query's embedding alone would rank it second.
    await add_item(api, token, "Garden hose", category="tools")
    query = NO_QUERY | {"names": ["Kindle"], "categories": ["electronics"]}
    chat_route.mock(return_value=analysis(**query))

    response = await post_search(api, token)

    assert response.status_code == 200
    assert response.json() == {"itemIds": [kindle], "query": query}
    assert json.loads(chat_route.calls.last.request.content)["messages"] == [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": QUERY},
    ]
    assert json.loads(embeddings_route.calls.last.request.content) == {
        "model": EMBEDDING_MODEL,
        "input": [QUERY],
        "input_type": "query",
    }
    assert await billed_calls(db_connection) == [
        ("query_analysis", CHAT_MODEL, 2270, None),
        ("embedding", EMBEDDING_MODEL, 12, None),
    ]


async def test_the_analysis_and_the_embedding_run_at_once(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    both_sent = asyncio.Barrier(2)

    async def meet() -> None:
        # Calls in turn would time out here, and the search would go on without them.
        async with asyncio.timeout(1):
            await both_sent.wait()

    async def analyze(request: httpx.Request) -> httpx.Response:
        await meet()
        return analysis(names=["Kindle"])

    async def embed(request: httpx.Request) -> httpx.Response:
        await meet()
        return embed_by_topic(request)

    chat_route.mock(side_effect=analyze)
    embeddings_route.mock(side_effect=embed)

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.json()["query"] is not None
    fields = search_log_fields(caplog)
    assert "analysis_error" not in fields
    assert "embedding_error" not in fields


@pytest.mark.parametrize(
    ("reply", "code", "billed"),
    [
        (UPSTREAM_DOWN, "provider_error", []),
        (httpx.ReadTimeout("slow"), "provider_timeout", []),
        (
            httpx.Response(200, json=chat_completion("Kindle")),
            "invalid_model_output",
            [("query_analysis", CHAT_MODEL, 2270, "invalid_model_output")],
        ),
    ],
    ids=["server-error", "timeout", "not-json"],
)
async def test_a_failed_analysis_leaves_the_raw_query(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
    reply: httpx.Response | Exception,
    code: str,
    billed: list[tuple[Any, ...]],
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite")
    hose = await add_item(api, token, "Garden hose")
    chat_route.mock(side_effect=[reply])

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.status_code == 200
    # The query's words find the Kindle, and its embedding ranks both.
    assert response.json() == {"itemIds": [kindle, hose], "query": None}
    assert search_log_fields(caplog)["analysis_error"] == code
    assert await billed_calls(db_connection) == [*billed, ("embedding", EMBEDDING_MODEL, 12, None)]


async def test_an_analysis_that_sets_nothing_leaves_the_raw_query(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite")
    hose = await add_item(api, token, "Garden hose")
    chat_route.mock(return_value=analysis())

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.json() == {"itemIds": [kindle, hose], "query": None}
    assert "analysis_error" not in search_log_fields(caplog)
    assert await billed_calls(db_connection) == [
        ("query_analysis", CHAT_MODEL, 2270, None),
        ("embedding", EMBEDDING_MODEL, 12, None),
    ]


async def test_a_failed_query_embedding_leaves_out_the_vector_channel(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, token, "Garden hose")
    # Billed, but with a vector too many
    embeddings_route.mock(
        return_value=httpx.Response(
            200, json=embeddings_body(direction(1, 0), direction(1, 0), usage=EMBEDDING_USAGE)
        )
    )
    chat_route.mock(return_value=analysis(text="kindle"))

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.json()["itemIds"] == [kindle]
    assert search_log_fields(caplog)["embedding_error"] == "provider_error"
    assert await billed_calls(db_connection) == [
        ("query_analysis", CHAT_MODEL, 2270, None),
        ("embedding", EMBEDDING_MODEL, 12, "provider_error"),
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"query": ""},
        {"query": " \t\n"},
        {"query": "　"},
        {"query": "k" * 501},
        {"query": "a\x00b"},
        {},
        {"query": QUERY, "limit": 5},
        {"query": 5},
        {"query": None},
    ],
    ids=[
        "empty",
        "blank",
        "ideographic-space",
        "too-long",
        "nul",
        "missing",
        "unknown-field",
        "number",
        "null",
    ],
)
async def test_a_bad_body_is_rejected_before_any_model_call(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    body: dict[str, Any],
) -> None:
    token = await create_account(api)

    response = await api.post("/api/search", json=body, headers=bearer(token))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert (chat_route.call_count, embeddings_route.call_count) == (0, 0)


async def test_a_query_at_the_length_limit_is_searched(
    api: httpx.AsyncClient, chat_route: respx.Route
) -> None:
    token = await create_account(api)
    chat_route.mock(return_value=analysis())

    response = await post_search(api, token, "k" * 500)

    assert response.status_code == 200


async def test_the_log_line_has_lengths_but_no_text(
    api: httpx.AsyncClient,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, token, "Garden hose")
    # With text, the vector channel adds the hose after the Kindle.
    chat_route.mock(return_value=analysis(names=["Kindle"], text="e-reader"))

    with caplog.at_level(logging.INFO):
        await post_search(api, token)

    fields = search_log_fields(caplog)
    assert (fields["query_length"], fields["result_count"]) == (len(QUERY), 2)
    for text in (QUERY, "Kindle", "e-reader", "Garden hose"):
        assert text not in caplog.text


async def test_a_container_that_is_not_found_is_null_with_its_words_in_the_text(
    api: httpx.AsyncClient, chat_route: respx.Route
) -> None:
    token = await create_account(api)
    chat_route.mock(return_value=analysis(container="garage shelf", text="drill"))

    response = await post_search(api, token, "Which drill is on the garage shelf?")

    assert response.json()["query"] == NO_QUERY | {"text": "drill garage shelf"}


async def test_another_accounts_items_do_not_appear(
    api: httpx.AsyncClient, embeddings_route: respx.Route, chat_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token, other = await create_account(api), await create_account(api)
    mine = await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, other, "Kindle Oasis")
    chat_route.mock(return_value=analysis(names=["Kindle"]))

    assert await found(api, token, QUERY) == [mine]


async def test_a_record_that_cannot_be_written_keeps_the_result(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    chat_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    account_id = await db_connection.scalar(select(Account.id))

    async def delete_the_account(request: httpx.Request) -> httpx.Response:
        # Both records then violate their foreign key.
        await db_connection.execute(delete(Account).where(Account.id == account_id))
        return analysis(names=["Kindle"])

    chat_route.mock(side_effect=delete_the_account)

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.status_code == 200
    # The first record's error, not the one of the session that it left unusable
    assert search_log_fields(caplog)["usage_record_error"] == "IntegrityError"
    assert str(account_id) not in caplog.text
    assert await billed_calls(db_connection) == []


async def test_the_results_follow_an_edit_and_a_delete(
    api: httpx.AsyncClient, embeddings_route: respx.Route, chat_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    chat_route.mock(side_effect=analyze_as_text)
    token = await create_account(api)
    edited = await add_item(api, token, "Kindle Paperwhite")
    tape = await add_item(api, token, "Tape measure")
    assert await found(api, token, "Kindle") == [edited, tape]

    await put_item(api, token, edited, ITEM | {"name": "Garden hose"})

    # Its words are gone, and its new vector points away from the Kindle.
    assert await found(api, token, "Kindle") == [tape, edited]
    assert await found(api, token, "Garden hose") == [edited, tape]

    await api.delete(f"/api/items/{edited}", headers=bearer(token))

    assert await found(api, token, "Kindle") == [tape]
