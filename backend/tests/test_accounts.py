"""Accounts and authentication: creating an account with a name and a password, the sign-in with
the password and its limit of wrong guesses, the sign-in's cookie, the confirmations by the
current password, a new password, signing out, deleting an account, the sign-in check and the
client header on every route, and keeping the secrets out of the logs (ADR-0034)."""

import errno
import hashlib
import io
import json
import logging
import logging.config
import os
import shutil
import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import anyio
import httpx
import pytest
import respx
import uvicorn.config
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import Table, event, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from starlette.routing import Route

from app.assistant.history import append_message, fold_into_summary
from app.auth import accounts as accounts_service
from app.auth import passwords
from app.auth.passwords import (
    FIRST_WAIT_SECONDS,
    SIGN_IN_CHECKS,
    SIGN_IN_RETRY_SECONDS,
    WRONG_GUESSES,
    PasswordGuesses,
    SignInChecks,
    hash_password,
)
from app.auth.sign_ins import SIGN_IN_DAYS
from app.auth.tokens import (
    REDACTED_TOKEN,
    hash_token,
    is_well_formed,
    new_token,
    redact_tokens,
)
from app.before_you_buy.sessions import new_session
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.photo_deletions import delete_queued_photos
from app.config import Settings
from app.db import Base
from app.decluttering.judgment import Verdict
from app.decluttering.verdicts import StoredVerdict, store_verdicts
from app.main import create_app
from app.models import Account, PhotoDeletion, SignIn
from tests.assistant import plain_answer
from tests.commands import run_on
from tests.conftest import (
    TEST_PASSWORD,
    TEST_SIGNUP_PASSWORD,
    bearer,
    cookie,
    create_account,
    db_session,
    new_name,
)
from tests.helpers import (
    CLIENT_HEADERS,
    ITEM_OUTPUT,
    OPENROUTER_URL,
    PNG_BYTES,
    completion,
    load_by_url,
    model_output,
    sign_in_cookie,
    signed_in_secret,
)
from tests.items import ITEM, function, new_id, note, put_item
from tests.passkeys import FakeAuthenticator, add_passkey, sign_in_with
from tests.vectors import account_of

pytestmark = pytest.mark.anyio

THING = BeforeYouBuyThing(
    name="Black rain jacket",
    notes=["A light waterproof jacket."],
    functions=["keeps rain off"],
    category="clothing",
    colors=["black"],
    purchase_price=89,
)

HEALTH = ("GET", "/api/health")
# The routes of FastAPI's own docs, outside the contract
FASTAPI_DOCS = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
# The routes that need no sign-in: the health check, creating an account, and the two sign-ins,
# with the password and with a passkey, which names the account itself (ADR-0034)
PUBLIC_ROUTES = {
    HEALTH,
    ("POST", "/api/accounts"),
    ("POST", "/api/sign-ins/password"),
    ("POST", "/api/sign-ins/options"),
    ("POST", "/api/sign-ins"),
}
# The GETs that a browser loads by their URL, an <img> or a download's link, which cannot send the
# client header. Each changes nothing, and SameSite=Lax keeps the cookie off another site's <img>.
LOADED_BY_URL = {
    ("GET", "/api/items/{id}/thumbnail"),
    ("GET", "/api/items/{id}/photo"),
    ("GET", "/api/catalog/export"),
}
MISSING_SIGN_IN = "Send the sign-in's cookie, or its secret in an Authorization: Bearer header."
INVALID_SIGN_IN = "The sign-in is not valid. Sign in again."
WRONG_NAME_OR_PASSWORD = "The name or the password is wrong."
NEW_PASSWORD = "a new pass phrase"

# Authorization headers that must get 401, or None for no header, with the message that each
# gets. The secrets are made at run time.
REJECTED_AUTHORIZATION: dict[str, tuple[Callable[[], str | None], str]] = {
    "missing": (lambda: None, MISSING_SIGN_IN),
    "other_scheme": (lambda: f"Token {new_token()}", MISSING_SIGN_IN),
    "empty": (lambda: "Bearer", MISSING_SIGN_IN),
    "malformed": (lambda: "Bearer not-a-secret", INVALID_SIGN_IN),
    "uppercase": (lambda: "Bearer loot_" + "A" * 32, INVALID_SIGN_IN),
    "too_long": (lambda: f"Bearer {new_token()}0", INVALID_SIGN_IN),
    "unknown": (lambda: f"Bearer {new_token()}", INVALID_SIGN_IN),
}


def now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def error(code: str, message: str) -> dict[str, object]:
    return {
        "error": {"code": code, "message": message, "details": None},
        "usage": None,
    }


def api_operations(app: FastAPI) -> set[tuple[str, str]]:
    """Every operation in the app's API contract, as (method, path)."""
    return {
        (method.upper(), path)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }


async def send_without_client_header(
    api: httpx.AsyncClient, method: str, path: str
) -> httpx.Response:
    request = api.build_request(method, path)
    del request.headers["X-Requested-With"]
    return await api.send(request)


def answer_with_an_item() -> respx.Route:
    body = completion(model_output(ITEM_OUTPUT))
    return respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))


async def recognize(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.post(
        "/api/recognize", files={"image": ("photo", PNG_BYTES, "image/png")}, headers=bearer(token)
    )


async def account_id_of(db_connection: AsyncConnection, secret: str) -> uuid.UUID:
    """The ID of the account of the sign-in that `secret` opens."""
    account_id = await db_connection.scalar(
        select(SignIn.account_id).where(SignIn.secret_hash == hash_token(secret))
    )
    assert account_id is not None
    return account_id


async def sign_in(
    api: httpx.AsyncClient, name: str, password: str = TEST_PASSWORD
) -> httpx.Response:
    return await api.post("/api/sign-ins/password", json={"name": name, "password": password})


async def change_password(
    api: httpx.AsyncClient, secret: str, password: str | None, new_password: str = NEW_PASSWORD
) -> httpx.Response:
    body: dict[str, str] = {"newPassword": new_password}
    if password is not None:
        body["password"] = password
    return await api.put("/api/accounts/me/password", json=body, headers=bearer(secret))


async def delete_account(
    api: httpx.AsyncClient, secret: str, password: str | None = TEST_PASSWORD
) -> httpx.Response:
    body = None if password is None else {"password": password}
    return await api.request("DELETE", "/api/accounts/me", json=body, headers=bearer(secret))


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    response = await api.get("/api/accounts/me", headers=bearer(secret))
    assert response.status_code in (200, 401), response.text
    return response.status_code == 200


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(app: FastAPI) -> Clock:
    """The clock of the app's count of wrong passwords, which a test moves."""
    clock = Clock()
    app.state.password_guesses = PasswordGuesses(clock)
    return clock


async def fill_account(api: httpx.AsyncClient, db_connection: AsyncConnection, token: str) -> None:
    """Give the account of the sign-in `token` a row in every table that holds an account's rows:
    an item with its note and its function, a photo, a note about the person, a usage record, a
    second item with the verdict of the pair, a Before you buy session, an exchange of the
    assistant chat with the summary of the conversation, a passkey, a second sign-in and the
    challenge of a registration not finished."""
    item_id, second_id = sorted([new_id(), new_id()])
    authenticator = FakeAuthenticator()
    added, _ = await add_passkey(api, token, authenticator)
    assert added.status_code == 201, added.text
    assert (await sign_in_with(api, authenticator)).status_code == 201
    assert (await api.post("/api/passkeys/options", headers=bearer(token))).status_code == 200
    with_function = ITEM | {"functions": [function("boils water", "user")]}
    assert (await put_item(api, token, item_id, with_function)).status_code == 201
    assert (await put_item(api, token, second_id, ITEM)).status_code == 201
    profile = {"notes": [note("I cycle to work", "user")]}
    assert (await api.put("/api/profile", json=profile, headers=bearer(token))).status_code == 200
    photo = io.BytesIO()
    Image.new("RGB", (4, 4), "teal").save(photo, "JPEG")
    response = await api.put(
        f"/api/items/{item_id}/photo",
        files={"image": ("photo", photo.getvalue(), "image/jpeg")},
        headers=bearer(token),
    )
    assert response.status_code == 200
    with respx.mock:
        answer_with_an_item()
        assert (await recognize(api, token)).status_code == 200
    # A Before you buy session without its turns, the verdict, the exchange and the summary,
    # through the services
    async with db_session(db_connection) as session:
        account = await account_of(db_connection, token)
        account_id = account.id
        now = datetime.now(UTC)
        session.add(new_session(account_id, THING, None, [uuid.UUID(item_id)], now))
        verdict = Verdict(
            job="Boiling water",
            first_only="",
            second_only="",
            first_can_go=True,
            second_can_go=False,
        )
        pair = (uuid.UUID(item_id), uuid.UUID(second_id))
        verdicts = {pair: StoredVerdict(verdict, "0" * 64)}
        assert await store_verdicts(session, account_id, verdicts, now) == 1
        await append_message(
            session,
            account_id,
            uuid.uuid4(),
            "What do I own?",
            plain_answer("One thing."),
            now,
        )
        summary = "They asked what they own."
        assert await fold_into_summary(session, account_id, summary, None, [])
        await session.commit()


def photo_files(tmp_path: Path) -> list[Path]:
    """The files of the photos in the test's data directory."""
    return sorted(path for path in (tmp_path / "data" / "photos").rglob("*") if path.is_file())


async def test_a_new_account_gets_a_sign_in_whose_secret_the_database_holds_only_as_a_hash(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    name = new_name()
    before = now_ms()
    response = await api.post(
        "/api/accounts",
        json={"name": name, "password": TEST_PASSWORD, "signupPassword": TEST_SIGNUP_PASSWORD},
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"expiresAt"}
    secret = signed_in_secret(response)
    assert is_well_formed(secret)
    expected_expiry = before + SIGN_IN_DAYS * 24 * 3600 * 1000
    assert abs(body["expiresAt"] - expected_expiry) < 60_000
    [sign_in] = (await db_connection.execute(select(SignIn))).all()
    assert sign_in.secret_hash == hashlib.sha256(secret.encode()).digest()
    assert sign_in.signed_in_by == "password"
    [account] = (await db_connection.execute(select(Account))).all()
    assert (account.name, account.name_key) == (name, name)
    # Argon2id with today's parameters, the password itself nowhere
    assert account.password_hash.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert TEST_PASSWORD not in account.password_hash


async def test_a_name_is_the_instances_once_whatever_its_case(api: httpx.AsyncClient) -> None:
    await create_account(api, "Ana Lee")

    for name in ("Ana Lee", "ana lee", "ANA LEE"):
        response = await api.post(
            "/api/accounts",
            json={"name": name, "password": TEST_PASSWORD, "signupPassword": TEST_SIGNUP_PASSWORD},
        )
        assert response.status_code == 409, name
        assert response.json() == error("name_taken", "This name is taken.")

    assert (await sign_in(api, "ana LEE")).status_code == 201


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("name", "ab", "string_too_short"),
        ("name", "x" * 41, "string_too_long"),
        ("name", " Ana", "untrimmed_name"),
        ("name", "Ana ", "untrimmed_name"),
        ("name", "Ana\x00", "nul_character"),
        ("password", "x" * 11, "string_too_short"),
        ("password", "x" * 129, "string_too_long"),
    ],
)
async def test_a_name_or_a_password_out_of_bounds_is_refused(
    api: httpx.AsyncClient, field: str, value: str, code: str
) -> None:
    body = {"name": new_name(), "password": TEST_PASSWORD, "signupPassword": TEST_SIGNUP_PASSWORD}
    body[field] = value

    response = await api.post("/api/accounts", json=body)

    assert response.status_code == 400
    [problem] = response.json()["error"]["details"]
    assert (problem["field"], problem["code"]) == (f"body.{field}", code)


async def test_the_bounds_of_a_name_and_a_password_are_accepted(api: httpx.AsyncClient) -> None:
    for name, password in [("Ana", "x" * 12), ("x" * 40, "y" * 128), ("Мария", "пароль из слов")]:
        await create_account(api, name, password)

        assert (await sign_in(api, name, password)).status_code == 201


async def test_me_returns_the_name_and_what_opened_the_sign_in(api: httpx.AsyncClient) -> None:
    name = new_name()
    before = now_ms()
    secret = await create_account(api, name)
    await create_account(api)

    response = await api.get("/api/accounts/me", headers=bearer(secret))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"name", "createdAt", "itemCount", "signedInBy", "chatMode"}
    assert (body["name"], body["itemCount"], body["signedInBy"]) == (name, 0, "password")
    assert body["chatMode"] == "thorough"
    assert before <= body["createdAt"] <= now_ms()


async def test_the_password_signs_in_whatever_the_names_case(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    created = await create_account(api, "Ana Lee")
    assert (await put_item(api, created, new_id(), ITEM)).status_code == 201

    response = await sign_in(api, "ANA LEE")

    assert response.status_code == 201
    secret = signed_in_secret(response)
    assert set(response.json()) == {"expiresAt"}
    assert secret != created
    me = (await api.get("/api/accounts/me", headers=bearer(secret))).json()
    assert (me["name"], me["itemCount"], me["signedInBy"]) == ("Ana Lee", 1, "password")
    assert len((await db_connection.scalars(select(SignIn.id))).all()) == 2


async def test_an_unknown_name_and_a_wrong_password_get_the_same_401_after_the_same_work(
    api: httpx.AsyncClient, db_connection: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    await create_account(api, "Ana Lee")
    checked: list[str] = []
    verify = accounts_service.verify_password

    async def counting(password: str, password_hash: str) -> bool:
        checked.append(password_hash)
        return await verify(password, password_hash)

    monkeypatch.setattr(accounts_service, "verify_password", counting)

    unknown = await sign_in(api, "Bo Chen")
    wrong = await sign_in(api, "Ana Lee", "not the password")

    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json() == error("unauthorized", WRONG_NAME_OR_PASSWORD)
    # One Argon2id check each, against a hash of the same parameters
    assert len(checked) == 2
    assert checked[0] != checked[1]
    assert checked[0].split("$")[:4] == checked[1].split("$")[:4]
    assert len((await db_connection.scalars(select(SignIn.id))).all()) == 1


async def test_a_name_takes_no_password_for_a_while_after_five_wrong_ones(
    api: httpx.AsyncClient, clock: Clock
) -> None:
    await create_account(api, "Ana Lee")
    for _ in range(WRONG_GUESSES):
        assert (await sign_in(api, "Ana Lee", "not the password")).status_code == 401

    # Refused for a minute, the right password too, and whatever the name's case
    refused = await sign_in(api, "ana lee")
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "rate_limited"
    assert refused.headers["Retry-After"] == str(FIRST_WAIT_SECONDS)
    # Another name is not refused.
    assert (await sign_in(api, "Bo Chen", "not the password")).status_code == 401

    clock.now += FIRST_WAIT_SECONDS
    # One more wrong password refuses the name for twice as long.
    assert (await sign_in(api, "Ana Lee", "not the password")).status_code == 401
    refused = await sign_in(api, "Ana Lee")
    assert refused.status_code == 429
    assert refused.headers["Retry-After"] == str(2 * FIRST_WAIT_SECONDS)

    clock.now += 2 * FIRST_WAIT_SECONDS
    assert (await sign_in(api, "Ana Lee")).status_code == 201
    # A right password starts the count again.
    for _ in range(WRONG_GUESSES - 1):
        assert (await sign_in(api, "Ana Lee", "not the password")).status_code == 401
    assert (await sign_in(api, "Ana Lee")).status_code == 201


async def test_guesses_sent_at_once_cannot_pass_the_limit_together(
    api: httpx.AsyncClient, app: FastAPI, clock: Clock
) -> None:
    await create_account(api, "Ana Lee")
    # Every guess is checked, so that the name's limit alone refuses.
    app.state.sign_in_checks = SignInChecks(WRONG_GUESSES * 2)
    statuses: list[int] = []

    async def guess(number: int) -> None:
        statuses.append((await sign_in(api, "Ana Lee", f"guess number {number}")).status_code)

    async with anyio.create_task_group() as group:
        for number in range(WRONG_GUESSES * 2):
            group.start_soon(guess, number)

    assert sorted(statuses) == [401] * WRONG_GUESSES + [429] * WRONG_GUESSES


async def test_sign_ins_beyond_the_checks_at_once_get_429_and_count_as_no_guess(
    api: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await create_account(api, "Ana Lee")
    release = threading.Event()
    verify = passwords._verify

    def held(password: str, password_hash: str) -> bool:
        release.wait(10)
        return verify(password, password_hash)

    monkeypatch.setattr(passwords, "_verify", held)
    statuses: list[int] = []

    async def guess(number: int) -> None:
        statuses.append((await sign_in(api, "Bo Chen", f"guess number {number}")).status_code)

    try:
        async with anyio.create_task_group() as group:
            for number in range(SIGN_IN_CHECKS):
                group.start_soon(guess, number)
            with anyio.fail_after(5):
                while api_checking(api) < SIGN_IN_CHECKS:
                    await anyio.sleep(0.01)

            # The checks at once are full: the right password and the wrong ones are refused
            # before the name's count.
            for _ in range(WRONG_GUESSES + 1):
                refused = await sign_in(api, "Ana Lee", "not the password")
                assert refused.status_code == 429
                assert refused.json()["error"]["code"] == "rate_limited"
                assert refused.headers["Retry-After"] == str(SIGN_IN_RETRY_SECONDS)
            assert (await sign_in(api, "Ana Lee")).status_code == 429
            release.set()
    finally:
        release.set()

    assert statuses == [401] * SIGN_IN_CHECKS
    # None of the refused tries counted against the name.
    for _ in range(WRONG_GUESSES - 1):
        assert (await sign_in(api, "Ana Lee", "not the password")).status_code == 401
    assert (await sign_in(api, "Ana Lee")).status_code == 201
    assert api_checking(api) == 0


def api_checking(api: httpx.AsyncClient) -> int:
    """The sign-ins that the app of `api` is checking."""
    transport = api._transport
    assert isinstance(transport, httpx.ASGITransport)
    return transport.app.state.sign_in_checks._checking  # type: ignore[attr-defined]


async def test_wrong_confirmations_count_against_the_names_limit(
    api: httpx.AsyncClient, clock: Clock
) -> None:
    secret = await create_account(api, "Ana Lee")
    for _ in range(WRONG_GUESSES):
        response = await change_password(api, secret, "not the password")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "invalid_password"

    assert (await change_password(api, secret, TEST_PASSWORD)).status_code == 429
    assert (await delete_account(api, secret)).status_code == 429
    assert (await sign_in(api, "Ana Lee")).status_code == 429
    clock.now += FIRST_WAIT_SECONDS
    assert (await sign_in(api, "Ana Lee")).status_code == 201


async def test_a_hash_with_older_parameters_is_replaced_at_the_sign_in(
    api: httpx.AsyncClient, db_connection: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    await create_account(api, "Ana Lee")
    monkeypatch.setattr("app.auth.passwords.ITERATIONS", 1)
    older = await hash_password(TEST_PASSWORD)
    monkeypatch.undo()
    await db_connection.execute(update(Account).values(password_hash=older))

    assert (await sign_in(api, "Ana Lee")).status_code == 201

    stored = await db_connection.scalar(select(Account.password_hash))
    assert stored is not None
    assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert (await sign_in(api, "Ana Lee")).status_code == 201


async def test_the_new_hash_of_a_sign_in_keeps_a_password_changed_meanwhile(
    api: httpx.AsyncClient, db_connection: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    await create_account(api, "Ana Lee")
    monkeypatch.setattr("app.auth.passwords.ITERATIONS", 1)
    older = await hash_password(TEST_PASSWORD)
    monkeypatch.undo()
    await db_connection.execute(update(Account).values(password_hash=older))
    changed = await hash_password(NEW_PASSWORD)
    rehash = accounts_service.hash_password

    async def changing_meanwhile(password: str) -> str:
        # A new password from another device, while the sign-in hashes the old one again.
        await db_connection.execute(update(Account).values(password_hash=changed))
        return await rehash(password)

    monkeypatch.setattr(accounts_service, "hash_password", changing_meanwhile)

    assert (await sign_in(api, "Ana Lee")).status_code == 201

    assert await db_connection.scalar(select(Account.password_hash)) == changed
    assert (await sign_in(api, "Ana Lee", NEW_PASSWORD)).status_code == 201


async def test_a_new_password_needs_the_current_one_and_ends_every_other_sign_in(
    api: httpx.AsyncClient,
) -> None:
    here = await create_account(api, "Ana Lee")
    there = signed_in_secret(await sign_in(api, "Ana Lee"))
    stranger = await create_account(api)

    for password, message in [
        (None, "Send the current password."),
        ("not the password", "The password is wrong."),
    ]:
        response = await change_password(api, here, password)
        assert response.status_code == 403
        assert response.json() == error("invalid_password", message)
    assert await is_signed_in(api, there)

    response = await change_password(api, here, TEST_PASSWORD)

    assert response.status_code == 204
    # This device's cookie stays as it is.
    assert "set-cookie" not in response.headers
    assert "clear-site-data" not in response.headers
    assert await is_signed_in(api, here)
    assert not await is_signed_in(api, there)
    assert await is_signed_in(api, stranger)
    assert (await sign_in(api, "Ana Lee")).status_code == 401
    assert (await sign_in(api, "Ana Lee", NEW_PASSWORD)).status_code == 201


async def test_a_new_password_out_of_bounds_is_refused(api: httpx.AsyncClient) -> None:
    secret = await create_account(api)

    for new_password in ("x" * 11, "x" * 129):
        response = await change_password(api, secret, TEST_PASSWORD, new_password)
        assert response.status_code == 400
        [problem] = response.json()["error"]["details"]
        assert problem["field"] == "body.newPassword"


async def test_a_passkeys_sign_in_confirms_with_the_password_too(api: httpx.AsyncClient) -> None:
    created = await create_account(api, "Ana Lee")
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    signed_in = signed_in_secret(await sign_in_with(api, authenticator))

    assert (await change_password(api, signed_in, None)).status_code == 403
    assert (await change_password(api, signed_in, TEST_PASSWORD)).status_code == 204
    assert not await is_signed_in(api, created)
    assert await is_signed_in(api, signed_in)


async def test_signing_out_ends_this_sign_in_or_every_one(api: httpx.AsyncClient) -> None:
    first = await create_account(api, "Ana Lee")
    second = signed_in_secret(await sign_in(api, "Ana Lee"))
    third = signed_in_secret(await sign_in(api, "Ana Lee"))
    stranger = await create_account(api)

    response = await api.delete("/api/sign-ins/current", headers=bearer(first))

    assert response.status_code == 204
    assert not await is_signed_in(api, first)
    assert await is_signed_in(api, second)

    response = await api.delete("/api/sign-ins", headers=bearer(second))

    assert response.status_code == 204
    assert not await is_signed_in(api, second)
    assert not await is_signed_in(api, third)
    assert await is_signed_in(api, stranger)
    # The password stays.
    assert (await sign_in(api, "Ana Lee")).status_code == 201


def cookie_attributes(response: httpx.Response) -> dict[str, object]:
    """The attributes of the response's sign-in cookie that a browser matches it by or keeps it
    under, all but its value and its age."""
    morsel = sign_in_cookie(response)
    return {name: morsel[name] for name in ("path", "domain", "secure", "httponly", "samesite")}


def assert_opens_a_sign_in(response: httpx.Response, *, secure: bool) -> str:
    """Check that the response sets the sign-in's cookie, with its secret in no body and no other
    header, and return the secret."""
    assert response.status_code == 201, response.text
    secret = signed_in_secret(response)
    assert is_well_formed(secret)
    assert set(response.json()) == {"expiresAt"}
    assert secret not in response.text
    others = [value for name, value in response.headers.multi_items() if name != "set-cookie"]
    assert all(secret not in value for value in others)
    morsel = sign_in_cookie(response)
    assert cookie_attributes(response) == {
        "path": "/api",
        "domain": "",
        "secure": True if secure else "",
        "httponly": True,
        "samesite": "lax",
    }
    # Until the sign-in expires
    assert morsel["max-age"] == str(SIGN_IN_DAYS * 24 * 3600)
    assert abs(response.json()["expiresAt"] - now_ms() - SIGN_IN_DAYS * 24 * 3600 * 1000) < 60_000
    return secret


def assert_ends_the_cookie(response: httpx.Response, opened: httpx.Response) -> None:
    """Check that the response expires the cookie that `opened` set, under the same name and
    attributes, and has the browser clear its cache."""
    assert response.status_code == 204, response.text
    morsel = sign_in_cookie(response)
    assert (morsel.value, morsel["max-age"]) == ("", "0")
    assert cookie_attributes(response) == cookie_attributes(opened)
    assert response.headers["clear-site-data"] == '"cache"'


async def test_each_sign_in_sets_its_secret_in_a_cookie_that_no_script_reads(
    api: httpx.AsyncClient,
) -> None:
    created = await api.post(
        "/api/accounts",
        json={"name": "Ana Lee", "password": TEST_PASSWORD, "signupPassword": TEST_SIGNUP_PASSWORD},
    )
    by_password = await sign_in(api, "Ana Lee")
    added, authenticator = await add_passkey(api, signed_in_secret(created))
    assert added.status_code == 201
    by_passkey = await sign_in_with(api, authenticator)

    secrets = [
        assert_opens_a_sign_in(response, secure=False)
        for response in (created, by_password, by_passkey)
    ]

    assert len(set(secrets)) == 3
    for secret in secrets:
        assert await is_signed_in(api, secret)


async def test_a_request_signs_in_by_the_cookie_alone(api: httpx.AsyncClient) -> None:
    secret = await create_account(api, "Ana Lee")

    response = await api.get("/api/accounts/me", headers=cookie(secret))

    assert response.status_code == 200
    assert response.json()["name"] == "Ana Lee"
    for value, message in [
        ("", MISSING_SIGN_IN),
        ("not-a-secret", INVALID_SIGN_IN),
        (new_token(), INVALID_SIGN_IN),
    ]:
        response = await api.get("/api/accounts/me", headers=cookie(value))
        assert response.status_code == 401, value
        assert response.json() == error("unauthorized", message), value


async def test_the_bearer_wins_over_the_cookie(api: httpx.AsyncClient) -> None:
    ana, bo = await create_account(api, "Ana Lee"), await create_account(api, "Bo Chen")

    response = await api.get("/api/accounts/me", headers=bearer(ana) | cookie(bo))

    assert response.json()["name"] == "Ana Lee"
    # A Bearer that opens nothing gets 401, whatever the cookie.
    response = await api.get("/api/accounts/me", headers=bearer(new_token()) | cookie(bo))
    assert response.json() == error("unauthorized", INVALID_SIGN_IN)


async def test_a_browser_keeps_the_cookie_for_the_api_until_it_signs_out(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    """Through a client that keeps cookies as a browser does, with no Bearer."""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test", headers=CLIENT_HEADERS
    ) as browser:
        created = await browser.post(
            "/api/accounts",
            json={
                "name": new_name(),
                "password": TEST_PASSWORD,
                "signupPassword": TEST_SIGNUP_PASSWORD,
            },
        )
        assert created.status_code == 201
        assert (await browser.get("/api/accounts/me")).status_code == 200

        assert (await browser.delete("/api/sign-ins/current")).status_code == 204

        assert list(browser.cookies.jar) == []
        response = await browser.get("/api/accounts/me")
        assert response.json() == error("unauthorized", MISSING_SIGN_IN)


async def end_by(api: httpx.AsyncClient, route: str, secret: str) -> httpx.Response:
    """End the sign-in of `secret` by `route`, as a browser sends it, with the cookie alone."""
    if route == "DELETE /api/accounts/me":
        body: dict[str, str] | None = {"password": TEST_PASSWORD}
    else:
        body = None
    method, path = route.split(" ")
    return await api.request(method, path, json=body, headers=cookie(secret))


@pytest.mark.parametrize(
    "route", ["DELETE /api/sign-ins/current", "DELETE /api/sign-ins", "DELETE /api/accounts/me"]
)
async def test_signing_out_and_deleting_expire_the_cookie_and_clear_the_cache(
    api: httpx.AsyncClient, route: str
) -> None:
    opened = await api.post(
        "/api/accounts",
        json={"name": "Ana Lee", "password": TEST_PASSWORD, "signupPassword": TEST_SIGNUP_PASSWORD},
    )
    secret = signed_in_secret(opened)
    there = signed_in_secret(await sign_in(api, "Ana Lee"))

    response = await end_by(api, route, secret)

    assert_ends_the_cookie(response, opened)
    assert not await is_signed_in(api, secret)
    assert await is_signed_in(api, there) is (route == "DELETE /api/sign-ins/current")


class TestOverHttps:
    """An instance that people open over HTTPS, whose cookie the browser sends over HTTPS alone."""

    @pytest.fixture
    def app_settings(self, make_settings: Callable[..., Settings]) -> Settings:
        return make_settings(base_url="https://loot.example.com")

    async def test_the_cookie_is_secure_from_its_sign_in_to_its_end(
        self, app: FastAPI, api: httpx.AsyncClient
    ) -> None:
        opened = await api.post(
            "/api/accounts",
            json={
                "name": "Ana Lee",
                "password": TEST_PASSWORD,
                "signupPassword": TEST_SIGNUP_PASSWORD,
            },
        )
        secret = assert_opens_a_sign_in(opened, secure=True)
        assert_opens_a_sign_in(await sign_in(api, "Ana Lee"), secure=True)

        assert_ends_the_cookie(await end_by(api, "DELETE /api/sign-ins/current", secret), opened)

    async def test_a_browser_sends_the_cookie_over_https_alone(
        self, app: FastAPI, api: httpx.AsyncClient
    ) -> None:
        signed_in = {}
        for scheme in ("http", "https"):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url=f"{scheme}://test",
                headers=CLIENT_HEADERS,
            ) as browser:
                created = await browser.post(
                    "/api/accounts",
                    json={
                        "name": new_name(),
                        "password": TEST_PASSWORD,
                        "signupPassword": TEST_SIGNUP_PASSWORD,
                    },
                )
                assert created.status_code == 201
                signed_in[scheme] = (await browser.get("/api/accounts/me")).status_code

        assert signed_in == {"http": 401, "https": 200}


async def test_deleting_the_account_needs_the_current_password(api: httpx.AsyncClient) -> None:
    secret = await create_account(api)

    for password in (None, "not the password"):
        response = await delete_account(api, secret, password)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "invalid_password"
        # The device stays signed in, its cookie and its cache with it.
        assert "set-cookie" not in response.headers
        assert "clear-site-data" not in response.headers
    assert await is_signed_in(api, secret)


async def test_deleting_the_account_removes_its_records_and_files_and_rejects_its_token(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    await fill_account(api, db_connection, token)
    await fill_account(api, db_connection, other_token)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    assert len(photo_files(tmp_path)) == 2

    response = await delete_account(api, token)

    assert response.status_code == 204
    assert response.content == b""
    # Every table with an account's rows, so that a table added later cannot be left out
    columns = [Account.id] + [table.c.account_id for table in account_tables()]
    for column in columns:
        assert set(await db_connection.scalars(select(column))) == {other_id}, column
    # The request's background task deleted the photos that it queued.
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]
    assert not (tmp_path / "data" / "photos" / str(account_id)).exists()
    assert (await db_connection.scalars(select(PhotoDeletion))).all() == []
    # The sign-ins stop working at once, and so do the name and the password.
    response = await api.get("/api/accounts/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json() == error("unauthorized", INVALID_SIGN_IN)
    response = await api.get("/api/accounts/me", headers=bearer(other_token))
    assert response.json()["itemCount"] == 2


async def test_deleting_the_account_from_a_passkeys_sign_in_frees_its_name(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    created = await create_account(api, "Ana Lee")
    other_secret = await create_account(api)
    added, authenticator = await add_passkey(api, created)
    assert added.status_code == 201
    secret = signed_in_secret(await sign_in_with(api, authenticator))
    await fill_account(api, db_connection, secret)
    await fill_account(api, db_connection, other_secret)
    other_id = await account_id_of(db_connection, other_secret)

    response = await delete_account(api, secret)

    assert response.status_code == 204
    columns = [Account.id] + [table.c.account_id for table in account_tables()]
    for column in columns:
        assert set(await db_connection.scalars(select(column))) == {other_id}, column
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]
    assert not await is_signed_in(api, created)
    assert (await sign_in(api, "Ana Lee")).status_code == 401
    assert (await sign_in_with(api, authenticator)).status_code == 401
    # The name is free again.
    await create_account(api, "Ana Lee")


async def test_deleting_an_account_without_photos_is_no_error(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await delete_account(api, token)

    assert response.status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401


def account_tables() -> list[Table]:
    """The tables that hold an account's rows, but the queue of photo deletions, whose rows outlive
    their account until its photos are gone."""
    return [
        table
        for table in Base.metadata.sorted_tables
        if "account_id" in table.c and table is not PhotoDeletion.__table__
    ]


async def account_rows(db_connection: AsyncConnection, account_id: uuid.UUID) -> dict[str, int]:
    """How many rows each table with an account's rows holds of `account_id`."""
    counts = {}
    for table in account_tables():
        rows = await db_connection.scalars(
            select(table.c.account_id).where(table.c.account_id == account_id)
        )
        counts[table.name] = len(rows.all())
    return counts


async def test_a_failed_photo_removal_leaves_the_photos_queued_for_the_next_run(
    api: httpx.AsyncClient,
    app: FastAPI,
    db_connection: AsyncConnection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    await fill_account(api, db_connection, token)
    await fill_account(api, db_connection, other_token)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    files = [path for path in photo_files(tmp_path) if path.parent.name == str(account_id)]
    assert len(files) == 1
    others = await account_rows(db_connection, other_id)
    assert 0 not in others.values()

    def fail(path: str | os.PathLike[str], *args: object, **kwargs: object) -> None:
        raise OSError(errno.EACCES, os.strerror(errno.EACCES), str(path))

    monkeypatch.setattr(shutil, "rmtree", fail)
    with caplog.at_level(logging.WARNING, logger="app.catalog.photo_deletions"):
        response = await delete_account(api, token)
    monkeypatch.undo()

    # The deletion stands, and its photos wait in the queue.
    assert response.status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    assert await db_connection.scalar(select(Account.id).where(Account.id == account_id)) is None
    assert set((await account_rows(db_connection, account_id)).values()) == {0}
    assert [path for path in photo_files(tmp_path) if path.parent == files[0].parent] == files
    rows = await db_connection.execute(select(PhotoDeletion.account_id, PhotoDeletion.photo_file))
    assert rows.all() == [(account_id, None)]
    # The log names the error's type, and neither the path nor the account ID.
    assert '"errors": ["PermissionError"]' in caplog.text
    assert str(account_id) not in caplog.text

    # The periodic job's next run
    await delete_queued_photos(partial(db_session, db_connection), app.state.photos)

    assert not (tmp_path / "data" / "photos" / str(account_id)).exists()
    assert (await db_connection.scalars(select(PhotoDeletion))).all() == []
    assert await account_rows(db_connection, other_id) == others
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]


async def test_recognize_accepts_a_sign_in(api: httpx.AsyncClient) -> None:
    token = await create_account(api)
    with respx.mock:
        answer_with_an_item()
        response = await recognize(api, token)

    assert response.status_code == 200
    assert len(response.json()["items"]) == 1


async def test_no_transaction_is_open_while_a_route_waits_for_a_model(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    token = await create_account(api)
    # A session gives its connection back to the pool as its transaction ends, so a connection
    # that is out of the pool of the app's engine is an open transaction of the app.
    open_during_call: list[bool] = []

    def answer_with(body: dict[str, object]) -> Callable[[httpx.Request], httpx.Response]:
        def answer(request: httpx.Request) -> httpx.Response:
            open_during_call.append(app.state.engine.pool.checkedout() > 0)
            return httpx.Response(200, json=body)

        return answer

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(
            side_effect=answer_with(completion(model_output(ITEM_OUTPUT)))
        )
        response = await recognize(api, token)

    assert response.status_code == 200
    assert open_during_call == [False]


@pytest.mark.parametrize("case", REJECTED_AUTHORIZATION)
async def test_every_protected_route_rejects_a_request_without_a_valid_sign_in(
    api: httpx.AsyncClient, make_settings: Callable[..., Settings], case: str
) -> None:
    build_authorization, message = REJECTED_AUTHORIZATION[case]
    authorization = build_authorization()
    headers = {} if authorization is None else {"Authorization": authorization}
    # Collected from the app, so that a new route cannot skip authentication unnoticed.
    routes = sorted(api_operations(create_app(make_settings())) - PUBLIC_ROUTES)
    assert ("POST", "/api/recognize") in routes

    for method, path in routes:
        with respx.mock:
            response = await api.request(method, path, headers=headers)

        assert response.status_code == 401, f"{method} {path}"
        assert response.json() == error("unauthorized", message), f"{method} {path}"
        assert response.headers["www-authenticate"] == "Bearer", f"{method} {path}"


def test_contract_shows_which_routes_need_a_sign_in(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings())
    paths = app.openapi()["paths"]

    for method, path in api_operations(app):
        operation = paths[path][method.lower()]
        if (method, path) in PUBLIC_ROUTES:
            assert "security" not in operation, f"{method} {path}"
        else:
            assert operation["security"] == [{"SignIn": []}, {"SignInCookie": []}], (
                f"{method} {path}"
            )
            assert "401" in operation["responses"], f"{method} {path}"


def test_every_route_is_in_the_contract(make_settings: Callable[..., Settings]) -> None:
    """A route outside the contract would skip the checks of this module."""
    app = create_app(make_settings())
    documented = {path for _method, path in api_operations(app)}
    paths = {route.path for route in app.routes if isinstance(route, Route)}

    assert paths - documented - FASTAPI_DOCS == set()


async def test_every_route_but_health_and_those_loaded_by_url_checks_the_client_header_first(
    api: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    operations = api_operations(create_app(make_settings()))
    assert operations >= LOADED_BY_URL
    routes = sorted(operations - {HEALTH} - LOADED_BY_URL)
    assert ("POST", "/api/accounts") in routes

    for method, path in routes:
        response = await send_without_client_header(api, method, path)

        assert response.status_code == 403, f"{method} {path}"
        assert response.json()["error"]["code"] == "forbidden", f"{method} {path}"
    # Those loaded by URL check the sign-in alone.
    for method, path in sorted(LOADED_BY_URL):
        response = await send_without_client_header(api, method, path)

        assert response.status_code == 401, f"{method} {path}"
        assert response.json() == error("unauthorized", MISSING_SIGN_IN), f"{method} {path}"


async def test_the_routes_loaded_by_url_answer_the_cookie_without_the_client_header(
    api: httpx.AsyncClient,
) -> None:
    token = await create_account(api)
    item_id = new_id()
    assert (await put_item(api, token, item_id, ITEM)).status_code == 201
    photo = io.BytesIO()
    Image.new("RGB", (4, 4), "teal").save(photo, "JPEG")
    files = {"image": ("photo", photo.getvalue(), "image/jpeg")}
    put = await api.put(f"/api/items/{item_id}/photo", files=files, headers=bearer(token))
    assert put.status_code == 200

    for method, path in sorted(LOADED_BY_URL):
        assert method == "GET"
        response = await load_by_url(api, path.format(id=item_id), token)
        assert response.status_code == 200, path
    # Another GET still needs the header, with the same cookie.
    response = await load_by_url(api, f"/api/items/{item_id}", token)
    assert response.status_code == 403


async def test_a_malformed_secret_is_rejected_without_a_query(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    statements: list[str] = []

    def record(**event_args: object) -> None:
        statements.append(str(event_args["statement"]))

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", record, named=True)
    try:
        malformed = await api.get("/api/accounts/me", headers=bearer("not-a-secret"))
        statements_for_malformed = list(statements)
        unknown = await api.get("/api/accounts/me", headers=bearer(new_token()))
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", record)

    assert malformed.status_code == unknown.status_code == 401
    assert statements_for_malformed == []
    # The unknown secret shows that the listener sees the lookup.
    assert any("FROM sign_ins" in statement for statement in statements)


async def test_logs_hold_no_secret_no_password_and_no_account_id(
    api: httpx.AsyncClient, db_connection: AsyncConnection, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO), respx.mock:
        answer_with_an_item()
        token = await create_account(api, "Ana Lee")
        await api.get("/api/accounts/me", headers=bearer(token))
        await recognize(api, token)
        await api.get("/api/accounts/me", headers=bearer(f"{token}0"))
        await api.get("/api/accounts/me", headers=bearer(new_token()))
        signed_in = signed_in_secret(await sign_in(api, "Ana Lee"))
        await sign_in(api, "Ana Lee", "a wrong password")
        await change_password(api, signed_in, TEST_PASSWORD)

    # The new password ended the creation's sign-in.
    account_id = await account_id_of(db_connection, signed_in)
    assert len([record for record in caplog.records if record.name == "app.main"]) == 8
    # Not even redacted.
    assert redact_tokens(caplog.text) == caplog.text
    assert REDACTED_TOKEN not in caplog.text
    for password in (TEST_PASSWORD, TEST_SIGNUP_PASSWORD, NEW_PASSWORD, "a wrong password"):
        assert password not in caplog.text
    assert "Ana Lee" not in caplog.text
    assert str(account_id) not in caplog.text
    assert account_id.hex not in caplog.text


@pytest.fixture
def uvicorn_logging() -> Iterator[None]:
    """uvicorn's logging, as uvicorn sets it up before it calls the app factory."""
    logging.config.dictConfig(uvicorn.config.LOGGING_CONFIG)
    yield
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.setLevel(logging.NOTSET)
        logger.propagate = True


@pytest.mark.usefixtures("uvicorn_logging")
def test_log_filter_redacts_tokens_in_the_output_of_the_app_and_uvicorn(
    make_settings: Callable[..., Settings],
) -> None:
    create_app(make_settings())
    [app_handler] = logging.getLogger("app").handlers
    # By their names in uvicorn's config, because pytest adds its own handlers to loggers
    # that do not propagate, as uvicorn's do not.
    handlers = [
        app_handler,
        logging.getHandlerByName("default"),
        logging.getHandlerByName("access"),
    ]
    assert all(isinstance(handler, logging.StreamHandler) for handler in handlers)
    output = io.StringIO()
    streams = [handler.setStream(output) for handler in handlers]
    token = new_token()
    try:
        # uvicorn's request line, as its HTTP protocols log it, with a token in the query.
        logging.getLogger("uvicorn.access").info(
            '%s - "%s %s HTTP/%s" %d',
            "127.0.0.1:50000",
            "GET",
            f"/api/health?t={token}",
            "1.1",
            200,
        )
        # An argument that is not a string.
        logging.getLogger("uvicorn.error").warning("Invalid request: %s", ValueError(token))
        try:
            raise ValueError(token)
        except ValueError:
            logging.getLogger("uvicorn.error").exception("Exception in ASGI application")
        logging.getLogger("app.main").info("request %s", json.dumps({"path": f"/api/{token}"}))
    finally:
        for handler, stream in zip(handlers, streams, strict=True):
            handler.setStream(stream)

    text = output.getvalue()
    assert token not in text
    assert text.count(REDACTED_TOKEN) == 4
    # The access formatter still got its arguments. uvicorn may colour the request line.
    assert f"GET /api/health?t={REDACTED_TOKEN} HTTP/1.1" in text


async def test_the_command_lists_the_names_with_their_creation_dates(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_on(monkeypatch, accounts_service, make_settings(), db_engine, [], "")
    assert await accounts_service.main() == 0
    assert capsys.readouterr() == ("", "The instance has no accounts.\n")
    names = ["Ana Lee", "bo-1"]
    for name in names:
        await create_account(api, name)

    assert await accounts_service.main() == 0

    today = datetime.now(UTC).date().isoformat()
    assert capsys.readouterr().out.splitlines() == [f"{today}  {name}" for name in names]
