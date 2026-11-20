"""The instance key and the account keys that it wraps, app/auth/keys.py (ADR-0028, ADR-0034):
the wrapping, and the check and the change of the key at a start."""

import logging
import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.auth.keys import (
    InstanceKeyError,
    new_account_key,
    unwrap_account_key,
    wrap_account_key,
    wrapping_key,
)
from app.config import Settings
from app.crypto import Key, SealError, place, seal, unseal, unseal_json, unwrap_with
from app.main import create_app
from app.models import Account
from tests.conftest import TEST_ENCRYPTION_KEY, bearer, create_account
from tests.helpers import CLIENT_HEADERS
from tests.items import ITEM, new_id, put_item

ACCOUNT_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
ITEM_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")
WHERE = place("items", "payload", ITEM_ID)
# Another instance key, made at runtime as `openssl rand -hex 32` makes one
OTHER_KEY = uuid.uuid4().hex + uuid.uuid4().hex

pytestmark = pytest.mark.anyio


def test_the_account_key_unwraps_with_the_instance_key_and_its_account_alone() -> None:
    wrapping = wrapping_key(SecretStr(TEST_ENCRYPTION_KEY))
    account_key = new_account_key()
    wrapped = wrap_account_key(account_key, wrapping, ACCOUNT_ID)
    sealed = seal(account_key, b"a kettle", WHERE)

    assert unseal(unwrap_account_key(wrapping, ACCOUNT_ID, wrapped), sealed, WHERE) == b"a kettle"
    with pytest.raises(SealError):
        unwrap_account_key(wrapping_key(SecretStr(OTHER_KEY)), ACCOUNT_ID, wrapped)
    with pytest.raises(SealError):
        unwrap_account_key(wrapping, uuid.UUID(int=9), wrapped)


def test_every_account_gets_a_key_of_its_own() -> None:
    first, second = new_account_key(), new_account_key()
    sealed = seal(first, b"a kettle", WHERE)

    with pytest.raises(SealError):
        unseal(second, sealed, WHERE)


def test_the_wrapping_key_is_hkdf_sha256_of_the_instance_key_under_its_label() -> None:
    raw = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"loot-explorer account key wrapping v1",
    ).derive(bytes.fromhex(TEST_ENCRYPTION_KEY))
    account_key = new_account_key()

    wrapped = wrap_account_key(account_key, Key(raw), ACCOUNT_ID)

    opened = unwrap_account_key(wrapping_key(SecretStr(TEST_ENCRYPTION_KEY)), ACCOUNT_ID, wrapped)
    assert unseal(opened, seal(account_key, b"a kettle", WHERE), WHERE) == b"a kettle"
    # The case of the hex digits makes no other key.
    upper = wrapping_key(SecretStr(TEST_ENCRYPTION_KEY.upper()))
    unwrap_account_key(upper, ACCOUNT_ID, wrapped)


def test_values_that_webcrypto_sealed_open_here() -> None:
    """WebCrypto in Node derived a key with HKDF-SHA256, sealed an account key of 32 bytes 0x11
    with it under a nonce of 12 bytes 0x21, and sealed a payload with the account key under a
    nonce of 12 bytes 0x31, so the format of a sealed value is WebCrypto's."""
    secret = "loot_" + "ab" * 16
    hkdf = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=ACCOUNT_ID.bytes, info=b"minifull token key v1"
    )
    derived = Key(hkdf.derive(secret.encode()))
    wrapped = bytes.fromhex(
        "012121212121212121212121213f12612f8612f667b742958f279ea3caf9a902ad2fc39b1c04a2d6fcdbdac508"
        "d10b9024c353ece2a6bbcb9367279f1c"
    )
    value = bytes.fromhex(
        "01313131313131313131313131d8f3588dba5ec4379d77f1f0eb9727e7805bb12d3ef8b9e7e404b0bde031dced"
        "d7"
    )

    key = unwrap_with(derived, wrapped, place("accounts", "wrapped_key", ACCOUNT_ID))

    assert unseal_json(key, value, WHERE) == {"name": "Kettle"}
    assert unseal(key, seal(key, b"a kettle", WHERE), WHERE) == b"a kettle"


@asynccontextmanager
async def started(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """The app started, as uvicorn starts it, with a client for it."""
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test", headers=CLIENT_HEADERS
        ) as client,
    ):
        yield client


async def wrapped_keys(db_connection: AsyncConnection) -> dict[uuid.UUID, bytes]:
    rows = await db_connection.execute(select(Account.id, Account.wrapped_key))
    return {row.id: row.wrapped_key for row in rows}


def opens_with(key: str, wrapped: dict[uuid.UUID, bytes]) -> bool:
    try:
        for account_id, wrapped_key in wrapped.items():
            unwrap_account_key(wrapping_key(SecretStr(key)), account_id, wrapped_key)
    except SealError:
        return False
    return True


async def test_a_start_without_the_instance_key_stops_and_says_how_to_make_one(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(encryption_key=None))

    with pytest.raises(InstanceKeyError, match="openssl rand -hex 32"):
        async with started(app):
            pass


async def test_a_start_with_another_key_stops_once_the_data_has_an_account(
    api: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    # Before the first account, any key starts: nothing is sealed yet.
    async with started(create_app(make_settings(encryption_key=OTHER_KEY))):
        pass
    await create_account(api)

    with pytest.raises(InstanceKeyError, match="not the key of this data"):
        async with started(create_app(make_settings(encryption_key=OTHER_KEY))):
            pass


async def test_a_start_with_the_previous_key_wraps_every_account_key_again(
    api: httpx.AsyncClient,
    make_settings: Callable[..., Settings],
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret, other_secret = await create_account(api), await create_account(api)
    item_id = new_id()
    assert (await put_item(api, secret, item_id, ITEM)).status_code == 201
    before = await wrapped_keys(db_connection)

    changed = make_settings(encryption_key=OTHER_KEY, encryption_key_previous=TEST_ENCRYPTION_KEY)
    with caplog.at_level(logging.WARNING, logger="app.auth.keys"):
        async with started(create_app(changed)) as client:
            item = await client.get(f"/api/items/{item_id}", headers=bearer(secret))
            other = await client.get("/api/items", headers=bearer(other_secret))

    after = await wrapped_keys(db_connection)
    assert after.keys() == before.keys()
    assert all(after[account_id] != before[account_id] for account_id in after)
    assert opens_with(OTHER_KEY, after)
    assert not opens_with(TEST_ENCRYPTION_KEY, after)
    # The sign-ins and the content stay as they were: only the wrappings changed.
    assert item.status_code == 200
    assert item.json()["name"] == ITEM["name"]
    assert other.status_code == 200
    assert "Wrapped 2 account keys again" in caplog.text
    assert TEST_ENCRYPTION_KEY not in caplog.text
    assert OTHER_KEY not in caplog.text
    # The new key alone starts now, and the old one alone no longer does.
    async with started(create_app(make_settings(encryption_key=OTHER_KEY))):
        pass
    with pytest.raises(InstanceKeyError):
        async with started(create_app(make_settings())):
            pass


async def test_a_previous_key_that_opens_nothing_stops_the_start_and_changes_nothing(
    api: httpx.AsyncClient, make_settings: Callable[..., Settings], db_connection: AsyncConnection
) -> None:
    await create_account(api)
    before = await wrapped_keys(db_connection)
    wrong = make_settings(
        encryption_key=OTHER_KEY, encryption_key_previous=uuid.uuid4().hex + uuid.uuid4().hex
    )

    with pytest.raises(InstanceKeyError, match="nothing changed"):
        async with started(create_app(wrong)):
            pass

    assert await wrapped_keys(db_connection) == before


async def test_a_previous_key_left_set_after_the_change_only_gets_a_warning(
    api: httpx.AsyncClient,
    make_settings: Callable[..., Settings],
    db_connection: AsyncConnection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    await create_account(api)
    before = await wrapped_keys(db_connection)
    left = make_settings(encryption_key_previous=OTHER_KEY)

    with caplog.at_level(logging.WARNING, logger="app.auth.keys"):
        async with started(create_app(left)):
            pass

    assert await wrapped_keys(db_connection) == before
    assert "remove ENCRYPTION_KEY_PREVIOUS" in caplog.text
