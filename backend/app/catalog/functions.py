"""The functions of an item: how a save replaces their list, and how the refresh of the functions
writes what the model read from the item's text while keeping what the person wrote."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.schemas import FunctionInput
from app.models import ItemFunction


def _owned_by(account_id: uuid.UUID, item_id: uuid.UUID) -> tuple[object, ...]:
    return (ItemFunction.account_id == account_id, ItemFunction.item_id == item_id)


async def read_functions(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID
) -> list[ItemFunction]:
    """The item's functions, in their order."""
    functions = await session.scalars(
        select(ItemFunction).where(*_owned_by(account_id, item_id)).order_by(ItemFunction.position)
    )
    return list(functions)


async def replace_functions(
    session: AsyncSession,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    functions: Sequence[FunctionInput],
    now: datetime,
    *,
    source_hash: bytes | None = None,
) -> list[ItemFunction]:
    """Make the item's functions the given list, in its order, and return the rows written anew.

    A function whose text is already there keeps its row, with its source and its creation time,
    and its embedding in the item's vectors, so an edited text is a new function, written now,
    without an embedding, with the source that the caller gives it. The functions that the list
    lacks are deleted, and the caller drops their embeddings (app/search/vectors.py). With
    `source_hash`, the refresh's, every function that is not the person's gets it, the kept ones
    too, so that the next refresh sees the item's functions as current. The caller commits.
    """
    owned = _owned_by(account_id, item_id)
    stored = {
        function.text: function
        for function in await session.scalars(select(ItemFunction).where(*owned))
    }
    kept: list[uuid.UUID] = []
    added: list[ItemFunction] = []
    for position, function in enumerate(functions):
        row = stored.get(function.text)
        if row is None:
            row = ItemFunction(
                id=uuid.uuid4(),
                account_id=account_id,
                item_id=item_id,
                position=position,
                text=function.text,
                source=function.source,
                source_hash=None,
                created_at=now,
            )
            added.append(row)
        else:
            row.position = position
            kept.append(row.id)
        if source_hash is not None and row.source != "user":
            row.source_hash = source_hash
    # Before the new rows are added, so that the delete cannot take them
    await session.execute(delete(ItemFunction).where(*owned, ItemFunction.id.not_in(kept)))
    session.add_all(added)
    await session.flush()
    return added
