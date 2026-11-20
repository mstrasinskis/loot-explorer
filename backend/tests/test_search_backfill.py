"""The backfill: embedding the items of an account, or of every account, whose embedding is
missing or stale."""

import json
import uuid
from collections.abc import Callable
from functools import partial
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.keys import wrapping_key
from app.catalog.schemas import ItemInput
from app.config import Settings
from app.crypto import Key
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import UsageRecord
from app.search import backfill, index
from app.search.template import render, text_hash
from app.search.vectors import ItemVectors
from tests.conftest import bearer, create_account, db_session, new_name
from tests.helpers import (
    EMBEDDING_MODEL,
    EMBEDDING_USAGE,
    embed_each_text,
    embeddings_body,
    vector,
)
from tests.items import ITEM, new_id, put_item
from tests.vectors import (
    change_vectors,
    drop_embedding,
    function_vectors,
    keyed_account,
    stored_vectors,
    wrapping_key_of_tests,
)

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


async def save_all(api: httpx.AsyncClient, secret: str, items: dict[str, dict[str, Any]]) -> None:
    for item_id, item in items.items():
        response = await put_item(api, secret, item_id, item)
        assert response.status_code == 201


async def entries(db_connection: AsyncConnection, secret: str) -> dict[str, bytes | None]:
    """The text hash of each embedding of the account's items, by item ID."""
    account = await keyed_account(db_connection, secret)
    return {
        str(item_id): stored.vectors.text_hash
        for item_id, stored in (await stored_vectors(db_connection, account)).items()
        if stored.vectors.embedding is not None
    }


async def drop_embeddings(db_connection: AsyncConnection, secret: str) -> None:
    """Drop the embeddings of the account's items, as failed embeddings leave them."""
    account = await keyed_account(db_connection, secret)
    for item_id in await stored_vectors(db_connection, account):
        await change_vectors(db_connection, account, item_id, drop_embedding)


async def named_account(api: httpx.AsyncClient) -> tuple[str, str]:
    """A new account's name with the secret of its sign-in."""
    name = new_name()
    return name, await create_account(api, name)


async def run_backfill(
    db_connection: AsyncConnection,
    settings: Settings,
    name: str | None,
    *,
    everything: bool = False,
    wrapping: Key | None = None,
) -> int:
    async with db_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        return await backfill.backfill(
            session, embeddings, wrapping or wrapping_key_of_tests(), name, everything=everything
        )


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


def change_hash(vectors: ItemVectors) -> None:
    vectors.text_hash = bytes(32)


def change_template(vectors: ItemVectors) -> None:
    vectors.template_version = 0


def keep(vectors: ItemVectors) -> None:
    pass


@pytest.mark.parametrize(
    ("change", "model"),
    [(change_hash, EMBEDDING_MODEL), (change_template, EMBEDDING_MODEL), (keep, "another/model")],
)
async def test_the_backfill_embeds_the_missing_and_stale_embeddings(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
    change: Callable[[ItemVectors], None],
    model: str,
) -> None:
    (name, secret), items = await named_account(api), numbered(3)
    missing, stale, _ = items
    # The embedding of the first save fails.
    embeddings_route.mock(side_effect=[UPSTREAM_DOWN, WITH_USAGE, WITH_USAGE])
    await save_all(api, secret, items)
    account = await keyed_account(db_connection, secret)
    await change_vectors(db_connection, account, uuid.UUID(stale), change, model=model)
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings(), name)

    assert status == 0
    assert sent_texts(embeddings_route) == [[text_of(items[missing]), text_of(items[stale])]]
    assert await entries(db_connection, secret) == {
        item_id: text_hash(text_of(item)) for item_id, item in items.items()
    }
    assert capsys.readouterr().out.splitlines() == summary(
        items=3, embedded=2, requests=1, tokens=12, cost="0.000024"
    )
    usage = (await api.get("/api/usage", headers=bearer(secret))).json()
    assert (usage["requestCount"], usage["totalTokens"]) == (3, 36)


async def test_all_re_embeds_the_current_embeddings(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    (name, secret), items = await named_account(api), numbered(2)
    await save_all(api, secret, items)
    embeddings_route.reset()

    status = await run_backfill(db_connection, make_settings(), name, everything=True)

    assert status == 0
    assert sent_texts(embeddings_route) == [[text_of(item) for item in items.values()]]
    assert capsys.readouterr().out.splitlines() == summary(items=2, embedded=2, requests=1)


async def test_the_backfill_embeds_only_the_account_of_its_name(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    (name, mine), (_, other) = [await named_account(api) for _ in range(2)]
    for secret in (mine, other):
        await save_all(api, secret, numbered(2))
        await drop_embeddings(db_connection, secret)
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    # The name is found whatever its case.
    status = await run_backfill(db_connection, make_settings(), name.upper())

    assert status == 0
    assert [len(texts) for texts in sent_texts(embeddings_route)] == [2]
    assert (len(await entries(db_connection, mine)), await entries(db_connection, other)) == (2, {})
    for secret, requests in ((mine, 1), (other, 0)):
        usage = (await api.get("/api/usage", headers=bearer(secret))).json()
        assert (usage["requestCount"], usage["totalTokens"]) == (requests, 12 * requests)


async def test_without_a_name_the_backfill_embeds_every_account(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    secrets = [await create_account(api) for _ in range(2)]
    for secret in secrets:
        await save_all(api, secret, numbered(2))
        await drop_embeddings(db_connection, secret)
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings(), None)

    assert status == 0
    assert [len(texts) for texts in sent_texts(embeddings_route)] == [2, 2]
    for secret in secrets:
        assert len(await entries(db_connection, secret)) == 2
    assert capsys.readouterr().out.splitlines() == summary(
        accounts=2, items=4, embedded=4, requests=2, tokens=24, cost="0.000048"
    )


async def test_an_unknown_name_stops_the_backfill_before_any_request(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    await create_account(api)

    status = await run_backfill(db_connection, make_settings(), new_name())

    assert status == 1
    assert not embeddings_route.calls
    out, err = capsys.readouterr()
    assert (out, err) == ("", "No account has this name, so the backfill did nothing.\n")


async def test_another_instance_key_stops_the_backfill_before_any_request(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    name, secret = await named_account(api)
    await save_all(api, secret, numbered(1))
    await drop_embeddings(db_connection, secret)
    embeddings_route.reset()
    other = wrapping_key(SecretStr(uuid.uuid4().hex + uuid.uuid4().hex))

    status = await run_backfill(db_connection, make_settings(), name, wrapping=other)

    assert status == 1
    assert not embeddings_route.calls
    out, err = capsys.readouterr()
    assert err == "ENCRYPTION_KEY does not open the account keys, so the backfill stopped.\n"
    assert out.splitlines() == summary(accounts=0, items=0)


async def test_the_backfill_splits_an_account_into_requests(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS_PER_REQUEST", 2)
    (name, secret), items = await named_account(api), numbered(5)
    await save_all(api, secret, items)
    await drop_embeddings(db_connection, secret)
    embeddings_route.reset()

    await run_backfill(db_connection, make_settings(), name)

    texts = [text_of(item) for item in items.values()]
    assert sent_texts(embeddings_route) == [texts[0:2], texts[2:4], texts[4:5]]
    assert len(await entries(db_connection, secret)) == 5


async def test_a_failed_request_stops_the_backfill_and_its_billed_usage_is_recorded(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(index, "MAX_TEXTS_PER_REQUEST", 2)
    (name, secret), items = await named_account(api), numbered(5)
    await save_all(api, secret, items)
    await drop_embeddings(db_connection, secret)
    embeddings_route.reset()
    # The second request gets two vectors for its two texts, and a third for no text.
    three_vectors = embeddings_body(vector(1), vector(1), vector(1), usage=EMBEDDING_USAGE)
    embeddings_route.mock(side_effect=[WITH_USAGE, httpx.Response(200, json=three_vectors)])

    status = await run_backfill(db_connection, make_settings(), name)

    assert status == 1
    out, err = capsys.readouterr()
    assert err == (
        "Embedding failed, so the backfill stopped: OpenRouter returned 3 embeddings for 2 texts.\n"
    )
    assert out.splitlines() == summary(items=5, embedded=2, requests=2, tokens=24, cost="0.000048")
    assert set(await entries(db_connection, secret)) == set(list(items)[0:2])
    records = await db_connection.execute(select(UsageRecord.error_code).order_by(UsageRecord.id))
    assert records.scalars().all() == [None, "provider_error"]


async def test_an_item_saved_during_its_request_keeps_the_embedding_of_its_save(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    (name, secret), items = await named_account(api), numbered(2)
    await save_all(api, secret, items)
    await drop_embeddings(db_connection, secret)
    changed_id = next(iter(items))
    changed = items[changed_id] | {"name": "Jute tote bag"}
    saves = [changed]

    async def save_during_the_backfill(request: httpx.Request) -> httpx.Response:
        if saves:
            # The save embeds the new text before the backfill's request answers.
            await put_item(api, secret, changed_id, saves.pop())
        return embed_each_text(request)

    embeddings_route.mock(side_effect=save_during_the_backfill)

    status = await run_backfill(db_connection, make_settings(), name)

    assert status == 0
    assert capsys.readouterr().out.splitlines() == summary(
        items=2, embedded=1, changed=1, requests=1
    )
    assert (await entries(db_connection, secret))[changed_id] == text_hash(text_of(changed))


async def test_a_database_failure_prints_only_its_type(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    name, _ = await named_account(api)
    account_id = str(uuid.uuid4())

    async def fail(*args: object, **kwargs: object) -> None:
        detail = f"Key (account_id)=({account_id}) is not present in table accounts."
        raise IntegrityError("UPDATE items", {}, Exception(detail))

    monkeypatch.setattr(backfill, "embed_account", fail)

    status = await run_backfill(db_connection, make_settings(), name)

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
    (name, secret), ids = await named_account(api), sorted(new_id() for _ in range(3))
    missing, stale, current = ids
    functions = {
        missing: ["carries groceries", "holds a laptop"],
        stale: ["boils water"],
        current: ["keeps drinks cold"],
    }
    embeddings_route.mock(side_effect=WITH_USAGE)
    for item_id, texts in functions.items():
        item = ITEM | {"functions": [{"text": text, "source": "user"} for text in texts]}
        assert (await put_item(api, secret, item_id, item)).status_code == 201
    account = await keyed_account(db_connection, secret)
    await change_vectors(
        db_connection, account, uuid.UUID(missing), lambda vectors: vectors.functions.clear()
    )
    # Vectors of another model are stale, the item's own embedding with its functions'.
    await change_vectors(db_connection, account, uuid.UUID(stale), keep, model="another/model")
    embeddings_route.reset()
    embeddings_route.mock(side_effect=WITH_USAGE)

    status = await run_backfill(db_connection, make_settings(), name)

    assert status == 0
    # The stale item's text first, then the functions, one request per item.
    assert sent_texts(embeddings_route) == [[text_of(ITEM)], functions[missing], functions[stale]]
    assert {
        (row["embedding_model"], row["embedding"] is not None)
        for row in await function_vectors(db_connection, account)
    } == {(EMBEDDING_MODEL, True)}
    assert capsys.readouterr().out.splitlines() == summary(
        items=3, embedded=1, functions=3, requests=3, tokens=36, cost="0.000072"
    )
    usage = (await api.get("/api/usage", headers=bearer(secret))).json()
    # The three saves embedded each item and its functions, then the backfill's three requests.
    assert (usage["requestCount"], usage["totalTokens"]) == (9, 108)
