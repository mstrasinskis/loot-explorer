"""The assistant's conversation in the database: the exchanges stored and capped, the window that
the replay keeps and the fold takes from, replayed as the agent's history with the items by their
handles, the items that the conversation named, the summary that a fold writes, the exchanges
found by their ID within the account, and cleared with the summary."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant.history import (
    KEPT_EXCHANGES,
    MAX_EXCHANGES,
    MAX_STORED_EXCHANGES,
    Exchange,
    NamedItem,
    Summary,
    answer_text,
    append_message,
    cited_items,
    clear_history,
    find_message,
    fold_into_summary,
    history_messages,
    past_window,
    read_history,
    read_named_items,
    read_summary,
    replayed,
    to_fold,
)
from app.assistant.schemas import (
    AssistantResponse,
    CitedItem,
    Replaceable,
    ReplaceableGroup,
    ReplaceableItem,
    ToolCall,
)
from app.catalog.handles import handle
from app.models import AssistantMessage, AssistantSummary
from tests.assistant import plain_answer as answer
from tests.conftest import bearer, create_account, db_session
from tests.items import ITEM, new_id, put_item
from tests.vectors import KeyedAccount, keyed_account

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 10, 19, 12, 0, tzinfo=UTC)


async def new_account(api: httpx.AsyncClient, db_connection: AsyncConnection) -> KeyedAccount:
    return await keyed_account(db_connection, await create_account(api))


def exchange(text: str, reply: str = "Fine.") -> Exchange:
    return Exchange(uuid.uuid4(), text, answer(reply))


def with_items(reply: str, *items: tuple[uuid.UUID, str]) -> AssistantResponse:
    """An answer that cites `items`, each an ID with its name."""
    cited = [CitedItem(id=item_id, name=name) for item_id, name in items]
    return answer(reply).model_copy(update={"items": cited})


async def append_numbered(
    db_connection: AsyncConnection, account: KeyedAccount, count: int
) -> list[uuid.UUID]:
    """Store `count` exchanges, Message 1 to Message `count`, a minute apart, and return their
    IDs."""
    ids = [uuid.uuid4() for _ in range(count)]
    async with db_session(db_connection) as session:
        for number, message_id in enumerate(ids, 1):
            await append_message(
                session,
                account.key,
                account.id,
                message_id,
                f"Message {number}",
                answer(f"Answer {number}"),
                NOW + timedelta(minutes=number),
            )
        await session.commit()
    return ids


async def test_append_keeps_the_last_stored_exchanges_oldest_first(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    count = MAX_STORED_EXCHANGES + 1
    await append_numbered(db_connection, account, count)
    async with db_session(db_connection) as session:
        stored = await read_history(session, account.key, account.id)

    assert [row.text for row in stored] == [f"Message {number}" for number in range(2, count + 1)]
    assert [row.answer.reply for row in stored] == [
        f"Answer {number}" for number in range(2, count + 1)
    ]


async def test_append_replaces_what_the_conversation_cannot_show(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    # A model's text can hold a lone surrogate, which the conversation's JSON could not write, and
    # a NUL character
    call = ToolCall(
        name="search_catalog",
        arguments={"query": "tote\x00"},
        status="ok",
        duration_ms=1,
        summary="",
    )
    unstorable = answer(f"Tote {chr(0xD800)} bag").model_copy(update={"tool_calls": [call]})
    async with db_session(db_connection) as session:
        await append_message(
            session, account.key, account.id, uuid.uuid4(), "Tote?", unstorable, NOW
        )
        await session.commit()
        [row] = await read_history(session, account.key, account.id)

    stored = row.answer
    assert stored.reply == "Tote � bag"
    assert stored.tool_calls[0].arguments == {"query": "tote�"}


async def test_the_history_replays_the_text_and_the_reply_with_its_question(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    async with db_session(db_connection) as session:
        await append_message(
            session,
            account.key,
            account.id,
            uuid.uuid4(),
            "Where are my boots?",
            answer("In the hallway.", "The brown ones?"),
            NOW,
        )
        await append_message(
            session,
            account.key,
            account.id,
            uuid.uuid4(),
            "Yes.",
            answer("On the shoe rack."),
            NOW + timedelta(minutes=1),
        )
        await session.commit()
        stored = await read_history(session, account.key, account.id)

    assert [(type(message).__name__, message.content) for message in history_messages(stored)] == [
        ("HumanMessage", "Where are my boots?"),
        ("AIMessage", "In the hallway.\n\nThe brown ones?"),
        ("HumanMessage", "Yes."),
        ("AIMessage", "On the shoe rack."),
    ]


def test_an_answer_names_its_items_by_the_handles_that_the_catalog_still_holds() -> None:
    kettle, pot, gone = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    group = ReplaceableGroup(
        job="Boil water",
        items=[
            ReplaceableItem(id=kettle, name="Kettle", only="", can_go=True),
            ReplaceableItem(id=pot, name="Pot", only="Cooks soup", can_go=False),
            ReplaceableItem(id=gone, name="Old kettle", only="", can_go=True),
        ],
    )
    cited = with_items("Your kettle and pot.", (kettle, "Kettle"), (gone, "Old pan")).model_copy(
        update={
            "replaceable": Replaceable(
                groups=[group], more_groups=0, pairs_compared=3, pairs_waiting=0
            )
        }
    )
    handles = {kettle: handle(1), pot: handle(2)}

    assert answer_text(cited, handles) == (
        "Your kettle and pot.\n\n"
        "The app showed these groups of things that could replace each other:\n"
        f"- Boil water: Kettle ({handle(1)}; could go), Pot ({handle(2)}; Cooks soup), "
        "Old kettle (could go)\n\n"
        f"Items named: Kettle ({handle(1)})"
    )
    # Without the handles, as the chat shows it
    assert answer_text(cited) == (
        "Your kettle and pot.\n\n"
        "The app showed these groups of things that could replace each other:\n"
        "- Boil water: Kettle (could go), Pot (Cooks soup), Old kettle (could go)"
    )
    assert cited_items([cited, answer("Nothing.")]) == {kettle, pot, gone}


def test_within_the_window_the_whole_conversation_is_replayed_and_nothing_folded() -> None:
    stored = [exchange(f"Message {number}") for number in range(MAX_EXCHANGES)]

    assert not past_window(stored)
    assert to_fold(stored) == []
    assert replayed(stored) == stored


def test_past_its_count_a_fold_takes_all_but_the_newest_exchanges() -> None:
    stored = [exchange(f"Message {number}") for number in range(MAX_EXCHANGES + 1)]

    assert past_window(stored)
    assert to_fold(stored) == stored[: MAX_EXCHANGES + 1 - KEPT_EXCHANGES]
    # The replay keeps them until the fold has taken them
    assert replayed(stored) == stored


def test_past_its_length_a_fold_and_the_replay_keep_the_newest_within_theirs() -> None:
    # 9,005 characters each with the answer: 45,025 in all, past the window's 40,000
    stored = [exchange("x" * 9_000) for _ in range(5)]

    assert past_window(stored)
    # Two fit the 25,000 that a fold keeps, and four the 40,000 that the replay takes.
    assert to_fold(stored) == stored[:3]
    assert replayed(stored) == stored[1:]


def test_the_newest_exchange_stays_whatever_its_length() -> None:
    stored = [exchange("x" * 30_000), exchange("y" * 30_000)]

    assert to_fold(stored) == stored[:1]
    assert replayed(stored) == stored[1:]


async def test_the_named_items_are_the_accounts_own_that_it_still_holds(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    other_token = await create_account(api)
    ids = [new_id() for _ in range(3)]
    for item_id, name in zip(ids, ["Kettle", "Pot", "Pan"], strict=True):
        assert (await put_item(api, token, item_id, ITEM | {"name": name})).status_code == 201
    theirs = new_id()
    assert (await put_item(api, other_token, theirs, ITEM)).status_code == 201
    response = await api.delete(f"/api/items/{ids[1]}", headers=bearer(token))
    assert response.status_code == 204

    async with db_session(db_connection) as session:
        named = await read_named_items(
            session,
            account.key,
            account.id,
            {uuid.UUID(ids[0]), uuid.UUID(ids[1]), uuid.UUID(theirs)},
            {3},
        )

    assert sorted(named, key=lambda item: item.number) == [
        NamedItem(uuid.UUID(ids[0]), 1, "Kettle"),
        NamedItem(uuid.UUID(ids[2]), 3, "Pan"),
    ]


async def test_a_fold_writes_the_summary_and_deletes_what_it_holds(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    ids = await append_numbered(db_connection, account, 3)
    async with db_session(db_connection) as session:
        assert await read_summary(session, account.key, account.id) is None

        assert await fold_into_summary(
            session, account.key, account.id, "Asked about boots.", None, ids[:2]
        )
        await session.commit()

        assert await read_summary(session, account.key, account.id) == Summary(
            "Asked about boots.", 1
        )
        assert [row.text for row in await read_history(session, account.key, account.id)] == [
            "Message 3"
        ]
        assert await fold_into_summary(
            session, account.key, account.id, "Boots, then a kettle.", 1, ids[2:]
        )
        await session.commit()

        assert await read_summary(session, account.key, account.id) == Summary(
            "Boots, then a kettle.", 2
        )
        assert await read_history(session, account.key, account.id) == []


async def test_a_fold_that_another_fold_or_clear_chat_overtook_writes_nothing(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    ids = await append_numbered(db_connection, account, 2)
    async with db_session(db_connection) as session:
        assert await fold_into_summary(session, account.key, account.id, "First.", None, ids[:1])
        await session.commit()

        # A fold that read the conversation before the summary of revision 1
        assert not await fold_into_summary(
            session, account.key, account.id, "Stale.", None, ids[1:]
        )
        # A fold of an exchange that is gone
        assert not await fold_into_summary(
            session, account.key, account.id, "Stale.", 1, [ids[0], ids[1]]
        )
        await session.commit()

        assert await read_summary(session, account.key, account.id) == Summary("First.", 1)
        assert [row.id for row in await read_history(session, account.key, account.id)] == ids[1:]


async def test_a_message_is_found_within_its_account_only(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    other = await new_account(api, db_connection)
    message_id = uuid.uuid4()
    async with db_session(db_connection) as session:
        await append_message(
            session, account.key, account.id, message_id, "Mine", answer("Yours."), NOW
        )
        await session.commit()

        found = await find_message(session, account.key, account.id, message_id)

        assert found is not None
        assert found.text == "Mine"
        assert await find_message(session, other.key, other.id, message_id) is None
        # The same ID in the other account is an exchange of its own
        await append_message(
            session, other.key, other.id, message_id, "Theirs", answer("Theirs."), NOW
        )
        await session.commit()
        assert [row.text for row in await read_history(session, other.key, other.id)] == ["Theirs"]
        assert [row.text for row in await read_history(session, account.key, account.id)] == [
            "Mine"
        ]


async def test_clearing_deletes_the_accounts_exchanges_and_summary_and_no_others(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    other = await new_account(api, db_connection)
    async with db_session(db_connection) as session:
        mine = uuid.uuid4()
        await append_message(session, account.key, account.id, mine, "Mine", answer("Yours."), NOW)
        await append_message(
            session, account.key, account.id, uuid.uuid4(), "Later", answer("Yes."), NOW
        )
        theirs = uuid.uuid4()
        await append_message(session, other.key, other.id, theirs, "Theirs", answer("No."), NOW)
        await append_message(
            session, other.key, other.id, uuid.uuid4(), "Later", answer("Yes."), NOW
        )
        await fold_into_summary(session, account.key, account.id, "Mine.", None, [mine])
        await fold_into_summary(session, other.key, other.id, "Theirs.", None, [theirs])
        await session.commit()

        await clear_history(session, account.id)
        await session.commit()

        assert await read_history(session, account.key, account.id) == []
        assert await read_summary(session, account.key, account.id) is None
        assert [row.text for row in await read_history(session, other.key, other.id)] == ["Later"]
        assert await read_summary(session, other.key, other.id) == Summary("Theirs.", 1)


async def test_the_rows_hold_the_exchange_and_the_summary_only_sealed(
    api: httpx.AsyncClient, db_connection: AsyncConnection
) -> None:
    account = await new_account(api, db_connection)
    async with db_session(db_connection) as session:
        folded = uuid.uuid4()
        await append_message(session, account.key, account.id, folded, "Hello", answer("Hi."), NOW)
        await append_message(
            session,
            account.key,
            account.id,
            uuid.uuid4(),
            "Where is my kettle?",
            answer("On the shelf."),
            NOW + timedelta(minutes=1),
        )
        await fold_into_summary(
            session, account.key, account.id, "Greeted the assistant.", None, [folded]
        )
        await session.commit()

    row = (
        await db_connection.execute(select(AssistantMessage.text, AssistantMessage.answer))
    ).one()
    summary = await db_connection.scalar(select(AssistantSummary.text))

    assert b"kettle" not in row.text
    assert b"shelf" not in row.answer
    assert summary is not None
    assert b"Greeted" not in summary
