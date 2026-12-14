"""Import: an archive read into the open catalog, through the checks of a save, each of its items
a new one (ADR-0033), added to the catalog's or, with `replace`, in place of them.

Every check of the archive comes before a write. The photos go to the store before the database's
write lock, and the rows in one transaction, so that a refused or failed import adds nothing, and
deletes the photos it wrote; a replacing one deletes the catalog's items in that transaction too,
so the catalog is either the one before or the archive's, and their photos after the commit. The
embeddings come after the commit, with no transaction open during a request, and a failed request
leaves the items without some of their vectors, as a save's failed embedding does.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import batched
from typing import BinaryIO

from anyio import CancelScope, to_thread
from pydantic import ValidationError
from sqlalchemy import delete, insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.archive.document import (
    DOCUMENT_NAME,
    MAX_DOCUMENT_BYTES,
    READABLE_VERSIONS,
    UNKNOWN_PURCHASE_DATE,
    ArchiveItem,
    CatalogDocument,
    DocumentVersion,
)
from app.archive.reading import Archive, open_archive, read_document, read_entry
from app.catalog.content import OpenNote, dump_content
from app.catalog.fields import MAX_NOTES_PER_PERSON
from app.catalog.notes import new_note, read_notes, replace_notes
from app.catalog.photos import PhotoStore, PreparedPhoto, discard_photos, prepare_photo
from app.catalog.schemas import NoteInput
from app.catalog.service import item_content
from app.config import Settings
from app.db import lock_database
from app.errors import ApiError, FieldError
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, OpenRouterEmbeddings
from app.models import Account, Item
from app.schemas import unix_ms
from app.search.functions import RecordEmbedding, store_function_embeddings
from app.search.index import store_embeddings
from app.search.vectors import read_states
from app.uploads import detect_image_type
from app.usage.service import with_usage

# The problems that a refusal lists at most, so that a document broken in every item gets a
# short answer
MAX_PROBLEMS = 100


@dataclass
class StoredPhoto:
    """An item's photo, written to the store, with its thumbnail, and the original of a blurred
    one, also written, whose type its name's extension gives."""

    name: str
    mime_type: str
    thumbnail: bytes
    original: str | None = None

    @property
    def names(self) -> list[str]:
        return [self.name] if self.original is None else [self.name, self.original]


def invalid_catalog(problems: Sequence[FieldError]) -> ApiError:
    """400 `invalid_catalog`, with the problems, each at its place in the document."""
    shown = list(problems[:MAX_PROBLEMS])
    message = "; ".join(f"{problem.field}: {problem.message}" for problem in shown)
    return ApiError("invalid_catalog", message, details=shown)


def _validation_problems(error: ValidationError) -> list[FieldError]:
    # Only where and what, never the input, as with a request's body
    return [
        FieldError(
            field=".".join(str(part) for part in problem["loc"]) or DOCUMENT_NAME,
            code=problem["type"],
            message=problem["msg"],
        )
        for problem in error.errors(include_url=False, include_input=False)
    ]


def parse_document(data: bytes) -> CatalogDocument:
    """The document, of a version this release reads, as a save checks its items, or 400
    `unsupported_catalog_version` or `invalid_catalog`."""
    try:
        version = DocumentVersion.model_validate_json(data).version
    except ValidationError as error:
        raise invalid_catalog(_validation_problems(error)) from None
    if version not in READABLE_VERSIONS:
        *earlier, last = (str(readable) for readable in READABLE_VERSIONS)
        readable = f"{', '.join(earlier)} and {last}" if earlier else last
        raise ApiError(
            "unsupported_catalog_version",
            f"The catalog is of version {version}, and this release reads versions {readable}.",
        )
    try:
        return CatalogDocument.model_validate_json(data)
    except ValidationError as error:
        raise invalid_catalog(_validation_problems(error)) from None


def link_problems(
    document: CatalogDocument, archive: Archive, max_photo_bytes: int
) -> list[FieldError]:
    """The problems of the links within the archive: the items' IDs, each once; the containers
    and the notes' related items, each an item of the archive and not the item itself, as a save
    has them; and the photos and the originals of the blurred ones, each an entry of the archive
    within `max_photo_bytes`, by its declared size, none the same as another, and no original
    without its photo."""
    problems: list[FieldError] = []
    ids: set[uuid.UUID] = set()
    for index, item in enumerate(document.items):
        if item.id in ids:
            message = "Another item of the archive has this ID"
            problems.append(
                FieldError(field=f"items.{index}.id", code="duplicate_item", message=message)
            )
        ids.add(item.id)
    photos: set[str] = set()
    for index, item in enumerate(document.items):
        at = f"items.{index}"
        if item.stored_in:
            container = uuid.UUID(item.stored_in)
            if container == item.id:
                message = "An item cannot hold itself"
                problems.append(
                    FieldError(field=f"{at}.storedIn", code="stored_in_self", message=message)
                )
            elif container not in ids:
                message = "No item of the archive has this ID"
                problems.append(
                    FieldError(field=f"{at}.storedIn", code="unknown_container", message=message)
                )
        problems += _note_problems(item.notes, f"{at}.notes", item.id, ids)
        if item.photo is not None:
            problems += _photo_problems(item.photo, f"{at}.photo", archive, photos, max_photo_bytes)
        if item.original_photo is None:
            continue
        field = f"{at}.originalPhoto"
        if item.photo is None:
            message = "An original needs the photo that was blurred from it"
            problems.append(FieldError(field=field, code="original_without_photo", message=message))
        else:
            problems += _photo_problems(
                item.original_photo, field, archive, photos, max_photo_bytes
            )
    problems += _note_problems(document.profile.notes, "profile.notes", None, ids)
    return problems


def _photo_problems(
    name: str, field: str, archive: Archive, seen: set[str], max_photo_bytes: int
) -> list[FieldError]:
    """The problem of a photo's or an original's entry, if it has one, and `name` added to
    `seen`, the entries of the photos and originals before it."""
    entry = archive.entry(name)
    problems = []
    if name in seen:
        message = "Another photo of the archive has this entry"
        problems.append(FieldError(field=field, code="duplicate_photo", message=message))
    elif entry is None:
        message = "The archive has no entry of this name"
        problems.append(FieldError(field=field, code="missing_photo", message=message))
    elif entry.file_size > max_photo_bytes:
        message = f"The photo is larger than {max_photo_bytes} bytes."
        problems.append(FieldError(field=field, code="image_too_large", message=message))
    seen.add(name)
    return problems


def _note_problems(
    notes: Sequence[NoteInput], at: str, item_id: uuid.UUID | None, ids: set[uuid.UUID]
) -> list[FieldError]:
    problems = []
    for index, note in enumerate(notes):
        if note.related_item_id is None:
            continue
        field = f"{at}.{index}.relatedItemId"
        if note.related_item_id == item_id:
            message = "A note cannot link an item to itself"
            problems.append(FieldError(field=field, code="related_item_self", message=message))
        elif note.related_item_id not in ids:
            message = "No item of the archive has this ID"
            problems.append(FieldError(field=field, code="unknown_related_item", message=message))
    return problems


def _relinked(note: NoteInput, new_ids: dict[uuid.UUID, uuid.UUID]) -> NoteInput:
    """The note with its related item under the item's new ID."""
    if note.related_item_id is None:
        return note
    return note.model_copy(update={"related_item_id": new_ids[note.related_item_id]})


def _with_person_notes(
    stored: Sequence[OpenNote], imported: Sequence[NoteInput]
) -> tuple[list[NoteInput], int]:
    """The notes about the person that the catalog has, then those of the archive that it lacks,
    with how many of those, or 400 `too_many_notes` beyond the limit of a profile."""
    kept = [
        # As they are stored, which a save keeps without checking them again
        NoteInput.model_construct(
            text=note.text, source=note.source, related_item_id=note.related_item_id
        )
        for note in stored
    ]
    present = {(note.text, note.related_item_id) for note in kept}
    added = [note for note in imported if (note.text, note.related_item_id) not in present]
    if len(kept) + len(added) > MAX_NOTES_PER_PERSON:
        raise ApiError(
            "too_many_notes",
            f"The catalog has {len(kept)} notes about the person and the archive adds "
            f"{len(added)}, more than {MAX_NOTES_PER_PERSON} together.",
        )
    return kept + added, len(added)


async def store_photos(
    archive: Archive,
    document: CatalogDocument,
    photos: PhotoStore,
    account_id: uuid.UUID,
) -> dict[int, StoredPhoto]:
    """Write each item's photo to the store, with its thumbnail, and the original of a blurred
    one, by the item's index, as `PUT /api/items/{id}/photo` stores them: by their magic bytes.
    One photo at a time is in memory. A photo that is no image refuses the import with 400
    `invalid_catalog`, and any failure deletes the photos written before it."""
    stored: dict[int, StoredPhoto] = {}
    written: list[str] = []
    try:
        for index, item in enumerate(document.items):
            if item.photo is None:
                continue
            mime_type, prepared = await _prepared(archive, item.photo, f"items.{index}.photo")
            name = await photos.write(account_id, prepared.data, mime_type)
            written.append(name)
            original = None
            if item.original_photo is not None:
                field = f"items.{index}.originalPhoto"
                original_type, original_photo = await _prepared(archive, item.original_photo, field)
                original = await photos.write(account_id, original_photo.data, original_type)
                written.append(original)
            stored[index] = StoredPhoto(name, mime_type, prepared.thumbnail, original)
    except BaseException:
        await delete_photos(photos, account_id, written)
        raise
    return stored


async def _prepared(archive: Archive, name: str, field: str) -> tuple[str, PreparedPhoto]:
    """The photo of the entry `name`, with its type, encoded as the store keeps it, or 400
    `invalid_catalog` at `field`."""
    entry = archive.entry(name)
    assert entry is not None  # link_problems() found it
    data = await to_thread.run_sync(read_entry, archive, entry)
    mime_type = detect_image_type(data)
    try:
        if mime_type is None:
            raise ApiError("unsupported_image", "The photo is not a JPEG, PNG, WebP or GIF file.")
        return mime_type, await prepare_photo(data, mime_type)
    except ApiError as error:
        problem = FieldError(field=field, code=error.code, message=error.message)
        raise invalid_catalog([problem]) from None


async def delete_photos(photos: PhotoStore, account_id: uuid.UUID, names: Iterable[str]) -> None:
    """Delete the photos that a failed import wrote, a cancelled one's too."""
    with CancelScope(shield=True):
        for name in names:
            with suppress(OSError):
                await photos.delete(account_id, name)


def stored_names(stored: dict[int, StoredPhoto]) -> list[str]:
    """The files of the stored photos and originals."""
    return [name for photo in stored.values() for name in photo.names]


def _item_row(
    account_id: uuid.UUID,
    item: ArchiveItem,
    item_id: uuid.UUID,
    new_ids: dict[uuid.UUID, uuid.UUID],
    photo: StoredPhoto | None,
    now: int,
) -> dict[str, object]:
    """The row of a new item from the archive's `item`, under its new ID, without its number."""
    creation_time = min(item.creation_time, now)
    if item.purchase_date == UNKNOWN_PURCHASE_DATE:
        item = item.model_copy(update={"purchase_date": creation_time})
    return {
        "account_id": account_id,
        "id": item_id,
        "creation_time": creation_time,
        "last_edited_time": now,
        "payload": dump_content(item_content(item, [], now)),
        "stored_in": str(new_ids[uuid.UUID(item.stored_in)]) if item.stored_in else "",
        "thumbnail": None if photo is None else photo.thumbnail,
        "photo_file": None if photo is None else photo.name,
        "photo_type": None if photo is None else photo.mime_type,
        "original_photo_file": None if photo is None else photo.original,
    }


async def delete_items(session: AsyncSession, account_id: uuid.UUID) -> list[list[str]]:
    """Delete every item of the account, which takes their notes, the notes linked to them and
    the verdicts on them, and return each one's photo and original, those it has. The caller
    commits, then deletes the photos."""
    rows = await session.execute(
        delete(Item)
        .where(Item.account_id == account_id)
        .returning(Item.photo_file, Item.original_photo_file)
    )
    return [[name for name in row if name is not None] for row in rows]


async def write_catalog(
    session: AsyncSession,
    account_id: uuid.UUID,
    document: CatalogDocument,
    new_ids: dict[uuid.UUID, uuid.UUID],
    photos: dict[int, StoredPhoto],
    *,
    replace: bool = False,
) -> tuple[int, list[list[str]]]:
    """Add the archive's items under `new_ids`, numbered after the catalog's, with their notes
    and `photos`, and the notes about the person that the catalog lacks, in one transaction, and
    return how many of those, with the photos of each item that went, as `delete_items()` returns
    them. With `replace`, the transaction deletes the catalog's items first, and the archive's
    notes about the person take the place of the catalog's, all of them counted. The numbers go
    on after the deleted items', as after a deletion. The rows are made before the write lock,
    which every other write waits on."""
    now = datetime.now(UTC)
    now_ms = unix_ms(now)
    rows = []
    notes = []
    for index, item in enumerate(document.items):
        item_id = new_ids[item.id]
        rows.append(_item_row(account_id, item, item_id, new_ids, photos.get(index), now_ms))
        notes += [
            new_note(account_id, item_id, _relinked(note, new_ids), position, now)
            for position, note in enumerate(item.notes)
        ]
    person_notes = [_relinked(note, new_ids) for note in document.profile.notes]

    await lock_database(session)
    if replace:
        removed = await delete_items(session, account_id)
        merged, added = person_notes, len(person_notes)
    else:
        removed = []
        stored = await read_notes(session, account_id, None)
        merged, added = _with_person_notes(stored, person_notes)
    if rows:
        # The account's next numbers, in the archive's order, as a save takes one
        last = await session.scalar(
            update(Account)
            .where(Account.id == account_id)
            .values(last_item_number=Account.last_item_number + len(rows))
            .returning(Account.last_item_number)
        )
        assert last is not None
        for offset, row in enumerate(rows):
            row["number"] = last - len(rows) + 1 + offset
        await session.execute(insert(Item), rows)
    session.add_all(notes)
    await session.flush()
    if added or replace:
        await replace_notes(session, account_id, None, merged, now)
    await session.commit()
    return added, removed


async def embed_imported(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID],
    record: RecordEmbedding,
) -> None:
    """Embed the imported items, then their functions, up to MAX_TEXTS_PER_REQUEST texts a
    request, as the backfill does, and commit after each, so that no transaction is open during
    a request. `record` gets what each request billed.

    Raises ApiError, after recording what the failed request billed. The vectors of the earlier
    requests stay, and the rest wait for the item's next save or the backfill.
    """
    states = await read_states(session, account_id, item_ids, embeddings.model, lock=False)
    await session.commit()
    for batch in batched(states, MAX_TEXTS_PER_REQUEST, strict=False):
        texts = [state.text for state in batch]
        vectors = await with_usage(embeddings.embed(texts, input_type="document"), record)
        embedded = [
            (state.id, state.text, vector) for state, vector in zip(batch, vectors, strict=True)
        ]
        await store_embeddings(session, account_id, embeddings.model, embedded)
        await session.commit()
    functions = [(state.id, text) for state in states for text in state.functions]
    for batch in batched(functions, MAX_TEXTS_PER_REQUEST, strict=False):
        vectors = await with_usage(
            embeddings.embed([text for _, text in batch], input_type="document"), record
        )
        by_item: dict[uuid.UUID, list[tuple[str, list[float]]]] = defaultdict(list)
        for (item_id, text), vector in zip(batch, vectors, strict=True):
            by_item[item_id].append((text, vector))
        for item_id, pairs in by_item.items():
            await store_function_embeddings(session, account_id, item_id, embeddings.model, pairs)
        await session.commit()


@dataclass
class Imported:
    """What an import added."""

    items: int
    person_notes: int
    # Whether every item and function got its embedding
    embedded: bool


def read_import(file: BinaryIO, max_import_bytes: int) -> tuple[Archive, CatalogDocument]:
    """The archive in `file` with its document, checked as far as neither the store nor the
    database is needed. It reads the file, so the import runs it in a worker thread."""
    archive = open_archive(file, max_import_bytes + MAX_DOCUMENT_BYTES)
    return archive, parse_document(read_document(archive))


async def import_catalog(
    file: BinaryIO,
    session: AsyncSession,
    account_id: uuid.UUID,
    photos: PhotoStore,
    embeddings: OpenRouterEmbeddings,
    settings: Settings,
    record: RecordEmbedding,
    log: dict[str, object],
    *,
    replace: bool = False,
) -> Imported:
    """Import the archive in `file` into the account's catalog, or with `replace` in place of its
    items and its notes about the person: every check first, then the photos to the store, the
    rows in one transaction, and the embeddings. A refusal or a failure before the commit changes
    nothing; a failed embedding leaves the items without some of their vectors, and the answer
    says so. The counts, never the content, go into `log`."""
    archive, document = await to_thread.run_sync(read_import, file, settings.max_import_bytes)
    with archive.zip:
        problems = link_problems(document, archive, settings.max_upload_bytes)
        if problems:
            raise invalid_catalog(problems)
        new_ids = {item.id: uuid.uuid4() for item in document.items}
        if not replace:
            # Refused before a photo is written: the write checks again under the lock
            _with_person_notes(
                await read_notes(session, account_id, None),
                [_relinked(note, new_ids) for note in document.profile.notes],
            )
            await session.commit()
        stored = await store_photos(archive, document, photos, account_id)
    log["import_photos"] = len(stored)
    log["import_originals"] = sum(photo.original is not None for photo in stored.values())
    try:
        person_notes, removed = await write_catalog(
            session, account_id, document, new_ids, stored, replace=replace
        )
    except BaseException:
        await delete_photos(photos, account_id, stored_names(stored))
        raise
    log["import_items"] = len(new_ids)
    if replace:
        log["import_removed_items"] = len(removed)
        await discard_photos(photos, account_id, [name for names in removed for name in names])
    embedded = True
    try:
        await embed_imported(session, embeddings, account_id, list(new_ids.values()), record)
    except ApiError as error:
        embedded = False
        log["embedding_error"] = error.code
    except Exception as error:
        embedded = False
        # Only the type, because a database error's message can hold an account ID
        log["embedding_store_error"] = type(error).__name__
    if not embedded:
        await session.rollback()
    return Imported(len(new_ids), person_notes, embedded)
