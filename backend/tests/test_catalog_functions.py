"""How a save replaces the functions of an item on the test database, and how the refresh
writes them: the identity rule, the order, what a kept function keeps, the account scope and the
cascade."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.accounts.service import create_account
from app.catalog.functions import read_functions, replace_functions
from app.catalog.schemas import FunctionInput, ItemInput
from app.catalog.service import save_item
from app.models import Item, ItemFunction
from tests.conftest import joined_session
from tests.helpers import EMBEDDING_MODEL, vector
from tests.items import ITEM

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 10, 19, 9, 30, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)
HASH = bytes(range(32))


@pytest.fixture
async def session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with joined_session(db_connection) as session:
        yield session


def function(text: str, source: str = "recognition") -> FunctionInput:
    return FunctionInput(text=text, source=source)  # type: ignore[arg-type]


async def add_item(session: AsyncSession, account_id: uuid.UUID, name: str) -> uuid.UUID:
    item_id = uuid.uuid4()
    item = ItemInput.model_validate(ITEM | {"name": name})
    await save_item(session, account_id, item_id, item, EMBEDDING_MODEL)
    return item_id


async def rows(session: AsyncSession, account_id: uuid.UUID) -> list[ItemFunction]:
    result = await session.scalars(
        select(ItemFunction)
        .where(ItemFunction.account_id == account_id)
        .order_by(ItemFunction.item_id, ItemFunction.position)
    )
    return list(result)


async def test_a_repeated_function_keeps_its_row_and_the_others_are_written_anew(
    session: AsyncSession,
) -> None:
    account, _ = await create_account(session)
    item_id = await add_item(session, account.id, "Canvas tote bag")
    await replace_functions(
        session,
        account.id,
        item_id,
        [function("carries groceries"), function("holds a laptop")],
        NOW,
    )
    [carries, holds] = await rows(session, account.id)
    # The laptop function has its embedding by now.
    holds.embedding, holds.embedding_model = vector(1), EMBEDDING_MODEL
    await session.flush()

    # The laptop function comes first now and claims another source, the groceries one is
    # edited, and one function is new.
    await replace_functions(
        session,
        account.id,
        item_id,
        [
            function("holds a laptop", "user"),
            function("carries groceries home", "user"),
            function("hangs on a hook", "refresh"),
        ],
        LATER,
    )

    [kept, edited, added] = await rows(session, account.id)
    assert (kept.id, kept.source, kept.created_at, kept.position) == (
        holds.id,
        "recognition",
        NOW,
        0,
    )
    assert (list(kept.embedding), kept.embedding_model) == (vector(1), EMBEDDING_MODEL)
    assert (edited.text, edited.source, edited.created_at, edited.position) == (
        "carries groceries home",
        "user",
        LATER,
        1,
    )
    assert (added.text, added.source, added.created_at, added.position) == (
        "hangs on a hook",
        "refresh",
        LATER,
        2,
    )
    assert (edited.embedding, edited.embedding_model, added.embedding) == (None, None, None)
    assert carries.id not in {kept.id, edited.id, added.id}


async def test_the_refresh_stamps_its_hash_on_every_function_but_the_persons(
    session: AsyncSession,
) -> None:
    account, _ = await create_account(session)
    item_id = await add_item(session, account.id, "Kettle")
    await replace_functions(
        session,
        account.id,
        item_id,
        [function("boils water"), function("keeps water hot", "user")],
        NOW,
    )

    # The refresh keeps what the recognition wrote and what the person wrote, and adds one.
    added = await replace_functions(
        session,
        account.id,
        item_id,
        [
            function("boils water", "refresh"),
            function("whistles", "refresh"),
            function("keeps water hot", "user"),
        ],
        LATER,
        source_hash=HASH,
    )

    assert [row.text for row in added] == ["whistles"]
    assert [(row.text, row.source, row.source_hash) for row in await rows(session, account.id)] == [
        ("boils water", "recognition", HASH),
        ("whistles", "refresh", HASH),
        ("keeps water hot", "user", None),
    ]


async def test_a_save_without_a_hash_leaves_the_kept_hashes_as_they_are(
    session: AsyncSession,
) -> None:
    account, _ = await create_account(session)
    item_id = await add_item(session, account.id, "Kettle")
    await replace_functions(
        session, account.id, item_id, [function("boils water", "refresh")], NOW, source_hash=HASH
    )

    await replace_functions(
        session,
        account.id,
        item_id,
        [function("boils water", "user"), function("whistles", "user")],
        LATER,
    )

    assert [(row.text, row.source, row.source_hash) for row in await rows(session, account.id)] == [
        ("boils water", "refresh", HASH),
        ("whistles", "user", None),
    ]


async def test_the_functions_of_two_items_are_replaced_apart(session: AsyncSession) -> None:
    account, _ = await create_account(session)
    kettle, pot = (
        await add_item(session, account.id, "Kettle"),
        await add_item(session, account.id, "Pot"),
    )
    await replace_functions(session, account.id, kettle, [function("boils water")], NOW)
    await replace_functions(session, account.id, pot, [function("boils water")], NOW)

    await replace_functions(session, account.id, pot, [function("cooks soup")], LATER)

    assert [row.text for row in await read_functions(session, account.id, kettle)] == [
        "boils water"
    ]
    assert [row.text for row in await read_functions(session, account.id, pot)] == ["cooks soup"]


async def test_a_function_cannot_point_into_another_account(session: AsyncSession) -> None:
    owner, other = (await create_account(session))[0], (await create_account(session))[0]
    others_kettle = await add_item(session, other.id, "Kettle")

    with pytest.raises(IntegrityError):
        await replace_functions(session, owner.id, others_kettle, [function("boils water")], NOW)


async def test_deleting_an_item_deletes_its_functions(session: AsyncSession) -> None:
    account, _ = await create_account(session)
    kettle, pot = (
        await add_item(session, account.id, "Kettle"),
        await add_item(session, account.id, "Pot"),
    )
    await replace_functions(session, account.id, kettle, [function("boils water")], NOW)
    await replace_functions(session, account.id, pot, [function("cooks soup")], NOW)

    await session.execute(delete(Item).where(Item.account_id == account.id, Item.id == pot))

    assert [(row.item_id, row.text) for row in await rows(session, account.id)] == [
        (kettle, "boils water")
    ]
