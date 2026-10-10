"""The notes of an item, or of the person: how a save replaces their list."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.schemas import NoteInput
from app.models import Note


def _owned_by(account_id: uuid.UUID, item_id: uuid.UUID | None) -> tuple[object, ...]:
    """The filter of an item's notes, or of the person's for no item."""
    of_item = Note.item_id.is_(None) if item_id is None else Note.item_id == item_id
    return (Note.account_id == account_id, of_item)


async def replace_notes(
    session: AsyncSession,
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
        (note.text, note.related_item_id): note
        for note in await session.scalars(select(Note).where(*owned))
    }
    kept: list[uuid.UUID] = []
    added: list[Note] = []
    for position, note in enumerate(notes):
        row = stored.get((note.text, note.related_item_id))
        if row is None:
            added.append(
                Note(
                    id=uuid.uuid4(),
                    account_id=account_id,
                    item_id=item_id,
                    related_item_id=note.related_item_id,
                    position=position,
                    text=note.text,
                    source=note.source,
                    created_at=now,
                )
            )
        else:
            row.position = position
            kept.append(row.id)
    # Before the new rows are added, so that the delete cannot take them
    await session.execute(delete(Note).where(*owned, Note.id.not_in(kept)))
    session.add_all(added)
    await session.flush()
