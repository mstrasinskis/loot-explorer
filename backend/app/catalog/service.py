"""Reading and writing an account's items. Every query filters by the account."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog import photos
from app.catalog.normalization import (
    NO_STORED_IN_CONTAINER,
    create_detected_snapshot,
    normalize_item,
)
from app.catalog.schemas import ItemFields, ItemInput
from app.models import Item
from app.schemas import unix_ms
from app.search.index import delete_stale_entry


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
    session: AsyncSession,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    item: ItemInput,
    embedding_model: str,
) -> tuple[Item, bool, str | None]:
    """Create or replace an item, as saveItemWithPhoto() did. Return it, whether it was created,
    and the text to embed, or None when its embedding entry is current.

    The server sets the times. A replace keeps the creation time and the detected snapshot, and
    deletes a stale entry, so a search never meets a vector of old text.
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
    # After the upsert, whose row lock keeps an embedding task from storing an entry meanwhile
    text = await delete_stale_entry(session, saved, embedding_model)
    await session.commit()
    return saved, existing_id is None, text


async def delete_item(
    session: AsyncSession, photo_dir: Path, account_id: uuid.UUID, item_id: uuid.UUID
) -> None:
    """Delete an item with its photo, and empty the storedIn of the items it held, as
    deleteItemWithPhoto() did.

    A missing item is no error, as in Dexie. The file goes after the commit, so a failed delete
    keeps it.
    """
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.stored_in == str(item_id))
        .values(stored_in=NO_STORED_IN_CONTAINER)
    )
    photo_file = await session.scalar(
        delete(Item)
        .where(Item.account_id == account_id, Item.id == item_id)
        .returning(Item.photo_file)
    )
    await session.commit()
    if photo_file is not None:
        await photos.delete_photo(photo_dir, account_id, photo_file)


async def save_photo(
    session: AsyncSession,
    photo_dir: Path,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    data: bytes,
    mime_type: str,
) -> Item | None:
    """Replace an item's photo and thumbnail, or return None when the item is missing.

    The new file is complete before the row names it, and the old file goes after the commit,
    so a row never names a missing file. A failed commit deletes the new file instead.
    """
    # The lock keeps a concurrent upload or delete from orphaning a file.
    item = await session.get(Item, (account_id, item_id), with_for_update=True)
    if item is None:
        return None
    thumbnail = await photos.make_thumbnail(data)
    old_file = item.photo_file
    new_file = await photos.write_photo(photo_dir, account_id, data, mime_type)
    item.thumbnail, item.photo_file, item.photo_type = thumbnail, new_file, mime_type
    try:
        await session.commit()
    except Exception:
        await photos.delete_photo(photo_dir, account_id, new_file)
        raise
    if old_file is not None:
        await photos.delete_photo(photo_dir, account_id, old_file)
    return item


async def read_photo(
    session: AsyncSession, photo_dir: Path, account_id: uuid.UUID, item_id: uuid.UUID
) -> tuple[bytes, str] | None:
    """An item's photo and its MIME type, or None when the item or its photo is missing."""
    result = await session.execute(
        select(Item.photo_file, Item.photo_type).where(
            Item.account_id == account_id, Item.id == item_id
        )
    )
    row = result.one_or_none()
    if row is None or row.photo_file is None:
        return None
    return await photos.read_photo(photo_dir, account_id, row.photo_file), row.photo_type
