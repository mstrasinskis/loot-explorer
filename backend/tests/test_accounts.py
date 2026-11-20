"""Accounts and authentication: creating and deleting an account, the token check on every
route, and keeping tokens out of the logs."""

import errno
import hashlib
import io
import json
import logging
import logging.config
import os
import shutil
import time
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
from fastapi.security import HTTPAuthorizationCredentials
from PIL import Image
from sqlalchemy import Table, event, select
from sqlalchemy.ext.asyncio import AsyncConnection
from starlette.routing import Route

from app.assistant.history import append_message
from app.auth.accounts import Credential
from app.auth.dependencies import account_key
from app.auth.keys import unwrap_key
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
from app.crypto import SealError, place, seal, unseal
from app.db import Base
from app.decluttering.schemas import Assessment, Target
from app.decluttering.sessions import create_session
from app.decluttering.trials import start_trial
from app.errors import ApiError
from app.main import create_app
from app.models import (
    Account,
    PhotoDeletion,
)
from tests.assistant import plain_answer
from tests.conftest import bearer, create_account, db_session
from tests.helpers import (
    ITEM_OUTPUT,
    OPENROUTER_URL,
    PNG_BYTES,
    completion,
    model_output,
    privacy_answer,
    privacy_check,
)
from tests.items import ITEM, function, new_id, note, put_item
from tests.passkeys import (
    FakeAuthenticator,
    add_passkey,
    confirmation_by,
    create_with_passkey,
    sign_in_with,
)
from tests.vectors import keyed_account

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
# The routes that need no token: the health check, creating an account, with a token or with a
# passkey, and the sign-in by a passkey, which names the account itself (ADR-0030)
PUBLIC_ROUTES = {
    HEALTH,
    ("POST", "/api/accounts"),
    ("POST", "/api/accounts/with-passkey/options"),
    ("POST", "/api/accounts/with-passkey"),
    ("POST", "/api/sign-ins/options"),
    ("POST", "/api/sign-ins"),
}
MISSING_TOKEN = "Send the account token in an Authorization: Bearer header."
INVALID_TOKEN = "The account token is not valid."

# Authorization headers that must get 401, or None for no header, with the message that each
# gets. The tokens are made at run time.
REJECTED_AUTHORIZATION: dict[str, tuple[Callable[[], str | None], str]] = {
    "missing": (lambda: None, MISSING_TOKEN),
    "other_scheme": (lambda: f"Token {new_token()}", MISSING_TOKEN),
    "empty": (lambda: "Bearer", MISSING_TOKEN),
    "malformed": (lambda: "Bearer not-a-token", INVALID_TOKEN),
    "uppercase": (lambda: "Bearer loot_" + "A" * 32, INVALID_TOKEN),
    "too_long": (lambda: f"Bearer {new_token()}0", INVALID_TOKEN),
    "unknown": (lambda: f"Bearer {new_token()}", INVALID_TOKEN),
}


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def error(code: str, message: str) -> dict[str, object]:
    return {
        "error": {"code": code, "message": message, "details": None, "categories": None},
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
    privacy_check()
    body = completion(model_output(ITEM_OUTPUT))
    return respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(200, json=body))


async def recognize(api: httpx.AsyncClient, token: str) -> httpx.Response:
    return await api.post(
        "/api/recognize", files={"image": ("photo", PNG_BYTES, "image/png")}, headers=bearer(token)
    )


async def account_id_of(db_connection: AsyncConnection, token: str) -> uuid.UUID:
    """The ID of the account that `token` belongs to."""
    account_id = await db_connection.scalar(
        select(Account.id).where(Account.token_hash == hash_token(token))
    )
    assert account_id is not None
    return account_id


async def fill_account(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    token: str,
    *,
    confirmed_by: FakeAuthenticator | None = None,
) -> None:
    """Give the account of `token`, or of a sign-in's secret, whose passkey `confirmed_by` is, a
    row in every table that holds an account's rows: an item with its note and its function, a photo, a note about the person, a
    usage record, a decluttering session on the item, a trial, a Before you buy session, an
    exchange of the assistant chat, a passkey, a sign-in and the challenges of a registration not
    finished."""
    item_id = new_id()
    authenticator = FakeAuthenticator()
    confirmation = None if confirmed_by is None else await confirmation_by(api, token, confirmed_by)
    added, _ = await add_passkey(api, token, authenticator, confirmation=confirmation)
    assert added.status_code == 201, added.text
    assert (await sign_in_with(api, authenticator)).status_code == 201
    assert (await api.post("/api/passkeys/options", headers=bearer(token))).status_code == 200
    with_function = ITEM | {"functions": [function("boils water", "user")]}
    assert (await put_item(api, token, item_id, with_function)).status_code == 201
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
    # A decluttering session without its turns, and a trial it started, through the services
    async with db_session(db_connection) as session:
        account = await keyed_account(db_connection, token)
        account_id = account.id
        now = datetime.now(UTC)
        assessment = Assessment(
            verdict="none", why="Nothing covers it.", covered=[], uncovered=[], doubt=None
        )
        target = Target(item_id=uuid.UUID(item_id), replacements=[], assessment=assessment)
        stored = await create_session(session, account.key, account_id, target, now)
        await start_trial(
            session, account.key, account_id, uuid.UUID(item_id), 7, "", now, stored.id
        )
        session.add(new_session(account.key, account_id, THING, None, [uuid.UUID(item_id)], now))
        await append_message(
            session,
            account.key,
            account_id,
            uuid.uuid4(),
            "What do I own?",
            plain_answer("One thing."),
            now,
        )
        await session.commit()


def photo_files(tmp_path: Path) -> list[Path]:
    """The files of the photos in the test's data directory."""
    return sorted(path for path in (tmp_path / "data" / "photos").rglob("*") if path.is_file())


async def test_new_account_gets_a_token_that_the_database_holds_only_as_a_hash(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    before = now_ms()
    response = await api.post("/api/accounts")
    after = now_ms()

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"token", "createdAt"}
    assert is_well_formed(body["token"])
    assert before <= body["createdAt"] <= after
    [stored] = (await db_connection.scalars(select(Account.token_hash))).all()
    assert stored == hashlib.sha256(body["token"].encode()).digest()


async def test_new_account_gets_a_key_that_only_its_token_unwraps(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    async with db_session(db_connection) as session:
        account = (await session.scalars(select(Account))).one()

    key = await account_key(
        HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), Credential(account, None)
    )

    where = place("items", "payload", uuid.UUID(int=1))
    sealed = seal(key, b"a kettle", where)
    assert unseal(unwrap_key(token, account.id, account.wrapped_key), sealed, where) == b"a kettle"
    with pytest.raises(SealError):
        unwrap_key(new_token(), account.id, account.wrapped_key)


async def test_a_key_that_does_not_unwrap_is_refused_as_an_invalid_token(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    token = await create_account(api)
    async with db_session(db_connection) as session:
        account = (await session.scalars(select(Account))).one()
    changed = bytearray(account.wrapped_key)
    changed[-1] ^= 1
    account.wrapped_key = bytes(changed)

    with pytest.raises(ApiError) as raised:
        await account_key(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials=token),
            Credential(account, None),
        )

    assert raised.value.code == "unauthorized"


async def test_open_sign_up_ignores_a_sign_up_password(api: httpx.AsyncClient) -> None:
    # A server without SIGNUP_PASSWORD, as on the author's machine. tests/test_signup_password.py
    # has one.
    response = await api.post("/api/accounts", json={"signupPassword": "any-signup-password"})

    assert response.status_code == 201
    assert is_well_formed(response.json()["token"])


async def test_me_returns_the_account_that_the_token_belongs_to(api: httpx.AsyncClient) -> None:
    created = (await api.post("/api/accounts")).json()
    await create_account(api)

    response = await api.get("/api/accounts/me", headers=bearer(created["token"]))

    assert response.status_code == 200
    assert response.json() == {
        "createdAt": created["createdAt"],
        "itemCount": 0,
        "signedInBy": "token",
        "hasToken": True,
    }


async def test_deleting_the_account_removes_its_records_and_files_and_rejects_its_token(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    token, other_token = await create_account(api), await create_account(api)
    await fill_account(api, db_connection, token)
    await fill_account(api, db_connection, other_token)
    account_id = await account_id_of(db_connection, token)
    other_id = await account_id_of(db_connection, other_token)
    assert len(photo_files(tmp_path)) == 2

    response = await api.delete("/api/accounts/me", headers=bearer(token))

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
    # The token stops working at once.
    response = await api.get("/api/accounts/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json() == error("unauthorized", INVALID_TOKEN)
    response = await api.get("/api/accounts/me", headers=bearer(other_token))
    assert response.json()["itemCount"] == 1


async def test_deleting_a_catalog_created_with_a_passkey_removes_its_rows(
    api: httpx.AsyncClient, db_connection: AsyncConnection, tmp_path: Path
) -> None:
    created, authenticator = await create_with_passkey(api)
    secret = created.json()["secret"]
    other_token = await create_account(api)
    await fill_account(api, db_connection, secret, confirmed_by=authenticator)
    await fill_account(api, db_connection, other_token)
    other_id = await account_id_of(db_connection, other_token)
    assert len(photo_files(tmp_path)) == 2

    # From a sign-in, with a confirmation by a passkey of the catalog
    confirmation = await confirmation_by(api, secret, authenticator)
    response = await api.request(
        "DELETE", "/api/accounts/me", json={"confirmation": confirmation}, headers=bearer(secret)
    )

    assert response.status_code == 204
    columns = [Account.id] + [table.c.account_id for table in account_tables()]
    for column in columns:
        assert set(await db_connection.scalars(select(column))) == {other_id}, column
    assert [path.parent.name for path in photo_files(tmp_path)] == [str(other_id)]
    assert (await api.get("/api/accounts/me", headers=bearer(secret))).status_code == 401


async def test_deleting_an_account_without_photos_is_no_error(api: httpx.AsyncClient) -> None:
    token = await create_account(api)

    response = await api.delete("/api/accounts/me", headers=bearer(token))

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
        response = await api.delete("/api/accounts/me", headers=bearer(token))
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


async def test_recognize_accepts_an_account_token(api: httpx.AsyncClient) -> None:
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
        privacy_check().mock(side_effect=answer_with(privacy_answer()))
        respx.post(OPENROUTER_URL).mock(
            side_effect=answer_with(completion(model_output(ITEM_OUTPUT)))
        )
        response = await recognize(api, token)

    assert response.status_code == 200
    # The privacy check, then the recognition
    assert open_during_call == [False, False]


@pytest.mark.parametrize("case", REJECTED_AUTHORIZATION)
async def test_every_protected_route_rejects_a_request_without_a_valid_token(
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


def test_contract_shows_which_routes_need_a_token(make_settings: Callable[..., Settings]) -> None:
    app = create_app(make_settings())
    paths = app.openapi()["paths"]

    for method, path in api_operations(app):
        operation = paths[path][method.lower()]
        if (method, path) in PUBLIC_ROUTES:
            assert "security" not in operation, f"{method} {path}"
        else:
            assert operation["security"] == [{"AccountToken": []}], f"{method} {path}"
            assert "401" in operation["responses"], f"{method} {path}"


def test_every_route_is_in_the_contract(make_settings: Callable[..., Settings]) -> None:
    """A route outside the contract would skip the checks of this module."""
    app = create_app(make_settings())
    documented = {path for _method, path in api_operations(app)}
    paths = {route.path for route in app.routes if isinstance(route, Route)}

    assert paths - documented - FASTAPI_DOCS == set()


async def test_every_route_but_health_checks_the_client_header_before_the_token(
    api: httpx.AsyncClient, make_settings: Callable[..., Settings]
) -> None:
    routes = sorted(api_operations(create_app(make_settings())) - {HEALTH})
    assert ("POST", "/api/accounts") in routes

    for method, path in routes:
        response = await send_without_client_header(api, method, path)

        assert response.status_code == 403, f"{method} {path}"
        assert response.json()["error"]["code"] == "forbidden", f"{method} {path}"


async def test_malformed_token_is_rejected_without_a_query(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    statements: list[str] = []

    def record(**event_args: object) -> None:
        statements.append(str(event_args["statement"]))

    event.listen(app.state.engine.sync_engine, "before_cursor_execute", record, named=True)
    try:
        malformed = await api.get("/api/accounts/me", headers=bearer("not-a-token"))
        statements_for_malformed = list(statements)
        unknown = await api.get("/api/accounts/me", headers=bearer(new_token()))
    finally:
        event.remove(app.state.engine.sync_engine, "before_cursor_execute", record)

    assert malformed.status_code == unknown.status_code == 401
    assert statements_for_malformed == []
    # The unknown token shows that the listener sees the lookup.
    assert any("FROM accounts" in statement for statement in statements)


async def test_logs_hold_no_token_and_no_account_id(
    api: httpx.AsyncClient, db_connection: AsyncConnection, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO), respx.mock:
        answer_with_an_item()
        token = await create_account(api)
        await api.get("/api/accounts/me", headers=bearer(token))
        await recognize(api, token)
        await api.get("/api/accounts/me", headers=bearer(f"{token}0"))
        await api.get("/api/accounts/me", headers=bearer(new_token()))

    account_id = await account_id_of(db_connection, token)
    assert len([record for record in caplog.records if record.name == "app.main"]) == 5
    # Not even redacted.
    assert redact_tokens(caplog.text) == caplog.text
    assert REDACTED_TOKEN not in caplog.text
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
