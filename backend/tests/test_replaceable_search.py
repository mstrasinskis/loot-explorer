"""The search for replaceable things (app/decluttering/search.py) on the test database, with the
judge on OpenRouter's mocked route: what it judges and what it keeps, the marks, the bound of a
search, the judge's failures, the time limit, and the progress it reports."""

import json
from collections.abc import Callable

import anyio
import httpx
import pytest
import respx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import Settings
from app.decluttering import search as search_module
from app.decluttering.search import Progress
from app.errors import ApiError, ErrorCode
from app.models import PairVerdict
from app.schemas import Usage
from tests.conftest import bearer, create_account
from tests.helpers import OPENROUTER_URL, USAGE, chat_completion
from tests.items import ITEM, function, put_item
from tests.replaceable import (
    answer_with,
    embed_by_text,
    goes,
    judge_with,
    named,
    names_of,
    save,
    save_kitchen,
    search,
)

pytestmark = pytest.mark.anyio

KETTLES = frozenset({"Electric kettle", "Stovetop kettle"})
KETTLE_AND_THERMOS = frozenset({"Electric kettle", "Thermos"})
TOASTERS = frozenset({"Toaster", "Sandwich grill"})
BAGS = frozenset({"Canvas tote", "Backpack"})
DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


@pytest.fixture
def judge_route(outbound: respx.MockRouter, embeddings_route: respx.Route) -> respx.Route:
    """The judge's route, with the embeddings that give each function its vector."""
    embeddings_route.mock(side_effect=embed_by_text)
    return outbound.post(OPENROUTER_URL, name="judge")


def judged_pairs(route: respx.Route) -> list[frozenset[str]]:
    """The pairs of every call of the judge, each as its two names."""
    return [pair for call in route.calls for pair in names_of(call.request)]


async def stored_count(db_connection: AsyncConnection) -> int:
    return (await db_connection.execute(select(func.count()).select_from(PairVerdict))).scalar_one()


async def test_a_search_judges_the_near_pairs_and_groups_those_of_which_an_item_could_go(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle", "Sandwich grill")))

    found = await search(db_connection, token, make_settings())

    assert judge_route.call_count == 1
    assert set(judged_pairs(judge_route)) == {KETTLES, KETTLE_AND_THERMOS, TOASTERS, BAGS}
    assert named(found) == [
        {"Electric kettle": False, "Stovetop kettle": True},
        {"Sandwich grill": True, "Toaster": False},
    ]
    assert [group.job for group in found.groups] == ["Heating water"] * 2
    assert {
        found.items[item.item_id].name: item.only for group in found.groups for item in group.items
    } == {
        "Electric kettle": "Only the electric kettle",
        "Stovetop kettle": "Only the stovetop kettle",
        "Toaster": "Only the toaster",
        "Sandwich grill": "Only the sandwich grill",
    }
    assert (found.pairs_judged, found.pairs_known, found.pairs_waiting) == (4, 0, 0)
    assert (found.more_groups, found.failed_calls) == (0, 0)


async def test_a_second_search_judges_only_the_pairs_of_an_item_that_changed(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    things = await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle")))
    first = await search(db_connection, token, make_settings())

    again = await search(db_connection, token, make_settings())

    assert judge_route.call_count == 1
    assert (again.pairs_judged, again.pairs_known, again.pairs_waiting) == (0, 4, 0)
    assert named(again) == named(first) == [{"Electric kettle": False, "Stovetop kettle": True}]
    assert await stored_count(db_connection) == 4

    # The thermos gets a function: the judge reads its one pair again, and by now otherwise.
    thermos = ITEM | {
        "name": "Thermos",
        "functions": [function("keeps water hot"), function("goes on hikes", "user")],
    }
    assert (await put_item(api, token, str(things["Thermos"]), thermos)).status_code == 200
    judge_route.mock(side_effect=judge_with(goes("Thermos")))

    after = await search(db_connection, token, make_settings())

    assert names_of(judge_route.calls.last.request) == [KETTLE_AND_THERMOS]
    assert (after.pairs_judged, after.pairs_known) == (1, 3)
    # The thermos could go by its pair with the kettle, which is already in the nearer group.
    assert named(after) == [{"Electric kettle": False, "Stovetop kettle": True}]
    assert await stored_count(db_connection) == 4


async def test_another_chat_model_judges_every_pair_again(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes()))
    await search(db_connection, token, make_settings())

    found = await search(db_connection, token, make_settings(chat_model="another/model"))

    assert (found.pairs_judged, found.pairs_known) == (4, 0)
    assert json.loads(judge_route.calls.last.request.content)["model"] == "another/model"
    assert await stored_count(db_connection) == 4


async def test_a_loved_item_never_goes_and_an_item_in_question_is_left_out(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save(api, token, "Electric kettle", "boils water", mark="loved")
    await save(api, token, "Stovetop kettle", "heats water on a hob")
    await save(api, token, "Thermos", "keeps water hot", mark="loved")
    await save(api, token, "Toaster", "toasts bread", mark="in_question")
    await save(api, token, "Sandwich grill", "grills sandwiches")
    judge_route.mock(side_effect=judge_with(goes("Electric kettle", "Stovetop kettle")))

    found = await search(db_connection, token, make_settings())

    # The toaster is in question already, and the kettle and the thermos are both loved.
    assert judged_pairs(judge_route) == [KETTLES]
    assert named(found) == [{"Electric kettle": False, "Stovetop kettle": True}]


async def test_a_scope_judges_only_the_pairs_of_its_items(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    things = await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Toaster")))

    found = await search(db_connection, token, make_settings(), scope=[things["Toaster"]])

    assert judged_pairs(judge_route) == [TOASTERS]
    assert named(found) == [{"Sandwich grill": False, "Toaster": True}]
    assert (found.pairs_judged, found.pairs_waiting) == (1, 0)


async def test_a_catalog_without_near_functions_calls_no_model(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    await save(api, token, "Electric kettle", "boils water")
    await save(api, token, "Toaster", "toasts bread")
    progress: list[Progress] = []

    found = await search(db_connection, token, make_settings(), on_progress=progress.append)

    assert judge_route.call_count == 0
    assert (found.groups, found.pairs_judged, found.pairs_waiting) == ([], 0, 0)
    assert progress == []


async def test_a_search_judges_a_bounded_number_of_pairs_the_nearest_first(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "MAX_PAIRS_PER_SEARCH", 2)
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle", "Backpack")))

    first = await search(db_connection, token, make_settings())

    assert set(judged_pairs(judge_route)) == {KETTLES, TOASTERS}
    assert (first.pairs_judged, first.pairs_known, first.pairs_waiting) == (2, 0, 2)
    assert named(first) == [{"Electric kettle": False, "Stovetop kettle": True}]

    second = await search(db_connection, token, make_settings())

    assert set(names_of(judge_route.calls.last.request)) == {KETTLE_AND_THERMOS, BAGS}
    assert (second.pairs_judged, second.pairs_known, second.pairs_waiting) == (2, 2, 0)
    assert named(second) == [
        {"Backpack": True, "Canvas tote": False},
        {"Electric kettle": False, "Stovetop kettle": True},
    ]


async def test_the_calls_run_in_rounds_and_report_their_progress(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "PAIRS_PER_CALL", 1)
    monkeypatch.setattr(search_module, "CONCURRENT_CALLS", 2)
    token = await create_account(api)
    await save_kitchen(api, token)
    stored_at_each_call: list[int] = []

    async def answer(request: httpx.Request) -> httpx.Response:
        stored_at_each_call.append(await stored_count(db_connection))
        return answer_with(request, goes())

    judge_route.mock(side_effect=answer)
    progress: list[Progress] = []

    found = await search(db_connection, token, make_settings(), on_progress=progress.append)

    assert judge_route.call_count == 4
    # The second round starts once the first one's verdicts are stored.
    assert stored_at_each_call == [0, 0, 2, 2]
    assert [(step.pairs_total, step.pairs_compared) for step in progress] == [
        (4, 0),
        (4, 1),
        (4, 2),
        (4, 3),
        (4, 4),
    ]
    # Two rounds to go at first, then one, then none.
    assert [step.seconds_left for step in progress] == [90, 90, 45, 45, 0]
    assert (found.pairs_judged, found.groups) == (4, [])


async def test_a_failed_call_leaves_its_pairs_for_the_next_search(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "PAIRS_PER_CALL", 1)
    token = await create_account(api)
    await save_kitchen(api, token)

    def answer(request: httpx.Request) -> httpx.Response:
        pair = names_of(request)[0]
        if pair == TOASTERS:
            return DOWN
        if pair == BAGS:
            # Billed, and not the schema's
            return httpx.Response(200, json=chat_completion("not JSON"))
        return answer_with(request, goes("Stovetop kettle"))

    judge_route.mock(side_effect=answer)
    billed: list[tuple[int, ErrorCode | None]] = []

    def note(usage: Usage, error_code: ErrorCode | None) -> None:
        billed.append((usage.total_tokens, error_code))

    found = await search(db_connection, token, make_settings(), on_billed=note)

    assert (found.pairs_judged, found.pairs_waiting, found.failed_calls) == (2, 2, 2)
    assert named(found) == [{"Electric kettle": False, "Stovetop kettle": True}]
    assert sorted(billed, key=str) == sorted(
        [(USAGE["total_tokens"], None)] * 2 + [(USAGE["total_tokens"], "invalid_model_output")],
        key=str,
    )
    assert await stored_count(db_connection) == 2

    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle", "Toaster")))
    again = await search(db_connection, token, make_settings())

    assert (again.pairs_judged, again.pairs_known, again.pairs_waiting) == (2, 2, 0)


async def test_a_search_whose_calls_all_fail_fails_after_its_first_round(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "PAIRS_PER_CALL", 1)
    monkeypatch.setattr(search_module, "CONCURRENT_CALLS", 2)
    token = await create_account(api)
    await save_kitchen(api, token)
    judge_route.mock(return_value=DOWN)

    with pytest.raises(ApiError) as failure:
        await search(db_connection, token, make_settings())

    assert failure.value.code == "provider_error"
    assert judge_route.call_count == 2
    assert await stored_count(db_connection) == 0


async def test_the_time_limit_keeps_what_was_judged_by_then(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search_module, "PAIRS_PER_CALL", 1)
    monkeypatch.setattr(search_module, "SEARCH_TIMEOUT_SECONDS", 0.2)
    token = await create_account(api)
    await save_kitchen(api, token)

    async def answer(request: httpx.Request) -> httpx.Response:
        if names_of(request)[0] == TOASTERS:
            await anyio.sleep(5)
        return answer_with(request, goes("Stovetop kettle"))

    judge_route.mock(side_effect=answer)

    found = await search(db_connection, token, make_settings())

    assert (found.pairs_judged, found.pairs_waiting, found.failed_calls) == (3, 1, 0)
    assert named(found) == [{"Electric kettle": False, "Stovetop kettle": True}]
    assert await stored_count(db_connection) == 3


async def test_the_verdicts_are_stored_and_go_with_their_items(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token = await create_account(api)
    things = await save_kitchen(api, token)
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle")))
    await search(db_connection, token, make_settings())

    rows = (await db_connection.execute(select(PairVerdict.verdict))).scalars().all()
    assert len(rows) == 4
    for verdict in rows:
        assert verdict["job"] == "Heating water"
        assert verdict["first_only"].startswith("Only the ")

    kettle = things["Electric kettle"]
    assert (await api.delete(f"/api/items/{kettle}", headers=bearer(token))).status_code == 204

    pairs = (
        await db_connection.execute(select(PairVerdict.first_item_id, PairVerdict.second_item_id))
    ).all()
    assert {frozenset(pair) for pair in pairs} == {
        frozenset({things["Toaster"], things["Sandwich grill"]}),
        frozenset({things["Canvas tote"], things["Backpack"]}),
    }


async def test_a_search_reads_only_its_accounts_items_and_verdicts(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    judge_route: respx.Route,
) -> None:
    token, other = await create_account(api), await create_account(api)
    await save_kitchen(api, token)
    await save(api, other, "Electric kettle", "boils water")
    await save(api, other, "Camping kettle", "heats water on a hob")
    judge_route.mock(side_effect=judge_with(goes("Stovetop kettle")))
    await search(db_connection, token, make_settings())

    found = await search(db_connection, other, make_settings())

    assert names_of(judge_route.calls.last.request) == [
        frozenset({"Electric kettle", "Camping kettle"})
    ]
    assert (found.pairs_judged, found.pairs_known) == (1, 0)
    assert {item.name for item in found.items.values()} == {"Electric kettle", "Camping kettle"}
