"""The replacements of an item by the vectors of the functions: app/search/replacements.py."""

import json
import uuid

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.models import ItemFunction
from app.search import replacements
from app.search.replacements import Replacements, find_replacements
from app.search.vectors import read_function_embeddings
from tests.conftest import create_account, joined_session
from tests.helpers import EMBEDDING_MODEL, direction, embeddings_body, vector
from tests.items import ITEM, function, new_id, put_item
from tests.vectors import change_vectors, keyed_account

pytestmark = pytest.mark.anyio

THRESHOLD = 0.8

# Unit vectors, so that the cosine similarity of two of them is their dot product: the next
# three lie 0.9, 0.85 and 0.82 from "boils water", the pot 0.6 from it and from the bottle, and
# the filler 0.95 from "fills a hot-water bottle".
VECTORS: dict[str, list[float]] = {
    "boils water": direction(1, 0),
    "heats water on a hob": direction(0.9, 0.43589),
    "keeps water hot": direction(0.85, 0.52678),
    "simmers water": direction(0.82, 0.57236),
    "warms a pot of water": direction(0.6, 0.6, 0.52915),
    "fills a hot-water bottle": direction(0, 1),
    "tops up a hot-water bottle": direction(0, 0.95, 0.31225),
    "toasts bread": direction(0, 0, 1),
}


def embed_by_text(request: httpx.Request) -> httpx.Response:
    """Answer an embeddings request with the vector of each text, and a default for an item's."""
    texts = json.loads(request.content)["input"]
    return httpx.Response(
        200, json=embeddings_body(*(VECTORS.get(text, vector(1)) for text in texts))
    )


async def save(api: httpx.AsyncClient, token: str, name: str, *functions: str) -> uuid.UUID:
    item_id = new_id()
    item = ITEM | {"name": name, "functions": [function(text) for text in functions]}
    assert (await put_item(api, token, item_id, item)).status_code == 201
    return uuid.UUID(item_id)


async def find(
    db_connection: AsyncConnection,
    token: str,
    item_id: uuid.UUID,
    excluded: frozenset[uuid.UUID] = frozenset(),
) -> Replacements:
    """The replacements of the item among the account's items, as a decluttering run finds
    them."""
    account = await keyed_account(db_connection, token)
    async with joined_session(db_connection) as session:
        vectors = await read_function_embeddings(session, account.key, account.id, EMBEDDING_MODEL)
    functions = await db_connection.scalars(
        select(ItemFunction.text)
        .where(ItemFunction.item_id == item_id)
        .order_by(ItemFunction.position)
    )
    return find_replacements(
        vectors, item_id, list(functions), threshold=THRESHOLD, excluded=excluded
    )


def found(result: Replacements) -> list[tuple[uuid.UUID, list[tuple[str, str, float]]]]:
    """Each replacement with its matches, the similarities rounded to the hundredth, as the 8-bit
    integers that the item keeps hold them."""
    return [
        (
            replacement.item_id,
            [
                (match.function, match.replacement_function, round(match.similarity, 2))
                for match in replacement.matches
            ],
        )
        for replacement in result.items
    ]


async def test_finds_the_items_whose_functions_lie_near_the_items_own(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water", "fills a hot-water bottle")
    stovetop = await save(api, token, "Stovetop kettle", "heats water on a hob")
    thermos = await save(api, token, "Thermos", "keeps water hot")
    await save(api, token, "Saucepan", "warms a pot of water")
    await save(api, token, "Toaster", "toasts bread")

    result = await find(db_connection, token, kettle)

    assert result.searched == ["boils water", "fills a hot-water bottle"]
    assert result.unsearchable == []
    assert found(result) == [
        (stovetop, [("boils water", "heats water on a hob", 0.9)]),
        (thermos, [("boils water", "keeps water hot", 0.85)]),
    ]
    assert [replacement.covered for replacement in result.items] == [["boils water"]] * 2
    assert result.uncovered == ["fills a hot-water bottle"]


async def test_a_replacement_that_covers_more_functions_ranks_first(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water", "fills a hot-water bottle")
    stovetop = await save(api, token, "Stovetop kettle", "heats water on a hob")
    urn = await save(api, token, "Hot-water urn", "keeps water hot", "fills a hot-water bottle")

    result = await find(db_connection, token, kettle)

    # The urn's matches come nearest first, so its covered functions do too.
    assert found(result) == [
        (
            urn,
            [
                ("fills a hot-water bottle", "fills a hot-water bottle", 1.0),
                ("boils water", "keeps water hot", 0.85),
            ],
        ),
        (stovetop, [("boils water", "heats water on a hob", 0.9)]),
    ]
    assert result.uncovered == []


async def test_the_item_itself_and_the_excluded_items_are_left_out(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    # Two functions of the kettle lie near each other, and never match each other.
    kettle = await save(api, token, "Electric kettle", "boils water", "heats water on a hob")
    stovetop = await save(api, token, "Stovetop kettle", "keeps water hot")

    result = await find(db_connection, token, kettle)
    without_stovetop = await find(db_connection, token, kettle, excluded=frozenset({stovetop}))

    assert found(result) == [
        (
            stovetop,
            [
                ("heats water on a hob", "keeps water hot", 0.99),
                ("boils water", "keeps water hot", 0.85),
            ],
        )
    ]
    assert without_stovetop.items == []
    assert without_stovetop.uncovered == ["boils water", "heats water on a hob"]


async def test_only_the_accounts_items_are_searched(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token, other_token = await create_account(api), await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water")
    await save(api, other_token, "Electric kettle", "boils water")

    result = await find(db_connection, token, kettle)

    assert result.items == []


async def test_functions_without_a_current_vector_are_neither_searched_nor_found(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water", "fills a hot-water bottle")
    stovetop = await save(api, token, "Stovetop kettle", "heats water on a hob")
    thermos = await save(api, token, "Thermos", "keeps water hot")
    account = await keyed_account(db_connection, token)
    await change_vectors(
        db_connection,
        account,
        kettle,
        lambda vectors: vectors.functions.pop("fills a hot-water bottle"),
    )
    await change_vectors(
        db_connection, account, stovetop, lambda vectors: None, model="another/model"
    )

    result = await find(db_connection, token, kettle)

    assert result.searched == ["boils water"]
    assert result.unsearchable == ["fills a hot-water bottle"]
    assert found(result) == [(thermos, [("boils water", "keeps water hot", 0.85)])]


async def test_one_match_per_function_and_replacement(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water")
    stovetop = await save(api, token, "Stovetop kettle", "keeps water hot", "heats water on a hob")

    result = await find(db_connection, token, kettle)

    # The nearest of the stovetop kettle's two functions, whatever their order.
    assert found(result) == [(stovetop, [("boils water", "heats water on a hob", 0.9)])]


async def test_each_function_keeps_its_nearest_matches_and_the_item_its_best_replacements(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(replacements, "MAX_MATCHES_PER_FUNCTION", 2)
    monkeypatch.setattr(replacements, "MAX_REPLACEMENTS", 2)
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water", "fills a hot-water bottle")
    await save(api, token, "Stovetop kettle", "heats water on a hob")
    await save(api, token, "Thermos", "keeps water hot")
    await save(api, token, "Simmer pot", "simmers water")
    urn = await save(api, token, "Hot-water urn", "fills a hot-water bottle")
    topper = await save(api, token, "Bottle filler", "tops up a hot-water bottle")

    result = await find(db_connection, token, kettle)

    # The simmer pot, third nearest to "boils water", is dropped by the first limit, and the two
    # kettles, nearer than the urn and the filler, by the second.
    assert found(result) == [
        (urn, [("fills a hot-water bottle", "fills a hot-water bottle", 1.0)]),
        (topper, [("fills a hot-water bottle", "tops up a hot-water bottle", 0.95)]),
    ]
