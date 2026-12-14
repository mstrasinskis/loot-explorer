"""Accounts and authentication: creating an account with its first passkey (ADR-0043), the
sign-in's cookie, signing out, deleting an account, the sign-in check and the client header on
every route, and keeping the secrets out of the logs (ADR-0034)."""

import errno
import hashlib
import io
import json
import logging
import logging.config
import os
import shutil
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
import uvicorn.config
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import Table, event, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from starlette.routing import Route

from app.assistant.history import append_message, fold_into_summary
from app.auth import accounts as accounts_service
from app.auth import delete_account as delete_command
from app.auth.one_time_codes import set_recovery_code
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
from app.catalog.photo_sweep import sweep_photos
from app.config import Settings
from app.db import Base
from app.decluttering.judgment import Verdict
from app.decluttering.verdicts import StoredVerdict, store_verdicts
from app.main import create_app
from app.models import Account, Passkey, SignIn
from tests.assistant import plain_answer
from tests.commands import run_on
from tests.conftest import (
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
    LOCAL_URL,
    OPENROUTER_URL,
    PNG_BYTES,
    completion,
    load_by_url,
    model_output,
    sign_in_cookie,
    signed_in_secret,
)
from tests.items import ITEM, function, new_id, note, put_item
from tests.passkeys import (
    FakeAuthenticator,
    add_passkey,
    confirmed,
    sign_in_with,
    sign_in_with_code,
)
from tests.test_photos import FAILED_DELETION, deletion_logs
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
# The routes that need no sign-in: the health check, creating an account with its first passkey,
# the sign-in with a passkey, which names the account itself, and the sign-in with a one-time
# code, which makes a passkey of the device (ADR-0043)
PUBLIC_ROUTES = {
    HEALTH,
    ("POST", "/api/accounts/options"),
    ("POST", "/api/accounts"),
    ("POST", "/api/sign-ins/options"),
    ("POST", "/api/sign-ins"),
    ("POST", "/api/sign-ins/code/options"),
    ("POST", "/api/sign-ins/code"),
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


async def account_options(api: httpx.AsyncClient, name: str, **fields: object) -> httpx.Response:
    """The options of the passkey that creates the catalog of `name`, as the start screen asks."""
    body = {"name": name, "signupPassword": TEST_SIGNUP_PASSWORD, **fields}
    return await api.post("/api/accounts/options", json=body)


async def create(
    api: httpx.AsyncClient,
    asked: httpx.Response,
    authenticator: FakeAuthenticator | None = None,
    label: str = "This Mac",
) -> httpx.Response:
    """The creation with the passkey that the options of `asked` make."""
    assert asked.status_code == 200, asked.text
    registration = (authenticator or FakeAuthenticator()).register(asked.json()["creation"])
    return await api.post("/api/accounts", json={"label": label, "registration": registration})


async def delete_account(
    api: httpx.AsyncClient, secret: str, confirm_with: FakeAuthenticator | None
) -> httpx.Response:
    """Delete the account as Settings does, confirmed by the passkey, or by none for None."""
    body = await confirmed(api, secret, confirm_with)
    return await api.request("DELETE", "/api/accounts/me", json=body, headers=bearer(secret))


async def is_signed_in(api: httpx.AsyncClient, secret: str) -> bool:
    response = await api.get("/api/accounts/me", headers=bearer(secret))
    assert response.status_code in (200, 401), response.text
    return response.status_code == 200


async def fill_account(
    api: httpx.AsyncClient, db_connection: AsyncConnection, token: str, passkey: FakeAuthenticator
) -> None:
    """Give the account of the sign-in `token` a row in every table that holds an account's rows:
    an item with its note and its function, a photo, a note about the person, a usage record, a
    second item with the verdict of the pair, a Before you buy session, an exchange of the
    assistant chat with the summary of the conversation, a second passkey beside `passkey`, a
    second sign-in, the challenge of a registration not finished and a one-time code."""
    item_id, second_id = sorted([new_id(), new_id()])
    added, authenticator = await add_passkey(api, token, passkey)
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
        await set_recovery_code(session, account_id, now)


def photo_files(tmp_path: Path) -> list[Path]:
    """The files of the photos in the test's data directory."""
    return sorted(path for path in (tmp_path / "data" / "photos").rglob("*") if path.is_file())


async def test_a_new_account_gets_its_first_passkey_and_a_sign_in_whose_secret_is_a_hash(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    name, authenticator = new_name(), FakeAuthenticator()
    before = now_ms()
    asked = await account_options(api, name)

    assert asked.status_code == 200, asked.text
    assert set(asked.json()) == {"creation"}
    creation = asked.json()["creation"]
    assert creation["rp"]["id"] == "localhost"
    assert (creation["user"]["name"], creation["user"]["displayName"]) == (name, name)
    assert creation["authenticatorSelection"]["residentKey"] == "required"
    assert creation["authenticatorSelection"]["userVerification"] == "required"
    assert creation["excludeCredentials"] == []
    # The options create nothing.
    assert (await db_connection.scalars(select(Account.id))).all() == []

    response = await create(api, asked, authenticator, label="Kitchen Mac")

    assert response.status_code == 201, response.text
    body = response.json()
    assert set(body) == {"expiresAt"}
    secret = signed_in_secret(response)
    assert is_well_formed(secret)
    expected_expiry = before + SIGN_IN_DAYS * 24 * 3600 * 1000
    assert abs(body["expiresAt"] - expected_expiry) < 60_000
    [sign_in] = (await db_connection.execute(select(SignIn))).all()
    assert sign_in.secret_hash == hashlib.sha256(secret.encode()).digest()
    [account] = (await db_connection.execute(select(Account))).all()
    assert (account.name, account.name_key) == (name, name)
    # The options' user handle is the account's ID.
    assert authenticator.user_handle == account.id.bytes
    [passkey] = (await db_connection.execute(select(Passkey))).all()
    assert (passkey.account_id, passkey.label) == (account.id, "Kitchen Mac")
    assert passkey.credential_id == authenticator.credential_id
    assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_name_is_the_instances_once_whatever_its_case(api: httpx.AsyncClient) -> None:
    await create_account(api, "Ana Lee")

    for name in ("Ana Lee", "ana lee", "ANA LEE"):
        response = await account_options(api, name)
        assert response.status_code == 409, name
        assert response.json() == error("name_taken", "This name is taken.")


async def test_a_name_taken_after_the_options_is_refused_and_its_passkey_left_unused(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    first, second = await account_options(api, "Ana Lee"), await account_options(api, "ANA LEE")
    late = FakeAuthenticator()
    assert (await create(api, first)).status_code == 201

    response = await create(api, second, late)

    assert response.status_code == 409
    assert response.json() == error("name_taken", "This name is taken.")
    assert len((await db_connection.scalars(select(Account.id))).all()) == 1
    assert len((await db_connection.scalars(select(Passkey.id))).all()) == 1
    assert (await sign_in_with(api, late)).status_code == 401


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("ab", "string_too_short"),
        ("x" * 41, "string_too_long"),
        (" Ana", "untrimmed_name"),
        ("Ana ", "untrimmed_name"),
        ("Ana\x00", "nul_character"),
    ],
)
async def test_a_name_out_of_bounds_is_refused(
    api: httpx.AsyncClient, value: str, code: str
) -> None:
    response = await account_options(api, value)

    assert response.status_code == 400
    [problem] = response.json()["error"]["details"]
    assert (problem["field"], problem["code"]) == ("body.name", code)


async def test_the_bounds_of_a_name_are_accepted(api: httpx.AsyncClient) -> None:
    for name in ("Ana", "x" * 40, "Мария"):
        authenticator = FakeAuthenticator()
        secret = await create_account(api, name, authenticator)

        assert (await api.get("/api/accounts/me", headers=bearer(secret))).json()["name"] == name
        assert (await sign_in_with(api, authenticator)).status_code == 201


async def test_a_creation_challenge_serves_once_and_only_its_own_ceremony(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    passkey = FakeAuthenticator()
    secret = await create_account(api, authenticator=passkey)
    asked = await account_options(api, new_name())
    settings_options = (await api.post("/api/passkeys/options", headers=bearer(secret))).json()

    # A challenge of Settings creates no catalog, and a creation's adds no passkey in Settings.
    by_settings = await create(api, httpx.Response(200, json=settings_options))
    by_creation = await api.post(
        "/api/passkeys",
        headers=bearer(secret),
        json={
            **await confirmed(api, secret, passkey),
            "label": "Phone",
            "registration": FakeAuthenticator().register(asked.json()["creation"]),
        },
    )
    assert (by_settings.status_code, by_creation.status_code) == (400, 400)

    registration = FakeAuthenticator().register(asked.json()["creation"])
    body = {"label": "Mac", "registration": registration}
    assert (await api.post("/api/accounts", json=body)).status_code == 201
    assert (await api.post("/api/accounts", json=body)).status_code == 400
    assert len((await db_connection.scalars(select(Account.id))).all()) == 2


async def test_a_creation_refuses_what_does_not_verify(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    for refused in (
        FakeAuthenticator(origin="https://evil.example"),
        FakeAuthenticator(rp_id="evil.example"),
        FakeAuthenticator(user_verified=False),
    ):
        response = await create(api, await account_options(api, new_name()), refused)
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "invalid_request"
    for label, code in [("", "blank_label"), ("x" * 41, "string_too_long")]:
        response = await create(api, await account_options(api, new_name()), label=label)
        assert response.status_code == 400
        [problem] = response.json()["error"]["details"]
        assert (problem["field"], problem["code"]) == ("body.label", code)

    assert (await db_connection.scalars(select(Account.id))).all() == []


async def test_me_returns_the_name_the_count_and_the_chat_mode(api: httpx.AsyncClient) -> None:
    name = new_name()
    before = now_ms()
    secret = await create_account(api, name)
    await create_account(api)

    response = await api.get("/api/accounts/me", headers=bearer(secret))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"name", "createdAt", "itemCount", "chatMode"}
    assert (body["name"], body["itemCount"], body["chatMode"]) == (name, 0, "thorough")
    assert before <= body["createdAt"] <= now_ms()


async def test_signing_out_ends_this_sign_in_or_every_one(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    first = await create_account(api, "Ana Lee", passkey)
    second = signed_in_secret(await sign_in_with(api, passkey))
    third = signed_in_secret(await sign_in_with(api, passkey))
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
    # The passkey stays.
    assert (await sign_in_with(api, passkey)).status_code == 201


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
    passkey, code = FakeAuthenticator(), FakeAuthenticator()
    created = await create(api, await account_options(api, "Ana Lee"), passkey)
    by_passkey = await sign_in_with(api, passkey)
    given = await api.post(
        "/api/one-time-codes",
        json=await confirmed(api, signed_in_secret(created), passkey),
        headers=bearer(signed_in_secret(created)),
    )
    by_code, _ = await sign_in_with_code(api, "Ana Lee", given.json()["code"], code)

    secrets = [
        assert_opens_a_sign_in(response, secure=False)
        for response in (created, by_passkey, by_code)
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
        transport=httpx.ASGITransport(app=app), base_url=LOCAL_URL, headers=CLIENT_HEADERS
    ) as browser:
        created = await create(browser, await account_options(browser, new_name()))
        assert created.status_code == 201
        assert (await browser.get("/api/accounts/me")).status_code == 200

        assert (await browser.delete("/api/sign-ins/current")).status_code == 204

        assert list(browser.cookies.jar) == []
        response = await browser.get("/api/accounts/me")
        assert response.json() == error("unauthorized", MISSING_SIGN_IN)


async def end_by(
    api: httpx.AsyncClient, route: str, secret: str, passkey: FakeAuthenticator
) -> httpx.Response:
    """End the sign-in of `secret` by `route`, as a browser sends it, with the cookie alone, and
    the passkey's confirmation for the deletion."""
    body = await confirmed(api, secret, passkey) if route == "DELETE /api/accounts/me" else None
    method, path = route.split(" ")
    return await api.request(method, path, json=body, headers=cookie(secret))


@pytest.mark.parametrize(
    "route", ["DELETE /api/sign-ins/current", "DELETE /api/sign-ins", "DELETE /api/accounts/me"]
)
async def test_signing_out_and_deleting_expire_the_cookie_and_clear_the_cache(
    api: httpx.AsyncClient, route: str
) -> None:
    passkey = FakeAuthenticator()
    opened = await create(api, await account_options(api, "Ana Lee"), passkey)
    secret = signed_in_secret(opened)
    there = signed_in_secret(await sign_in_with(api, passkey))

    response = await end_by(api, route, secret, passkey)

    assert_ends_the_cookie(response, opened)
    assert not await is_signed_in(api, secret)
    assert await is_signed_in(api, there) is (route == "DELETE /api/sign-ins/current")


class TestOverHttps:
    """An instance that people open over HTTPS, whose cookie the browser sends over HTTPS alone."""

    @pytest.fixture
    def app_settings(self, make_settings: Callable[..., Settings]) -> Settings:
        return make_settings(base_url="https://loot.example.com")

    def passkey(self) -> FakeAuthenticator:
        return FakeAuthenticator(rp_id="loot.example.com", origin="https://loot.example.com")

    async def test_the_cookie_is_secure_from_its_sign_in_to_its_end(
        self, app: FastAPI, api: httpx.AsyncClient
    ) -> None:
        passkey = self.passkey()
        opened = await create(api, await account_options(api, "Ana Lee"), passkey)
        secret = assert_opens_a_sign_in(opened, secure=True)
        assert_opens_a_sign_in(await sign_in_with(api, passkey), secure=True)

        ended = await end_by(api, "DELETE /api/sign-ins/current", secret, passkey)
        assert_ends_the_cookie(ended, opened)

    async def test_a_browser_sends_the_cookie_over_https_alone(
        self, app: FastAPI, api: httpx.AsyncClient
    ) -> None:
        signed_in = {}
        for scheme in ("http", "https"):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url=f"{scheme}://loot.example.com",
                headers=CLIENT_HEADERS,
            ) as browser:
                asked = await account_options(browser, new_name())
                created = await create(browser, asked, self.passkey())
                assert created.status_code == 201
                signed_in[scheme] = (await browser.get("/api/accounts/me")).status_code

        assert signed_in == {"http": 401, "https": 200}


async def test_deleting_the_account_needs_the_confirmation_of_a_passkey_of_the_account(
    api: httpx.AsyncClient,
) -> None:
    stranger = FakeAuthenticator()
    secret = await create_account(api)
    await create_account(api, authenticator=stranger)

    for confirming in (None, stranger):
        response = await delete_account(api, secret, confirming)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "unconfirmed"
        # The device stays signed in, its cookie and its cache with it.
        assert "set-cookie" not in response.headers
        assert "clear-site-data" not in response.headers
    assert await is_signed_in(api, secret)


async def test_deleting_the_account_removes_its_records_and_files_and_rejects_its_token(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    passkey, others = FakeAuthenticator(), FakeAuthenticator()
    token = await create_account(api, authenticator=passkey)
    other_token = await create_account(api, authenticator=others)
    await fill_account(api, db_connection, token, passkey)
    await fill_account(api, db_connection, other_token, others)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    assert len(photo_files(tmp_path)) == 2

    response = await delete_account(api, token, passkey)

    assert response.status_code == 204
    assert response.content == b""
    # Every table with an account's rows, so that a table added later cannot be left out
    columns = [Account.id] + [table.c.account_id for table in account_tables()]
    for column in columns:
        assert set(await db_connection.scalars(select(column))) == {other_id}, column
    # The request deleted the account's folder after its commit.
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]
    assert not (tmp_path / "data" / "photos" / str(account_id)).exists()
    # The sign-ins stop working at once, and so do the passkeys.
    response = await api.get("/api/accounts/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json() == error("unauthorized", INVALID_SIGN_IN)
    response = await api.get("/api/accounts/me", headers=bearer(other_token))
    assert response.json()["itemCount"] == 2
    assert (await sign_in_with(api, passkey)).status_code == 401


async def test_deleting_the_account_from_another_sign_in_frees_its_name(
    api: httpx.AsyncClient,
) -> None:
    passkey = FakeAuthenticator()
    created = await create_account(api, "Ana Lee", passkey)
    secret = signed_in_secret(await sign_in_with(api, passkey))

    response = await delete_account(api, secret, passkey)

    assert response.status_code == 204
    assert not await is_signed_in(api, created)
    # The name is free again.
    await create_account(api, "Ana Lee")


async def test_deleting_an_account_without_photos_is_no_error(api: httpx.AsyncClient) -> None:
    passkey = FakeAuthenticator()
    token = await create_account(api, authenticator=passkey)

    response = await delete_account(api, token, passkey)

    assert response.status_code == 204
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401


def account_tables() -> list[Table]:
    """The tables that hold an account's rows."""
    return [table for table in Base.metadata.sorted_tables if "account_id" in table.c]


async def account_rows(db_connection: AsyncConnection, account_id: uuid.UUID) -> dict[str, int]:
    """How many rows each table with an account's rows holds of `account_id`."""
    counts = {}
    for table in account_tables():
        rows = await db_connection.scalars(
            select(table.c.account_id).where(table.c.account_id == account_id)
        )
        counts[table.name] = len(rows.all())
    return counts


async def test_a_failed_removal_of_the_photos_leaves_them_for_the_sweep_and_logs_no_path(
    api: httpx.AsyncClient,
    app_settings: Settings,
    db_connection: AsyncConnection,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    passkey, others = FakeAuthenticator(), FakeAuthenticator()
    token = await create_account(api, authenticator=passkey)
    other_token = await create_account(api, authenticator=others)
    await fill_account(api, db_connection, token, passkey)
    await fill_account(api, db_connection, other_token, others)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    files = [path for path in photo_files(tmp_path) if path.parent.name == str(account_id)]
    assert len(files) == 1
    others = await account_rows(db_connection, other_id)
    assert 0 not in others.values()

    def fail(path: str | os.PathLike[str], *args: object, **kwargs: object) -> None:
        raise OSError(errno.EACCES, os.strerror(errno.EACCES), str(path))

    monkeypatch.setattr(shutil, "rmtree", fail)
    response = await delete_account(api, token, passkey)
    monkeypatch.undo()

    # The deletion stands, and its photos wait on the disk.
    assert response.status_code == 204
    assert response.headers["clear-site-data"] == '"cache"'
    assert (await api.get("/api/accounts/me", headers=bearer(token))).status_code == 401
    assert await db_connection.scalar(select(Account.id).where(Account.id == account_id)) is None
    assert set((await account_rows(db_connection, account_id)).values()) == {0}
    assert [path for path in photo_files(tmp_path) if path.parent == files[0].parent] == files
    # The log names the error's type, and neither the path nor the account ID.
    assert deletion_logs(caplog) == [FAILED_DELETION]

    # The sweep of the next start
    await sweep_photos(partial(db_session, db_connection), app_settings.photo_dir)

    assert not (tmp_path / "data" / "photos" / str(account_id)).exists()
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


async def test_logs_hold_no_secret_no_code_and_no_account_id(
    api: httpx.AsyncClient, db_connection: AsyncConnection, caplog: pytest.LogCaptureFixture
) -> None:
    passkey = FakeAuthenticator()
    with caplog.at_level(logging.INFO), respx.mock:
        answer_with_an_item()
        token = await create_account(api, "Ana Lee", passkey)
        await api.get("/api/accounts/me", headers=bearer(token))
        await recognize(api, token)
        await api.get("/api/accounts/me", headers=bearer(f"{token}0"))
        await api.get("/api/accounts/me", headers=bearer(new_token()))
        signed_in = signed_in_secret(await sign_in_with(api, passkey))
        given = await api.post(
            "/api/one-time-codes",
            json=await confirmed(api, signed_in, passkey),
            headers=bearer(signed_in),
        )
        code = given.json()["code"]
        await sign_in_with_code(api, "Ana Lee", code)

    account_id = await account_id_of(db_connection, signed_in)
    assert len([record for record in caplog.records if record.name == "app.main"]) == 12
    # Not even redacted.
    assert redact_tokens(caplog.text) == caplog.text
    assert REDACTED_TOKEN not in caplog.text
    for secret in (TEST_SIGNUP_PASSWORD, code, code.replace("-", "")):
        assert secret not in caplog.text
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
    found = [app_handler, logging.getHandlerByName("default"), logging.getHandlerByName("access")]
    handlers = [handler for handler in found if isinstance(handler, logging.StreamHandler)]
    assert len(handlers) == len(found)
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


async def test_the_delete_command_deletes_the_account_once_its_name_is_typed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    name, passkey, others = "Ana Lee", FakeAuthenticator(), FakeAuthenticator()
    token = await create_account(api, name, authenticator=passkey)
    other_token = await create_account(api, authenticator=others)
    await fill_account(api, db_connection, token, passkey)
    await fill_account(api, db_connection, other_token, others)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    # The name is found whatever its case, and typed again as the instance shows it.
    run_on(monkeypatch, delete_command, make_settings(), db_engine, ["ana lee"], f"{name}\n")

    assert await delete_command.main() == 0

    out = capsys.readouterr().out
    assert out.startswith(f"{name} holds 2 things. Deleting it takes them")
    assert out.endswith(f"Deleted {name}.\n")
    columns = [Account.id] + [table.c.account_id for table in account_tables()]
    for column in columns:
        assert set(await db_connection.scalars(select(column))) == {other_id}, column
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]
    assert not (tmp_path / "data" / "photos" / str(account_id)).exists()
    response = await api.get("/api/accounts/me", headers=bearer(token))
    assert response.status_code == 401
    assert (await api.get("/api/accounts/me", headers=bearer(other_token))).status_code == 200


@pytest.mark.parametrize("typed", ["", "ana lee", "Ana"])
async def test_the_delete_command_deletes_nothing_unless_the_name_is_typed_as_shown(
    typed: str,
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    token = await create_account(api, "Ana Lee")
    run_on(monkeypatch, delete_command, make_settings(), db_engine, ["Ana Lee"], f"{typed}\n")

    assert await delete_command.main() == 1

    captured = capsys.readouterr()
    assert captured.out.startswith("Ana Lee holds 0 things.")
    assert captured.err == "The name was not typed, so nothing was deleted.\n"
    assert await is_signed_in(api, token)


async def test_the_delete_command_refuses_an_unknown_name(
    api: httpx.AsyncClient,
    db_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    await create_account(api)
    run_on(monkeypatch, delete_command, make_settings(), db_engine, [new_name()], "")

    assert await delete_command.main() == 1

    assert capsys.readouterr() == ("", "No account has this name.\n")
