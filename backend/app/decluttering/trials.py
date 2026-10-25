"""The trials of decluttering: the person lives without an item until a day, with the
substitutes they named, and ends the trial with an outcome. An item has one active trial at
most, and stays in the catalog whatever the outcome. The substitutes are sealed by the
account's key in the trial's row (ADR-0028). Every query filters by the account."""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.catalog.content import OpenNote
from app.catalog.fields import MAX_NOTES_PER_ITEM
from app.catalog.notes import append_note
from app.catalog.schemas import NoteInput
from app.catalog.service import find_item
from app.crypto import Key, place, seal, unseal
from app.decluttering.rendering import ActiveTrial
from app.decluttering.schemas import NEED_NOTE_PREFIX
from app.errors import FieldError
from app.models import Item, Trial

# A trial runs a day at least, and at most this many.
MAX_TRIAL_DAYS = 365


class TrialProblem(Exception):
    """A trial that cannot start, with the reason, for the person."""


def end_date_problem(ends_on: date, today: date, field: str) -> FieldError | None:
    """The problem of a trial's last day, at `field` of the request: today or earlier, or more
    than MAX_TRIAL_DAYS ahead."""
    if ends_on <= today:
        message = "The last day must be after today"
        return FieldError(field=field, code="trial_end_not_ahead", message=message)
    if ends_on > today + timedelta(days=MAX_TRIAL_DAYS):
        message = f"A trial runs at most {MAX_TRIAL_DAYS} days"
        return FieldError(field=field, code="trial_too_long", message=message)
    return None


def _active(account_id: uuid.UUID) -> tuple[object, ...]:
    return (Trial.account_id == account_id, Trial.ended_at.is_(None))


_ITEM_OF_TRIAL = and_(Item.account_id == Trial.account_id, Item.id == Trial.item_id)


def _substitutes_place(trial_id: uuid.UUID) -> bytes:
    return place("trials", "substitutes", trial_id)


def open_substitutes(key: Key, trial: Trial) -> str:
    """The substitutes that `start_trial()` sealed. Raises SealError."""
    return unseal(key, trial.substitutes, _substitutes_place(trial.id)).decode()


async def start_trial(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    days: int,
    substitutes: str,
    now: datetime,
    session_id: uuid.UUID | None = None,
) -> Trial:
    """Start a trial of `days` days without the item, from today, in the decluttering session
    `session_id` if one started it. The caller commits.

    Raises TrialProblem when `days` is not 1 to MAX_TRIAL_DAYS, the item is not the account's,
    or the item is in a trial already.
    """
    if not 1 <= days <= MAX_TRIAL_DAYS:
        raise TrialProblem(f"A trial runs 1 to {MAX_TRIAL_DAYS} days.")
    item = await find_item(session, key, account_id, item_id)
    if item is None:
        raise TrialProblem("No item has this ID.")
    running = await session.scalar(
        select(Trial.id).where(*_active(account_id), Trial.item_id == item_id)
    )
    if running is not None:
        raise TrialProblem(f"{item.name} is in a trial already.")
    trial_id = uuid.uuid4()
    trial = Trial(
        id=trial_id,
        account_id=account_id,
        item_id=item_id,
        session_id=session_id,
        started_at=now,
        ends_on=now.date() + timedelta(days=days),
        substitutes=seal(key, substitutes.encode(), _substitutes_place(trial_id)),
        outcome=None,
        ended_at=None,
    )
    session.add(trial)
    await session.flush()
    return trial


async def list_active_trials(
    session: AsyncSession, account_id: uuid.UUID
) -> list[tuple[Trial, Item]]:
    """The active trials with their items, the one that ends first at the top."""
    rows = await session.execute(
        select(Trial, Item)
        .join(Item, _ITEM_OF_TRIAL)
        .where(*_active(account_id))
        .order_by(Trial.ends_on, Trial.started_at, Trial.id)
    )
    return [(trial, item) for trial, item in rows.tuples()]


async def active_trials(
    session: AsyncSession, key: Key, account_id: uuid.UUID
) -> list[ActiveTrial]:
    """The active trials as the prompts read them."""
    return [
        ActiveTrial(trial.item_id, trial.ends_on, open_substitutes(key, trial))
        for trial, _item in await list_active_trials(session, account_id)
    ]


async def find_active_trial(
    session: AsyncSession, account_id: uuid.UUID, trial_id: uuid.UUID
) -> tuple[Trial, Item] | None:
    """The trial with its item, or None for a trial that is not the account's or has ended."""
    row = (
        await session.execute(
            select(Trial, Item)
            .join(Item, _ITEM_OF_TRIAL)
            .where(*_active(account_id), Trial.id == trial_id)
        )
    ).first()
    return None if row is None else (row[0], row[1])


async def record_need(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    what: str,
    now: datetime,
) -> OpenNote:
    """Write what the item was needed for as a note on it, the person's words after today's
    date, with the source `user`. The same words on the same day add no second note. The
    caller commits.

    Raises NotesFull when the item has MAX_NOTES_PER_ITEM notes already.
    """
    text = NEED_NOTE_PREFIX.format(date=now.date().isoformat()) + what
    note = NoteInput(text=text, source="user", related_item_id=None)
    return await append_note(session, key, account_id, item_id, note, MAX_NOTES_PER_ITEM, now)


def extend_trial(trial: Trial, ends_on: date) -> None:
    """Move the trial's last day. The caller checks the day with `end_date_problem()` and
    commits."""
    trial.ends_on = ends_on


def end_trial(trial: Trial, outcome: str, now: datetime) -> None:
    """End the trial with `keep` or `part`. The item stays either way. The caller commits."""
    trial.outcome = outcome
    trial.ended_at = now
