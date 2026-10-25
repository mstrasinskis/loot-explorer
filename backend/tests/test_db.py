"""The database plumbing: the engine, the request session and the migrations."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from alembic import command
from fastapi import Request
from sqlalchemy import Connection, Row, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import Settings
from app.db import database_url, get_session, get_sessionmaker
from app.main import create_app
from tests.conftest import alembic_config

pytestmark = pytest.mark.anyio


async def test_app_refuses_to_start_without_postgres_password(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(postgres_password=None))

    with pytest.raises(RuntimeError, match="POSTGRES_PASSWORD is not set"):
        async with app.router.lifespan_context(app):
            pass


def test_database_url_takes_the_password_from_postgres_password(
    make_settings: Callable[..., Settings],
) -> None:
    url = database_url(make_settings(postgres_password="dummy-value"))

    assert url.password == "dummy-value"
    assert "dummy-value" not in str(url)


async def test_request_session_connects_with_the_configured_password(
    make_settings: Callable[..., Settings], postgres: dict[str, str]
) -> None:
    app = create_app(make_settings(**postgres))

    async with app.router.lifespan_context(app):
        sessionmaker = get_sessionmaker(Request({"type": "http", "app": app}))
        async for session in get_session(sessionmaker):
            assert await session.scalar(text("select current_user")) == "loot_explorer"


async def test_database_errors_hold_no_query_parameters(db_connection: AsyncConnection) -> None:
    with pytest.raises(DBAPIError) as caught:
        await db_connection.execute(
            text("select cast(:value as text), 1 / 0"), {"value": "parameter-value"}
        )

    assert "division by zero" in str(caught.value)
    assert "parameter-value" not in str(caught.value)


async def test_every_table_has_row_level_security_and_no_policy(
    db_connection: AsyncConnection,
) -> None:
    # So a migration that creates a table enables it too: without a policy, the roles of
    # Supabase's Data API get no row even with a grant, and the backend owns the tables.
    tables = await db_connection.execute(
        text("select tablename, rowsecurity from pg_tables where schemaname = 'public'")
    )
    security = dict(tables.tuples().all())
    policies = await db_connection.scalar(
        text("select count(*) from pg_policies where schemaname = 'public'")
    )

    assert {"accounts", "alembic_version"} <= security.keys()
    assert [table for table, enabled in security.items() if not enabled] == []
    assert policies == 0


async def test_the_numbering_migration_numbers_the_existing_items_by_creation(
    db_connection: AsyncConnection,
) -> None:
    """The migration that adds the item numbers gives every stored item one, in the order of
    its creation within its account, and sets each account's counter after its last item."""
    first, second = uuid.UUID(int=1), uuid.UUID(int=2)
    older, newer, other = uuid.UUID(int=11), uuid.UUID(int=12), uuid.UUID(int=13)
    item_columns = (
        "account_id, id, creation_time, last_edited_time, name, colors, category, purchase_date, "
        "purchase_price, annual_upkeep, days_between_uses, stored_in, is_container"
    )

    def run(connection: Connection) -> tuple[list[Row[Any]], list[Row[Any]]]:
        config = alembic_config(connection)
        command.downgrade(config, "7b961f4d7896")
        connection.execute(
            text(
                "INSERT INTO accounts (id, token_hash, created_at) VALUES "
                "(:first, :first_hash, now()), (:second, :second_hash, now())"
            ),
            {"first": first, "first_hash": b"1", "second": second, "second_hash": b"2"},
        )
        for account_id, item_id, created in [
            (first, newer, 2000),
            (first, older, 1000),
            (second, other, 1500),
        ]:
            connection.execute(
                text(
                    f"INSERT INTO items ({item_columns}) VALUES (:account_id, :item_id, :created, "
                    ":created, 'An item', '{{navy}}', 'bags', -1, 0, 0, 7, '', false)"
                ),
                {"account_id": account_id, "item_id": item_id, "created": created},
            )
        # Not to the head, whose migration of the account keys deletes every account.
        command.upgrade(config, "4f1c9a7b2e63")
        items = connection.execute(
            text("SELECT account_id, id, number FROM items ORDER BY account_id, number")
        ).all()
        accounts = connection.execute(
            text("SELECT id, last_item_number FROM accounts ORDER BY id")
        ).all()
        return items, accounts

    items, accounts = await db_connection.run_sync(run)

    assert [tuple(row) for row in items] == [
        (first, older, 1),
        (first, newer, 2),
        (second, other, 1),
    ]
    assert [tuple(row) for row in accounts] == [(first, 2), (second, 1)]


@pytest.mark.parametrize(
    ("before", "migration", "columns"),
    [
        pytest.param("70f91cb51ffe", "f7f24519a6d1", "", id="keys"),
        pytest.param("08f200011dec", "3c7d9e2f1a40", ", wrapped_key", id="payload"),
    ],
)
async def test_the_sealing_migrations_delete_every_account_and_queue_its_photos(
    db_connection: AsyncConnection, before: str, migration: str, columns: str
) -> None:
    """Without the tokens, nothing can make the accounts' keys or seal their rows, so the
    migrations that add the keys and seal the items delete every account and queue its photo
    folder (ADR-0028)."""
    first, second = uuid.UUID(int=1), uuid.UUID(int=2)
    values = ", :key" if columns else ""

    def run(connection: Connection) -> tuple[int, list[Row[Any]]]:
        config = alembic_config(connection)
        command.downgrade(config, before)
        connection.execute(
            text(
                f"INSERT INTO accounts (id, token_hash, created_at{columns}) VALUES "
                f"(:first, :first_hash, now(){values}), (:second, :second_hash, now(){values})"
            ),
            {
                "first": first,
                "first_hash": b"1",
                "second": second,
                "second_hash": b"2",
                "key": b"k",
            },
        )
        command.upgrade(config, migration)
        accounts = connection.execute(text("SELECT count(*) FROM accounts")).scalar_one()
        queued = connection.execute(
            text("SELECT account_id, photo_file FROM photo_deletions ORDER BY account_id")
        ).all()
        return accounts, queued

    accounts, queued = await db_connection.run_sync(run)

    assert accounts == 0
    assert [tuple(row) for row in queued] == [(first, None), (second, None)]


@pytest.mark.filterwarnings("error")
async def test_migrations_match_the_models(db_connection: AsyncConnection) -> None:
    # Fails when a model changes without a migration. Alembic only warns about a changed
    # generated column, hence the filter.
    await db_connection.run_sync(lambda connection: command.check(alembic_config(connection)))
