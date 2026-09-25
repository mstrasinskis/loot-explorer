"""The catalog search on the test database: its channels and their fusion, the filters, the
container and similarTo, and the account's items only."""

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
from app.search.query import CatalogQuery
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


def catalog_query(**fields: Any) -> CatalogQuery:
    empty = {
        "names": [],
        "categories": [],
        "colors": [],
        "container": None,
        "similar_to": None,
        "text": "",
    }
    return CatalogQuery.model_validate(empty | fields)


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
    embedding: list[float] | None = None,
    **fields: Any,
) -> list[uuid.UUID]:
    result = await search_catalog(session, account_id, catalog_query(**fields), embedding)
    return result.item_ids


async def test_a_name_matches_despite_a_typo(session: AsyncSession, account: uuid.UUID) -> None:
    kindle = await add(session, account, "Kindle Paperwhite")
    macbook = await add(session, account, "MacBook Air 13-inch")
    await add(session, account, "Garden hose")

    assert await search(session, account, names=["kindel"]) == [kindle]
    assert await search(session, account, names=["macbok"]) == [macbook]


async def test_name_matches_come_first_best_first(
    session: AsyncSession, account: uuid.UUID
) -> None:
    kindle = await add(session, account, "Kindle Paperwhite", direction(0, 1))
    macbook = await add(session, account, "MacBook Air 13-inch", direction(0, 1))
    lamp = await add(session, account, "Book light", direction(1, 0))

    found = await search(
        session, account, direction(1, 0), names=["kindel", "macbook"], text="reading light"
    )

    # The vector channel ranks the lamp first. MacBook matches its name exactly, and Kindle with
    # a typo.
    assert found == [macbook, kindle, lamp]


async def test_a_name_match_is_not_repeated_among_the_others(
    session: AsyncSession, account: uuid.UUID
) -> None:
    macbook = await add(session, account, "MacBook Air 13-inch", direction(1, 0))
    sleeve = await add(
        session, account, "Laptop sleeve", direction(1, 1), description="Fits the MacBook"
    )

    found = await search(session, account, direction(1, 0), names=["macbook"], text="laptop")

    assert found == [macbook, sleeve]


async def test_names_alone_return_only_their_matches(
    session: AsyncSession, account: uuid.UUID
) -> None:
    kindle = await add(session, account, "Kindle Paperwhite", direction(1, 0))
    novel = await add(session, account, "Hardcover novel", direction(1, 1))

    assert await search(session, account, direction(1, 0), names=["kindle"]) == [kindle]
    # A name that matches no item leaves the ranking to the other channels.
    assert await search(session, account, direction(1, 1), names=["chelsea boots"]) == [
        novel,
        kindle,
    ]


async def test_the_full_text_needs_every_word(session: AsyncSession, account: uuid.UUID) -> None:
    umbrella = await add(session, account, "Umbrella", description="Keeps the rain off")
    await add(session, account, "Rain boots")

    # The English configuration ignores "an", "for" and "the".
    assert await search(session, account, text="an umbrella for the rain") == [umbrella]


async def test_the_full_text_ranks_a_word_in_the_name_above_one_elsewhere(
    session: AsyncSession, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    anorak = await add(session, account, "Anorak", description="For rain")
    umbrella = await add(session, account, "Rain umbrella")

    assert await search(session, account, text="rain") == [umbrella, anorak]
    monkeypatch.setattr(catalog, "FULL_TEXT_DEPTH", 1)
    assert await search(session, account, text="rain") == [umbrella]


async def test_the_vector_channel_ranks_by_cosine_distance(
    session: AsyncSession, account: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    near = await add(session, account, "Wool socks", direction(1, 0))
    nearer = await add(session, account, "Wool scarf", direction(3, 1))
    far = await add(session, account, "Sun hat", direction(0, 1))
    # Without an entry, so only the full text could find it
    await add(session, account, "Winter coat")

    # No item has the word, so the vector channel ranks alone.
    assert await search(session, account, direction(2, 1), text="warmth") == [nearer, near, far]
    monkeypatch.setattr(catalog, "VECTOR_DEPTH", 2)
    assert await search(session, account, direction(2, 1), text="warmth") == [nearer, near]


async def test_an_item_that_both_channels_find_ranks_above_the_best_of_one(
    session: AsyncSession, account: uuid.UUID
) -> None:
    umbrella = await add(session, account, "Rain umbrella", direction(1, 1))
    poncho = await add(session, account, "Poncho", direction(1, 0))
    hose = await add(session, account, "Garden hose", direction(0, 1))

    found = await search(session, account, direction(1, 0), text="rain")

    # The umbrella: first in the full text and second in the vector channel
    assert found == [umbrella, poncho, hose]


async def test_the_full_text_channel_can_be_left_out(
    session: AsyncSession, account: uuid.UUID
) -> None:
    umbrella = await add(session, account, "Rain umbrella", direction(1, 1))
    poncho = await add(session, account, "Poncho", direction(1, 0))
    hose = await add(session, account, "Garden hose", direction(0, 1))

    result = await search_catalog(
        session, account, catalog_query(text="rain"), direction(1, 0), full_text=False
    )

    # By the vector alone. The full text would rank the umbrella first.
    assert result.item_ids == [poncho, umbrella, hose]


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

    assert await search(session, account, direction(1, 0), text="rain") == [anorak, umbrella]


async def test_a_search_returns_at_most_ten_items(
    session: AsyncSession, account: uuid.UUID
) -> None:
    boxes = [await add(session, account, f"Box {number:02}") for number in range(1, 13)]

    assert await search(session, account, names=["box"], text="box") == boxes[:10]


async def test_the_filters_narrow_every_channel(session: AsyncSession, account: uuid.UUID) -> None:
    # Stored as the user typed it
    blue = await add(
        session, account, "Blue sneakers", direction(1, 0), category="footwear", color="Blue"
    )
    await add(session, account, "Red sneakers", direction(1, 0), category="footwear", color="red")
    await add(session, account, "Blue shirt", direction(1, 0), category="clothing", color="blue")

    found = await search(
        session,
        account,
        direction(1, 0),
        names=["sneakers"],
        categories=["footwear"],
        colors=["blue"],
        text="sneakers",
    )

    assert found == [blue]


async def test_filters_alone_list_every_item_that_passes_by_name(
    session: AsyncSession, account: uuid.UUID
) -> None:
    # More than a ranked search returns
    boxes = [
        await add(session, account, f"Box {number:02}", category="storage", color="blue")
        for number in range(12, 0, -1)
    ]
    bag = await add(session, account, "Bag", category="bags", color="Red")
    await add(session, account, "Green box", category="storage", color="green")
    await add(session, account, "Red scarf", category="accessories", color="red")

    found = await search(
        session, account, direction(1, 0), categories=["storage", "bags"], colors=["blue", "red"]
    )

    assert found == [bag, *reversed(boxes)]


async def test_a_container_lists_its_contents(session: AsyncSession, account: uuid.UUID) -> None:
    red_box = await add(session, account, "Red storage box", isContainer=True)
    blue_box = await add(session, account, "Blue storage box", isContainer=True)
    gloves = await add(session, account, "Winter gloves", storedIn=str(red_box))
    scarf = await add(session, account, "Wool scarf", storedIn=str(red_box))
    await add(session, account, "Tape measure", storedIn=str(blue_box))
    query = catalog_query(container="red storage box")

    result = await search_catalog(session, account, query, None)

    # Both boxes match the name, and the red one best.
    assert result.item_ids == [gloves, scarf]
    assert result.query == query


async def test_a_container_resolves_by_its_color_and_name(
    session: AsyncSession, account: uuid.UUID
) -> None:
    # Its ID comes first, so the name alone would pick the blue box.
    blue_box = await add(
        session, account, "Storage box", item_id=uuid.UUID(int=1), color="blue", isContainer=True
    )
    red_box = await add(
        session, account, "Storage box", item_id=uuid.UUID(int=2), color="red", isContainer=True
    )
    await add(session, account, "Tape measure", storedIn=str(blue_box))
    gloves = await add(session, account, "Winter gloves", storedIn=str(red_box))

    assert await search(session, account, container="red storage box") == [gloves]


async def test_a_container_that_is_found_filters_the_ranked_items(
    session: AsyncSession, account: uuid.UUID
) -> None:
    box = await add(session, account, "Toolbox", isContainer=True)
    drill = await add(session, account, "Cordless drill", storedIn=str(box))
    await add(session, account, "Drill bits")

    assert await search(session, account, container="toolbox", text="drill") == [drill]


async def test_a_container_that_is_not_found_joins_the_text(
    session: AsyncSession, account: uuid.UUID
) -> None:
    # Not a container, so the search never lists what it holds.
    bag = await add(session, account, "Tote bag", material="canvas")
    await add(session, account, "Umbrella", storedIn=str(bag))

    result = await search_catalog(
        session, account, catalog_query(container="tote bag", text="canvas"), None
    )

    assert result.item_ids == [bag]
    assert result.query == catalog_query(text="canvas tote bag")


async def test_similar_to_ranks_by_the_items_embedding_without_the_item(
    session: AsyncSession, account: uuid.UUID
) -> None:
    await add(session, account, "Denim jacket", direction(1, 0))
    leather = await add(session, account, "Leather jacket", direction(3, 1))
    hose = await add(session, account, "Garden hose", direction(0, 1))
    query = catalog_query(similar_to="denim jacket")

    # The query's own embedding would rank the hose first.
    result = await search_catalog(session, account, query, direction(0, 1))

    assert result.item_ids == [leather, hose]
    assert result.query == query


async def test_similar_to_an_item_without_an_entry_keeps_the_querys_embedding(
    session: AsyncSession, account: uuid.UUID
) -> None:
    await add(session, account, "Denim jacket")
    leather = await add(session, account, "Leather jacket", direction(3, 1))
    hose = await add(session, account, "Garden hose", direction(0, 1))

    found = await search(session, account, direction(0, 1), similar_to="denim jacket")

    assert found == [hose, leather]


async def test_similar_to_an_item_that_is_not_found_joins_the_text(
    session: AsyncSession, account: uuid.UUID
) -> None:
    gloves = await add(
        session, account, "Winter gloves", material="wool", description="From a set with a scarf"
    )

    result = await search_catalog(
        session, account, catalog_query(similar_to="wool scarf"), direction(1, 0)
    )

    assert result.item_ids == [gloves]
    assert result.query == catalog_query(text="wool scarf")


async def test_similar_to_resolves_by_the_items_color_and_name(
    session: AsyncSession, account: uuid.UUID
) -> None:
    await add(session, account, "USB-C charging cable", direction(1, 0), color="white")
    braided = await add(session, account, "Braided USB-C cable", direction(3, 1), color="black")

    # The name alone would pick the braided cable, and return the white one.
    assert await search(session, account, similar_to="white USB-C cable") == [braided]


async def test_a_text_of_stop_words_leaves_the_vector_channel(
    session: AsyncSession, account: uuid.UUID
) -> None:
    socks = await add(session, account, "Wool socks", direction(1, 0))
    hat = await add(session, account, "Sun hat", direction(0, 1))

    assert await search(session, account, direction(1, 0), text="where is the") == [socks, hat]


async def test_another_accounts_items_never_appear(
    session: AsyncSession, account: uuid.UUID
) -> None:
    other = await new_account(session)
    mine = await add(session, account, "Kindle Paperwhite", direction(0, 1), category="electronics")
    box = await add(
        session, other, "Kindle box", direction(0, 1), category="electronics", isContainer=True
    )
    await add(
        session, other, "Kindle cover", direction(0, 1), category="electronics", storedIn=str(box)
    )
    await add(session, other, "Denim jacket", direction(1, 0))

    found = await search(session, account, direction(0, 1), names=["kindle"], text="kindle")
    assert found == [mine]
    assert await search(session, account, categories=["electronics"]) == [mine]
    # Found in the other account, the box would hold none of this account's items.
    result = await search_catalog(
        session, account, catalog_query(container="kindle box"), direction(0, 1)
    )
    assert (result.item_ids, result.query.container) == ([mine], None)
    # Found in the other account, the jacket's embedding would rank the Kindle.
    result = await search_catalog(session, account, catalog_query(similar_to="denim jacket"), None)
    assert (result.item_ids, result.query.similar_to) == ([], None)
