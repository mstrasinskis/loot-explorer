import os
import shutil
import urllib.request
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime
from http.cookiejar import Cookie, CookieJar, DefaultCookiePolicy
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from app.auth.cookie import SIGN_IN_COOKIE
from app.auth.dependencies import current_account
from app.config import BACKEND_DIR, Settings
from app.db import create_engine
from app.dependencies import usage_recorder
from app.errors import ErrorCode
from app.main import create_app
from app.models import Account
from app.schemas import Usage
from app.usage.service import UsageKind
from evals.authenticator import FakeAuthenticator
from tests.helpers import (
    CLIENT_HEADERS,
    EMBEDDINGS_URL,
    LOCAL_URL,
    embed_each_text,
    signed_in_secret,
)
from tests.transactions import transactions

# A dummy. Tests never call the real provider.
TEST_API_KEY = "test-openrouter-key"
# The sign-up password of the tests' settings, which create_account() sends
TEST_SIGNUP_PASSWORD = "test-signup-password"


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep variables exported in the developer's shell out of the tests: the settings, and
    LangSmith's own variables, with which LangChain would trace every run on its own."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    for name in list(os.environ):
        if name.startswith(("LANGSMITH_", "LANGCHAIN_")):
            monkeypatch.delenv(name)


@pytest.fixture
def make_settings(tmp_path: Path) -> Callable[..., Settings]:
    """Build settings for a test, with a data directory of the test's own. They never read
    `backend/.env`."""

    def build(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "openrouter_api_key": TEST_API_KEY,
            # Sign-up stays open to every account that a test creates (ADR-0033).
            "signup_password": TEST_SIGNUP_PASSWORD,
            "data_dir": tmp_path / "data",
            **overrides,
        }
        return Settings(_env_file=None, **values)

    return build


async def record_no_usage(kind: UsageKind, usage: Usage, error_code: ErrorCode | None) -> None:
    pass


def without_accounts(app: FastAPI) -> FastAPI:
    """Let requests in without a sign-in, and record no usage, so that tests of the routes that
    store nothing else need no database. tests/test_accounts.py tests the authentication itself,
    and tests/test_usage.py the usage records."""
    app.dependency_overrides[current_account] = lambda: Account(
        id=uuid.UUID(int=1),
        name="test",
        name_key="test",
        created_at=datetime(2026, 9, 23, tzinfo=UTC),
    )
    app.dependency_overrides[usage_recorder] = lambda: record_no_usage
    return app


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    """A client for the routes that store nothing but usage. It sends no sign-in, records no
    usage and needs no database."""
    with TestClient(
        without_accounts(create_app(make_settings())), base_url=LOCAL_URL
    ) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    # The session scope lets the fixture that migrates the database once be async.
    return "asyncio"


def alembic_config(connection: Connection) -> Config:
    """Alembic's configuration, with a connection that env.py uses instead of Settings."""
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
async def migrated_database(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A database file, migrated once, from empty to the latest, which each test copies."""
    settings = Settings(_env_file=None, data_dir=tmp_path_factory.mktemp("migrated"))
    engine = create_engine(settings)
    async with engine.connect() as connection:
        await connection.run_sync(lambda sync: command.upgrade(alembic_config(sync), "head"))
        # Into the one file, which is all that a test copies
        await connection.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")
    await engine.dispose()
    return settings.database_file


@pytest.fixture
async def db_engine(
    migrated_database: Path, make_settings: Callable[..., Settings]
) -> AsyncIterator[AsyncEngine]:
    """An engine on the test's database: a copy of the migrated one in the test's data directory,
    where the app of `app` opens it too."""
    settings = make_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(migrated_database, settings.database_file)
    engine = create_engine(settings)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_connection(db_engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """A connection for the test's own statements, each committed as it runs, so that the test
    holds no lock while the app writes."""
    async with db_engine.connect() as connection:
        yield await connection.execution_options(isolation_level="AUTOCOMMIT")


def db_session(db_connection: AsyncConnection) -> AsyncSession:
    """A session on the test's database, as the app's sessions are, on a connection of its own.
    The database has one write lock: a test commits what it wrote before the app writes."""
    return AsyncSession(db_connection.engine, expire_on_commit=False)


@pytest.fixture
def outbound() -> Iterator[respx.MockRouter]:
    """The outbound HTTP of a test, mocked: a test adds the routes it needs, such as Open-Meteo's,
    and any request that no route answers fails."""
    with respx.MockRouter(assert_all_called=False) as router:
        yield router


@pytest.fixture
def embeddings_route(outbound: respx.MockRouter) -> respx.Route:
    """OpenRouter's embeddings, mocked for the app of `api`, which embeds each item it saves.

    The route answers with `embed_each_text()`, so the saves record no usage, and a test can
    mock other answers. Any other request that the test does not mock fails.
    """
    return outbound.post(EMBEDDINGS_URL, name="embeddings").mock(side_effect=embed_each_text)


@pytest.fixture
def app_settings(make_settings: Callable[..., Settings]) -> Settings:
    """The settings of `app`. A module overrides this fixture to run the app on other settings,
    as tests/test_signup_password.py does."""
    return make_settings()


@pytest.fixture
def app(app_settings: Settings, db_engine: AsyncEngine) -> FastAPI:
    """The app on the test's database, which its own engine opens in the data directory of its
    settings. A test adds its overrides before its first request."""
    return create_app(app_settings)


class KeepNoCookies(DefaultCookiePolicy):
    def set_ok(self, cookie: Cookie, request: urllib.request.Request) -> bool:
        return False


@pytest.fixture
async def api(app: FastAPI, embeddings_route: respx.Route) -> AsyncIterator[httpx.AsyncClient]:
    """A client for `app`. It sends the client header, but no sign-in, and keeps no cookie, so a
    request carries only the sign-in that the test gives it, as a Bearer or a Cookie header.

    The app runs on the tests' event loop, beside the test's own engine, so this is httpx over
    ASGI rather than Starlette's TestClient. The ASGI transport returns a response only after the
    app's background tasks, so a test sees what they wrote.

    The test fails if the app called out while one of its transactions was open.
    """

    async def watch(request: httpx.Request) -> None:
        transactions.check(f"{request.method} {request.url.host}{request.url.path}")

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=LOCAL_URL,
            headers=CLIENT_HEADERS,
            cookies=CookieJar(KeepNoCookies()),
        ) as client,
    ):
        transactions.engine, transactions.open = app.state.engine, []
        app.state.http_client.event_hooks["request"].append(watch)
        try:
            yield client
        finally:
            transactions.engine = None
    assert transactions.open == []


def new_name() -> str:
    """A name that no other account of the test has."""
    return f"person-{uuid.uuid4().hex[:12]}"


async def create_account(
    api: httpx.AsyncClient,
    name: str | None = None,
    authenticator: FakeAuthenticator | None = None,
) -> str:
    """Create an account through the API, as the start screen does, with a new name unless the
    test gives one and its first passkey in `authenticator`, or in a new one, and return the
    secret of the sign-in that its creation opened."""
    options = await api.post(
        "/api/accounts/options",
        json={"name": name or new_name(), "signupPassword": TEST_SIGNUP_PASSWORD},
    )
    assert options.status_code == 200, options.text
    authenticator = authenticator or FakeAuthenticator()
    registration = authenticator.register(options.json()["creation"])
    response = await api.post(
        "/api/accounts", json={"label": "This Mac", "registration": registration}
    )
    assert response.status_code == 201, response.text
    return signed_in_secret(response)


def bearer(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def cookie(secret: str) -> dict[str, str]:
    """The sign-in's cookie, as a browser sends it."""
    return {"Cookie": f"{SIGN_IN_COOKIE}={secret}"}
