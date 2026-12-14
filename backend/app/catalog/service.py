"""Reading and writing an account's items (app/catalog/content.py). Every query filters by the
account."""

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
    dump_content,
    load_content,
    open_item,
)
from app.catalog.functions import merge_functions
from app.catalog.notes import replace_notes
from app.catalog.photos import (
    PhotoStore,
    PreparedPhoto,
    discard_photos,
    make_thumbnail,
    photo_type,
    prepare_photo,
)
from app.catalog.schemas import ItemInput
from app.db import lock_database
from app.models import Account, Item
from app.schemas import unix_ms
from app.search.index import drop_stale_vectors


async def list_items(
    session: AsyncSession,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID] | None = None,
) -> list[OpenItem]:
    """The account's items, or those of them with `item_ids`, ordered by ID. A filter or
    an order by a field of the payload is the caller's, in Python."""
    query = select(Item).where(Item.account_id == account_id).order_by(Item.id)
    if item_ids is not None:
        query = query.where(Item.id.in_(item_ids))
    return [open_item(item) for item in await session.scalars(query)]


async def find_item(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID
) -> OpenItem | None:
    item = await session.get(Item, (account_id, item_id))
    return None if item is None else open_item(item)


async def find_item_by_number(
    session: AsyncSession, account_id: uuid.UUID, number: int
) -> OpenItem | None:
    item = await session.scalar(
        select(Item).where(Item.account_id == account_id, Item.number == number)
    )
    return None if item is None else open_item(item)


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
        quantity=item.quantity,
        functions=merge_functions(stored, item.functions, now),
    )


async def save_item(
    session: AsyncSession,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    item: ItemInput,
    embedding_model: str,
) -> tuple[OpenItem, bool, str | None]:
    """Create or replace an item with its notes and its functions. Return it, whether it was
    created, and the text to embed, or None when its embedding is current.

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
    stored = [] if existing is None else load_content(existing.payload).functions
    content = item_content(item, stored, unix_ms(now))
    columns = {"payload": dump_content(content), "stored_in": item.stored_in}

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
    await replace_notes(session, account_id, item_id, item.notes, now)
    await session.refresh(saved, ["notes"])
    text = await drop_stale_vectors(session, account_id, item_id, embedding_model)
    saved_item = open_item(saved)
    await session.commit()
    return saved_item, existing is None, text


def photo_files(item: Item) -> list[str]:
    """The files of an item's photo and of its original, those it has."""
    return [name for name in (item.photo_file, item.original_photo_file) if name is not None]


async def delete_item(
    session: AsyncSession, photos: PhotoStore, account_id: uuid.UUID, item_id: uuid.UUID
) -> None:
    """Delete an item, and empty the storedIn of the items it held, then its photo and the
    photo's original after the commit. A missing item is no error.
    """
    await session.execute(
        update(Item)
        .where(Item.account_id == account_id, Item.stored_in == str(item_id))
        .values(stored_in="")
    )
    deleted = (
        await session.execute(
            delete(Item)
            .where(Item.account_id == account_id, Item.id == item_id)
            .returning(Item.photo_file, Item.original_photo_file)
        )
    ).one_or_none()
    await session.commit()
    if deleted is not None:
        await discard_photos(photos, account_id, [name for name in deleted if name is not None])


async def save_photo(
    session: AsyncSession,
    photos: PhotoStore,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    data: bytes,
    mime_type: str,
    original: tuple[bytes, str] | None = None,
) -> OpenItem | None:
    """Replace an item's photo and its thumbnail, or return None when the item is missing.
    `original`, the photo's bytes and type before its background was blurred, is kept beside a
    blurred photo; without it the item's photo is no blurred one.

    The new photos are stored before the row names them, and the old ones, the photo and its
    original, are deleted after the commit, so a row never names a missing photo. A failed
    commit deletes the new photos instead.
    """
    if await session.get(Item, (account_id, item_id)) is None:
        return None
    # The encoding and the files come before the write lock, which every other write would wait
    # on while the images are decoded and written.
    prepared = await prepare_photo(data, mime_type)
    prepared_original = None if original is None else await prepare_photo(*original)
    new_files = [await photos.write(account_id, prepared.data, mime_type)]
    try:
        if original is not None and prepared_original is not None:
            new_files.append(await photos.write(account_id, prepared_original.data, original[1]))
        # The lock keeps a concurrent upload or delete from orphaning a photo.
        await lock_database(session)
        item = await session.get(Item, (account_id, item_id), populate_existing=True)
    except Exception:
        await _delete_new(photos, account_id, new_files)
        raise
    if item is None:
        # Deleted while the photos were written
        await _delete_new(photos, account_id, new_files)
        return None
    old_files = photo_files(item)
    item.thumbnail = prepared.thumbnail
    item.photo_file, item.photo_type = new_files[0], mime_type
    item.original_photo_file = new_files[1] if len(new_files) > 1 else None
    saved = open_item(item)
    try:
        await session.commit()
    except Exception:
        await _delete_new(photos, account_id, new_files)
        raise
    await discard_photos(photos, account_id, old_files)
    return saved


async def set_blurred_photo(
    session: AsyncSession,
    photos: PhotoStore,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    photo_file: str,
    blurred: PreparedPhoto,
) -> OpenItem | None:
    """Make `blurred`, the item's photo in `photo_file` with its background blurred, the item's
    photo, in the same type, and keep `photo_file` as its original. Return the item, or None
    when it is missing.

    A photo that was replaced, restored or blurred while the blur ran stays as it is, and the
    blurred one goes. The new file is stored before the row names it, as a replaced photo is.
    """
    mime_type = photo_type(photo_file)
    new_file = await photos.write(account_id, blurred.data, mime_type)
    try:
        await lock_database(session)
        item = await session.get(Item, (account_id, item_id), populate_existing=True)
    except Exception:
        await _delete_new(photos, account_id, [new_file])
        raise
    if item is None or item.photo_file != photo_file or item.original_photo_file is not None:
        await _delete_new(photos, account_id, [new_file])
        saved = None if item is None else open_item(item)
        await session.commit()
        return saved
    item.original_photo_file = photo_file
    item.photo_file, item.photo_type = new_file, mime_type
    item.thumbnail = blurred.thumbnail
    saved = open_item(item)
    try:
        await session.commit()
    except Exception:
        await _delete_new(photos, account_id, [new_file])
        raise
    return saved


async def restore_original_photo(
    session: AsyncSession, photos: PhotoStore, account_id: uuid.UUID, item_id: uuid.UUID
) -> OpenItem | None:
    """Put an item's original photo back in place of the blurred one, with its thumbnail, and
    delete the blurred file after the commit. An item whose photo is not blurred stays as it
    is. Return the item, or None when it is missing or has no photo."""
    item = await session.get(Item, (account_id, item_id))
    if item is None or item.photo_file is None:
        return None
    original = item.original_photo_file
    if original is None:
        saved = open_item(item)
        await session.commit()
        return saved
    # The thumbnail before the write lock, which every other write would wait on meanwhile
    thumbnail = await make_thumbnail(await photos.read(account_id, original))
    await lock_database(session)
    item = await session.get(Item, (account_id, item_id), populate_existing=True)
    if item is None or item.photo_file is None:
        await session.commit()
        return None
    if item.original_photo_file != original:
        # Replaced or restored meanwhile
        saved = open_item(item)
        await session.commit()
        return saved
    blurred_file = item.photo_file
    item.photo_file, item.photo_type = original, photo_type(original)
    item.original_photo_file = None
    item.thumbnail = thumbnail
    saved = open_item(item)
    await session.commit()
    await discard_photos(photos, account_id, [blurred_file])
    return saved


async def _delete_new(photos: PhotoStore, account_id: uuid.UUID, names: list[str]) -> None:
    """Delete the photos that a write stored for a row that will not name them."""
    for name in names:
        await photos.delete(account_id, name)


async def read_thumbnail(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID
) -> bytes | None:
    """An item's thumbnail, or None when the item or its photo is missing."""
    return await session.scalar(
        select(Item.thumbnail).where(Item.account_id == account_id, Item.id == item_id)
    )


async def read_photo(
    session: AsyncSession,
    photos: PhotoStore,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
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


async def read_original_photo(
    session: AsyncSession,
    photos: PhotoStore,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
) -> tuple[bytes, str] | None:
    """The original of an item's blurred photo and its MIME type, or None when the item is
    missing or its photo is not blurred."""
    original = await session.scalar(
        select(Item.original_photo_file).where(Item.account_id == account_id, Item.id == item_id)
    )
    if original is None:
        return None
    return await photos.read(account_id, original), photo_type(original)
