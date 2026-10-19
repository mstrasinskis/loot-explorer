"""The assistant's conversation: the account's last exchanges, each the person's message and the
answer as the run returned it, stored once the run has answered. A request replays them to the
model as its history, the chat shows them after a reload, and the exchanges beyond the last ten
go as new ones come, so the server never holds a long conversation."""

import re
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.assistant.schemas import AssistantResponse

# How many exchanges the server keeps and a request replays: 20 messages, the cap of a request
# when the browser sent the conversation.
MAX_EXCHANGES = 10

# What JSON can escape and Postgres cannot store: a NUL character and a lone surrogate, which a
# model's text can hold (app/responses.py)
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


async def read_history(
    session: AsyncSession, account_id: uuid.UUID
) -> list[models.AssistantMessage]:
    """The account's stored exchanges, oldest first."""
    rows = await session.scalars(
        select(models.AssistantMessage)
        .where(models.AssistantMessage.account_id == account_id)
        .order_by(models.AssistantMessage.created_at, models.AssistantMessage.id)
    )
    return list(rows)


async def find_message(
    session: AsyncSession, account_id: uuid.UUID, message_id: uuid.UUID
) -> models.AssistantMessage | None:
    """The account's exchange with the message's ID, or None."""
    return await session.get(models.AssistantMessage, (account_id, message_id))


def storable_json(value: Any) -> Any:
    """`value`, a JSON value, with every character that Postgres cannot store replaced by U+FFFD
    in its strings, keys included."""
    if isinstance(value, str):
        return _UNSTORABLE.sub("\ufffd", value)
    if isinstance(value, list):
        return [storable_json(item) for item in value]
    if isinstance(value, dict):
        return {storable_json(key): storable_json(item) for key, item in value.items()}
    return value


def answer_text(answer: AssistantResponse) -> str:
    """The answer as the chat shows it: the reply, with the clarifying question under it."""
    return answer.reply if answer.question is None else f"{answer.reply}\n\n{answer.question}"


def history_messages(stored: Sequence[models.AssistantMessage]) -> list[BaseMessage]:
    """The exchanges as the agent's history, text only: the person's message, then the answer as
    the chat shows it, so that the model knows what the person's next message answers. The tool
    calls and results of the earlier runs are not replayed."""
    messages: list[BaseMessage] = []
    for row in stored:
        messages.append(HumanMessage(row.text))
        messages.append(AIMessage(answer_text(AssistantResponse.model_validate(row.answer))))
    return messages


async def append_message(
    session: AsyncSession,
    account_id: uuid.UUID,
    message_id: uuid.UUID,
    text: str,
    answer: AssistantResponse,
    now: datetime,
) -> models.AssistantMessage:
    """Store the exchange, and delete the account's exchanges beyond the last MAX_EXCHANGES. The
    caller commits. A second exchange with the ID fails on the primary key. The answer is stored
    as its JSON, with what Postgres cannot store replaced by U+FFFD: the stream sent it as it
    was."""
    row = models.AssistantMessage(
        account_id=account_id,
        id=message_id,
        created_at=now,
        text=text,
        answer=storable_json(answer.model_dump(mode="json")),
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
    return row


async def clear_history(session: AsyncSession, account_id: uuid.UUID) -> None:
    """Delete the account's exchanges. The caller commits."""
    await session.execute(
        delete(models.AssistantMessage).where(models.AssistantMessage.account_id == account_id)
    )
