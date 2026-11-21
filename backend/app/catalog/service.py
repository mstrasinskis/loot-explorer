"""Reading and writing an account's items, opened and sealed with the account's key
(app/catalog/content.py). Every query filters by the account."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import (
    ItemContent,
    OpenItem,
    StoredFunction,
    open_content,
    open_item,
    open_thumbnail,
    seal_content,
    seal_thumbnail,
)
from app.catalog.functions import merge_functions
from app.catalog.notes import replace_notes
from app.catalog.photo_deletions import queue_photo_deletion
from app.catalog.photos import PhotoStore, make_thumbnail
from app.catalog.schemas import ItemInput
from app.crypto import Key
from app.db import lock_database
from app.models import Account, Item
from app.schemas import unix_ms
from app.search.index import drop_stale_vectors


async def list_items(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID] | None = None,
) -> list[OpenItem]:
    """The account's items, or those of them with `item_ids`, opened, ordered by ID. A filter or
    an order by a field of the payload is the caller's, in Python."""
    query = select(Item).where(Item.account_id == account_id).order_by(Item.id)
    if item_ids is not None:
        query = query.where(Item.id.in_(item_ids))
    return [open_item(key, item) for item in await session.scalars(query)]


async def find_item(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID
) -> OpenItem | None:
    item = await session.get(Item, (account_id, item_id))
    return None if item is None else open_item(key, item)


async def find_item_by_number(
    session: AsyncSession, key: Key, account_id: uuid.UUID, number: int
) -> OpenItem | None:
    item = await session.scalar(
        select(Item).where(Item.account_id == account_id, Item.number == number)
    )
    return None if item is None else open_item(key, item)


async def count_items(session: AsyncSession, account_id: uuid.UUID) -> int:
    result = await session.execute(
        select(func.count()).select_from(Item).where(Item.account_id == account_id)
    )
    return result.scalar_one()


def item_content(item: ItemInput, stored: Sequence[StoredFunction], now: int) -> ItemContent:
    """The payload of an item saved as `item`, whose payload held the functions `stored`, at
    `now`, in Unix milliseconds."""
    return ItemContent(
        name=item.name,
        colors=list(item.colors),
        category=item.category,
        purchase_date=item.purchase_date,
        purchase_price=item.purchase_price,
        annual_upkeep=item.annual_upkeep,
        days_between_uses=item.days_between_uses,
        is_container=item.is_container,
        mark=item.mark,
        functions=merge_functions(stored, item.functions, now),
    )


async def save_item(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    item: ItemInput,
    embedding_model: str,
) -> tuple[OpenItem, bool, str | None]:
    """Create or replace an item with its notes and its functions, sealed with `key`. Return it,
    whether it was created, and the text to embed, or None when its embedding is current.

    The server sets the times and, on creation, the item's number. A replace keeps the creation
    time and the number, keeps the notes and the functions that the request repeats, and drops
    the stale vectors, so a search never meets a vector of old text. A new function has no
    embedding until `embed_functions()` in app/search/functions.py makes it.
    """
    now = datetime.now(UTC)
    # Under the write lock until the commit, so that a second save or a refresh of the functions
    # waits, and the functions kept are those the row holds
    await lock_database(session)
    existing = (
        await session.execute(
            select(Item.number, Item.payload).where(
                Item.account_id == account_id, Item.id == item_id
            )
        )
    ).one_or_none()
    stored = [] if existing is None else open_content(key, item_id, existing.payload).functions
    content = item_content(item, stored, unix_ms(now))
    columns = {"payload": seal_content(key, item_id, content), "stored_in": item.stored_in}

    if existing is not None:
        number = existing.number
    else:
        # The account's next number, which no item had before: a deleted item leaves a gap.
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
    await replace_notes(session, key, account_id, item_id, item.notes, now)
    await session.refresh(saved, ["notes"])
    text = await drop_stale_vectors(session, key, account_id, item_id, embedding_model)
    opened = open_item(key, saved)
    await session.commit()
    return opened, existing is None, text


async def mark_edited(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    now: datetime,
    embedding_model: str,
) -> str | None:
    """After a note was added to the item outside a save: set its edit time to `now` and drop
    its stale vectors. Return the text to embed, or None when the item is gone or its embedding
    is current. The caller commits."""
    edited = await session.scalar(
        update(Item)
        .where(Item.account_id == account_id, Item.id == item_id)
        .values(last_edited_time=unix_ms(now))
        .returning(Item.id)
    )
    if edited is None:
        return None
    return await drop_stale_vectors(session, key, account_id, item_id, embedding_model)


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
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    data: bytes,
    mime_type: str,
) -> OpenItem | None:
    """Replace an item's photo and its thumbnail, sealed with `key`, or return None when the item
    is missing.

    The new photo is stored before the row names it, and the old one is queued in the same
    commit (app/catalog/photo_deletions.py), so a row never names a missing photo. A failed
    commit deletes the new photo instead.
    """
    if await session.get(Item, (account_id, item_id)) is None:
        return None
    # The thumbnail and the file come before the write lock, which every other write would wait
    # on while the image is decoded and written.
    thumbnail = await make_thumbnail(data)
    new_file = await photos.write(key, account_id, data, mime_type)
    try:
        # The lock keeps a concurrent upload or delete from orphaning a photo.
        await lock_database(session)
        item = await session.get(Item, (account_id, item_id), populate_existing=True)
    except Exception:
        await photos.delete(account_id, new_file)
        raise
    if item is None:
        # Deleted while the photo was written
        await photos.delete(account_id, new_file)
        return None
    old_file = item.photo_file
    item.thumbnail = seal_thumbnail(key, item_id, thumbnail)
    item.photo_file, item.photo_type = new_file, mime_type
    if old_file is not None:
        queue_photo_deletion(session, account_id, old_file)
    opened = open_item(key, item)
    try:
        await session.commit()
    except Exception:
        await photos.delete(account_id, new_file)
        raise
    return opened


async def read_thumbnail(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID
) -> bytes | None:
    """An item's thumbnail, opened with `key`, or None when the item or its photo is missing."""
    sealed = await session.scalar(
        select(Item.thumbnail).where(Item.account_id == account_id, Item.id == item_id)
    )
    return open_thumbnail(key, item_id, sealed)


async def read_photo(
    session: AsyncSession,
    photos: PhotoStore,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
) -> tuple[bytes, str] | None:
    """An item's photo, opened with `key`, and its MIME type, or None when the item or its photo
    is missing."""
    result = await session.execute(
        select(Item.photo_file, Item.photo_type).where(
            Item.account_id == account_id, Item.id == item_id
        )
    )
    row = result.one_or_none()
    if row is None or row.photo_file is None:
        return None
    return await photos.read(key, account_id, row.photo_file), row.photo_type
