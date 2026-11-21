"""The assistant's conversation: the account's last exchanges, each the person's message and the
answer as the run returned it, stored once the run has answered. A request replays them to the
model as its history, the chat shows them after a reload, and the exchanges beyond the last ten
go as new ones come, so the server never holds a long conversation. The message and the answer
are sealed by the account's key in their row (ADR-0028)."""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.schemas import AssistantResponse, ReplaceableGroup
from app.crypto import Key, place, seal_json, unseal_json

# How many exchanges the server keeps and a request replays: 20 messages, the cap of a request
# when the browser sent the conversation.
MAX_EXCHANGES = 10

# What a model's text can hold and the stored answer does not: a NUL character, and a lone
# surrogate, which the JSON of the conversation's response could not write (app/responses.py)
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


@dataclass
class Exchange:
    """A stored exchange, opened."""

    id: uuid.UUID
    text: str
    answer: AssistantResponse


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
        return _UNSTORABLE.sub("\ufffd", value)
    if isinstance(value, list):
        return [storable_json(item) for item in value]
    if isinstance(value, dict):
        return {storable_json(key): storable_json(item) for key, item in value.items()}
    return value


def answer_text(answer: AssistantResponse) -> str:
    """The answer as the chat shows it, in text: the reply, the clarifying question under it,
    and the groups of a search for replaceable things, a line each, the job and the names with
    what the search said of each item."""
    parts = [answer.reply]
    if answer.question is not None:
        parts.append(answer.question)
    if answer.replaceable is not None and answer.replaceable.groups:
        lines = ["The app showed these groups of things that could replace each other:"]
        lines += [_group_line(group) for group in answer.replaceable.groups]
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _group_line(group: ReplaceableGroup) -> str:
    items = []
    for item in group.items:
        said = [text for text in ("could go" if item.can_go else "", item.only) if text]
        items.append(f"{item.name} ({'; '.join(said)})" if said else item.name)
    return f"- {group.job}: {', '.join(items)}"


def history_messages(stored: Sequence[Exchange]) -> list[BaseMessage]:
    """The exchanges as the agent's history, text only: the person's message, then the answer as
    the chat shows it, so that the model knows what the person's next message answers. The tool
    calls and results of the earlier runs are not replayed."""
    messages: list[BaseMessage] = []
    for row in stored:
        messages.append(HumanMessage(row.text))
        messages.append(AIMessage(answer_text(row.answer)))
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
    """Store the exchange, and delete the account's exchanges beyond the last MAX_EXCHANGES. The
    caller commits. A second exchange with the ID fails on the primary key. The message and the
    answer are stored as their JSON, with the characters of `_UNSTORABLE` replaced by U+FFFD:
    the stream sent the answer as it was."""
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
        .limit(MAX_EXCHANGES)
    )
    await session.execute(
        delete(models.AssistantMessage).where(
            models.AssistantMessage.account_id == account_id,
            models.AssistantMessage.id.not_in(kept),
        )
    )


async def clear_history(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Delete the account's exchanges. The caller commits."""
    await session.execute(
        delete(models.AssistantMessage).where(models.AssistantMessage.account_id == account_id)
    )
