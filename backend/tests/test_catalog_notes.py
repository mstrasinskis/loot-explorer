"""How a save replaces the notes of an item, or of the person, on the test database: the
identity rule, the order, the account scope and the cascades."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.catalog.content import open_note, open_note_text
from app.catalog.notes import replace_notes
from app.catalog.schemas import ItemInput, NoteInput
from app.catalog.service import save_item
from app.crypto import SealError
from app.models import Item, Note
from tests.conftest import db_session
from tests.helpers import EMBEDDING_MODEL
from tests.items import ITEM
from tests.vectors import KeyedAccount, new_keyed_account

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 10, 11, 9, 30, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)


@pytest.fixture
async def session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with db_session(db_connection) as session:
        yield session


def note(
    text: str, source: str = "recognition", related_item_id: uuid.UUID | None = None
) -> NoteInput:
    return NoteInput(text=text, source=source, related_item_id=related_item_id)  # type: ignore[arg-type]


async def add_item(session: AsyncSession, account: KeyedAccount, name: str) -> uuid.UUID:
    item_id = uuid.uuid4()
    item = ItemInput.model_validate(ITEM | {"name": name, "notes": []})
    await save_item(session, account.key, account.id, item_id, item, EMBEDDING_MODEL)
    return item_id


async def rows(session: AsyncSession, account: KeyedAccount) -> list[SimpleNamespace]:
    """The account's notes, opened, with their positions."""
    result = await session.scalars(
        select(Note)
        .where(Note.account_id == account.id)
        .order_by(Note.item_id.nulls_last(), Note.position)
    )
    return [
        SimpleNamespace(**vars(open_note(account.key, row)), position=row.position)
        for row in result
    ]


async def test_a_repeated_note_keeps_its_row_and_the_others_are_written_anew(
    session: AsyncSession,
) -> None:
    account = await new_keyed_account(session)
    item_id = await add_item(session, account, "Canvas tote bag")
    await replace_notes(
        session,
        account.key,
        account.id,
        item_id,
        [note("Natural canvas tote"), note("Long handles")],
        NOW,
    )
    [tote, handles] = await rows(session, account)

    # The handles note comes first now and claims another source, the tote note is edited, and
    # one note is new.
    await replace_notes(
        session,
        account.key,
        account.id,
        item_id,
        [
            note("Long handles", "user"),
            note("Natural canvas tote, washed once", "user"),
            note("Goes to the market", "decluttering"),
        ],
        LATER,
    )

    [kept, edited, added] = await rows(session, account)
    assert (kept.id, kept.source, kept.created_at, kept.position) == (
        handles.id,
        "recognition",
        NOW,
        0,
    )
    assert (edited.text, edited.source, edited.created_at, edited.position) == (
        "Natural canvas tote, washed once",
        "user",
        LATER,
        1,
    )
    assert (added.text, added.source, added.created_at, added.position) == (
        "Goes to the market",
        "decluttering",
        LATER,
        2,
    )
    assert tote.id not in {kept.id, edited.id, added.id}


async def test_the_same_text_with_another_related_item_is_another_note(
    session: AsyncSession,
) -> None:
    account = await new_keyed_account(session)
    bike = await add_item(session, account, "Bike")
    pump, lock = (
        await add_item(session, account, "Pump"),
        await add_item(session, account, "Lock"),
    )
    await replace_notes(
        session, account.key, account.id, bike, [note("Goes with", "user", pump)], NOW
    )
    [first] = await rows(session, account)

    await replace_notes(
        session,
        account.key,
        account.id,
        bike,
        [note("Goes with", "user", lock), note("Goes with", "user", pump)],
        LATER,
    )

    [to_lock, to_pump] = await rows(session, account)
    assert (to_lock.related_item_id, to_lock.created_at) == (lock, LATER)
    assert (to_pump.id, to_pump.related_item_id, to_pump.created_at) == (first.id, pump, NOW)


async def test_the_persons_notes_and_an_items_are_replaced_apart(session: AsyncSession) -> None:
    account = await new_keyed_account(session)
    item_id = await add_item(session, account, "Canvas tote bag")
    await replace_notes(
        session, account.key, account.id, None, [note("I swim on Mondays", "user")], NOW
    )
    await replace_notes(
        session, account.key, account.id, item_id, [note("Goes to the pool", "user")], NOW
    )

    await replace_notes(
        session, account.key, account.id, None, [note("I swim on Tuesdays", "user")], LATER
    )

    assert [(row.item_id, row.text) for row in await rows(session, account)] == [
        (item_id, "Goes to the pool"),
        (None, "I swim on Tuesdays"),
    ]


async def test_a_note_cannot_point_into_another_account(session: AsyncSession) -> None:
    owner, other = await new_keyed_account(session), await new_keyed_account(session)
    bike = await add_item(session, owner, "Bike")
    others_pump = await add_item(session, other, "Pump")

    with pytest.raises(IntegrityError):
        await replace_notes(
            session, owner.key, owner.id, bike, [note("Goes with", "user", others_pump)], NOW
        )


async def test_deleting_an_item_deletes_its_notes_and_the_links_to_it(
    session: AsyncSession,
) -> None:
    account = await new_keyed_account(session)
    bike, pump = (
        await add_item(session, account, "Bike"),
        await add_item(session, account, "Pump"),
    )
    await replace_notes(session, account.key, account.id, pump, [note("A floor pump")], NOW)
    await replace_notes(
        session,
        account.key,
        account.id,
        bike,
        [note("A city bike"), note("Goes with", "user", pump)],
        NOW,
    )
    await replace_notes(
        session, account.key, account.id, None, [note("I cycle to work", "user")], NOW
    )

    await session.execute(delete(Item).where(Item.account_id == account.id, Item.id == pump))

    assert [(row.item_id, row.text) for row in await rows(session, account)] == [
        (bike, "A city bike"),
        (None, "I cycle to work"),
    ]


async def test_the_text_is_sealed_in_the_notes_row(session: AsyncSession) -> None:
    account = await new_keyed_account(session)
    item_id = await add_item(session, account, "Canvas tote bag")
    await replace_notes(
        session, account.key, account.id, item_id, [note("Natural canvas tote")], NOW
    )

    [row] = await session.scalars(select(Note).where(Note.account_id == account.id))

    assert b"canvas" not in row.text
    assert open_note_text(account.key, row.id, row.text) == "Natural canvas tote"
    # Under another note's ID, the text does not open.
    with pytest.raises(SealError):
        open_note_text(account.key, uuid.uuid4(), row.text)
