"""The seed command: loading the seed catalog into a new account."""

import json
import logging
import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import seed
from app.auth.passwords import hash_password
from app.auth.tokens import REDACTED_TOKEN, redact_tokens
from app.catalog.photos import DirectoryPhotoStore
from app.config import Settings
from app.llm.embeddings import OpenRouterEmbeddings
from tests.commands import run_on
from tests.conftest import TEST_PASSWORD, bearer, create_account, db_session, new_name
from tests.helpers import EMBEDDING_USAGE, embed_each_text
from tests.items import list_items
from tests.vectors import function_vectors, item_embeddings, keyed_account, wrapping_key_of_tests

pytestmark = pytest.mark.anyio

SEED_ITEMS = json.loads((seed.SEED_DIR / "items.json").read_text(encoding="utf-8"))
SEED_PROFILE = json.loads((seed.SEED_DIR / "profile.json").read_text(encoding="utf-8"))


async def sign_in_response(
    api: httpx.AsyncClient, name: str, password: str = TEST_PASSWORD
) -> httpx.Response:
    return await api.post("/api/sign-ins/password", json={"name": name, "password": password})


async def sign_in(api: httpx.AsyncClient, name: str, password: str = TEST_PASSWORD) -> str:
    """The secret of a new sign-in to the account of `name`."""
    response = await sign_in_response(api, name, password)
    assert response.status_code == 201, response.text
    return response.json()["secret"]


async def load_seed(
    api: httpx.AsyncClient, db_connection: AsyncConnection, settings: Settings
) -> str:
    """Load the seed into a new account, and return the secret of a sign-in to it."""
    name = new_name()
    async with db_session(db_connection) as session, httpx.AsyncClient() as http_client:
        embeddings = OpenRouterEmbeddings(http_client, settings)
        await seed.load_seed(
            session,
            DirectoryPhotoStore(settings.photo_dir),
            embeddings,
            wrapping_key_of_tests(),
            name,
            await hash_password(TEST_PASSWORD),
        )
    return await sign_in(api, name)


async def embedded_count(db_connection: AsyncConnection, secret: str) -> int:
    """How many of the account's items have an embedding."""
    return len(await item_embeddings(db_connection, await keyed_account(db_connection, secret)))


async def embedded_function_count(db_connection: AsyncConnection, secret: str) -> int:
    """How many of the account's functions have an embedding."""
    account = await keyed_account(db_connection, secret)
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
        secret = await load_seed(api, db_connection, make_settings())

    # Not even redacted.
    assert redact_tokens(caplog.text) == caplog.text
    assert REDACTED_TOKEN not in caplog.text
    items = await list_items(api, secret)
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
    profile = (await api.get("/api/profile", headers=bearer(secret))).json()
    assert [
        {key: value for key, value in note.items() if key != "createdAt"}
        for note in profile["notes"]
    ] == SEED_PROFILE["notes"]
    assert {item["id"] for item in items if item["photoVersion"] is not None} == {
        path.stem for path in photos
    }
    for path in photos:
        response = await api.get(f"/api/items/{path.stem}/photo", headers=bearer(secret))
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

    secret = await load_seed(api, db_connection, make_settings())

    inputs = [json.loads(call.request.content)["input"] for call in embeddings_route.calls]
    assert len(inputs[0]) == len(SEED_ITEMS)
    assert inputs[1:] == [
        [function["text"] for function in item["functions"]] for item in SEED_ITEMS
    ]
    assert await embedded_count(db_connection, secret) == len(SEED_ITEMS)
    assert await embedded_function_count(db_connection, secret) == sum(
        len(item["functions"]) for item in SEED_ITEMS
    )
    usage = (await api.get("/api/usage", headers=bearer(secret))).json()
    requests = 1 + len(SEED_ITEMS)
    assert (usage["requestCount"], usage["totalTokens"]) == (requests, 12 * requests)


async def test_seed_without_a_key_leaves_the_embeddings_to_the_backfill(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret = await load_seed(api, db_connection, make_settings(openrouter_api_key=None))

    assert capsys.readouterr().err.splitlines() == [
        "The seed is not fully embedded: OPENROUTER_API_KEY is not set.",
        "`uv run python -m app.search.backfill` embeds the rest.",
    ]
    assert len(await list_items(api, secret)) == len(SEED_ITEMS)
    assert embeddings_route.call_count == 0
    assert await embedded_count(db_connection, secret) == 0


async def test_the_command_creates_an_account_with_the_name_and_the_password_it_reads(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = new_name()
    # A password keeps the spaces at its ends.
    password = f" {TEST_PASSWORD} "
    run_on(monkeypatch, seed, make_settings(), db_engine, [], f"{name}\n{password}\n")

    assert await seed.main() == 0

    assert capsys.readouterr().out == f"Created the account {name} with the seed catalog.\n"
    secret = await sign_in(api, name, password)
    assert len(await list_items(api, secret)) == len(SEED_ITEMS)


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ("ab\n", "A name has 3 to 40 characters."),
        ("a seed person\nshort\n", "A password has 12 to 128 characters."),
        ("a seed person\n", "A password has 12 to 128 characters."),
    ],
)
async def test_the_command_refuses_a_name_or_a_password_out_of_bounds(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    lines: str,
    message: str,
) -> None:
    run_on(monkeypatch, seed, make_settings(), db_engine, [], lines)

    assert await seed.main() == 1

    assert capsys.readouterr().err == f"{message}\n"
    assert (await sign_in_response(api, "a seed person")).status_code == 401


async def test_the_command_refuses_a_name_that_an_account_has_whatever_its_case(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    name = new_name()
    secret = await create_account(api, name)
    run_on(monkeypatch, seed, make_settings(), db_engine, [], f"{name.upper()}\n{TEST_PASSWORD}\n")

    assert await seed.main() == 1

    assert capsys.readouterr().err == "An account has this name already.\n"
    assert await list_items(api, secret) == []


async def test_the_command_stops_on_another_instance_key(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await create_account(api)
    other = make_settings(encryption_key=uuid.uuid4().hex + uuid.uuid4().hex)
    run_on(monkeypatch, seed, other, db_engine, [], f"{new_name()}\n{TEST_PASSWORD}\n")

    assert await seed.main() == 1

    assert "not the key of this data" in capsys.readouterr().err


def test_seed_items_are_checked_as_the_api_checks_a_request_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    items = [SEED_ITEMS[0] | {"purchasePrice": "12"}]
    (tmp_path / "items.json").write_text(json.dumps(items), encoding="utf-8")
    monkeypatch.setattr(seed, "SEED_DIR", tmp_path)

    with pytest.raises(ValidationError, match="purchasePrice"):
        seed.read_seed_items()
