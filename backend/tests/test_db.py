"""The database plumbing: the engine and its connections, the request session, the write lock,
the times, the migrations, and the tests' watch for a transaction left open during a call out."""

import asyncio
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import respx
from alembic import command
from alembic.util import CommandError
from fastapi import FastAPI, Request
from sqlalchemy import Connection, select, text, update
from sqlalchemy.exc import DBAPIError, OperationalError, StatementError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import db
from app.config import Settings
from app.db import Base, create_engine, get_session, get_sessionmaker, lock_database
from app.main import create_app
from app.models import Account
from tests.conftest import alembic_config, db_session
from tests.transactions import transactions

pytestmark = pytest.mark.anyio


async def test_the_engine_creates_the_data_directory(
    make_settings: Callable[..., Settings], tmp_path: Path
) -> None:
    settings = make_settings(data_dir=tmp_path / "new" / "data")
    engine = create_engine(settings)

    async with engine.connect() as connection:
        assert await connection.scalar(text("select 1")) == 1
    await engine.dispose()

    assert settings.database_file == tmp_path / "new" / "data" / "loot-explorer.db"
    assert settings.database_file.is_file()


async def test_every_connection_enforces_the_foreign_keys_in_wal_mode(
    db_engine: AsyncEngine,
) -> None:
    async with db_engine.connect() as first, db_engine.connect() as second:
        for connection in (first, second):
            assert await connection.scalar(text("PRAGMA foreign_keys")) == 1
            assert await connection.scalar(text("PRAGMA journal_mode")) == "wal"
            assert await connection.scalar(text("PRAGMA busy_timeout")) == 5000


async def test_request_session_reads_the_database_of_the_settings(
    app_settings: Settings, db_engine: AsyncEngine
) -> None:
    app = create_app(app_settings)

    async with app.router.lifespan_context(app):
        sessionmaker = get_sessionmaker(Request({"type": "http", "app": app}))
        async for session in get_session(sessionmaker):
            assert await session.scalar(text("select count(*) from accounts")) == 0


async def test_database_errors_hold_no_query_parameters(db_connection: AsyncConnection) -> None:
    with pytest.raises(DBAPIError) as caught:
        await db_connection.execute(
            text("select :value from no_such_table"), {"value": "parameter-value"}
        )

    assert "no such table" in str(caught.value)
    assert "parameter-value" not in str(caught.value)


async def test_a_broken_constraint_names_its_columns_and_not_the_values(
    db_connection: AsyncConnection,
) -> None:
    # SQLite's message names the columns alone, as PostgreSQL's DETAIL would not.
    first, second = new_account(datetime.now(UTC)), new_account(datetime.now(UTC))
    first.name_key = second.name_key = "taken-name-value"
    async with db_session(db_connection) as session:
        session.add(first)
        await session.commit()
    async with db_session(db_connection) as session:
        session.add(second)
        with pytest.raises(DBAPIError) as caught:
            await session.commit()

    assert "UNIQUE constraint failed: accounts.name_key" in str(caught.value)
    assert "taken-name-value" not in str(caught.value)
    assert second.name not in str(caught.value)


def new_account(created_at: datetime) -> Account:
    """An account row with nothing but what the database requires."""
    account_id = uuid.uuid4()
    return Account(
        id=account_id,
        name=str(account_id),
        name_key=str(account_id),
        created_at=created_at,
    )


async def test_a_time_comes_back_as_an_aware_utc_time(db_connection: AsyncConnection) -> None:
    riga = timezone(timedelta(hours=2))
    created_at = datetime(2026, 11, 20, 14, 30, 15, 123456, tzinfo=riga)
    async with db_session(db_connection) as session:
        account = new_account(created_at)
        session.add(account)
        await session.commit()

        stored = await session.scalar(select(Account.created_at).where(Account.id == account.id))
        earlier = await session.scalar(
            select(Account.id).where(Account.created_at < datetime(2026, 11, 20, 13, tzinfo=UTC))
        )

    assert stored == created_at
    assert stored is not None
    assert stored.tzinfo is UTC
    # The comparison is made in UTC: half past two in Riga is half past noon.
    assert earlier == account.id


async def test_a_time_without_its_zone_is_refused(db_connection: AsyncConnection) -> None:
    async with db_session(db_connection) as session:
        session.add(new_account(datetime(2026, 11, 20, 14, 30)))

        with pytest.raises(StatementError, match="needs its time zone"):
            await session.commit()


async def test_a_locked_transaction_makes_every_other_write_wait(
    db_connection: AsyncConnection,
) -> None:
    async with db_session(db_connection) as session:
        session.add(new_account(datetime(2026, 11, 20, tzinfo=UTC)))
        await session.commit()

    async def add_one() -> None:
        # Read, then write what was read: without the lock, both would read 0 and write 1.
        async with db_session(db_connection) as session:
            await lock_database(session)
            number = await session.scalar(select(Account.last_item_number))
            assert number is not None
            await asyncio.sleep(0.05)
            await session.execute(update(Account).values(last_item_number=number + 1))
            await session.commit()

    await asyncio.gather(add_one(), add_one(), add_one())

    assert await db_connection.scalar(select(Account.last_item_number)) == 3


async def test_the_lock_is_taken_once_in_a_transaction_that_has_written(
    db_connection: AsyncConnection,
) -> None:
    async with db_session(db_connection) as session:
        session.add(new_account(datetime(2026, 11, 20, tzinfo=UTC)))
        await session.flush()
        await lock_database(session)
        await lock_database(session)
        await session.rollback()

    assert await db_connection.scalar(text("select count(*) from accounts")) == 0


async def test_a_write_that_waits_too_long_for_the_lock_fails(
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(db, "BUSY_TIMEOUT_SECONDS", 0.1)
    impatient = create_engine(make_settings())

    async with db_session(db_connection) as holder:
        await lock_database(holder)
        async with impatient.connect() as connection:
            assert await connection.scalar(text("select count(*) from accounts")) == 0
            with pytest.raises(OperationalError, match="database is locked"):
                await connection.execute(text("delete from accounts"))
    await impatient.dispose()


async def test_the_migrations_keep_the_rows_that_refer_to_a_rebuilt_table(
    db_connection: AsyncConnection,
) -> None:
    # A batch migration drops the table it rebuilds, which would delete, by the cascades, every
    # row that refers to it: env.py turns the foreign keys off for the run, and on again after.
    def migrate_down_and_up(connection: Connection) -> None:
        config = alembic_config(connection)
        command.downgrade(config, "base")
        command.upgrade(config, "head")

    async with db_connection.engine.connect() as connection:
        await connection.run_sync(migrate_down_and_up)
        assert await connection.scalar(text("PRAGMA foreign_keys")) == 1
        tables = await connection.scalars(
            text("select name from sqlite_master where type = 'table'")
        )
        assert {"accounts", "items", "knowledge_chunks", "knowledge_chunks_fts"} <= set(tables)


async def insert_sealed_account(connection: AsyncConnection) -> None:
    """An account as the versions with an instance key made it, with its wrapped key."""
    number = uuid.uuid4()
    await connection.execute(
        text(
            "insert into accounts (id, name, name_key, password_hash, wrapped_key, created_at)"
            " values (:id, :name, :name, 'hash', x'00', '2026-11-22 12:00:00')"
        ),
        {"id": number.hex, "name": number.hex[:12]},
    )


async def test_an_account_made_before_thorough_became_the_default_keeps_its_mode(
    db_connection: AsyncConnection,
) -> None:
    async with db_connection.engine.connect() as connection:
        await connection.run_sync(
            lambda sync: command.downgrade(alembic_config(sync), "31037ac19fec")
        )
        await insert_sealed_account(connection)
        await connection.commit()
        await connection.run_sync(
            lambda sync: command.upgrade(alembic_config(sync), "c7f3a91d2b64")
        )
        await insert_sealed_account(connection)
        await connection.commit()
        modes = await connection.scalars(text("select chat_mode from accounts order by rowid"))

        assert list(modes) == ["quick", "thorough"]


async def test_a_database_with_a_sealed_catalog_is_refused_and_left_as_it_was(
    db_connection: AsyncConnection,
) -> None:
    async with db_connection.engine.connect() as connection:
        await connection.run_sync(
            lambda sync: command.downgrade(alembic_config(sync), "31037ac19fec")
        )
        await insert_sealed_account(connection)
        await connection.commit()

        # The two migrations before the refusal are undone with it.
        with pytest.raises(CommandError, match="Export each catalog with the version before"):
            await connection.run_sync(lambda sync: command.upgrade(alembic_config(sync), "head"))

        assert await connection.scalar(text("select version_num from alembic_version")) == (
            "31037ac19fec"
        )
        columns = await connection.scalars(text("select name from pragma_table_info('accounts')"))
        assert "wrapped_key" in set(columns)
        assert await connection.scalar(text("select count(*) from accounts")) == 1
        assert await connection.scalar(text("PRAGMA foreign_keys")) == 1
        # Without the account, the same run goes through.
        await connection.execute(text("delete from accounts"))
        await connection.commit()
        await connection.run_sync(lambda sync: command.upgrade(alembic_config(sync), "head"))
        columns = await connection.scalars(text("select name from pragma_table_info('accounts')"))
        assert "wrapped_key" not in set(columns)
        # Nor does a catalog in the clear go back to the version before.
        await connection.execute(
            text(
                "insert into accounts (id, name, name_key, created_at)"
                " values (:id, 'ana', 'ana', '2026-12-10 12:00:00')"
            ),
            {"id": uuid.uuid4().hex},
        )
        await connection.commit()
        with pytest.raises(CommandError, match="the version before cannot read"):
            await connection.run_sync(
                lambda sync: command.downgrade(alembic_config(sync), "c7f3a91d2b64")
            )
        assert await connection.scalar(text("select count(*) from accounts")) == 1


def test_every_foreign_key_has_an_index_that_starts_with_its_columns() -> None:
    # SQLite looks up the rows that refer to a deleted row by the foreign key's columns, and
    # without an index it reads the whole table for each deleted row, under the write lock.
    missing = []
    for table in Base.metadata.tables.values():
        starts = [[column.name for column in index.columns] for index in table.indexes]
        starts.append([column.name for column in table.primary_key.columns])
        for constraint in table.foreign_key_constraints:
            columns = [column.name for column in constraint.columns]
            if not any(start[: len(columns)] == columns for start in starts):
                missing.append(f"{table.name}({', '.join(columns)})")

    assert missing == []


@pytest.mark.filterwarnings("error")
async def test_migrations_match_the_models(db_connection: AsyncConnection) -> None:
    # Fails when a model changes without a migration.
    await db_connection.run_sync(lambda connection: command.check(alembic_config(connection)))


async def test_the_watch_reports_a_call_made_while_a_connection_is_out(
    app: FastAPI, api: httpx.AsyncClient, outbound: respx.MockRouter
) -> None:
    """The check that fails any test of `api`, shown to see a call inside a transaction."""
    outbound.get("https://provider.test/models").respond(200)

    await app.state.http_client.get("https://provider.test/models")
    assert transactions.open == []

    async with app.state.engine.connect():
        await app.state.http_client.get("https://provider.test/models")

    assert transactions.open == ["GET provider.test/models"]
    # Or the fixture fails this test too
    transactions.open.clear()
