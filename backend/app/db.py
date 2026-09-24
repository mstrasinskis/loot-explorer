"""The database engine, the request session and the base of the ORM models."""

from collections.abc import AsyncIterator
from typing import Annotated, Any, ClassVar

from fastapi import Depends, Request
from sqlalchemy import URL, Double, Text, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import Settings


class Base(DeclarativeBase):
    """The base of the ORM models. Alembic compares its metadata with the database."""

    # Postgres's own types, rather than varchar and float.
    type_annotation_map: ClassVar[dict[Any, Any]] = {str: Text, float: Double}


def database_url(settings: Settings) -> URL:
    """`DATABASE_URL` with the password from `POSTGRES_PASSWORD`.

    A `URL` masks its password when printed, so it may appear in errors.
    """
    if settings.postgres_password is None:
        raise RuntimeError("POSTGRES_PASSWORD is not set. The backend README says how to add it.")
    return make_url(settings.database_url).set(
        password=settings.postgres_password.get_secret_value()
    )


def create_engine(settings: Settings) -> AsyncEngine:
    # The server logs the message of an unhandled error, and a query's parameters can be account
    # IDs, token hashes or image bytes.
    return create_async_engine(database_url(settings), hide_parameters=True)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Give a request one session. A write endpoint commits once, so its writes land together."""
    async with request.app.state.sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
