"""The pairs of items whose functions lie near each other, which the search for replaceable
things has the judge decide: find_pairs() in app/search/replacements.py."""

import uuid

import httpx
import pytest
import respx
from sqlalchemy.ext.asyncio import AsyncConnection

from app.search.replacements import MAX_MATCHES_PER_PAIR, Pair, find_pairs
from app.search.vectors import read_function_embeddings
from tests.conftest import create_account, db_session
from tests.helpers import EMBEDDING_MODEL
from tests.replaceable import embed_by_text, save, save_kitchen
from tests.vectors import keyed_account

pytestmark = pytest.mark.anyio

THRESHOLD = 0.75


async def pairs_of(
    db_connection: AsyncConnection, token: str, threshold: float = THRESHOLD, **options: object
) -> list[Pair]:
    account = await keyed_account(db_connection, token)
    async with db_session(db_connection) as session:
        vectors = await read_function_embeddings(session, account.key, account.id, EMBEDDING_MODEL)
    return find_pairs(vectors, threshold=threshold, **options)  # type: ignore[arg-type]


def described(pairs: list[Pair], names: dict[uuid.UUID, str]) -> list[tuple[frozenset[str], float]]:
    """Each pair as its two names with its similarity, rounded to the hundredth, as the 8-bit
    integers that the item keeps hold the vectors."""
    return [
        (frozenset((names[pair.first], names[pair.second])), round(pair.similarity, 2))
        for pair in pairs
    ]


async def test_every_two_items_with_near_functions_are_a_pair_the_nearest_first(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    things = await save_kitchen(api, token)
    names = {item_id: name for name, item_id in things.items()}

    pairs = await pairs_of(db_connection, token)

    # The stovetop kettle and the thermos lie 0.72 from each other, under the threshold.
    assert sorted(described(pairs[:2], names), key=str) == sorted(
        [
            (frozenset({"Electric kettle", "Stovetop kettle"}), 0.9),
            (frozenset({"Toaster", "Sandwich grill"}), 0.9),
        ],
        key=str,
    )
    assert sorted(described(pairs[2:], names), key=str) == sorted(
        [
            (frozenset({"Electric kettle", "Thermos"}), 0.8),
            (frozenset({"Canvas tote", "Backpack"}), 0.8),
        ],
        key=str,
    )
    # A pair's first item is the one whose ID sorts first, and equals come in the IDs' order.
    assert all(pair.first < pair.second for pair in pairs)
    assert [(pair.first, pair.second) for pair in pairs[:2]] == sorted(
        (pair.first, pair.second) for pair in pairs[:2]
    )
    assert len(described(await pairs_of(db_connection, token, 0.7), names)) == 5


async def test_a_pair_keeps_the_functions_that_found_it_as_its_first_and_second_items_have_them(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    kettle = await save(api, token, "Electric kettle", "boils water", "toasts bread")
    stovetop = await save(api, token, "Stovetop kettle", "heats water on a hob", "boils water")

    [pair] = await pairs_of(db_connection, token)

    matches = [
        (
            match.first_function if pair.first == kettle else match.second_function,
            match.second_function if pair.first == kettle else match.first_function,
            round(match.similarity, 2),
        )
        for match in pair.matches
    ]
    assert {pair.first, pair.second} == {kettle, stovetop}
    # The nearest first: the function that both have, then the kettle's with the hob's. Two
    # functions of one item never match each other.
    assert matches == [
        ("boils water", "boils water", 1.0),
        ("boils water", "heats water on a hob", 0.9),
    ]
    assert len(pair.matches) <= MAX_MATCHES_PER_PAIR


async def test_a_scope_keeps_the_pairs_of_its_items_and_an_excluded_item_has_none(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=embed_by_text)
    token = await create_account(api)
    things = await save_kitchen(api, token)
    names = {item_id: name for name, item_id in things.items()}

    scoped = await pairs_of(db_connection, token, items=[things["Thermos"], things["Toaster"]])
    without = await pairs_of(db_connection, token, excluded=[things["Electric kettle"]])

    assert {pair for pair, _ in described(scoped, names)} == {
        frozenset({"Electric kettle", "Thermos"}),
        frozenset({"Toaster", "Sandwich grill"}),
    }
    assert {pair for pair, _ in described(without, names)} == {
        frozenset({"Toaster", "Sandwich grill"}),
        frozenset({"Canvas tote", "Backpack"}),
    }


async def test_an_account_without_functions_has_no_pair(
    api: httpx.AsyncClient, db_connection: AsyncConnection, embeddings_route: respx.Route
) -> None:
    token = await create_account(api)
    await save(api, token, "Electric kettle")

    assert await pairs_of(db_connection, token) == []
