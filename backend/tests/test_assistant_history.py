"""The assistant's conversation in the database: the exchanges stored and trimmed to the last
ten, replayed as the agent's history, found by their ID within the account, and cleared."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from app.accounts.service import find_account
from app.assistant.history import (
    MAX_EXCHANGES,
    append_message,
    clear_history,
    find_message,
    history_messages,
    read_history,
)
from app.assistant.schemas import AssistantResponse, ToolCall
from tests.assistant import plain_answer as answer
from tests.conftest import create_account, joined_session

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 10, 19, 12, 0, tzinfo=UTC)


async def new_account(api: httpx.AsyncClient, db_connection: AsyncConnection) -> uuid.UUID:
    token = await create_account(api)
    async with joined_session(db_connection) as session:
        account = await find_account(session, token)
    assert account is not None
    return account.id


async def test_append_keeps_the_last_ten_exchanges_oldest_first(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account_id = await new_account(api, db_connection)
    numbers = range(1, MAX_EXCHANGES + 2)
    async with joined_session(db_connection) as session:
        for number in numbers:
            await append_message(
                session,
                account_id,
                uuid.uuid4(),
                f"Message {number}",
                answer(f"Answer {number}"),
                NOW + timedelta(minutes=number),
            )
        await session.commit()
        stored = await read_history(session, account_id)

    assert [row.text for row in stored] == [f"Message {number}" for number in numbers[1:]]
    assert [AssistantResponse.model_validate(row.answer).reply for row in stored] == [
        f"Answer {number}" for number in numbers[1:]
    ]


async def test_append_stores_what_postgres_can_hold(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account_id = await new_account(api, db_connection)
    # JSON can escape a lone surrogate and a NUL character, and Postgres can store neither
    call = ToolCall(
        name="search_catalog",
        arguments={"query": "tote\x00"},
        status="ok",
        duration_ms=1,
        summary="",
    )
    unstorable = answer(f"Tote {chr(0xD800)} bag").model_copy(update={"tool_calls": [call]})
    async with joined_session(db_connection) as session:
        await append_message(session, account_id, uuid.uuid4(), "Tote?", unstorable, NOW)
        await session.commit()
        [row] = await read_history(session, account_id)

    stored = AssistantResponse.model_validate(row.answer)
    assert stored.reply == "Tote \ufffd bag"
    assert stored.tool_calls[0].arguments == {"query": "tote\ufffd"}


async def test_the_history_replays_the_text_and_the_reply_with_its_question(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account_id = await new_account(api, db_connection)
    async with joined_session(db_connection) as session:
        await append_message(
            session,
            account_id,
            uuid.uuid4(),
            "Where are my boots?",
            answer("In the hallway.", "The brown ones?"),
            NOW,
        )
        await append_message(
            session,
            account_id,
            uuid.uuid4(),
            "Yes.",
            answer("On the shoe rack."),
            NOW + timedelta(minutes=1),
        )
        await session.commit()
        stored = await read_history(session, account_id)

    assert [(type(message).__name__, message.content) for message in history_messages(stored)] == [
        ("HumanMessage", "Where are my boots?"),
        ("AIMessage", "In the hallway.\n\nThe brown ones?"),
        ("HumanMessage", "Yes."),
        ("AIMessage", "On the shoe rack."),
    ]


async def test_a_message_is_found_within_its_account_only(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account_id = await new_account(api, db_connection)
    other_id = await new_account(api, db_connection)
    message_id = uuid.uuid4()
    async with joined_session(db_connection) as session:
        await append_message(session, account_id, message_id, "Mine", answer("Yours."), NOW)
        await session.commit()

        found = await find_message(session, account_id, message_id)

        assert found is not None
        assert found.text == "Mine"
        assert await find_message(session, other_id, message_id) is None
        # The same ID in the other account is an exchange of its own
        await append_message(session, other_id, message_id, "Theirs", answer("Theirs."), NOW)
        await session.commit()
        assert [row.text for row in await read_history(session, other_id)] == ["Theirs"]
        assert [row.text for row in await read_history(session, account_id)] == ["Mine"]


async def test_clearing_deletes_the_accounts_exchanges_and_no_others(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account_id = await new_account(api, db_connection)
    other_id = await new_account(api, db_connection)
    async with joined_session(db_connection) as session:
        await append_message(session, account_id, uuid.uuid4(), "Mine", answer("Yours."), NOW)
        await append_message(session, other_id, uuid.uuid4(), "Theirs", answer("Theirs."), NOW)
        await session.commit()

        await clear_history(session, account_id)
        await session.commit()

        assert await read_history(session, account_id) == []
        assert [row.text for row in await read_history(session, other_id)] == ["Theirs"]
