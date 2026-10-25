"""Reading and writing an account's items. Every query filters by the account."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.functions import replace_functions
from app.catalog.notes import replace_notes
from app.catalog.photo_deletions import queue_photo_deletion
from app.catalog.photos import PhotoStore, make_thumbnail
from app.catalog.schemas import ItemInput
from app.crypto import Key
from app.models import Account, Item
from app.schemas import unix_ms
from app.search.index import drop_stale_vectors

# The fields of the item that are rows of other tables, not columns of its own
_LISTS = {"notes", "functions"}


async def list_items(session: AsyncSession, account_id: uuid.UUID) -> list[Item]:
    """The account's items, ordered by ID."""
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
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    item: ItemInput,
    embedding_model: str,
) -> tuple[Item, bool, str | None]:
    """Create or replace an item with its notes and its functions. Return it, whether it was
    created, and the text to embed, or None when its embedding is current.

    The server sets the times and, on creation, the item's number. A replace keeps the creation
    time and the number, keeps the notes and the functions that the request repeats, and drops
    the stale vectors with `key`, so a search never meets a vector of old text. A new function
    has no embedding until `embed_functions()` in app/search/functions.py makes it.
    """
    now = datetime.now(UTC)
    fields = item.model_dump(mode="json", exclude=_LISTS)
    # The columns have the names of the API model's fields.
    columns = {
        name: fields[field.alias]
        for name, field in ItemInput.model_fields.items()
        if name not in _LISTS
    }

    # Two requests that race to create one ID can both get 201. The upsert stores the right
    # row either way.
    existing_number = await session.scalar(
        select(Item.number).where(Item.account_id == account_id, Item.id == item_id)
    )
    number = existing_number
    if number is None:
        # The account's next number, which no item had before. The update locks the account's
        # row until the commit, so two creations never share a number; the loser of a race on
        # one ID leaves a gap, as a deleted item does.
        number = await session.scalar(
            update(Account)
            .where(Account.id == account_id)
            .values(last_item_number=Account.last_item_number + 1)
            .returning(Account.last_item_number)
        )
    insert_item = insert(Item).values(
        account_id=account_id,
        id=item_id,
        number=number,
        creation_time=unix_ms(now),
        last_edited_time=unix_ms(now),
        **columns,
    )
    replaced = {name: insert_item.excluded[name] for name in [*columns, "last_edited_time"]}
    result = await session.execute(
        insert_item.on_conflict_do_update(
            index_elements=[Item.account_id, Item.id], set_=replaced
        ).returning(Item)
    )
    saved = result.scalar_one()
    # After the upsert, whose row lock keeps a second save and an embedding task waiting
    await replace_notes(session, account_id, item_id, item.notes, now)
    await replace_functions(session, account_id, item_id, item.functions, now)
    await session.refresh(saved, ["notes", "functions"])
    text = await drop_stale_vectors(session, key, saved, embedding_model)
    await session.commit()
    return saved, existing_number is None, text


async def delete_item(session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Delete an item, queue its photo, and empty the storedIn of the items it held.

    A missing item is no error. The photo goes with the queue (app/catalog/photo_deletions.py),
    so a failure of the store leaves it queued, not lost.
    """
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.stored_in == str(item_id))
        .values(stored_in="")
    )
    photo_file = await session.scalar(
        delete(Item)
        .where(Item.account_id == account_id, Item.id == item_id)
        .returning(Item.photo_file)
    )
    if photo_file is not None:
        queue_photo_deletion(session, account_id, photo_file)
    await session.commit()


async def save_photo(
    session: AsyncSession,
    photos: PhotoStore,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    data: bytes,
    mime_type: str,
) -> Item | None:
    """Replace an item's photo and thumbnail, or return None when the item is missing.

    The new photo is stored before the row names it, and the old one is queued in the same
    commit (app/catalog/photo_deletions.py), so a row never names a missing photo. A failed
    commit deletes the new photo instead.
    """
    # The lock keeps a concurrent upload or delete from orphaning a photo.
    item = await session.get(Item, (account_id, item_id), with_for_update=True)
    if item is None:
        return None
    thumbnail = await make_thumbnail(data)
    old_file = item.photo_file
    new_file = await photos.write(account_id, data, mime_type)
    item.thumbnail, item.photo_file, item.photo_type = thumbnail, new_file, mime_type
    if old_file is not None:
        queue_photo_deletion(session, account_id, old_file)
    try:
        await session.commit()
    except Exception:
        await photos.delete(account_id, new_file)
        raise
    return item


async def read_photo(
    session: AsyncSession, photos: PhotoStore, account_id: uuid.UUID, item_id: uuid.UUID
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
    return await photos.read(account_id, row.photo_file), row.photo_type
