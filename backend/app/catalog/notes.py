"""The notes of an item, or of the person: how a save checks their links and replaces their
list, and how decluttering adds one. Each note's text is sealed by the account's key in its row
(app/catalog/content.py)."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import OpenNote, open_note, seal_note_text
from app.catalog.schemas import NoteInput
from app.crypto import Key
from app.errors import FieldError
from app.models import Item, Note


class NotesFull(Exception):
    """The list has its limit of notes."""


def _owned_by(account_id: uuid.UUID, item_id: uuid.UUID | None) -> tuple[object, ...]:
    """The filter of an item's notes, or of the person's for no item."""
    of_item = Note.item_id.is_(None) if item_id is None else Note.item_id == item_id
    return (Note.account_id == account_id, of_item)


async def read_notes(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID | None
) -> list[OpenNote]:
    """The item's notes, or the person's for no item, opened, in their order."""
    notes = await session.scalars(
        select(Note).where(*_owned_by(account_id, item_id)).order_by(Note.position)
    )
    return [open_note(key, note) for note in notes]


def new_note(
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID | None,
    note: NoteInput,
    position: int,
    now: datetime,
) -> Note:
    """A new row of the note at `position` in its list, its text sealed, which the caller adds."""
    note_id = uuid.uuid4()
    return Note(
        id=note_id,
        account_id=account_id,
        item_id=item_id,
        related_item_id=note.related_item_id,
        position=position,
        text=seal_note_text(key, note_id, note.text),
        source=note.source,
        created_at=now,
    )


async def related_item_problems(
    session: AsyncSession,
    account_id: uuid.UUID,
    notes: Sequence[NoteInput],
    item_id: uuid.UUID | None,
) -> list[FieldError]:
    """The problems of the notes' links, each at the note's `relatedItemId` in the request body:
    a link to the item itself, or to an item that is not the account's. The foreign keys
    enforce the same in the database, without saying which note."""
    wanted = {note.related_item_id for note in notes} - {None, item_id}
    found: set[uuid.UUID | None] = set()
    if wanted:
        found = set(
            await session.scalars(
                select(Item.id).where(Item.account_id == account_id, Item.id.in_(wanted))
            )
        )
    problems = []
    for index, note in enumerate(notes):
        if note.related_item_id is None:
            continue
        field = f"body.notes.{index}.relatedItemId"
        if note.related_item_id == item_id:
            message = "A note cannot link an item to itself"
            problems.append(FieldError(field=field, code="related_item_self", message=message))
        elif note.related_item_id not in found:
            message = "No item has this ID"
            problems.append(FieldError(field=field, code="unknown_related_item", message=message))
    return problems


async def replace_notes(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID | None,
    notes: Sequence[NoteInput],
    now: datetime,
) -> None:
    """Make the item's notes, or the person's for no item, the given list, in its order.

    A note whose text and related item are already there keeps its row, with its source and its
    creation time, so an edited text is a new note, written now, with the source that the client
    gives it. The notes that the list lacks are deleted. The caller commits.
    """
    owned = _owned_by(account_id, item_id)
    stored = {
        (open_note(key, note).text, note.related_item_id): note
        for note in await session.scalars(select(Note).where(*owned))
    }
    kept: list[uuid.UUID] = []
    added: list[Note] = []
    for position, note in enumerate(notes):
        row = stored.get((note.text, note.related_item_id))
        if row is None:
            added.append(new_note(key, account_id, item_id, note, position, now))
        else:
            row.position = position
            kept.append(row.id)
    # Before the new rows are added, so that the delete cannot take them
    await session.execute(delete(Note).where(*owned, Note.id.not_in(kept)))
    session.add_all(added)
    await session.flush()


async def append_note(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID | None,
    note: NoteInput,
    limit: int,
    now: datetime,
) -> OpenNote:
    """Add the note at the end of the item's notes, or of the person's for no item, and return
    it, opened: the note with its text and related item that is there already, which stays as it
    is, or a new one. The caller checks the note's link and commits.

    Raises NotesFull when the list has `limit` notes.
    """
    stored = await read_notes(session, key, account_id, item_id)
    for opened in stored:
        if (opened.text, opened.related_item_id) == (note.text, note.related_item_id):
            return opened
    if len(stored) >= limit:
        raise NotesFull
    row = new_note(key, account_id, item_id, note, len(stored), now)
    session.add(row)
    await session.flush()
    return open_note(key, row)
