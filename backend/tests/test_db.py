"""The database plumbing: the engine, the request session and the migrations."""

from collections.abc import Callable

import pytest
from alembic import command
from fastapi import Request
from sqlalchemy import text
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


@pytest.mark.filterwarnings("error")
async def test_migrations_match_the_models(db_connection: AsyncConnection) -> None:
    # Fails when a model changes without a migration. Alembic only warns about a changed
    # generated column, hence the filter.
    await db_connection.run_sync(lambda connection: command.check(alembic_config(connection)))
