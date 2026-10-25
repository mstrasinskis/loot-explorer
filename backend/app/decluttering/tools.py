"""The tools of a decluttering session: two closures that write, bound to the session's account, the
catalog as the turn read it, and the trace. `save_note` adds a note to an item or to the
person, and `start_trial` starts a trial. Each records its call in the trace, and returns an
explicit error result when it fails, so that the model can never mistake a failure for a
write."""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Protocol

from langchain_core.tools import BaseTool, tool
from pydantic import ValidationError

from app.assistant.tools import ToolError, Trace, run_tool
from app.catalog.fields import MAX_NOTES_PER_ITEM, MAX_NOTES_PER_PERSON
from app.catalog.handles import handle, parse_handle
from app.catalog.notes import NotesFull, append_note
from app.catalog.schemas import NoteInput
from app.catalog.service import find_item
from app.crypto import Key
from app.db import SessionFactory
from app.decluttering.rendering import CatalogItem
from app.decluttering.trials import MAX_TRIAL_DAYS, TrialProblem, start_trial
from app.schemas import unix_ms
from app.search.index import drop_stale_vectors


@dataclass(frozen=True)
class SavedNote:
    """A note that `save_note` wrote, or found there already."""

    text: str
    item_id: uuid.UUID | None
    related_item_id: uuid.UUID | None


@dataclass(frozen=True)
class StartedTrial:
    """A trial that `start_trial` started."""

    id: uuid.UUID
    item_id: uuid.UUID
    ends_on: date
    substitutes: str


class DeclutteringWriter(Protocol):
    """Where the tools write: the catalog, or a record of the script's."""

    async def save_note(self, item_id: uuid.UUID | None, note: NoteInput) -> None:
        """Add the note to the item, or to the person for no item. Raises NotesFull."""
        ...

    async def start_trial(self, item_id: uuid.UUID, days: int, substitutes: str) -> StartedTrial:
        """Start a trial without the item. Raises TrialProblem."""
        ...


@dataclass
class DeclutteringToolContext:
    """What a turn's tools are bound to: the catalog as the turn's prompt read it, with the
    item of each number, the items in a trial, which a trial started this turn joins, the
    writer, the trace, and whether the person has said anything yet: the opening turn runs on
    a line the app wrote, so nothing in it can be a fact the person stated or their agreement
    to a trial, and the tools write nothing then. The tools append what they wrote, one at a
    time: the agent runs the calls of one model turn at once, and the lock puts them in their
    order, so that two notes on an item get their own positions."""

    items: Mapping[uuid.UUID, CatalogItem]
    in_trial: set[uuid.UUID]
    writer: DeclutteringWriter
    trace: Trace
    person_spoke: bool
    saved_notes: list[SavedNote] = field(default_factory=list)
    trials: list[StartedTrial] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    numbers: dict[int, uuid.UUID] = field(init=False)

    def __post_init__(self) -> None:
        self.numbers = {item.number: item.id for item in self.items.values()}


def build_tools(context: DeclutteringToolContext) -> list[BaseTool]:
    """The two tools, bound to `context`. Their docstrings are what the model reads."""

    @tool
    async def save_note(
        text: str, item_id: str | None = None, related_item_id: str | None = None
    ) -> str:
        """Save a fact that the person stated, in their words, as a note: on the item `item_id`,
        or about the person when `item_id` is null. `related_item_id` is the ID of another item
        that the fact is about, such as the item that stands in for this one, or null. The IDs
        are the catalog's, such as 23K. A note that is there already is not saved twice. The
        result says what was saved, or why nothing was."""
        arguments = {"text": text, "item_id": item_id, "related_item_id": related_item_id}
        given = {name: value for name, value in arguments.items() if value is not None}
        return await run_tool(
            context.trace, "save_note", given, _save_note(context, text, item_id, related_item_id)
        )

    @tool
    async def start_trial(item_id: str, days: int, substitute_ids: list[str]) -> str:
        """Start a trial: the person lives without the item `item_id` for `days` days, from
        today, with the items `substitute_ids` standing in for it, which can be empty. The IDs
        are the catalog's, such as 23K. Only when the person agreed to this trial. The result
        says the trial's last day, or why it did not start."""
        arguments = {"item_id": item_id, "days": days, "substitute_ids": substitute_ids}
        return await run_tool(
            context.trace,
            "start_trial",
            arguments,
            _start_trial(context, item_id, days, substitute_ids),
        )

    return [save_note, start_trial]


def _require_person(context: DeclutteringToolContext, written: str) -> None:
    """A ToolError in the opening turn, before the person has said anything."""
    if not context.person_spoke:
        raise ToolError(
            f"No {written}: the person has not said anything yet. Ask them first, and write "
            "only what they say."
        )


def _item_of(context: DeclutteringToolContext, text: str, name: str) -> CatalogItem:
    """The item that the handle `text` names, or a ToolError: a text that is no handle, or whose
    check letter does not fit its digits, as a miscopied one, and a handle of no item."""
    number = parse_handle(text)
    if number is None:
        raise ToolError(f"{name} must be an item ID, as the catalog lists them.")
    item_id = context.numbers.get(number)
    if item_id is None:
        raise ToolError(f"{name}: no item of the catalog has the ID {handle(number)}.")
    return context.items[item_id]


async def _save_note(
    context: DeclutteringToolContext, text: str, item_id: str | None, related_item_id: str | None
) -> tuple[dict[str, Any], str]:
    async with context.lock:
        return await _save_note_now(context, text, item_id, related_item_id)


async def _save_note_now(
    context: DeclutteringToolContext, text: str, item_id: str | None, related_item_id: str | None
) -> tuple[dict[str, Any], str]:
    _require_person(context, "note was saved")
    item = None if item_id is None else _item_of(context, item_id, "item_id")
    related = (
        None if related_item_id is None else _item_of(context, related_item_id, "related_item_id")
    )
    if item is not None and related is not None and related.id == item.id:
        raise ToolError("related_item_id must be another item than item_id.")
    try:
        note = NoteInput(
            text=text,
            source="decluttering",
            related_item_id=None if related is None else related.id,
        )
    except ValidationError as error:
        raise ToolError(f"The note was not saved: {error.errors()[0]['msg']}.") from None
    try:
        await context.writer.save_note(None if item is None else item.id, note)
    except NotesFull:
        limit = MAX_NOTES_PER_PERSON if item is None else MAX_NOTES_PER_ITEM
        about = "The person" if item is None else "The item"
        raise ToolError(f"{about} has {limit} notes already, the most it can have.") from None
    saved = SavedNote(note.text, None if item is None else item.id, note.related_item_id)
    context.saved_notes.append(saved)
    result = {
        "saved": {
            "text": saved.text,
            "about": "the person" if item is None else item.name,
            "relatedItem": None if related is None else related.name,
        }
    }
    return result, "1 note"


async def _start_trial(
    context: DeclutteringToolContext, item_id: str, days: int, substitute_ids: list[str]
) -> tuple[dict[str, Any], str]:
    async with context.lock:
        return await _start_trial_now(context, item_id, days, substitute_ids)


async def _start_trial_now(
    context: DeclutteringToolContext, item_id: str, days: int, substitute_ids: list[str]
) -> tuple[dict[str, Any], str]:
    _require_person(context, "trial was started")
    item = _item_of(context, item_id, "item_id")
    if not 1 <= days <= MAX_TRIAL_DAYS:
        raise ToolError(f"A trial runs 1 to {MAX_TRIAL_DAYS} days.")
    if item.id in context.in_trial:
        raise ToolError(f"{item.name} is in a trial already.")
    substitutes: list[CatalogItem] = []
    for text in substitute_ids:
        substitute = _item_of(context, text, "substitute_ids")
        if substitute.id == item.id:
            raise ToolError("The item cannot stand in for itself.")
        if substitute.id in context.in_trial:
            raise ToolError(f"{substitute.name} is in a trial, so it stands in for nothing.")
        if substitute.id not in {found.id for found in substitutes}:
            substitutes.append(substitute)
    names = ", ".join(substitute.name for substitute in substitutes)
    try:
        started = await context.writer.start_trial(item.id, days, names)
    except TrialProblem as error:
        raise ToolError(str(error)) from None
    context.in_trial.add(item.id)
    context.trials.append(started)
    result = {
        "started": {
            "item": item.name,
            "endsOn": started.ends_on.isoformat(),
            "substitutes": names,
        }
    }
    return result, "1 trial"


@dataclass
class CatalogWriter:
    """The writer of the app's sessions: each write in a session of its own, committed at once,
    so that a note or a trial stays when the turn fails after it. An item that gets a note is
    embedded again after the turn: the writer collects the text to embed."""

    open_session: SessionFactory
    account_id: uuid.UUID
    key: Key
    session_id: uuid.UUID
    embedding_model: str
    now: datetime
    to_embed: dict[uuid.UUID, str] = field(default_factory=dict)

    async def save_note(self, item_id: uuid.UUID | None, note: NoteInput) -> None:
        async with self.open_session() as session:
            limit = MAX_NOTES_PER_PERSON if item_id is None else MAX_NOTES_PER_ITEM
            await append_note(session, self.account_id, item_id, note, limit, self.now)
            if item_id is not None:
                item = await find_item(session, self.account_id, item_id)
                if item is not None:
                    await session.refresh(item, ["notes"])
                    item.last_edited_time = unix_ms(self.now)
                    text = await drop_stale_vectors(session, self.key, item, self.embedding_model)
                    if text is not None:
                        self.to_embed[item_id] = text
            await session.commit()

    async def start_trial(self, item_id: uuid.UUID, days: int, substitutes: str) -> StartedTrial:
        async with self.open_session() as session:
            trial = await start_trial(
                session, self.account_id, item_id, days, substitutes, self.now, self.session_id
            )
            started = StartedTrial(trial.id, trial.item_id, trial.ends_on, trial.substitutes)
            await session.commit()
        return started
