"""Alembic's environment. The database is the file in the data directory of Settings, as in the
app."""

import asyncio
from logging.config import fileConfig
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy.engine import Connection

# Puts every table on Base.metadata.
import app.models  # noqa: F401
from app.config import get_settings
from app.db import Base, UtcDateTime, create_engine

config = context.config
target_metadata = Base.metadata


def include_name(name: str | None, type_: str, parent_names: object) -> bool:
    """Whether autogenerate and check compare the object. The full-text index of the knowledge
    base is a virtual table, with tables of its own under its name, which its migration creates
    in SQL and no model describes."""
    return not (type_ == "table" and name is not None and name.startswith("knowledge_chunks_fts"))


def render_item(type_: str, item: object, autogen_context: AutogenContext) -> str | Literal[False]:
    """A migration names a time column by the type that the database has, not by the app's."""
    if type_ == "type" and isinstance(item, UtcDateTime):
        return "sa.DateTime()"
    return False


def run_migrations_offline() -> None:
    """Print the SQL instead of running it, which needs no database."""
    context.configure(
        dialect_name="sqlite",
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations(connection: Connection) -> None:
    """Run the migrations in one transaction, with the foreign keys off.

    SQLite alters a table by copying it, which Alembic's batch mode does, and dropping the old
    table deletes its rows: with the foreign keys on, the cascades would delete every row that
    refers to them. So the keys are off for the run, and checked before its commit. The setting
    changes only outside a transaction.
    """
    connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
    connection.commit()
    try:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=include_name,
            render_item=render_item,
            # compare_server_default makes autogenerate and check compare the defaults too.
            compare_server_default=True,
            render_as_batch=True,
            transactional_ddl=True,
        )
        with context.begin_transaction():
            # The driver begins a transaction only before a write of rows, so without this
            # the DDL of a failed run would stay.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            context.run_migrations()
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
                raise RuntimeError("The migrations left rows that refer to no row.")
    finally:
        connection.exec_driver_sql("PRAGMA foreign_keys = ON")
        connection.commit()


async def run_migrations_online() -> None:
    engine = create_engine(get_settings())
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


# The tests pass a connection to their database, and keep their own logging.
test_connection = config.attributes.get("connection")
if test_connection is not None:
    run_migrations(test_connection)
else:
    if config.config_file_name is not None:
        fileConfig(config.config_file_name)
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        asyncio.run(run_migrations_online())
