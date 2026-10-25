"""The shortlist of decluttering: app/decluttering/shortlist.py."""

import uuid
from datetime import UTC, datetime

import httpx
import pytest
import respx
from sqlalchemy.ext.asyncio import AsyncConnection

from app.decluttering.rendering import CatalogItem
from app.decluttering.shortlist import (
    Candidate,
    rarity,
    read_candidates,
    replacers_needed,
    shortlist,
)
from app.decluttering.trials import start_trial
from app.search.replacements import FunctionMatch, Replacement, Replacements
from app.search.vectors import read_function_embeddings
from tests.conftest import create_account, joined_session
from tests.helpers import EMBEDDING_MODEL
from tests.items import ITEM, function, new_id, put_item
from tests.test_search_replacements import THRESHOLD, embed_by_text
from tests.vectors import keyed_account

pytestmark = pytest.mark.anyio


def item(number: int, days_between_uses: float = 7, *functions: str) -> CatalogItem:
    return CatalogItem(
        id=uuid.uuid4(),
        number=number,
        name=f"Item {number}",
        category="kitchen",
        colors=("white",),
        stored_in=None,
        is_container=False,
        days_between_uses=days_between_uses,
        purchase_price=10,
        annual_upkeep=0,
        notes=(),
        functions=functions,
    )


def replacement(other: CatalogItem, *covered: str) -> Replacement:
    """A replacement that covers the functions, each by the other item's function of the same
    name."""
    return Replacement(other.id, [FunctionMatch(text, text, 0.9) for text in covered])


def candidate(
    own: CatalogItem, *replacements: Replacement, unsearchable: list[str] | None = None
) -> Candidate:
    searched = [text for text in own.functions if text not in (unsearchable or [])]
    return Candidate(own, Replacements(searched, unsearchable or [], list(replacements)))


def numbers(listed: list[Candidate]) -> list[int]:
    return [candidate.item.number for candidate in listed]


def test_coverage_is_the_share_of_the_searched_functions_that_some_replacement_covers() -> None:
    kettle = item(1, 7, "boils water", "whistles when ready", "fills a bottle")
    pot = item(2)
    full = candidate(
        kettle, replacement(pot, "boils water", "whistles when ready", "fills a bottle")
    )
    assert full.coverage == 1
    part = candidate(kettle, replacement(pot, "boils water"), replacement(item(3), "boils water"))
    assert part.coverage == pytest.approx(1 / 3)
    # A function without a vector is not searched, so it counts neither way
    unsearched = candidate(kettle, replacement(pot, "boils water"), unsearchable=["fills a bottle"])
    assert unsearched.coverage == 0.5


def test_the_replacers_needed_are_the_fewest_that_cover_the_covered_functions_together() -> None:
    kettle = item(1, 7, "boils water", "whistles when ready", "fills a bottle")
    pot, bottle, both = item(2), item(3), item(4)
    one = Replacements(
        list(kettle.functions),
        [],
        [
            replacement(both, "boils water", "fills a bottle"),
            replacement(pot, "boils water"),
            replacement(bottle, "fills a bottle"),
        ],
    )
    assert replacers_needed(one) == 1
    two = Replacements(
        list(kettle.functions),
        [],
        [
            replacement(both, "boils water", "whistles when ready"),
            replacement(pot, "boils water"),
            replacement(bottle, "fills a bottle"),
        ],
    )
    assert replacers_needed(two) == 2
    assert replacers_needed(Replacements(list(kettle.functions), [], [])) == 0


def test_never_used_is_rarer_than_hardly_ever_which_is_rarer_than_weekly() -> None:
    assert rarity(0) > rarity(487) > rarity(7)


def test_the_list_ranks_by_coverage_then_rarity_then_replacers_then_number() -> None:
    # Six candidates, each replaced by items of its own, so that none relates to another
    weekly_full = item(10, 7, "a", "b")
    daily_full = item(11, 1, "a", "b")
    never_half = item(12, 0, "a", "b")
    weekly_full_two_replacers = item(13, 7, "a", "b")
    weekly_full_later = item(14, 7, "a", "b")
    candidates = [
        candidate(weekly_full_later, replacement(item(24), "a", "b")),
        candidate(
            weekly_full_two_replacers, replacement(item(23), "a"), replacement(item(33), "b")
        ),
        candidate(never_half, replacement(item(22), "a")),
        candidate(daily_full, replacement(item(21), "a", "b")),
        candidate(weekly_full, replacement(item(20), "a", "b")),
    ]
    assert numbers(shortlist(candidates)) == [10, 14, 13, 11, 12]


def test_the_list_holds_the_size_at_most() -> None:
    candidates = [
        candidate(item(number, 7, "a"), replacement(item(number + 100), "a"))
        for number in range(1, 8)
    ]
    assert numbers(shortlist(candidates)) == [1, 2, 3, 4, 5]
    assert numbers(shortlist(candidates, size=2)) == [1, 2]


def test_of_two_items_that_could_replace_each_other_the_list_takes_the_one_that_ranks_first() -> (
    None
):
    electric = item(1, 7, "boils water")
    stovetop = item(2, 0, "heats water")
    toaster = item(3, 7, "toasts bread")
    grill = item(4, 30.44, "toasts bread")
    candidates = [
        candidate(electric, replacement(stovetop, "boils water")),
        candidate(stovetop, replacement(electric, "heats water")),
        candidate(toaster, replacement(grill, "toasts bread")),
        candidate(grill, replacement(toaster, "toasts bread")),
    ]
    # The never used kettle and the monthly used grill rank first among their pairs
    assert numbers(shortlist(candidates)) == [2, 4]


def test_a_candidate_waits_when_a_listed_item_could_replace_it_or_it_could_replace_one() -> None:
    first = item(1, 0, "a")
    second = item(2, 487, "a")
    third = item(3, 182.63, "a")
    fourth = item(4, 91.31, "b")
    other = item(5)
    candidates = [
        # The first is replaced by the second, which is not replaced by the first
        candidate(first, replacement(second, "a")),
        candidate(second, replacement(other, "a")),
        # The third is replaced by the first, which is not replaced by the third
        candidate(third, replacement(first, "a")),
        candidate(fourth, replacement(other, "b")),
    ]
    assert numbers(shortlist(candidates)) == [1, 4]


async def save(
    api: httpx.AsyncClient, token: str, name: str, *functions: str, **fields: object
) -> uuid.UUID:
    item_id = new_id()
    body = ITEM | {"name": name, "functions": [function(text) for text in functions], **fields}
    assert (await put_item(api, token, item_id, body)).status_code == 201
    return uuid.UUID(item_id)


async def test_the_candidates_are_the_items_with_a_replacement_outside_the_trials(
    api: httpx.AsyncClient, embeddings_route: respx.Route, db_connection: AsyncConnection
) -> None:
    embeddings_route.side_effect = embed_by_text
    token = await create_account(api)
    account = await keyed_account(db_connection, token)
    account_id = account.id
    electric = await save(api, token, "Electric kettle", "boils water", "fills a hot-water bottle")
    stovetop = await save(api, token, "Stovetop kettle", "heats water on a hob")
    thermos = await save(api, token, "Thermos", "keeps water hot")
    settled = await save(api, token, "Camping kettle", "simmers water")
    toaster = await save(api, token, "Toaster", "toasts bread")
    without_functions = await save(api, token, "Mystery box")
    async with joined_session(db_connection) as session:
        await start_trial(
            session, account.key, account_id, thermos, 14, "the kettle", datetime.now(UTC)
        )
        await session.commit()
    items = [
        CatalogItem(
            id=item_id,
            number=number,
            name="",
            category="kitchen",
            colors=("white",),
            stored_in=None,
            is_container=False,
            days_between_uses=7,
            purchase_price=10,
            annual_upkeep=0,
            notes=(),
            functions=functions,
        )
        for number, (item_id, functions) in enumerate(
            [
                (electric, ("boils water", "fills a hot-water bottle")),
                (stovetop, ("heats water on a hob",)),
                (thermos, ("keeps water hot",)),
                (settled, ("simmers water",)),
                (toaster, ("toasts bread",)),
                (without_functions, ()),
            ],
            start=1,
        )
    ]
    account = await keyed_account(db_connection, token)
    async with joined_session(db_connection) as session:
        vectors = await read_function_embeddings(session, account.key, account.id, EMBEDDING_MODEL)
    candidates = read_candidates(
        vectors, items, threshold=THRESHOLD, in_trials={thermos}, settled={settled}
    )
    assert [(candidate.item.id, candidate.replacement_ids) for candidate in candidates] == [
        (electric, {stovetop, settled}),
        (stovetop, {electric, settled}),
    ]
    assert candidates[0].coverage == 0.5
    assert candidates[0].replacements.uncovered == ["fills a hot-water bottle"]
