import os
import re
import secrets
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx
import pytest
import respx
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import URL, Connection, delete
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession
from testcontainers.community.postgres import PostgresContainer

from app.auth.dependencies import account_key, current_account
from app.config import BACKEND_DIR, Settings
from app.crypto import Key
from app.db import create_engine, get_sessionmaker
from app.dependencies import usage_recorder
from app.errors import ErrorCode
from app.main import create_app
from app.models import Account, KnowledgeChunk
from app.schemas import Usage
from app.usage.service import UsageKind
from tests.helpers import CLIENT_HEADERS, EMBEDDINGS_URL, embed_each_text

# Dummies. Tests never call the real provider, and only the database fixtures below
# connect to a database.
TEST_API_KEY = "test-openrouter-key"
TEST_POSTGRES_PASSWORD = "test-postgres-password"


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
    """Build settings for a test. They never read `backend/.env`."""

    def build(**overrides: object) -> Settings:
        values: dict[str, object] = {
            "openrouter_api_key": TEST_API_KEY,
            "postgres_password": TEST_POSTGRES_PASSWORD,
            "photo_dir": tmp_path / "photos",
            # A job would reach the database of DATABASE_URL, not the test's.
            "periodic_jobs": False,
            **overrides,
        }
        return Settings(_env_file=None, **values)

    return build


async def record_no_usage(kind: UsageKind, usage: Usage, error_code: ErrorCode | None) -> None:
    pass


def without_accounts(app: FastAPI) -> FastAPI:
    """Let requests in without a token, with a key of zeros, and record no usage, so that tests
    of the routes that store nothing else need no database. tests/test_accounts.py tests the
    authentication itself, and tests/test_usage.py the usage records."""
    app.dependency_overrides[current_account] = lambda: Account(
        id=uuid.UUID(int=1), token_hash=bytes(32), created_at=datetime(2026, 9, 23, tzinfo=UTC)
    )
    app.dependency_overrides[account_key] = lambda: Key(bytes(32))
    app.dependency_overrides[usage_recorder] = lambda: record_no_usage
    return app


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    """A client for the routes that store nothing but usage. It sends no token, records no
    usage and needs no database."""
    with TestClient(without_accounts(create_app(make_settings()))) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    # The session scope lets the database fixtures live for the whole run on one event loop,
    # which asyncpg's connections need.
    return "asyncio"


def compose_image() -> str:
    """The image in compose.yaml, so that tests and development use the same database."""
    compose = (BACKEND_DIR / "compose.yaml").read_text(encoding="utf-8")
    match = re.search(r"^\s+image:\s*(\S+)\s*$", compose, re.MULTILINE)
    assert match is not None, "compose.yaml names no image"
    return match.group(1)


def alembic_config(connection: Connection) -> Config:
    """Alembic's configuration, with a connection that env.py uses instead of Settings."""
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def postgres() -> Iterator[dict[str, str]]:
    """Settings for a throwaway Postgres, which starts when the first test needs it."""
    # A new password for each run, because Docker publishes the container's port.
    password = secrets.token_hex(16)
    container = PostgresContainer(
        compose_image(),
        username="loot_explorer",
        password=password,
        dbname="loot_explorer",
        driver=None,
    )
    with container:
        url = URL.create(
            "postgresql+asyncpg",
            username="loot_explorer",
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            database="loot_explorer",
        )
        yield {"database_url": url.render_as_string(), "postgres_password": password}


@pytest.fixture(scope="session")
async def db_engine(postgres: dict[str, str]) -> AsyncIterator[AsyncEngine]:
    """An engine for the test database, which is migrated once, from empty to the latest."""
    engine = create_engine(Settings(_env_file=None, **postgres))
    async with engine.begin() as connection:
        await connection.run_sync(lambda sync: command.upgrade(alembic_config(sync), "head"))
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_connection(db_engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    """A connection in a transaction, which is rolled back after the test."""
    async with db_engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest.fixture
async def knowledge_engine(db_engine: AsyncEngine) -> AsyncIterator[AsyncEngine]:
    """The test database's engine, for the knowledge-base store. The store commits on
    connections of its own, which a test's rollback cannot undo, so this empties
    knowledge_chunks after the test."""
    yield db_engine
    async with db_engine.begin() as connection:
        await connection.execute(delete(KnowledgeChunk))


def joined_session(db_connection: AsyncConnection) -> AsyncSession:
    """A session in the test's transaction. Its commits become savepoints, and the test's
    rollback undoes them."""
    return AsyncSession(
        bind=db_connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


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
    as tests/test_supabase_photos.py does."""
    return make_settings()


@pytest.fixture
def app(app_settings: Settings, db_connection: AsyncConnection) -> FastAPI:
    """The app on the test database. Its sessions, its background tasks' and its tools' included,
    come from `joined_session()`. A test adds overrides of its own before its first request."""
    app = create_app(app_settings)
    app.dependency_overrides[get_sessionmaker] = lambda: partial(joined_session, db_connection)
    return app


@pytest.fixture
async def api(app: FastAPI, embeddings_route: respx.Route) -> AsyncIterator[httpx.AsyncClient]:
    """A client for `app`. It sends the client header, but no token.

    The app runs on the tests' event loop, which asyncpg needs, so this is httpx over ASGI
    rather than Starlette's TestClient. The ASGI transport returns a response only after the
    app's background tasks, so a test sees what they wrote.
    """
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test", headers=CLIENT_HEADERS
        ) as client,
    ):
        yield client


async def create_account(api: httpx.AsyncClient) -> str:
    """Create an account through the API, and return its token."""
    response = await api.post("/api/accounts")
    assert response.status_code == 201
    return response.json()["token"]


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
