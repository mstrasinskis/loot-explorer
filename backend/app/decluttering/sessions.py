"""The decluttering sessions: a session's row with its turns, as the API returns them,
a turn's run: the agent on the session's target, with the catalog as it is now, its tools
writing the catalog, and the turn to store after, and the items that the outcomes settle. The
target and the turns are sealed by the account's key in the session's row (ADR-0028). Every
query filters by the account."""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from sqlalchemy import Row, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import Trace
from app.config import Settings
from app.crypto import Key, place, seal_json, unseal_json
from app.db import SessionFactory
from app.decluttering.agent import Catalog, run_turn, turn_message
from app.decluttering.catalog import read_catalog
from app.decluttering.schemas import (
    DeclutteringMessage,
    DeclutteringSession,
    DeclutteringSessionSummary,
    DeclutteringTurn,
    SessionOutcome,
    Target,
)
from app.decluttering.tools import CatalogWriter
from app.decluttering.trials import active_trials
from app.schemas import Usage, unix_ms

# A turn's history holds this many of the session's last turns. The prompt holds the catalog
# with the notes that the earlier turns saved, so the agent loses little.
MAX_REPLAYED_TURNS = 10
# An item that a session skipped is no target again for this long.
SKIP_DAYS = 30


def _place(column: str, session_id: uuid.UUID) -> bytes:
    return place("decluttering_sessions", column, session_id)


def open_target(key: Key, stored: models.DeclutteringSession) -> Target:
    """Raises SealError."""
    return Target.model_validate(unseal_json(key, stored.target, _place("target", stored.id)))


def _messages(key: Key, stored: models.DeclutteringSession) -> list[dict[str, Any]]:
    return unseal_json(key, stored.messages, _place("messages", stored.id))


def open_messages(key: Key, stored: models.DeclutteringSession) -> list[DeclutteringMessage]:
    """The session's turns, in their order. Raises SealError."""
    return [DeclutteringMessage.model_validate(message) for message in _messages(key, stored)]


async def create_session(
    session: AsyncSession, key: Key, account_id: uuid.UUID, target: Target, now: datetime
) -> models.DeclutteringSession:
    """A new open session on `target`, without turns. The caller commits."""
    session_id = uuid.uuid4()
    stored = models.DeclutteringSession(
        id=session_id,
        account_id=account_id,
        item_id=target.item_id,
        created_at=now,
        updated_at=now,
        status="open",
        target=seal_json(key, target.model_dump(mode="json"), _place("target", session_id)),
        messages=seal_json(key, [], _place("messages", session_id)),
        outcome=None,
    )
    session.add(stored)
    await session.flush()
    return stored


async def find_open_session(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID
) -> models.DeclutteringSession | None:
    """The account's open session on the item, the last updated when there are several."""
    return await session.scalar(
        select(models.DeclutteringSession)
        .where(
            models.DeclutteringSession.account_id == account_id,
            models.DeclutteringSession.item_id == item_id,
            models.DeclutteringSession.status == "open",
        )
        .order_by(models.DeclutteringSession.updated_at.desc(), models.DeclutteringSession.id)
        .limit(1)
    )


def _unedited_since(rows: Iterable[Row[tuple[uuid.UUID, datetime, int]]]) -> set[uuid.UUID]:
    """The items of the rows, each an item's ID, a time and the item's `last_edited_time`, that
    were not edited after that time. The edit time is Unix milliseconds, so they are compared
    here."""
    return {
        item_id for item_id, decided_at, edited_time in rows if edited_time <= unix_ms(decided_at)
    }


async def settled_items(
    session: AsyncSession, account_id: uuid.UUID, now: datetime
) -> set[uuid.UUID]:
    """The items that no run targets: those a session is open on, those a session was closed on
    with `keep`, and those whose trial ended, with either outcome, as long as the item was not
    edited since, and those a session was closed on with `skip` within SKIP_DAYS. Nothing keeps
    them from replacing others."""
    decided = models.DeclutteringSession
    discussed = select(decided.item_id).where(
        decided.account_id == account_id, decided.status == "open"
    )
    kept = (
        select(decided.item_id, decided.updated_at, models.Item.last_edited_time)
        .join(
            models.Item,
            and_(models.Item.account_id == decided.account_id, models.Item.id == decided.item_id),
        )
        .where(decided.account_id == account_id, decided.outcome == "keep")
    )
    skipped = select(decided.item_id).where(
        decided.account_id == account_id,
        decided.outcome == "skip",
        decided.updated_at > now - timedelta(days=SKIP_DAYS),
    )
    tried = (
        select(models.Trial.item_id, models.Trial.ended_at, models.Item.last_edited_time)
        .join(
            models.Item,
            and_(
                models.Item.account_id == models.Trial.account_id,
                models.Item.id == models.Trial.item_id,
            ),
        )
        .where(models.Trial.account_id == account_id, models.Trial.ended_at.is_not(None))
    )
    settled: set[uuid.UUID] = set()
    for query in (discussed, skipped):
        settled.update(await session.scalars(query))
    for query in (kept, tried):
        settled |= _unedited_since(await session.execute(query))
    return settled


async def list_sessions(
    session: AsyncSession, account_id: uuid.UUID
) -> list[models.DeclutteringSession]:
    """The account's sessions, the open ones first, the last updated at the top of each part."""
    rows = await session.scalars(
        select(models.DeclutteringSession)
        .where(models.DeclutteringSession.account_id == account_id)
        .order_by(
            models.DeclutteringSession.status.desc(),
            models.DeclutteringSession.updated_at.desc(),
            models.DeclutteringSession.id,
        )
    )
    return list(rows)


async def find_session(
    session: AsyncSession, account_id: uuid.UUID, session_id: uuid.UUID
) -> models.DeclutteringSession | None:
    stored = await session.get(models.DeclutteringSession, session_id)
    return stored if stored is not None and stored.account_id == account_id else None


def history(
    key: Key, stored: models.DeclutteringSession, handles: Mapping[uuid.UUID, str]
) -> list[BaseMessage]:
    """The session's last turns as the agent's history: the person's text, then the turn, with
    the items by their handles, `handles`."""
    messages: list[BaseMessage] = []
    for message in open_messages(key, stored)[-MAX_REPLAYED_TURNS:]:
        messages.append(HumanMessage(message.text))
        messages.append(turn_message(message.turn, handles))
    return messages


def append_turn(
    key: Key,
    stored: models.DeclutteringSession,
    text: str,
    turn: DeclutteringTurn,
    usage: Usage | None,
    now: datetime,
) -> None:
    """Add the exchange to the session, with what the turn billed. The caller commits."""
    message = DeclutteringMessage(text=text, turn=turn, usage=usage)
    messages = [*_messages(key, stored), message.model_dump(mode="json")]
    stored.messages = seal_json(key, messages, _place("messages", stored.id))
    stored.updated_at = now


def close_session(
    stored: models.DeclutteringSession, outcome: SessionOutcome | None, now: datetime
) -> None:
    """Close the session with the person's decision, once: a closed session keeps its outcome.
    The caller commits."""
    if stored.status != "closed":
        stored.status = "closed"
        stored.outcome = outcome
        stored.updated_at = now


def summary_response(key: Key, stored: models.DeclutteringSession) -> DeclutteringSessionSummary:
    return DeclutteringSessionSummary(
        id=stored.id,
        status=stored.status,  # type: ignore[arg-type]  # the column holds the Literal's values
        created_at=unix_ms(stored.created_at),
        updated_at=unix_ms(stored.updated_at),
        target=open_target(key, stored),
        outcome=stored.outcome,  # type: ignore[arg-type]  # the column holds the Literal's values
    )


def session_response(key: Key, stored: models.DeclutteringSession) -> DeclutteringSession:
    return DeclutteringSession(
        **summary_response(key, stored).model_dump(), messages=open_messages(key, stored)
    )


@dataclass
class TurnOutcome:
    """A turn that ran: what to store and return, and the items to embed again, with their
    text, because a note was added to them."""

    turn: DeclutteringTurn
    to_embed: dict[uuid.UUID, str]


async def run_session_turn(
    session: AsyncSession,
    stored: models.DeclutteringSession,
    text: str,
    *,
    model: BaseChatModel,
    settings: Settings,
    open_session: SessionFactory,
    key: Key,
    embedding_model: str,
    trace: Trace,
    tracer: BaseCallbackHandler | None,
    run_id: uuid.UUID,
    now: datetime,
) -> TurnOutcome:
    """Run the agent on the person's text, after the session's last turns, with the catalog as
    it is now: the target with its replacements as the session stored them, every item with its
    notes, and the active trials. The tools write the catalog as they run, each write committed
    on its own, so a note or a trial stays when the turn fails after it. The turn is not stored
    here: the caller appends it.

    The read's transaction ends before the model call (ADR-0033). Raises ApiError as
    `run_turn()` does.
    """
    target = open_target(key, stored)
    items, profile_notes = await read_catalog(session, key, stored.account_id)
    trials = await active_trials(session, key, stored.account_id)
    await session.commit()
    writer = CatalogWriter(open_session, stored.account_id, key, stored.id, embedding_model, now)
    catalog = Catalog(items, profile_notes, trials)
    turn = await run_turn(
        model,
        settings,
        target,
        catalog,
        now.date(),
        [*history(key, stored, catalog.handles), HumanMessage(text)],
        writer,
        trace,
        tracer=tracer,
        run_id=run_id,
    )
    return TurnOutcome(turn, writer.to_embed)
