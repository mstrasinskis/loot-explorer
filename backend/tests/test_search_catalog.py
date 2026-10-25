"""The catalog search on the test database: the ranking by the query's embedding, the limit of
ten, and the account's items only."""

import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.catalog.schemas import ItemInput
from app.catalog.service import save_item
from app.search.catalog import search_catalog
from app.search.index import store_embeddings
from tests.conftest import joined_session
from tests.helpers import EMBEDDING_MODEL, direction
from tests.items import ITEM
from tests.vectors import KeyedAccount, change_vectors, new_keyed_account

pytestmark = pytest.mark.anyio


@pytest.fixture
async def session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with joined_session(db_connection) as session:
        yield session


@pytest.fixture
async def account(session: AsyncSession) -> KeyedAccount:
    return await new_keyed_account(session)


async def add(
    session: AsyncSession,
    account: KeyedAccount,
    name: str,
    embedding: list[float] | None = None,
    *,
    item_id: uuid.UUID | None = None,
) -> uuid.UUID:
    """Save ITEM with `name`, and its embedding, `embedding`."""
    item_id = item_id or uuid.uuid4()
    item = ItemInput.model_validate(ITEM | {"name": name})
    _, _, text = await save_item(session, account.key, account.id, item_id, item, EMBEDDING_MODEL)
    if embedding is not None:
        assert text is not None
        await store_embeddings(
            session, account.key, account.id, EMBEDDING_MODEL, [(item_id, text, embedding)]
        )
        await session.commit()
    return item_id


async def search(
    session: AsyncSession, account: KeyedAccount, embedding: list[float]
) -> list[uuid.UUID]:
    return await search_catalog(session, account.key, account.id, embedding, EMBEDDING_MODEL)


async def test_the_items_are_ranked_by_cosine_distance(
    session: AsyncSession, account: KeyedAccount
) -> None:
    near = await add(session, account, "Wool socks", direction(1, 0))
    nearer = await add(session, account, "Wool scarf", direction(3, 1))
    far = await add(session, account, "Sun hat", direction(0, 1))
    # Without an embedding, so the search cannot find it
    await add(session, account, "Winter coat")

    assert await search(session, account, direction(2, 1)) == [nearer, near, far]


async def test_a_tie_is_broken_by_name(session: AsyncSession, account: KeyedAccount) -> None:
    # Its ID comes first, so only the names put the anorak before it.
    umbrella = await add(
        session, account, "Rain umbrella", direction(1, 0), item_id=uuid.UUID(int=1)
    )
    anorak = await add(session, account, "Anorak", direction(1, 0), item_id=uuid.UUID(int=2))

    assert await search(session, account, direction(1, 0)) == [anorak, umbrella]


async def test_a_search_returns_at_most_ten_items(
    session: AsyncSession, account: KeyedAccount
) -> None:
    boxes = [
        await add(session, account, f"Box {number:02}", direction(1, 0)) for number in range(1, 13)
    ]

    assert await search(session, account, direction(1, 0)) == boxes[:10]


async def test_another_accounts_items_never_appear(
    session: AsyncSession, account: KeyedAccount
) -> None:
    other = await new_keyed_account(session)
    mine = await add(session, account, "Kindle Paperwhite", direction(0, 1))
    await add(session, other, "Kindle Oasis", direction(0, 1))

    assert await search(session, account, direction(0, 1)) == [mine]


async def test_the_vectors_of_another_model_are_not_searched(
    session: AsyncSession, account: KeyedAccount
) -> None:
    current = await add(session, account, "Wool socks", direction(1, 0))
    stale = await add(session, account, "Wool scarf", direction(1, 0))
    await change_vectors(session, account, stale, lambda vectors: None, model="another/model")

    assert await search(session, account, direction(1, 0)) == [current]
