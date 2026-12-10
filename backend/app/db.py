"""The database, one SQLite file in the data directory (ADR-0033): the engine, the sessions, the
write lock and the base of the ORM models.

A transaction begins with its first statement that writes, and waits for the database's one
write lock then. What a session reads before that is outside the transaction: each read sees
what is committed, and holds nothing once it has returned. A transaction that must not read
what another write then changes takes the lock first, with `lock_database()`.
"""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Annotated, Any, ClassVar

from fastapi import Depends, Request
from sqlalchemy import URL, DateTime, Dialect, Text, event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import TypeDecorator

from app.config import Settings

# How long a write waits for the write lock before it fails
BUSY_TIMEOUT_SECONDS = 5


class UtcDateTime(TypeDecorator[datetime]):
    """A time column. SQLite keeps no time zone, so the time is stored in UTC and comes back as
    an aware UTC time, which compares with the aware times of the code."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("A time for the database needs its time zone.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    """The base of the ORM models. Alembic compares its metadata with the database."""

    # text, rather than varchar
    type_annotation_map: ClassVar[dict[Any, Any]] = {str: Text}


def create_engine(settings: Settings) -> AsyncEngine:
    """The engine over the database file, in the data directory, which it creates."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    # The server logs the message of an unhandled error, and a query's parameters can be account
    # IDs, secrets' hashes or image bytes.
    engine = create_async_engine(
        URL.create("sqlite+aiosqlite", database=str(settings.database_file)), hide_parameters=True
    )

    @event.listens_for(engine.sync_engine, "connect")
    def configure(dbapi_connection: Any, _record: Any) -> None:
        cursor = dbapi_connection.cursor()
        # First, because switching the journal can itself wait for a lock
        cursor.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_SECONDS * 1000}")
        # Readers and the one writer do not block each other.
        cursor.execute("PRAGMA journal_mode = WAL")
        # SQLite enforces foreign keys, and their cascades, only when asked, per connection.
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    return engine


async def lock_database(session: AsyncSession) -> None:
    """Take the database's write lock for the session's transaction, before it reads what it
    will write: until its commit or rollback every other write waits, so nothing it reads
    changes under it. SQLite locks the database, not a row. A transaction that has written holds
    the lock already."""
    connection = await session.connection()
    raw_connection = await connection.get_raw_connection()
    driver_connection = raw_connection.driver_connection
    assert driver_connection is not None  # only an invalidated connection has none
    if not driver_connection.in_transaction:
        await connection.exec_driver_sql("BEGIN IMMEDIATE")


SessionFactory = Callable[[], AsyncSession]


def get_sessionmaker(request: Request) -> SessionFactory:
    """The factory of the app's sessions. A background task opens its own session with it, so
    that the task does not depend on when FastAPI closes the request's."""
    return request.app.state.sessionmaker


SessionmakerDep = Annotated[SessionFactory, Depends(get_sessionmaker)]


async def get_session(sessionmaker: SessionmakerDep) -> AsyncIterator[AsyncSession]:
    """Give a request one session. A write endpoint commits once, so its writes land together."""
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
