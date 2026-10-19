"""The functions' embeddings: what a save and its background task do to them."""

import json
import logging
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import ItemFunction, UsageRecord
from tests.conftest import bearer, create_account
from tests.helpers import EMBEDDING_USAGE, embed_each_text, embeddings_body, vector
from tests.items import ITEM, function, new_id, put_item
from tests.test_search_index import UPSTREAM_DOWN, answer, sent_texts, text_of

pytestmark = pytest.mark.anyio

MODEL = "voyageai/voyage-4-lite"
KETTLE = ITEM | {
    "name": "Kettle",
    "category": "kitchen",
    "functions": [function("boils water"), function("keeps water hot")],
}


async def functions(db_connection: AsyncConnection) -> list[dict[str, Any]]:
    result = await db_connection.execute(
        select(
            ItemFunction.text,
            ItemFunction.embedding,
            ItemFunction.embedding_model,
            ItemFunction.source_hash,
        ).order_by(ItemFunction.position)
    )
    return [
        dict(row) | {"embedding": None if row["embedding"] is None else row["embedding"].tolist()}
        for row in result.mappings()
    ]


async def embedding_records(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        )
    )
    return [tuple(row) for row in result]


def function_log_fields(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [
        json.loads(record.getMessage().removeprefix("function embedding "))
        for record in caplog.records
        if record.name == "app.search.functions"
    ]


async def test_a_new_function_gets_its_embedding_after_the_item(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    embeddings_route.mock(
        side_effect=[answer(1), httpx.Response(200, json=embeddings_body(vector(2), vector(3)))]
    )

    response = await put_item(api, token, item_id, KETTLE)

    assert response.status_code == 201
    assert sent_texts(embeddings_route) == [[text_of(KETTLE)], ["boils water", "keeps water hot"]]
    assert json.loads(embeddings_route.calls.last.request.content)["input_type"] == "document"
    assert await functions(db_connection) == [
        {
            "text": "boils water",
            "embedding": vector(2),
            "embedding_model": MODEL,
            "source_hash": None,
        },
        {
            "text": "keeps water hot",
            "embedding": vector(3),
            "embedding_model": MODEL,
            "source_hash": None,
        },
    ]


async def test_a_save_embeds_only_the_functions_it_writes_anew(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    await put_item(api, token, item_id, KETTLE)
    embeddings_route.reset()
    changed = KETTLE | {"functions": [function("keeps water hot"), function("whistles", "user")]}

    await put_item(api, token, item_id, changed)

    # The item's text has not changed, so only the new function is embedded.
    assert sent_texts(embeddings_route) == [["whistles"]]
    assert [(row["text"], row["embedding"]) for row in await functions(db_connection)] == [
        ("keeps water hot", vector(1)),
        ("whistles", vector(1)),
    ]


@pytest.mark.parametrize(
    "changes", [{"purchasePrice": 30}, {"name": "Electric kettle"}, {"functions": []}]
)
async def test_a_save_without_a_new_function_embeds_none(
    api: httpx.AsyncClient, embeddings_route: respx.Route, changes: dict[str, Any]
) -> None:
    token, item_id = await create_account(api), new_id()
    await put_item(api, token, item_id, KETTLE)
    embeddings_route.reset()

    await put_item(api, token, item_id, KETTLE | changes)

    assert [
        text for text in sent_texts(embeddings_route) if text != [text_of(KETTLE | changes)]
    ] == []


async def test_a_failed_embedding_leaves_the_functions_without_one_and_only_its_code_in_the_log(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token, item_id = await create_account(api), new_id()
    embeddings_route.mock(side_effect=[answer(1), UPSTREAM_DOWN])

    with caplog.at_level(logging.INFO):
        response = await put_item(api, token, item_id, KETTLE)

    # The save stands, with its functions, which the next save or refresh embeds.
    assert response.status_code == 201
    assert [(row["text"], row["embedding"]) for row in await functions(db_connection)] == [
        ("boils water", None),
        ("keeps water hot", None),
    ]
    assert function_log_fields(caplog) == [{"embedding_error": "provider_error"}]


async def test_a_function_deleted_during_its_embedding_gets_no_vector(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    await put_item(api, token, item_id, ITEM)
    embeddings_route.reset()
    saves = [KETTLE | {"functions": [function("keeps water hot")]}]

    async def save_again_during_the_first(request: httpx.Request) -> httpx.Response:
        if saves and json.loads(request.content)["input"] == ["boils water", "keeps water hot"]:
            # The second save deletes the first function before its embedding answers.
            await put_item(api, token, item_id, saves.pop())
            return httpx.Response(200, json=embeddings_body(vector(2), vector(3)))
        return embed_each_text(request)

    embeddings_route.mock(side_effect=save_again_during_the_first)

    await put_item(api, token, item_id, KETTLE)

    assert [(row["text"], row["embedding"]) for row in await functions(db_connection)] == [
        ("keeps water hot", vector(3))
    ]


async def test_an_embedding_records_its_usage(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    embeddings_route.mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))

    await put_item(api, token, new_id(), KETTLE)

    # The item's, then the functions'
    assert await embedding_records(db_connection) == [
        ("embedding", MODEL, 12, None),
        ("embedding", MODEL, 12, None),
    ]
    response = await api.get("/api/usage", headers=bearer(token))
    assert response.json()["requestCount"] == 2


async def test_a_billed_failure_is_recorded_with_its_code(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    # One vector for two texts
    short = httpx.Response(200, json=embeddings_body(vector(1), usage=EMBEDDING_USAGE))
    embeddings_route.mock(side_effect=[answer(1), short])

    with caplog.at_level(logging.INFO):
        response = await put_item(api, token, new_id(), KETTLE)

    assert response.status_code == 201
    assert await embedding_records(db_connection) == [("embedding", MODEL, 12, "provider_error")]
    assert function_log_fields(caplog) == [{"embedding_error": "provider_error"}]
