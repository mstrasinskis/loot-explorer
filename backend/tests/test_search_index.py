"""The items' embeddings: what a save and its background task do to them."""

import io
import json
import logging
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.schemas import ItemInput
from app.models import UsageRecord
from app.search.template import TEMPLATE_VERSION, render, text_hash
from tests.conftest import bearer, create_account
from tests.helpers import EMBEDDING_USAGE, embed_each_text, embeddings_body, vector
from tests.items import ITEM, new_id, note, put_item
from tests.vectors import account_of, item_embeddings, kept

pytestmark = pytest.mark.anyio

MODEL = "voyageai/voyage-4-lite"
UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


def answer(marker: float, usage: object = None) -> httpx.Response:
    return httpx.Response(200, json=embeddings_body(vector(marker), usage=usage))


def text_of(item: dict[str, Any]) -> str:
    validated = ItemInput.model_validate(item)
    return render(validated, [item_note.text for item_note in validated.notes])


def sent_texts(route: respx.Route) -> list[list[str]]:
    return [json.loads(call.request.content)["input"] for call in route.calls]


async def entries(db_connection: AsyncConnection, token: str) -> list[dict[str, Any]]:
    return await item_embeddings(db_connection, await account_of(db_connection, token))


async def embedding_records(db_connection: AsyncConnection) -> list[tuple[Any, ...]]:
    result = await db_connection.execute(
        select(
            UsageRecord.kind, UsageRecord.model, UsageRecord.total_tokens, UsageRecord.error_code
        )
    )
    return [tuple(row) for row in result]


def embedding_log_fields(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    return [
        json.loads(record.getMessage().removeprefix("item embedding "))
        for record in caplog.records
        if record.name == "app.search.index"
    ]


async def test_a_new_item_gets_its_entry(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()

    response = await put_item(api, token, item_id, ITEM)

    assert response.status_code == 201
    assert json.loads(embeddings_route.calls.last.request.content) == {
        "model": MODEL,
        "input": [text_of(ITEM)],
        "input_type": "document",
    }
    [entry] = await entries(db_connection, token)
    assert str(entry["item_id"]) == item_id
    assert entry["embedding"] == kept(vector(1))
    assert (entry["model"], entry["template_version"], entry["text_hash"]) == (
        MODEL,
        TEMPLATE_VERSION,
        text_hash(text_of(ITEM)),
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "Jute tote bag"),
        ("category", "storage"),
        ("colors", ["brown"]),
        ("colors", ["beige", "brown"]),
        ("notes", [note("Jute shopping tote")]),
        ("notes", [*ITEM["notes"], note("Goes to the market")]),
        ("notes", []),
    ],
)
async def test_a_change_to_a_template_field_replaces_the_entry(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    field: str,
    value: object,
) -> None:
    token, item_id = await create_account(api), new_id()
    embeddings_route.mock(side_effect=[answer(1), answer(2)])
    await put_item(api, token, item_id, ITEM)
    changed = ITEM | {field: value}

    response = await put_item(api, token, item_id, changed)

    assert response.status_code == 200
    assert sent_texts(embeddings_route) == [[text_of(ITEM)], [text_of(changed)]]
    [entry] = await entries(db_connection, token)
    assert entry["text_hash"] == text_hash(text_of(changed))
    assert entry["embedding"] == kept(vector(2))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("purchasePrice", 30),
        ("storedIn", new_id()),
        ("isContainer", True),
        # A kept note keeps its source, and the text reads none anyway.
        ("notes", [ITEM["notes"][0] | {"source": "user"}]),
    ],
)
async def test_a_change_to_another_field_keeps_the_entry(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    field: str,
    value: object,
) -> None:
    token, item_id = await create_account(api), new_id()
    await put_item(api, token, item_id, ITEM)
    before = await entries(db_connection, token)

    response = await put_item(api, token, item_id, ITEM | {field: value})

    assert response.status_code == 200
    assert embeddings_route.call_count == 1
    assert await entries(db_connection, token) == before


async def test_a_new_photo_keeps_the_entry(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    await put_item(api, token, item_id, ITEM)
    before = await entries(db_connection, token)
    photo = io.BytesIO()
    Image.new("RGB", (40, 30), "teal").save(photo, "JPEG")

    response = await api.put(
        f"/api/items/{item_id}/photo",
        files={"image": ("photo.jpg", photo.getvalue(), "image/jpeg")},
        headers=bearer(token),
    )

    assert response.status_code == 200
    assert embeddings_route.call_count == 1
    assert await entries(db_connection, token) == before


async def test_a_failed_embedding_leaves_no_entry_and_only_its_code_in_the_log(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token, item_id = await create_account(api), new_id()
    embeddings_route.mock(side_effect=[answer(1), UPSTREAM_DOWN])
    await put_item(api, token, item_id, ITEM)

    with caplog.at_level(logging.INFO):
        response = await put_item(api, token, item_id, ITEM | {"name": "Jute tote bag"})

    # The save stands, and its stale entry is gone.
    assert response.status_code == 200
    assert await entries(db_connection, token) == []
    assert embedding_log_fields(caplog) == [{"embedding_error": "provider_error"}]


async def test_a_save_during_the_embedding_leaves_no_old_vector(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token, item_id = await create_account(api), new_id()
    changed = ITEM | {"name": "Jute tote bag"}
    saves = [changed]

    async def save_again_during_the_first(request: httpx.Request) -> httpx.Response:
        if saves:
            # The second save embeds its text before the first embedding answers.
            await put_item(api, token, item_id, saves.pop())
            return answer(1)
        return answer(2)

    embeddings_route.mock(side_effect=save_again_during_the_first)

    await put_item(api, token, item_id, ITEM)

    assert sorted(sent_texts(embeddings_route)) == sorted([[text_of(ITEM)], [text_of(changed)]])
    [entry] = await entries(db_connection, token)
    assert entry["text_hash"] == text_hash(text_of(changed))
    assert entry["embedding"] == kept(vector(2))


async def test_an_embedding_records_its_usage(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    embeddings_route.mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))

    await put_item(api, token, new_id(), ITEM)

    assert await embedding_records(db_connection) == [("embedding", MODEL, 12, None)]
    response = await api.get("/api/usage", headers=bearer(token))
    assert response.json() | {"firstRequestAt": None, "lastRequestAt": None} == {
        "requestCount": 1,
        "totalTokens": 12,
        "totalCents": 0.000024,
        "firstRequestAt": None,
        "lastRequestAt": None,
        "transcription": {"requestCount": 0, "totalTokens": 0, "totalCents": 0},
    }


async def test_a_billed_failure_is_recorded_with_its_code(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await create_account(api)
    # Two vectors for one text
    body = embeddings_body(vector(1), vector(2), usage=EMBEDDING_USAGE)
    embeddings_route.mock(return_value=httpx.Response(200, json=body))

    with caplog.at_level(logging.INFO):
        response = await put_item(api, token, new_id(), ITEM)

    assert response.status_code == 201
    assert await entries(db_connection, token) == []
    assert await embedding_records(db_connection) == [("embedding", MODEL, 12, "provider_error")]
    assert embedding_log_fields(caplog) == [{"embedding_error": "provider_error"}]


async def test_the_log_holds_no_item_text(
    api: httpx.AsyncClient, embeddings_route: respx.Route, caplog: pytest.LogCaptureFixture
) -> None:
    token, item_id = await create_account(api), new_id()
    item = ITEM | {
        "name": "Zanzibar lamp",
        "notes": [note("Quirky reading light, found at a flea market"), note("An heirloom")],
        "colors": ["maroon"],
    }
    embeddings_route.mock(side_effect=[answer(1, usage=EMBEDDING_USAGE), UPSTREAM_DOWN])

    # The database driver writes each statement with its values at DEBUG, the item's text among
    # them, but no log of the server shows its logger's DEBUG.
    caplog.set_level(logging.INFO, logger="aiosqlite")
    with caplog.at_level(logging.DEBUG):
        await put_item(api, token, item_id, item)
        await put_item(api, token, item_id, item | {"name": "Zanzibar lantern"})

    assert embedding_log_fields(caplog) == [{"embedding_error": "provider_error"}]
    for text in ("Zanzibar", "Quirky", "flea market", "heirloom", "maroon"):
        assert text not in caplog.text
