"""Export: the account's catalog as an archive, built while it streams, so that it never lies on
the server's disk and holds one photo at a time in memory."""

import io
import uuid
import zipfile
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath

from anyio import to_thread
from sqlalchemy.ext.asyncio import AsyncSession

from app.archive.document import (
    DOCUMENT_NAME,
    PHOTO_FOLDER,
    VERSION,
    ArchiveItem,
    CatalogDocument,
)
from app.catalog.content import OpenItem, OpenNote
from app.catalog.notes import read_notes
from app.catalog.photos import PhotoStore
from app.catalog.schemas import FunctionInput, NoteInput
from app.catalog.service import list_items
from app.profile.schemas import ProfileInput


@dataclass
class Catalog:
    """What an export holds, as it was read: the items in the order of their numbers, and the
    notes about the person."""

    items: list[OpenItem]
    person_notes: list[OpenNote]


async def read_catalog(session: AsyncSession, account_id: uuid.UUID) -> Catalog:
    """The account's catalog, in a transaction that ends before the archive streams."""
    items = sorted(await list_items(session, account_id), key=lambda item: item.number)
    person_notes = await read_notes(session, account_id, None)
    await session.commit()
    return Catalog(items, person_notes)


def _note(note: OpenNote) -> NoteInput:
    return NoteInput(text=note.text, source=note.source, related_item_id=note.related_item_id)


def catalog_document(
    catalog: Catalog, photos: dict[uuid.UUID, str], originals: dict[uuid.UUID, str]
) -> CatalogDocument:
    """The document of the catalog, with `photos` and `originals`, the name of each item's photo
    in the archive and of the original of its blurred one. A container outside the catalog, which
    only a client's own request leaves, goes as none."""
    ids = {item.id for item in catalog.items}
    items = [
        ArchiveItem(
            id=item.id,
            name=item.name,
            notes=[_note(note) for note in item.notes],
            functions=[
                FunctionInput(text=function.text, source=function.source)
                for function in item.functions
            ],
            colors=item.colors,
            purchase_date=item.purchase_date,
            purchase_price=item.purchase_price,
            annual_upkeep=item.annual_upkeep,
            days_between_uses=item.days_between_uses,
            stored_in=item.stored_in if item.stored_in and uuid.UUID(item.stored_in) in ids else "",
            is_container=item.is_container,
            category=item.category,
            mark=item.mark,
            quantity=item.quantity,
            creation_time=item.creation_time,
            photo=photos.get(item.id),
            original_photo=originals.get(item.id),
        )
        for item in catalog.items
    ]
    profile = ProfileInput(notes=[_note(note) for note in catalog.person_notes])
    return CatalogDocument(version=VERSION, items=items, profile=profile)


class _Chunks:
    """The file that the archive writes, from which the stream takes the bytes of each entry once
    it is complete. It keeps them until then, so that zipfile can go back to write the entry's
    sizes into its header, as in a file, and the archive needs no data descriptors."""

    def __init__(self) -> None:
        self._taken = 0
        self._pending = io.BytesIO()

    def write(self, data: bytes) -> int:
        return self._pending.write(data)

    def tell(self) -> int:
        return self._taken + self._pending.tell()

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence != io.SEEK_SET:
            raise OSError("Only a seek from the start")
        return self._taken + self._pending.seek(offset - self._taken)

    def flush(self) -> None:
        pass

    def take(self) -> bytes:
        data = self._pending.getvalue()
        self._taken += len(data)
        self._pending = io.BytesIO()
        return data


def _entry(name: str, method: int, now: datetime) -> zipfile.ZipInfo:
    entry = zipfile.ZipInfo(name, date_time=now.timetuple()[:6])
    entry.compress_type = method
    # rw-r--r--, as a file that a person saved
    entry.external_attr = 0o644 << 16
    return entry


async def archive_chunks(
    catalog: Catalog,
    photos: PhotoStore,
    account_id: uuid.UUID,
    log: dict[str, object],
) -> AsyncIterator[bytes]:
    """The archive of `catalog`, an entry at a time: the photos, each with the original of a
    blurred one, stored as they are, since they are compressed already, then the document,
    deflated, and the central directory.

    A photo that the store no longer has, deleted with its item since the catalog was read, is
    left out, and its item goes without one, and without its original. The counts of the photos
    and of the originals go into `log`.
    """
    now = datetime.now(UTC)
    chunks = _Chunks()
    names: dict[uuid.UUID, str] = {}
    originals: dict[uuid.UUID, str] = {}
    # typeshed asks a written file for close(), which zipfile never calls on one it was given.
    with zipfile.ZipFile(chunks, "w") as archive:  # ty: ignore[no-matching-overload]
        for item in catalog.items:
            if item.photo_file is None:
                continue
            try:
                data = await photos.read(account_id, item.photo_file)
            except FileNotFoundError:
                continue
            name = f"{PHOTO_FOLDER}/{item.id}{PurePosixPath(item.photo_file).suffix}"
            entry = _entry(name, zipfile.ZIP_STORED, now)
            await to_thread.run_sync(archive.writestr, entry, data)
            names[item.id] = name
            log["export_photos"] = len(names)
            yield chunks.take()
            if item.original_photo_file is None:
                continue
            try:
                data = await photos.read(account_id, item.original_photo_file)
            except FileNotFoundError:
                continue
            suffix = PurePosixPath(item.original_photo_file).suffix
            name = f"{PHOTO_FOLDER}/{item.id}-original{suffix}"
            entry = _entry(name, zipfile.ZIP_STORED, now)
            await to_thread.run_sync(archive.writestr, entry, data)
            originals[item.id] = name
            log["export_originals"] = len(originals)
            yield chunks.take()
        document = catalog_document(catalog, names, originals).model_dump_json(indent=2).encode()
        entry = _entry(DOCUMENT_NAME, zipfile.ZIP_DEFLATED, now)
        await to_thread.run_sync(archive.writestr, entry, document)
        yield chunks.take()
    yield chunks.take()
