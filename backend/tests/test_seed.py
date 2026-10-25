"""The seed command: loading the seed catalog into a new account."""

import json
import logging
from collections.abc import Callable
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncConnection

from app import seed
from app.accounts.tokens import REDACTED_TOKEN, redact_tokens
from app.catalog.photos import DirectoryPhotoStore
from app.config import Settings
from app.llm.embeddings import OpenRouterEmbeddings
from tests.conftest import bearer, joined_session
from tests.helpers import EMBEDDING_USAGE, embed_each_text
from tests.items import list_items
from tests.vectors import function_vectors, item_embeddings, keyed_account

pytestmark = pytest.mark.anyio

SEED_ITEMS = json.loads((seed.SEED_DIR / "items.json").read_text(encoding="utf-8"))
SEED_PROFILE = json.loads((seed.SEED_DIR / "profile.json").read_text(encoding="utf-8"))


async def load_seed(db_connection: AsyncConnection, settings: Settings) -> str:
    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        return await seed.load_seed(session, DirectoryPhotoStore(settings.photo_dir), embeddings)


async def embedded_count(db_connection: AsyncConnection, token: str) -> int:
    """How many of the account's items have an embedding."""
    return len(await item_embeddings(db_connection, await keyed_account(db_connection, token)))


async def embedded_function_count(db_connection: AsyncConnection, token: str) -> int:
    """How many of the account's functions have an embedding."""
    account = await keyed_account(db_connection, token)
    return sum(
        row["embedding"] is not None for row in await function_vectors(db_connection, account)
    )


async def test_seed_loads_into_a_new_account(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    photos = sorted((seed.SEED_DIR / "photos").glob("*.jpg"))

    with caplog.at_level(logging.DEBUG):
        token = await load_seed(db_connection, make_settings())

    # Not even redacted.
    assert redact_tokens(caplog.text) == caplog.text
    assert REDACTED_TOKEN not in caplog.text
    items = await list_items(api, token)
    # The server adds the times and the thumbnail, and each note's and function's time.
    saved = [
        {key: item[key] for key in seed_item}
        for item, seed_item in zip(items, SEED_ITEMS, strict=True)
    ]
    for item in saved:
        for field in ("notes", "functions"):
            item[field] = [
                {key: value for key, value in entry.items() if key != "createdAt"}
                for entry in item[field]
            ]
    assert saved == SEED_ITEMS
    profile = (await api.get("/api/profile", headers=bearer(token))).json()
    assert [
        {key: value for key, value in note.items() if key != "createdAt"}
        for note in profile["notes"]
    ] == SEED_PROFILE["notes"]
    assert {item["id"] for item in items if item["photoVersion"] is not None} == {
        path.stem for path in photos
    }
    for path in photos:
        response = await api.get(f"/api/items/{path.stem}/photo", headers=bearer(token))
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.content == path.read_bytes()


async def test_seed_embeds_its_items_in_one_request_and_their_functions_per_item(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    embeddings_route.mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))

    token = await load_seed(db_connection, make_settings())

    inputs = [json.loads(call.request.content)["input"] for call in embeddings_route.calls]
    assert len(inputs[0]) == len(SEED_ITEMS)
    assert inputs[1:] == [
        [function["text"] for function in item["functions"]] for item in SEED_ITEMS
    ]
    assert await embedded_count(db_connection, token) == len(SEED_ITEMS)
    assert await embedded_function_count(db_connection, token) == sum(
        len(item["functions"]) for item in SEED_ITEMS
    )
    usage = (await api.get("/api/usage", headers=bearer(token))).json()
    requests = 1 + len(SEED_ITEMS)
    assert (usage["requestCount"], usage["totalTokens"]) == (requests, 12 * requests)


async def test_seed_without_a_key_leaves_the_embeddings_to_the_backfill(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    token = await load_seed(db_connection, make_settings(openrouter_api_key=None))

    assert capsys.readouterr().err.splitlines() == [
        "The seed is not fully embedded: OPENROUTER_API_KEY is not set.",
        "`uv run python -m app.search.backfill` embeds the rest.",
    ]
    assert len(await list_items(api, token)) == len(SEED_ITEMS)
    assert embeddings_route.call_count == 0
    assert await embedded_count(db_connection, token) == 0


def test_seed_items_are_checked_as_the_api_checks_a_request_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    items = [SEED_ITEMS[0] | {"purchasePrice": "12"}]
    (tmp_path / "items.json").write_text(json.dumps(items), encoding="utf-8")
    monkeypatch.setattr(seed, "SEED_DIR", tmp_path)

    with pytest.raises(ValidationError, match="purchasePrice"):
        seed.read_seed_items()
