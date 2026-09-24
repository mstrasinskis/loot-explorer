"""Reading and writing an account's items. Every query filters by the account."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.normalization import (
    NO_STORED_IN_CONTAINER,
    create_detected_snapshot,
    normalize_item,
)
from app.catalog.schemas import ItemFields, ItemInput
from app.models import Item
from app.schemas import unix_ms


async def list_items(session: AsyncSession, account_id: uuid.UUID) -> list[Item]:
    """The account's items, ordered by ID, as Dexie returned them."""
    items = await session.scalars(
        select(Item).where(Item.account_id == account_id).order_by(Item.id)
    )
    return list(items)


async def find_item(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID
) -> Item | None:
    return await session.get(Item, (account_id, item_id))


async def count_items(session: AsyncSession, account_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count()).select_from(Item).where(Item.account_id == account_id)
    )
    return result.scalar_one()


async def save_item(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID, item: ItemInput
) -> tuple[Item, bool]:
    """Create or replace an item, as saveItemWithPhoto() did, and say whether it was created.

    The server sets the times. A replace keeps the creation time and the detected snapshot.
    """
    now = unix_ms(datetime.now(UTC))
    fields = item.model_dump(mode="json", exclude={"detected"})
    fields |= {"id": str(item_id), "creationTime": now, "lastEditedTime": now}
    detected = (
        item.detected.model_dump(mode="json")
        if item.detected is not None
        else create_detected_snapshot(fields)
    )
    normalized = normalize_item(fields | {"detected": detected}, now)
    # The columns have the names of the API model's fields.
    columns = {name: normalized[field.alias] for name, field in ItemFields.model_fields.items()}

    # Two requests that race to create one ID can both get 201. The upsert stores the right
    # row either way.
    existing_id = await session.scalar(
        select(Item.id).where(Item.account_id == account_id, Item.id == item_id)
    )
    insert_item = insert(Item).values(
        account_id=account_id,
        id=item_id,
        creation_time=now,
        last_edited_time=now,
        detected=normalized["detected"],
        **columns,
    )
    replaced = {name: insert_item.excluded[name] for name in [*columns, "last_edited_time"]}
    result = await session.execute(
        insert_item.on_conflict_do_update(
            index_elements=[Item.account_id, Item.id], set_=replaced
        ).returning(Item)
    )
    saved = result.scalar_one()
    await session.commit()
    return saved, existing_id is None


async def delete_item(session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Delete an item, and empty the storedIn of the items it held, as deleteItemWithPhoto() did.

    A missing item is no error, as in Dexie.
    """
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.stored_in == str(item_id))
        .values(stored_in=NO_STORED_IN_CONTAINER)
    )
    await session.execute(delete(Item).where(Item.account_id == account_id, Item.id == item_id))
    await session.commit()
