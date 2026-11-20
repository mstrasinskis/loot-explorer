"""The evals' database: a new SQLite file in a temporary data directory, migrated from empty.
An eval never touches the development database.

The evals import nothing from tests/, so this repeats what tests/conftest.py does for the tests.
"""

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import BACKEND_DIR


def _upgrade(connection: Connection) -> None:
    # env.py uses the connection instead of Settings, and leaves the logging alone.
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def migrate(engine: AsyncEngine) -> None:
    """Apply every migration, as `alembic upgrade head` does."""
    async with engine.connect() as connection:
        await connection.run_sync(_upgrade)
