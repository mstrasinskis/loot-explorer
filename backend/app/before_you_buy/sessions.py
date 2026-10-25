"""The Before you buy sessions: a session's row with its turns, as the API returns them, the
search for the account's items nearest to the thing, and a turn's run: the agent on the thing,
with those items as the catalog holds them now. The thing, its thumbnail and the turns are
sealed by the account's key in the session's row (ADR-0028). Every query filters by the
account."""

import uuid
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.tools import Billed, ToolContext, Trace
from app.before_you_buy.agent import TurnResult, run_turn, turn_message
from app.before_you_buy.prompt import OwnedItem, build_session_prompt
from app.before_you_buy.schemas import (
    BeforeYouBuyMessage,
    BeforeYouBuySession,
    BeforeYouBuyTurn,
    Outcome,
)
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.content import OpenItem
from app.catalog.notes import read_notes
from app.catalog.schemas import thumbnail_data_url
from app.catalog.service import list_items
from app.config import Settings
from app.crypto import Key, place, seal, seal_json, unseal, unseal_json
from app.decluttering.rendering import CatalogNote
from app.errors import ErrorCode
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage, unix_ms
from app.search.catalog import search_catalog as nearest_items
from app.search.template import render
from app.usage.service import with_usage

# A turn's history holds this many of the session's last turns, as a decluttering session's does.
MAX_REPLAYED_TURNS = 10


async def find_similar(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    thing: BeforeYouBuyThing,
    embeddings: OpenRouterEmbeddings,
    trace: Trace,
) -> list[uuid.UUID]:
    """The account's items nearest to the thing, nearest first. The thing is embedded as a
    document, as the duplicate check embeds an unsaved item, and the catalog search gives its
    nearest items, without the check's threshold, because the agent decides which are alike.
    The embedding's usage goes into the trace. Raises ApiError."""

    async def note(usage: Usage, error_code: ErrorCode | None) -> None:
        trace.billed.append(Billed("embedding", usage, error_code))

    vectors = await with_usage(
        embeddings.embed([render(thing, thing.notes)], input_type="document"), note
    )
    return await nearest_items(session, key, account_id, vectors[0], embeddings.model)


def _place(column: str, session_id: uuid.UUID) -> bytes:
    return place("before_you_buy_sessions", column, session_id)


def open_thing(key: Key, stored: models.BeforeYouBuySession) -> BeforeYouBuyThing:
    """Raises SealError."""
    thing = unseal_json(key, stored.thing, _place("thing", stored.id))
    return BeforeYouBuyThing.model_validate(thing)


def _messages(key: Key, stored: models.BeforeYouBuySession) -> list[dict[str, Any]]:
    return unseal_json(key, stored.messages, _place("messages", stored.id))


def open_messages(key: Key, stored: models.BeforeYouBuySession) -> list[BeforeYouBuyMessage]:
    """The session's turns, in their order. Raises SealError."""
    return [BeforeYouBuyMessage.model_validate(message) for message in _messages(key, stored)]


def new_session(
    key: Key,
    account_id: uuid.UUID,
    thing: BeforeYouBuyThing,
    thumbnail: bytes | None,
    similar_ids: Sequence[uuid.UUID],
    now: datetime,
) -> models.BeforeYouBuySession:
    """A new open session on the thing, without turns. It is not in the database yet: the
    caller adds it with its opening turn, so that a failed opening turn leaves nothing."""
    session_id = uuid.uuid4()
    return models.BeforeYouBuySession(
        id=session_id,
        account_id=account_id,
        created_at=now,
        updated_at=now,
        status="open",
        outcome=None,
        thing=seal_json(key, thing.model_dump(mode="json"), _place("thing", session_id)),
        thumbnail=None
        if thumbnail is None
        else seal(key, thumbnail, _place("thumbnail", session_id)),
        similar_ids=[str(item_id) for item_id in similar_ids],
        messages=seal_json(key, [], _place("messages", session_id)),
    )


async def find_session(
    session: AsyncSession, account_id: uuid.UUID, session_id: uuid.UUID
) -> models.BeforeYouBuySession | None:
    stored = await session.get(models.BeforeYouBuySession, session_id)
    return stored if stored is not None and stored.account_id == account_id else None


def append_turn(
    key: Key,
    stored: models.BeforeYouBuySession,
    text: str,
    turn: BeforeYouBuyTurn,
    usage: Usage | None,
    now: datetime,
) -> None:
    """Add the exchange to the session, with what its request billed. The caller commits."""
    message = BeforeYouBuyMessage(text=text, turn=turn, usage=usage)
    messages = [*_messages(key, stored), message.model_dump(mode="json")]
    stored.messages = seal_json(key, messages, _place("messages", stored.id))
    stored.updated_at = now


def close_session(stored: models.BeforeYouBuySession, outcome: Outcome, now: datetime) -> None:
    """Close the session with the person's decision, once: closing it again keeps the first
    one. The caller commits."""
    if stored.status != "closed":
        stored.status = "closed"
        stored.outcome = outcome
        stored.updated_at = now


def session_response(key: Key, stored: models.BeforeYouBuySession) -> BeforeYouBuySession:
    thumbnail = (
        None
        if stored.thumbnail is None
        else unseal(key, stored.thumbnail, _place("thumbnail", stored.id))
    )
    return BeforeYouBuySession(
        id=stored.id,
        status=stored.status,  # type: ignore[arg-type]  # the column holds the Literal's values
        outcome=stored.outcome,  # type: ignore[arg-type]  # the column holds the Literal's values
        created_at=unix_ms(stored.created_at),
        updated_at=unix_ms(stored.updated_at),
        thing=open_thing(key, stored),
        thumbnail=None if thumbnail is None else thumbnail_data_url(thumbnail),
        messages=open_messages(key, stored),
    )


def owned_item(item: OpenItem) -> OwnedItem:
    """A stored item as the session prompt lists it."""
    return OwnedItem(
        id=item.id,
        number=item.number,
        name=item.name,
        category=item.category,
        colors=tuple(item.colors),
        days_between_uses=item.days_between_uses,
        purchase_price=item.purchase_price,
        annual_upkeep=item.annual_upkeep,
        purchase_date=item.purchase_date,
        notes=tuple(note.text for note in item.notes),
        functions=tuple(function.text for function in item.functions),
    )


async def _read_items(
    session: AsyncSession, key: Key, account_id: uuid.UUID, ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, OpenItem]:
    """The account's items with `ids` that the catalog still holds, by ID."""
    return {item.id: item for item in await list_items(session, key, account_id, ids)}


def history(
    messages: Sequence[BeforeYouBuyMessage], handles: Mapping[uuid.UUID, str]
) -> list[BaseMessage]:
    """The turns as the agent's history: the person's text, then the turn, with the items by
    their handles, `handles`."""
    replayed: list[BaseMessage] = []
    for message in messages:
        replayed.append(HumanMessage(message.text))
        replayed.append(turn_message(message.turn, handles))
    return replayed


async def run_session_turn(
    session: AsyncSession,
    stored: models.BeforeYouBuySession,
    text: str,
    *,
    model: BaseChatModel,
    settings: Settings,
    context: ToolContext,
    tracer: BaseCallbackHandler | None,
    run_id: uuid.UUID,
    now: datetime,
) -> TurnResult:
    """Run the agent on the person's text, after the session's last turns, with the thing, the
    items nearest to it that the catalog still holds and the notes about the person. The trace
    of `context` learns the handles of those items and of the items that the replayed turns
    name, so that the turn may cite them, as it may cite what its tools return. The turn is not
    stored here: the caller appends it.

    The read's transaction ends before the model call (ADR-0007). Raises ApiError as
    `run_turn()` does.
    """
    thing = open_thing(context.key, stored)
    similar_ids = [uuid.UUID(item_id) for item_id in stored.similar_ids]
    replayed = open_messages(context.key, stored)[-MAX_REPLAYED_TURNS:]
    cited_ids = [item_id for message in replayed for item_id in message.turn.item_ids]
    items = await _read_items(session, context.key, stored.account_id, [*similar_ids, *cited_ids])
    profile_notes = [
        CatalogNote(note.text, note.related_item_id)
        for note in await read_notes(session, context.key, stored.account_id, None)
    ]
    await session.commit()
    handles = {
        item.id: context.trace.add_item(item.id, item.number, item.name) for item in items.values()
    }
    similar = [owned_item(items[item_id]) for item_id in similar_ids if item_id in items]
    prompt = build_session_prompt(thing, similar, profile_notes, now)
    return await run_turn(
        model,
        settings,
        prompt,
        [*history(replayed, handles), HumanMessage(text)],
        context,
        tracer=tracer,
        run_id=run_id,
    )
