"""The catalog search on the test database: its channels and their fusion, and the account's
items only."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.accounts.service import create_account
from app.catalog.schemas import ItemInput
from app.catalog.service import save_item
from app.search import catalog
from app.search.catalog import search_catalog
from app.search.index import store_entries
from tests.conftest import joined_session
from tests.helpers import EMBEDDING_MODEL, direction
from tests.items import ITEM

pytestmark = pytest.mark.anyio

# ITEM without its words, so that each test's full text finds only what the test gives it.
# The English configuration ignores "other".
PLAIN: dict[str, Any] = ITEM | {
    "description": "",
    "tags": [],
    "color": "",
    "material": "",
    "category": "other",
}


@pytest.fixture
async def session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with joined_session(db_connection) as session:
        yield session


async def new_account(session: AsyncSession) -> uuid.UUID:
    account, _ = await create_account(session)
    return account.id


@pytest.fixture
async def account(session: AsyncSession) -> uuid.UUID:
    return await new_account(session)


async def add(
    session: AsyncSession,
    account_id: uuid.UUID,
    name: str,
    embedding: list[float] | None = None,
    *,
    item_id: uuid.UUID | None = None,
    **fields: Any,
) -> uuid.UUID:
    """Save PLAIN with `name` and the API fields in `fields`, and an entry with `embedding`."""
    item_id = item_id or uuid.uuid4()
    item = ItemInput.model_validate(PLAIN | {"name": name, **fields})
    _, _, text = await save_item(session, account_id, item_id, item, EMBEDDING_MODEL)
    if embedding is not None:
        assert text is not None
        await store_entries(session, account_id, EMBEDDING_MODEL, [(item_id, text, embedding)])
        await session.commit()
    return item_id


async def search(
    session: AsyncSession,
    account_id: uuid.UUID,
    query: str,
    embedding: list[float] | None = None,
) -> list[uuid.UUID]:
    return await search_catalog(session, account_id, query, embedding)


async def test_the_full_text_needs_every_word(session: AsyncSession, account: uuid.UUID) -> None:
    umbrella = await add(session, account, "Umbrella", description="Keeps the rain off")
    await add(session, account, "Rain boots")

    # The English configuration ignores "an", "for" and "the".
    assert await search(session, account, "an umbrella for the rain") == [umbrella]


async def test_the_full_text_ranks_a_word_in_the_name_above_one_elsewhere(
    session: AsyncSession, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    anorak = await add(session, account, "Anorak", description="For rain")
    umbrella = await add(session, account, "Rain umbrella")

    assert await search(session, account, "rain") == [umbrella, anorak]
    monkeypatch.setattr(catalog, "FULL_TEXT_DEPTH", 1)
    assert await search(session, account, "rain") == [umbrella]


async def test_the_vector_channel_ranks_by_cosine_distance(
    session: AsyncSession, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    near = await add(session, account, "Wool socks", direction(1, 0))
    nearer = await add(session, account, "Wool scarf", direction(3, 1))
    far = await add(session, account, "Sun hat", direction(0, 1))
    # Without an entry, so only the full text could find it
    await add(session, account, "Winter coat")

    # No item has the word, so the vector channel ranks alone.
    assert await search(session, account, "warmth", direction(2, 1)) == [nearer, near, far]
    monkeypatch.setattr(catalog, "VECTOR_DEPTH", 2)
    assert await search(session, account, "warmth", direction(2, 1)) == [nearer, near]


async def test_an_item_that_both_channels_find_ranks_above_the_best_of_one(
    session: AsyncSession, account: uuid.UUID
) -> None:
    umbrella = await add(session, account, "Rain umbrella", direction(1, 1))
    poncho = await add(session, account, "Poncho", direction(1, 0))
    hose = await add(session, account, "Garden hose", direction(0, 1))

    found = await search(session, account, "rain", direction(1, 0))

    # The umbrella: first in the full text and second in the vector channel
    assert found == [umbrella, poncho, hose]


async def test_the_full_text_channel_can_be_left_out(
    session: AsyncSession, account: uuid.UUID
) -> None:
    umbrella = await add(session, account, "Rain umbrella", direction(1, 1))
    poncho = await add(session, account, "Poncho", direction(1, 0))
    hose = await add(session, account, "Garden hose", direction(0, 1))

    found = await search_catalog(session, account, "rain", direction(1, 0), full_text=False)

    # By the vector alone. The full text would rank the umbrella first.
    assert found == [poncho, umbrella, hose]


async def test_a_tie_is_broken_by_name(session: AsyncSession, account: uuid.UUID) -> None:
    # First in the full text, and second in the vector channel. Its ID comes first, so only the
    # names put the anorak before it.
    umbrella = await add(
        session, account, "Rain umbrella", direction(1, 1), item_id=uuid.UUID(int=1)
    )
    # Second in the full text, and first in the vector channel
    anorak = await add(
        session,
        account,
        "Anorak",
        direction(1, 0),
        item_id=uuid.UUID(int=2),
        description="For rain",
    )

    assert await search(session, account, "rain", direction(1, 0)) == [anorak, umbrella]


async def test_a_search_returns_at_most_ten_items(
    session: AsyncSession, account: uuid.UUID
) -> None:
    boxes = [await add(session, account, f"Box {number:02}") for number in range(1, 13)]

    assert await search(session, account, "box") == boxes[:10]


async def test_a_query_of_stop_words_leaves_the_vector_channel(
    session: AsyncSession, account: uuid.UUID
) -> None:
    socks = await add(session, account, "Wool socks", direction(1, 0))
    hat = await add(session, account, "Sun hat", direction(0, 1))

    assert await search(session, account, "where is the", direction(1, 0)) == [socks, hat]


async def test_another_accounts_items_never_appear(
    session: AsyncSession, account: uuid.UUID
) -> None:
    other = await new_account(session)
    mine = await add(session, account, "Kindle Paperwhite", direction(0, 1))
    await add(session, other, "Kindle Oasis", direction(0, 1))

    assert await search(session, account, "kindle", direction(0, 1)) == [mine]
