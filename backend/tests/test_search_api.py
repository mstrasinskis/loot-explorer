"""POST /api/search on the test database, against a mocked OpenRouter: the query's embedding, the
search without it, the usage record and the log line."""

import json
import logging
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import Account, UsageRecord
from tests.conftest import bearer, create_account
from tests.helpers import EMBEDDING_MODEL, EMBEDDING_USAGE, direction, embeddings_body
from tests.items import ITEM, new_id, put_item

pytestmark = pytest.mark.anyio

QUERY = "Where is my Kindle?"
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})
# Billed, but with a vector too many
BILLED_BUT_WRONG = httpx.Response(
    200, json=embeddings_body(direction(1, 0), direction(1, 0), usage=EMBEDDING_USAGE)
)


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


async def test_a_search_ranks_by_the_querys_words_and_its_embedding(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite")
    # Only the embedding ranks it: none of its words is in the query.
    hose = await add_item(api, token, "Garden hose")

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.status_code == 200
    assert response.json() == {"itemIds": [kindle, hose]}
    assert json.loads(embeddings_route.calls.last.request.content) == {
        "model": EMBEDDING_MODEL,
        "input": [QUERY],
        "input_type": "query",
    }
    assert await billed_calls(db_connection) == [("embedding", EMBEDDING_MODEL, 12, None)]
    assert "embedding_error" not in search_log_fields(caplog)


@pytest.mark.parametrize(
    ("reply", "code", "billed"),
    [
        (UPSTREAM_DOWN, "provider_error", []),
        (httpx.ReadTimeout("slow"), "provider_timeout", []),
        (
            BILLED_BUT_WRONG,
            "provider_error",
            [("embedding", EMBEDDING_MODEL, 12, "provider_error")],
        ),
    ],
    ids=["server-error", "timeout", "vector-too-many"],
)
async def test_a_failed_query_embedding_leaves_the_words_to_rank(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
    reply: httpx.Response | Exception,
    code: str,
    billed: list[tuple[Any, ...]],
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    kindle = await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, token, "Garden hose")
    embeddings_route.mock(side_effect=[reply])

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.status_code == 200
    # The query's words find the Kindle, and nothing ranks the hose.
    assert response.json() == {"itemIds": [kindle]}
    assert search_log_fields(caplog)["embedding_error"] == code
    assert await billed_calls(db_connection) == billed


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"query": ""}, "blank"),
        ({"query": " \t\n"}, "blank"),
        ({"query": "　"}, "blank"),
        ({"query": "k" * 501}, "string_too_long"),
        ({"query": "a\x00b"}, "nul_character"),
        ({}, "missing"),
        ({"query": QUERY, "limit": 5}, "extra_forbidden"),
        ({"query": 5}, "string_type"),
        ({"query": None}, "string_type"),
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
async def test_a_bad_body_is_rejected_before_the_embedding_request(
    api: httpx.AsyncClient, embeddings_route: respx.Route, body: dict[str, Any], code: str
) -> None:
    token = await create_account(api)

    response = await api.post("/api/search", json=body, headers=bearer(token))

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"
    assert [detail["code"] for detail in response.json()["error"]["details"]] == [code]
    assert embeddings_route.call_count == 0


async def test_a_query_at_the_length_limit_is_searched(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await post_search(api, token, "k" * 500)

    assert response.status_code == 200


async def test_the_log_line_has_lengths_but_no_text(
    api: httpx.AsyncClient, embeddings_route: respx.Route, caplog: pytest.LogCaptureFixture
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token = await create_account(api)
    await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, token, "Garden hose")

    with caplog.at_level(logging.INFO):
        await post_search(api, token)

    fields = search_log_fields(caplog)
    assert (fields["query_length"], fields["result_count"]) == (len(QUERY), 2)
    for text in (QUERY, "Kindle", "Garden hose"):
        assert text not in caplog.text


async def test_another_accounts_items_do_not_appear(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
    token, other = await create_account(api), await create_account(api)
    mine = await add_item(api, token, "Kindle Paperwhite")
    await add_item(api, other, "Kindle Oasis")

    assert await found(api, token, QUERY) == [mine]


async def test_a_record_that_cannot_be_written_keeps_the_result(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    account_id = await db_connection.scalar(select(Account.id))

    async def delete_the_account(request: httpx.Request) -> httpx.Response:
        # The record then violates its foreign key.
        await db_connection.execute(delete(Account).where(Account.id == account_id))
        return embed_by_topic(request)

    embeddings_route.mock(side_effect=delete_the_account)

    with caplog.at_level(logging.INFO):
        response = await post_search(api, token)

    assert response.status_code == 200
    assert search_log_fields(caplog)["usage_record_error"] == "IntegrityError"
    assert str(account_id) not in caplog.text
    assert await billed_calls(db_connection) == []


async def test_the_results_follow_an_edit_and_a_delete(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_topic)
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
