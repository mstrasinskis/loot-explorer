import re
import secrets
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL, Connection
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from testcontainers.community.postgres import PostgresContainer

from app.config import BACKEND_DIR, Settings
from app.db import create_engine
from app.main import create_app

# Dummies. Tests never call the real provider, and only the database fixtures below
# connect to a database.
TEST_API_KEY = "test-openrouter-key"
TEST_POSTGRES_PASSWORD = "test-postgres-password"


@pytest.fixture(autouse=True)
def isolate_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep variables exported in the developer's shell out of the tests."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def make_settings(tmp_path: Path) -> Callable[..., Settings]:
    """Build settings for a test. They never read `backend/.env`."""

    def build(**overrides: object) -> Settings:
        values: dict[str, object] = {
            "openrouter_api_key": TEST_API_KEY,
            "postgres_password": TEST_POSTGRES_PASSWORD,
            "photo_dir": tmp_path / "photos",
            **overrides,
        }
        return Settings(_env_file=None, **values)

    return build


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings())) as test_client:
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
        compose_image(), username="saccus", password=password, dbname="saccus", driver=None
    )
    with container:
        url = URL.create(
            "postgresql+asyncpg",
            username="saccus",
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            database="saccus",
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
