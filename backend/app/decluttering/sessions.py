"""The decluttering sessions: a session's row with its turns, as the API returns them,
and a turn's run: the agent on the session's group, with the catalog as it is now, its tools
writing the catalog, and the turn to store after. Every query filters by the account."""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import Trace
from app.config import Settings
from app.db import SessionFactory
from app.decluttering.agent import Catalog, run_turn, turn_message
from app.decluttering.analyses import read_catalog
from app.decluttering.schemas import (
    DeclutteringGroup,
    DeclutteringMessage,
    DeclutteringSession,
    DeclutteringSessionSummary,
    DeclutteringTurn,
)
from app.decluttering.tools import CatalogWriter
from app.decluttering.trials import active_trials
from app.schemas import Usage, unix_ms

# A turn's history holds this many of the session's last turns. The prompt holds the catalog
# with the notes that the earlier turns saved, so the agent loses little.
MAX_REPLAYED_TURNS = 10


async def create_session(
    session: AsyncSession, account_id: uuid.UUID, group: DeclutteringGroup, now: datetime
) -> models.DeclutteringSession:
    """A new open session on `group`, without turns. The caller commits."""
    stored = models.DeclutteringSession(
        id=uuid.uuid4(),
        account_id=account_id,
        created_at=now,
        updated_at=now,
        status="open",
        group=group.model_dump(mode="json"),
        messages=[],
    )
    session.add(stored)
    await session.flush()
    return stored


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
    stored: models.DeclutteringSession, handles: Mapping[uuid.UUID, str]
) -> list[BaseMessage]:
    """The session's last turns as the agent's history: the person's text, then the turn, with
    the items by their handles, `handles`."""
    messages: list[BaseMessage] = []
    for stored_message in stored.messages[-MAX_REPLAYED_TURNS:]:
        message = DeclutteringMessage.model_validate(stored_message)
        messages.append(HumanMessage(message.text))
        messages.append(turn_message(message.turn, handles))
    return messages


def append_turn(
    stored: models.DeclutteringSession,
    text: str,
    turn: DeclutteringTurn,
    usage: Usage | None,
    now: datetime,
) -> None:
    """Add the exchange to the session, with what the turn billed. The caller commits."""
    message = DeclutteringMessage(text=text, turn=turn, usage=usage)
    # A new list, because the ORM does not see a change inside the stored one.
    stored.messages = [*stored.messages, message.model_dump(mode="json")]
    stored.updated_at = now


def close_session(stored: models.DeclutteringSession, now: datetime) -> None:
    """Close the session, once. The caller commits."""
    if stored.status != "closed":
        stored.status = "closed"
        stored.updated_at = now


def summary_response(stored: models.DeclutteringSession) -> DeclutteringSessionSummary:
    return DeclutteringSessionSummary(
        id=stored.id,
        status=stored.status,  # type: ignore[arg-type]  # the column holds the Literal's values
        created_at=unix_ms(stored.created_at),
        updated_at=unix_ms(stored.updated_at),
        group=DeclutteringGroup.model_validate(stored.group),
    )


def session_response(stored: models.DeclutteringSession) -> DeclutteringSession:
    return DeclutteringSession(
        **summary_response(stored).model_dump(),
        messages=[DeclutteringMessage.model_validate(message) for message in stored.messages],
    )


@dataclass
class TurnOutcome:
    """A turn that ran: what to store and return, what the grounding check dropped, and the
    items to embed again, with their text, because a note was added to them."""

    turn: DeclutteringTurn
    dropped_ids: list[str]
    to_embed: dict[uuid.UUID, str]


async def run_session_turn(
    session: AsyncSession,
    stored: models.DeclutteringSession,
    text: str,
    *,
    model: BaseChatModel,
    settings: Settings,
    open_session: SessionFactory,
    embedding_model: str,
    trace: Trace,
    tracer: BaseCallbackHandler | None,
    run_id: uuid.UUID,
    now: datetime,
) -> TurnOutcome:
    """Run the agent on the person's text, after the session's last turns, with the catalog as
    it is now: the group's items that it still holds, every note, and the active trials. The
    tools write the catalog as they run, each write committed on its own, so a note or a trial
    stays when the turn fails after it. The turn is not stored here: the caller appends it.

    The read's transaction ends before the model call (ADR-0007). Raises ApiError as
    `run_turn()` does.
    """
    group = DeclutteringGroup.model_validate(stored.group)
    items, profile_notes = await read_catalog(session, stored.account_id)
    trials = await active_trials(session, stored.account_id)
    await session.commit()
    writer = CatalogWriter(open_session, stored.account_id, stored.id, embedding_model, now)
    catalog = Catalog(items, profile_notes, trials)
    result = await run_turn(
        model,
        settings,
        group,
        catalog,
        now.date(),
        [*history(stored, catalog.handles), HumanMessage(text)],
        writer,
        trace,
        tracer=tracer,
        run_id=run_id,
    )
    return TurnOutcome(result.turn, result.dropped_ids, writer.to_embed)
