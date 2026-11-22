"""The assistant's conversation: the account's latest exchanges, each the person's message and the
answer as the run returned it, stored once the run has answered, and the summary of the older ones
(docs/adr/0024-assistant-conversation-on-the-server.md). A request replays both to the model, the
summary in its prompt and the exchanges as its history, each answer with the items it named by
their handles, and the chat shows the exchanges after a reload. Once the exchanges pass the
window, the oldest are folded into the summary after the response (app/assistant/summary.py), so
the server never holds a long conversation. The message, the answer and the summary are sealed by
the account key in their rows (ADR-0028)."""

import re
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.schemas import AssistantResponse, ReplaceableGroup
from app.catalog.content import open_content
from app.crypto import Key, place, seal_json, unseal_json

# The window of the conversation: once the stored exchanges pass either limit, the oldest are
# folded into the summary. The length counts the characters of the messages and of the answers as
# the history replays them, about 10,000 tokens for the 40,000.
MAX_EXCHANGES = 30
MAX_HISTORY_LENGTH = 40_000
# What a fold keeps, the newest exchanges within both limits, so that a fold comes every ten
# exchanges or so, not with each one, and the replayed history keeps its start, which the
# provider caches, from one fold to the next
KEPT_EXCHANGES = 20
KEPT_HISTORY_LENGTH = 25_000
# The exchanges kept while the folds fail: beyond them the oldest go without a summary
MAX_STORED_EXCHANGES = 40

# What a model's text can hold and the stored answer does not: a NUL character, and a lone
# surrogate, which the JSON of the conversation's response could not write (app/responses.py)
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


@dataclass
class Exchange:
    """A stored exchange, opened."""

    id: uuid.UUID
    text: str
    answer: AssistantResponse


@dataclass
class Summary:
    """The account's summary, opened, with the revision that its row had."""

    text: str
    revision: int


@dataclass
class NamedItem:
    """An item that the conversation named, as the catalog holds it now."""

    id: uuid.UUID
    number: int
    name: str


def _open(key: Key, row: models.AssistantMessage) -> Exchange:
    """Raises SealError."""
    text = unseal_json(key, row.text, place("assistant_messages", "text", row.id))
    answer = unseal_json(key, row.answer, place("assistant_messages", "answer", row.id))
    return Exchange(row.id, text, AssistantResponse.model_validate(answer))


async def read_history(session: AsyncSession, key: Key, account_id: uuid.UUID) -> list[Exchange]:
    """The account's stored exchanges, oldest first."""
    rows = await session.scalars(
        select(models.AssistantMessage)
        .where(models.AssistantMessage.account_id == account_id)
        .order_by(models.AssistantMessage.created_at, models.AssistantMessage.id)
    )
    return [_open(key, row) for row in rows]


async def find_message(
    session: AsyncSession, key: Key, account_id: uuid.UUID, message_id: uuid.UUID
) -> Exchange | None:
    """The account's exchange with the message's ID, or None."""
    row = await session.get(models.AssistantMessage, (account_id, message_id))
    return None if row is None else _open(key, row)


def storable_json(value: Any) -> Any:
    """`value`, a JSON value, with every character of `_UNSTORABLE` replaced by U+FFFD in its
    strings, keys included."""
    if isinstance(value, str):
        return _UNSTORABLE.sub("�", value)
    if isinstance(value, list):
        return [storable_json(item) for item in value]
    if isinstance(value, dict):
        return {storable_json(key): storable_json(item) for key, item in value.items()}
    return value


def answer_text(answer: AssistantResponse, handles: Mapping[uuid.UUID, str] | None = None) -> str:
    """The answer as the chat shows it, in text: the reply, the clarifying question under it,
    and the groups of a search for replaceable things, a line each, the job and the names with
    what the search said of each item. With `handles`, each item that the answer named and the
    catalog still holds goes with its handle, in the groups and in a last line of the items it
    cited, so that a later turn knows which item the conversation means."""
    handles = handles or {}
    parts = [answer.reply]
    if answer.question is not None:
        parts.append(answer.question)
    if answer.replaceable is not None and answer.replaceable.groups:
        lines = ["The app showed these groups of things that could replace each other:"]
        lines += [_group_line(group, handles) for group in answer.replaceable.groups]
        parts.append("\n".join(lines))
    named = [f"{item.name} ({handles[item.id]})" for item in answer.items if item.id in handles]
    if named:
        parts.append(f"Items named: {', '.join(named)}")
    return "\n\n".join(parts)


def _group_line(group: ReplaceableGroup, handles: Mapping[uuid.UUID, str]) -> str:
    items = []
    for item in group.items:
        said = [handles.get(item.id, ""), "could go" if item.can_go else "", item.only]
        said = [text for text in said if text]
        items.append(f"{item.name} ({'; '.join(said)})" if said else item.name)
    return f"- {group.job}: {', '.join(items)}"


def exchange_length(exchange: Exchange) -> int:
    """The characters that the exchange takes in the history, without the items' handles."""
    return len(exchange.text) + len(answer_text(exchange.answer))


def _newest(stored: Sequence[Exchange], max_count: int, max_length: int) -> list[Exchange]:
    """The newest of `stored`, oldest first, within `max_count` and `max_length` together, and
    the newest one always."""
    kept: list[Exchange] = []
    length = 0
    for exchange in reversed(stored):
        length += exchange_length(exchange)
        if kept and (len(kept) == max_count or length > max_length):
            break
        kept.append(exchange)
    return kept[::-1]


def replayed(stored: Sequence[Exchange]) -> list[Exchange]:
    """The exchanges that a request replays: the newest within MAX_HISTORY_LENGTH, which are all
    of them but while a fold is due or failed."""
    return _newest(stored, MAX_STORED_EXCHANGES, MAX_HISTORY_LENGTH)


def past_window(stored: Sequence[Exchange]) -> bool:
    """Whether the exchanges pass the conversation's window, so that a fold is due."""
    return (
        len(stored) > MAX_EXCHANGES
        or sum(exchange_length(exchange) for exchange in stored) > MAX_HISTORY_LENGTH
    )


def to_fold(stored: Sequence[Exchange]) -> list[Exchange]:
    """The oldest exchanges, which a fold puts into the summary: none while the exchanges are
    within the window, and else all but the newest within KEPT_EXCHANGES and
    KEPT_HISTORY_LENGTH."""
    if not past_window(stored):
        return []
    kept = _newest(stored, KEPT_EXCHANGES, KEPT_HISTORY_LENGTH)
    return list(stored[: len(stored) - len(kept)])


def cited_items(answers: Iterable[AssistantResponse]) -> set[uuid.UUID]:
    """The items that the answers named: those they cited and those of a search's groups."""
    item_ids = set()
    for answer in answers:
        item_ids.update(item.id for item in answer.items)
        if answer.replaceable is not None:
            for group in answer.replaceable.groups:
                item_ids.update(item.id for item in group.items)
    return item_ids


async def read_named_items(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_ids: Collection[uuid.UUID],
    numbers: Collection[int] = (),
) -> list[NamedItem]:
    """The account's items among `item_ids` or with a number of `numbers`, each with its name
    now. An item deleted since is not among them."""
    if not item_ids and not numbers:
        return []
    rows = await session.execute(
        select(models.Item.id, models.Item.number, models.Item.payload).where(
            models.Item.account_id == account_id,
            or_(models.Item.id.in_(item_ids), models.Item.number.in_(numbers)),
        )
    )
    return [
        NamedItem(item_id, number, open_content(key, item_id, payload).name)
        for item_id, number, payload in rows
    ]


def history_messages(
    stored: Sequence[Exchange], handles: Mapping[uuid.UUID, str] | None = None
) -> list[BaseMessage]:
    """The exchanges as the agent's history, text only: the person's message, then the answer as
    the chat shows it, with the handles of the items it named, so that the model knows what the
    person's next message answers and which items it refers to. The tool calls and results of the
    earlier runs are not replayed."""
    messages: list[BaseMessage] = []
    for row in stored:
        messages.append(HumanMessage(row.text))
        messages.append(AIMessage(answer_text(row.answer, handles)))
    return messages


async def append_message(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    message_id: uuid.UUID,
    text: str,
    answer: AssistantResponse,
    now: datetime,
) -> None:
    """Store the exchange, and delete the account's exchanges beyond the last
    MAX_STORED_EXCHANGES, which a fold should have taken. The caller commits. A second exchange
    with the ID fails on the primary key. The message and the answer are stored as their JSON,
    with the characters of `_UNSTORABLE` replaced by U+FFFD: the stream sent the answer as it
    was."""
    row = models.AssistantMessage(
        account_id=account_id,
        id=message_id,
        created_at=now,
        text=seal_json(key, storable_json(text), place("assistant_messages", "text", message_id)),
        answer=seal_json(
            key,
            storable_json(answer.model_dump(mode="json")),
            place("assistant_messages", "answer", message_id),
        ),
    )
    session.add(row)
    await session.flush()
    kept = (
        select(models.AssistantMessage.id)
        .where(models.AssistantMessage.account_id == account_id)
        .order_by(models.AssistantMessage.created_at.desc(), models.AssistantMessage.id.desc())
        .limit(MAX_STORED_EXCHANGES)
    )
    await session.execute(
        delete(models.AssistantMessage).where(
            models.AssistantMessage.account_id == account_id,
            models.AssistantMessage.id.not_in(kept),
        )
    )


def _summary_place(account_id: uuid.UUID) -> bytes:
    return place("assistant_summaries", "text", account_id)


async def read_summary(session: AsyncSession, key: Key, account_id: uuid.UUID) -> Summary | None:
    """The account's summary, or None before the first fold."""
    row = await session.get(models.AssistantSummary, account_id)
    if row is None:
        return None
    return Summary(unseal_json(key, row.text, _summary_place(account_id)), row.revision)


async def summary_revision(session: AsyncSession, account_id: uuid.UUID) -> int | None:
    """The revision of the account's summary, or None without one."""
    return await session.scalar(
        select(models.AssistantSummary.revision).where(
            models.AssistantSummary.account_id == account_id
        )
    )


async def fold_into_summary(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    text: str,
    revision: int | None,
    folded: Collection[uuid.UUID],
) -> bool:
    """Write `text` as the account's summary in place of the one of `revision`, None for none,
    and delete the exchanges `folded`, which it holds now. Nothing changes, and the result is
    False, when the summary is no longer of `revision` or an exchange of `folded` is gone:
    another fold or *Clear chat* came first. The caller holds the database's write lock and
    commits."""
    present = await session.scalar(
        select(func.count()).where(
            models.AssistantMessage.account_id == account_id,
            models.AssistantMessage.id.in_(folded),
        )
    )
    if await summary_revision(session, account_id) != revision or present != len(folded):
        return False
    sealed = seal_json(key, storable_json(text), _summary_place(account_id))
    if revision is None:
        session.add(models.AssistantSummary(account_id=account_id, revision=1, text=sealed))
    else:
        row = await session.get_one(models.AssistantSummary, account_id)
        row.revision = revision + 1
        row.text = sealed
    await session.execute(
        delete(models.AssistantMessage).where(
            models.AssistantMessage.account_id == account_id,
            models.AssistantMessage.id.in_(folded),
        )
    )
    return True


async def clear_history(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Delete the account's exchanges and its summary. The caller commits."""
    await session.execute(
        delete(models.AssistantMessage).where(models.AssistantMessage.account_id == account_id)
    )
    await session.execute(
        delete(models.AssistantSummary).where(models.AssistantSummary.account_id == account_id)
    )
