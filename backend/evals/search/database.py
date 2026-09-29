"""The search eval's database: a throwaway Postgres from the image in compose.yaml, migrated from
empty. The eval never touches the development database.

The eval imports nothing from tests/, so this repeats what tests/conftest.py does for the tests.
"""

import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager

from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import URL, Connection
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.community.postgres import PostgresContainer

from app.config import BACKEND_DIR, Settings


def compose_image() -> str:
    """The image in compose.yaml, which the tests and development use too."""
    compose = (BACKEND_DIR / "compose.yaml").read_text(encoding="utf-8")
    match = re.search(r"^\s+image:\s*(\S+)\s*$", compose, re.MULTILINE)
    if match is None:
        raise RuntimeError("compose.yaml names no image.")
    return match.group(1)


@contextmanager
def throwaway_database(settings: Settings) -> Iterator[Settings]:
    """`settings` on a new Postgres container, which is removed on exit."""
    # A new password for each run, because Docker publishes the container's port.
    password = secrets.token_hex(16)
    container = PostgresContainer(
        compose_image(),
        username="loot_explorer",
        password=password,
        dbname="loot_explorer",
        driver=None,
    )
    try:
        container.start()
    except TimeoutError:
        container.stop()
        # The readiness check's error quotes its command, which holds the password.
        raise RuntimeError("The database container did not become ready in time.") from None
    try:
        url = URL.create(
            "postgresql+asyncpg",
            username="loot_explorer",
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            database="loot_explorer",
        )
        yield settings.model_copy(
            update={
                "database_url": url.render_as_string(),
                "postgres_password": SecretStr(password),
            }
        )
    finally:
        container.stop()


def _upgrade(connection: Connection) -> None:
    # env.py uses the connection instead of Settings, and leaves the logging alone.
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def migrate(engine: AsyncEngine) -> None:
    """Apply every migration, as `alembic upgrade head` does."""
    async with engine.begin() as connection:
        await connection.run_sync(_upgrade)
