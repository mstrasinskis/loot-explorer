"""The backfill: embedding the items whose entry is missing or stale."""

import json
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.catalog.schemas import ItemInput
from app.config import Settings
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import ItemEmbedding, ItemFunction, UsageRecord
from app.search import backfill, index
from app.search.template import render, text_hash
from tests.conftest import bearer, create_account, joined_session
from tests.helpers import EMBEDDING_USAGE, embed_each_text, embeddings_body, vector
from tests.items import ITEM, new_id, put_item

pytestmark = pytest.mark.anyio

UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})
WITH_USAGE = partial(embed_each_text, usage=EMBEDDING_USAGE)


def text_of(item: dict[str, Any]) -> str:
    validated = ItemInput.model_validate(item)
    return render(validated, [note.text for note in validated.notes])


def sent_texts(route: respx.Route) -> list[list[str]]:
    return [json.loads(call.request.content)["input"] for call in route.calls]


def numbered(count: int) -> dict[str, dict[str, Any]]:
    """Items with texts of their own, by ID in the order that the backfill embeds them."""
    ids = sorted(new_id() for _ in range(count))
    return {item_id: ITEM | {"name": f"Tote {n}"} for n, item_id in enumerate(ids)}


async def save_all(api: httpx.AsyncClient, token: str, items: dict[str, dict[str, Any]]) -> None:
    for item_id, item in items.items():
        response = await put_item(api, token, item_id, item)
        assert response.status_code == 201


async def entries(db_connection: AsyncConnection) -> dict[str, bytes]:
    """The text hash of each entry, by item ID."""
    result = await db_connection.execute(select(ItemEmbedding.item_id, ItemEmbedding.text_hash))
    return {str(item_id): digest for item_id, digest in result}


async def run_backfill(
    db_connection: AsyncConnection, settings: Settings, *, everything: bool = False
) -> int:
    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        return await backfill.backfill(session, embeddings, everything=everything)


def summary(**counts: object) -> list[str]:
    """The summary lines, with no requests unless given."""
    values = {
        "accounts": 1,
        "embedded": 0,
        "changed": 0,
        "functions": 0,
        "requests": 0,
        "tokens": 0,
        "cost": "0.000000",
    } | counts
    return [
        f"Accounts: {values['accounts']}",
        f"Items: {values['items']}",
        f"Embedded: {values['embedded']}",
        f"Changed during their request, left for their next save or run: {values['changed']}",
        f"Functions embedded: {values['functions']}",
        f"Requests: {values['requests']}",
        f"Tokens: {values['tokens']}",
        f"Cost: {values['cost']} cents",
    ]


@pytest.mark.parametrize(
    ("column", "value"),
    [("text_hash", bytes(32)), ("template_version", 0), ("model", "another/model")],
)
async def test_the_backfill_embeds_the_missing_and_stale_entries(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
    column: str,
    value: object,
) -> None:
    token, items = await create_account(api), numbered(3)
    missing, stale, _ = items
    # The embedding of the first save fails.
    embeddings_route.mock(side_effect=[UPSTREAM_DOWN, WITH_USAGE, WITH_USAGE])
    await save_all(api, token, items)
    await db_connection.execute(
        update(ItemEmbedding).where(ItemEmbedding.item_id == stale).values({column: value})
    )
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings())

    assert status == 0
    assert sent_texts(embeddings_route) == [[text_of(items[missing]), text_of(items[stale])]]
    assert await entries(db_connection) == {
        item_id: text_hash(text_of(item)) for item_id, item in items.items()
    }
    assert capsys.readouterr().out.splitlines() == summary(
        items=3, embedded=2, requests=1, tokens=12, cost="0.000024"
    )
    usage = (await api.get("/api/usage", headers=bearer(token))).json()
    assert (usage["requestCount"], usage["totalTokens"]) == (3, 36)


async def test_all_re_embeds_the_current_entries(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    token, items = await create_account(api), numbered(2)
    await save_all(api, token, items)
    embeddings_route.reset()

    status = await run_backfill(db_connection, make_settings(), everything=True)

    assert status == 0
    assert sent_texts(embeddings_route) == [[text_of(item) for item in items.values()]]
    assert capsys.readouterr().out.splitlines() == summary(items=2, embedded=2, requests=1)


async def test_the_backfill_embeds_each_account_in_its_own_requests(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    tokens = [await create_account(api) for _ in range(2)]
    for token in tokens:
        await save_all(api, token, numbered(2))
    await db_connection.execute(delete(ItemEmbedding))
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings())

    assert status == 0
    assert [len(texts) for texts in sent_texts(embeddings_route)] == [2, 2]
    for token in tokens:
        usage = (await api.get("/api/usage", headers=bearer(token))).json()
        assert (usage["requestCount"], usage["totalTokens"]) == (1, 12)


async def test_the_backfill_splits_an_account_into_requests(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS_PER_REQUEST", 2)
    token, items = await create_account(api), numbered(5)
    await save_all(api, token, items)
    await db_connection.execute(delete(ItemEmbedding))
    embeddings_route.reset()

    await run_backfill(db_connection, make_settings())

    texts = [text_of(item) for item in items.values()]
    assert sent_texts(embeddings_route) == [texts[0:2], texts[2:4], texts[4:5]]
    assert len(await entries(db_connection)) == 5


async def test_a_failed_request_stops_the_backfill_and_its_billed_usage_is_recorded(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS_PER_REQUEST", 2)
    token, items = await create_account(api), numbered(5)
    await save_all(api, token, items)
    await db_connection.execute(delete(ItemEmbedding))
    embeddings_route.reset()
    # The second request gets two vectors for its two texts, and a third for no text.
    three_vectors = embeddings_body(vector(1), vector(1), vector(1), usage=EMBEDDING_USAGE)
    embeddings_route.mock(side_effect=[WITH_USAGE, httpx.Response(200, json=three_vectors)])

    status = await run_backfill(db_connection, make_settings())

    assert status == 1
    out, err = capsys.readouterr()
    assert err == (
        "Embedding failed, so the backfill stopped: OpenRouter returned 3 embeddings for 2 texts.\n"
    )
    assert out.splitlines() == summary(items=5, embedded=2, requests=2, tokens=24, cost="0.000048")
    assert set(await entries(db_connection)) == set(list(items)[0:2])
    records = await db_connection.execute(select(UsageRecord.error_code).order_by(UsageRecord.id))
    assert records.scalars().all() == [None, "provider_error"]


async def test_an_item_saved_during_its_request_keeps_the_entry_of_its_save(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    token, items = await create_account(api), numbered(2)
    await save_all(api, token, items)
    await db_connection.execute(delete(ItemEmbedding))
    changed_id = next(iter(items))
    changed = items[changed_id] | {"name": "Jute tote bag"}
    saves = [changed]

    async def save_during_the_backfill(request: httpx.Request) -> httpx.Response:
        if saves:
            # The save embeds the new text before the backfill's request answers.
            await put_item(api, token, changed_id, saves.pop())
        return embed_each_text(request)

    embeddings_route.mock(side_effect=save_during_the_backfill)

    status = await run_backfill(db_connection, make_settings())

    assert status == 0
    assert capsys.readouterr().out.splitlines() == summary(
        items=2, embedded=1, changed=1, requests=1
    )
    assert (await entries(db_connection))[changed_id] == text_hash(text_of(changed))


async def test_a_database_failure_prints_only_its_type(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await create_account(api)
    account_id = str(uuid.uuid4())

    async def fail(*args: object, **kwargs: object) -> None:
        detail = f"Key (account_id)=({account_id}) is not present in table accounts."
        raise IntegrityError("INSERT INTO item_embeddings", {}, Exception(detail))

    monkeypatch.setattr(backfill, "embed_account", fail)

    status = await run_backfill(db_connection, make_settings())

    assert status == 1
    out, err = capsys.readouterr()
    assert err == "The database failed, so the backfill stopped: IntegrityError\n"
    assert account_id not in out + err


async def test_the_backfill_embeds_the_functions_without_a_current_vector(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    token, ids = await create_account(api), sorted(new_id() for _ in range(3))
    missing, stale, current = ids
    functions = {
        missing: ["carries groceries", "holds a laptop"],
        stale: ["boils water"],
        current: ["keeps drinks cold"],
    }
    embeddings_route.mock(side_effect=WITH_USAGE)
    for item_id, texts in functions.items():
        item = ITEM | {"functions": [{"text": text, "source": "user"} for text in texts]}
        assert (await put_item(api, token, item_id, item)).status_code == 201
    await db_connection.execute(
        update(ItemFunction).where(ItemFunction.item_id == missing).values(embedding=None)
    )
    await db_connection.execute(
        update(ItemFunction)
        .where(ItemFunction.item_id == stale)
        .values(embedding_model="another/model")
    )
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings())

    assert status == 0
    # The items' entries are current, so only the functions go out, one request per item.
    assert sent_texts(embeddings_route) == [functions[missing], functions[stale]]
    models = await db_connection.execute(
        select(ItemFunction.embedding_model, ItemFunction.embedding.is_not(None))
    )
    assert set(models) == {("voyageai/voyage-4-lite", True)}
    assert capsys.readouterr().out.splitlines() == summary(
        items=3, functions=3, requests=2, tokens=24, cost="0.000048"
    )
    usage = (await api.get("/api/usage", headers=bearer(token))).json()
    # The three saves embedded each item and its functions, then the backfill's two requests.
    assert (usage["requestCount"], usage["totalTokens"]) == (8, 96)
