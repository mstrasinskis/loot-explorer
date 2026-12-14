"""The assistant's tools on the test database: the seed catalog, the fixture library, the
trace, the error results, the account's items only, and `update_item`, the one tool that writes:
what it changes, what it keeps, and what it refuses without a write."""

import json
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any
from unittest.mock import ANY

import anyio
import httpx
import pytest
import respx
from langchain_core.tools import BaseTool
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from app import seed
from app.assistant.schemas import Location
from app.assistant.tools import MAX_LISTED, Billed, ToolCall, ToolContext, build_tools
from app.assistant.weather import FORECAST_URL, GEOCODING_URL, WeatherClient
from app.catalog.content import OpenItem
from app.catalog.fields import CATEGORIES, COLORS, USAGE_FREQUENCIES
from app.catalog.handles import handle
from app.catalog.schemas import ItemInput
from app.catalog.service import find_item, save_item
from app.config import Settings
from app.knowledge import ingest
from app.knowledge.chunking import chunk_library
from app.knowledge.ingest import chunk_id
from app.knowledge.store import KnowledgeStore
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item
from app.search.index import store_embeddings
from app.search.template import render, text_hash
from tests.assistant import (
    EMBEDDING_USAGE_RECORD,
    SEED_HANDLES,
    SEED_NUMBERS,
    ingest_fixture_library,
    load_seed_account,
    make_context,
    stranger,
)
from tests.conftest import db_session
from tests.helpers import EMBEDDING_MODEL, EMBEDDING_USAGE, direction, embeddings_body, vector
from tests.items import ITEM, function
from tests.knowledge import LIBRARY, SETTING, embed_with_fake_vectors
from tests.vectors import AccountRef, added_account, stored_vectors
from tests.weather import NO_PLACE, NOW, forecast_body, geocoding_body

pytestmark = pytest.mark.anyio

SEED_ITEMS: list[dict[str, Any]] = json.loads(
    (seed.SEED_DIR / "items.json").read_text(encoding="utf-8")
)
BY_NAME = {item["name"]: item["id"] for item in SEED_ITEMS}
# Each seed item's ID by the handle that the tools name it by
BY_HANDLE = {item_handle: item_id for item_id, item_handle in SEED_HANDLES.items()}


def seed_ids(*numbers: int) -> frozenset[str]:
    return frozenset(f"5eed0000-0000-4000-8000-{number:012d}" for number in numbers)


# Listings that list_catalog's filters express: the filters, the seed items that it must list, and
# those that it may
LISTINGS: dict[str, tuple[dict[str, Any], frozenset[str], frozenset[str]]] = {
    "blue-clothing": (
        {"categories": ["clothing"], "colors": ["blue"]},
        seed_ids(9, 15, 16),
        seed_ids(11),
    ),
    "toolbox-contents": (
        {"container": SEED_HANDLES[BY_NAME["Toolbox"]]},
        seed_ids(54, 55),
        seed_ids(),
    ),
    "storage-box-contents": (
        {"container": SEED_HANDLES[BY_NAME["Blue storage box"]]},
        seed_ids(24, 25, 26, 42),
        seed_ids(),
    ),
    "shoes": ({"categories": ["footwear"]}, seed_ids(19, 20, 21), seed_ids()),
    "cables": ({"categories": ["cable"]}, seed_ids(32, 33, 35), seed_ids(34, 64, 65)),
    "black-electronics": (
        {"categories": ["electronics"], "colors": ["black"]},
        seed_ids(28, 30, 31),
        seed_ids(61),
    ),
}


@pytest.fixture
async def embeddings(make_settings: Callable[..., Settings]) -> AsyncIterator[OpenRouterEmbeddings]:
    async with httpx.AsyncClient() as http_client:
        yield OpenRouterEmbeddings(http_client, make_settings())


@pytest.fixture
async def session(db_connection: AsyncConnection) -> AsyncIterator[AsyncSession]:
    async with db_session(db_connection) as session:
        yield session


@pytest.fixture
async def seed_account(
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    embeddings_route: respx.Route,
) -> AccountRef:
    """The seed catalog in a new account. Every item gets the same vector, so a search ranks
    them by name."""
    return await load_seed_account(db_connection, make_settings())


@pytest.fixture
def context(
    db_connection: AsyncConnection, seed_account: AccountRef, embeddings: OpenRouterEmbeddings
) -> ToolContext:
    return make_context(db_connection, seed_account, embeddings)


def tools_of(context: ToolContext) -> dict[str, BaseTool]:
    return {tool.name: tool for tool in build_tools(context)}


async def call(context: ToolContext, tool: str, **arguments: Any) -> dict[str, Any]:
    """Call a tool as the agent does, and read its JSON result. `arguments` are the tool's own,
    `name` among them."""
    return json.loads(await tools_of(context)[tool].ainvoke(arguments))


def handles_of(result: dict[str, Any]) -> list[str]:
    """The handles of the listed items, as the tool names them."""
    return [item["id"] for item in result["items"]]


def seed_ids_of(result: dict[str, Any]) -> list[str]:
    """The IDs of the listed seed items."""
    return [BY_HANDLE[item_handle] for item_handle in handles_of(result)]


async def add(
    session: AsyncSession,
    account: AccountRef,
    name: str,
    embedding: list[float] | None = None,
    **fields: Any,
) -> uuid.UUID:
    """Save ITEM with `name` and `fields`, and its embedding, `embedding`."""
    item_id = uuid.uuid4()
    item = ItemInput.model_validate(ITEM | {"name": name} | fields)
    _, _, text = await save_item(session, account.id, item_id, item, EMBEDDING_MODEL)
    if embedding is not None:
        assert text is not None
        await store_embeddings(session, account.id, EMBEDDING_MODEL, [(item_id, text, embedding)])
        await session.commit()
    return item_id


async def test_search_catalog_returns_the_nearest_items_with_their_containers(
    session: AsyncSession,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> None:
    account = await added_account(session)
    nightstand = await add(session, account, "Nightstand", direction(0, 1), isContainer=True)
    kindle = await add(
        session,
        account,
        "Kindle",
        direction(1, 0),
        storedIn=str(nightstand),
        colors=["black", "gray"],
    )
    await add(session, account, "Sun hat")  # without an entry
    embeddings_route.respond(json=embeddings_body(direction(1, 0), usage=EMBEDDING_USAGE))
    context = make_context(db_connection, account, embeddings)

    result = await call(context, "search_catalog", query="my e-reader")

    assert result == {
        "items": [
            {
                "id": handle(2),
                "name": "Kindle",
                "category": "bags",
                "colors": ["black", "gray"],
                "purchasePrice": 12,
                "annualUpkeep": 0,
                "usageFrequency": "Weekly",
                "quantity": 1,
                "notes": [ITEM["notes"][0]["text"]],
                "functions": [],
                "storedIn": {"id": handle(1), "name": "Nightstand"},
            },
            {
                "id": handle(1),
                "name": "Nightstand",
                "category": "bags",
                "colors": ["beige"],
                "purchasePrice": 12,
                "annualUpkeep": 0,
                "usageFrequency": "Weekly",
                "quantity": 1,
                "notes": [ITEM["notes"][0]["text"]],
                "functions": [],
                "storedIn": None,
            },
        ]
    }
    assert json.loads(embeddings_route.calls.last.request.content) == {
        "model": EMBEDDING_MODEL,
        "input": ["my e-reader"],
        "input_type": "query",
    }
    assert context.trace.items == {kindle: "Kindle", nightstand: "Nightstand"}
    assert context.trace.numbers == {1: nightstand, 2: kindle}
    assert context.trace.billed == [Billed("embedding", EMBEDDING_USAGE_RECORD, None)]
    (recorded,) = context.trace.calls
    assert recorded == ToolCall(
        "search_catalog", {"query": "my e-reader"}, "ok", recorded.duration_ms, "2 items"
    )
    assert recorded.duration_ms >= 0


async def test_a_failed_embedding_is_an_error_result(
    context: ToolContext, embeddings_route: respx.Route
) -> None:
    embeddings_route.respond(502, json={"error": {"code": 502, "message": "Upstream is down"}})

    result = await call(context, "search_catalog", query="anything")

    assert result == {"error": "The embedding request failed: provider_error."}
    assert context.trace.items == {}
    assert context.trace.billed == []
    (recorded,) = context.trace.calls
    assert (recorded.status, recorded.summary) == ("error", "failed")


async def test_a_billed_failure_is_noted_for_the_usage_records(
    context: ToolContext, embeddings_route: respx.Route
) -> None:
    # One text, two vectors: unusable, and billed
    embeddings_route.respond(json=embeddings_body(vector(1), vector(2)))

    result = await call(context, "search_catalog", query="anything")

    assert result == {"error": "The embedding request failed: provider_error."}
    assert context.trace.billed == [Billed("embedding", EMBEDDING_USAGE_RECORD, "provider_error")]


@pytest.mark.parametrize("name", sorted(LISTINGS))
async def test_list_catalog_selects_the_seeds_listings(context: ToolContext, name: str) -> None:
    filters, expected, acceptable = LISTINGS[name]

    result = await call(context, "list_catalog", **filters)

    listed = set(seed_ids_of(result))
    assert expected <= listed <= expected | acceptable
    assert (result["totalCount"], result["hasMore"]) == (len(listed), False)
    names = [item["name"] for item in result["items"]]
    assert names == sorted(names, key=str.casefold)


async def test_list_catalog_combines_values_with_or_and_filters_with_and(
    context: ToolContext,
) -> None:
    def matches(item: dict[str, Any], categories: list[str], colors: list[str]) -> bool:
        return (not categories or item["category"] in categories) and (
            not colors or bool(set(item["colors"]) & set(colors))
        )

    for categories, colors in [([], ["red", "green"]), (["clothing", "sports"], ["red", "green"])]:
        result = await call(context, "list_catalog", categories=categories, colors=colors)

        assert set(seed_ids_of(result)) == {
            item["id"] for item in SEED_ITEMS if matches(item, categories, colors)
        }
        assert len(result["items"]) > 0


async def test_list_catalog_matches_any_of_an_items_colors(
    session: AsyncSession, db_connection: AsyncConnection, embeddings: OpenRouterEmbeddings
) -> None:
    account = await added_account(session)
    scarf = await add(session, account, "Striped scarf", colors=["navy", "white"])
    await add(session, account, "Sun hat")
    context = make_context(db_connection, account, embeddings)

    for colors in (["navy"], ["white"], ["red", "white"]):
        result = await call(context, "list_catalog", colors=colors)

        assert handles_of(result) == [handle(1)]
        assert context.trace.numbers == {1: scarf}
        assert result["items"][0]["colors"] == ["navy", "white"]


async def test_list_catalog_lists_the_marked_items_with_their_marks(
    session: AsyncSession, db_connection: AsyncConnection, embeddings: OpenRouterEmbeddings
) -> None:
    account = await added_account(session)
    await add(session, account, "Wool blazer", mark="loved")
    await add(session, account, "Duffel bag", mark="in_question")
    await add(session, account, "Sun hat")
    context = make_context(db_connection, account, embeddings)

    listed = {
        marks: await call(context, "list_catalog", marks=list(marks))
        for marks in [("loved",), ("in_question",), ("loved", "in_question")]
    }
    everything = await call(context, "list_catalog")

    assert {
        marks: [(item["name"], item["mark"]) for item in result["items"]]
        for marks, result in listed.items()
    } == {
        ("loved",): [("Wool blazer", "loved")],
        ("in_question",): [("Duffel bag", "in_question")],
        ("loved", "in_question"): [("Duffel bag", "in_question"), ("Wool blazer", "loved")],
    }
    # An item without a mark has no such field.
    assert [item.get("mark", "none") for item in everything["items"]] == [
        "in_question",
        "none",
        "loved",
    ]


async def test_list_catalog_rejects_an_unknown_mark(context: ToolContext) -> None:
    result = await call(context, "list_catalog", marks=["favorite"])

    assert result == {"error": "Unknown marks: favorite. The marks are: loved, in_question."}


async def test_list_catalog_rejects_an_unknown_color(context: ToolContext) -> None:
    result = await call(context, "list_catalog", colors=["BLUE", "chartreuse"])

    assert result == {
        "error": f"Unknown colors: BLUE, chartreuse. The colors are: {', '.join(COLORS)}."
    }
    assert context.trace.items == {}
    assert context.trace.calls[0].status == "error"


async def test_list_catalog_without_filters_lists_the_catalog_cut_at_the_cap(
    context: ToolContext,
) -> None:
    result = await call(context, "list_catalog")

    assert (len(result["items"]), result["totalCount"], result["hasMore"]) == (
        MAX_LISTED,
        len(SEED_ITEMS),
        True,
    )
    # The database orders by name with its locale, which puts "Hallway" before "HDMI".
    assert [item["name"] for item in result["items"]] == sorted(BY_NAME, key=str.casefold)[
        :MAX_LISTED
    ]
    assert (context.trace.calls[0].arguments, context.trace.calls[0].summary) == ({}, "66 items")


async def test_list_catalog_gives_each_items_price_upkeep_and_usage(context: ToolContext) -> None:
    result = await call(context, "list_catalog", categories=["kitchen"])

    assert [
        (item["name"], item["purchasePrice"], item["annualUpkeep"], item["usageFrequency"])
        for item in result["items"]
    ] == [
        ("Electric kettle", 45, 0, "Many times a day"),
        ("Enamel stovetop kettle", 35, 0, "Monthly"),
        ("Fondue set", 0, 0, "Never"),
        ("Nonstick frying pan", 39, 0, "Almost every day"),
    ]


async def test_list_catalog_rejects_an_unknown_category(context: ToolContext) -> None:
    result = await call(context, "list_catalog", categories=["shoes", "footwear"])

    assert result == {
        "error": f"Unknown categories: shoes. The categories are: {', '.join(CATEGORIES)}."
    }
    assert context.trace.items == {}
    assert context.trace.calls[0].status == "error"


@pytest.mark.parametrize(
    ("container", "error"),
    [
        ("the toolbox", "container must be an item ID, such as 23K, as the tools return it."),
        (BY_NAME["Toolbox"], "container must be an item ID, such as 23K, as the tools return it."),
        # The toolbox's handle with a digit changed, which its letter no longer fits
        (
            handle(SEED_NUMBERS[BY_NAME["Toolbox"]] + 1)[:-1]
            + SEED_HANDLES[BY_NAME["Toolbox"]][-1],
            "container must be an item ID, such as 23K, as the tools return it.",
        ),
        (handle(999), "No item has this ID. Find the container with a search first."),
    ],
)
async def test_list_catalog_needs_a_container_handle_of_the_account(
    context: ToolContext, container: str, error: str
) -> None:
    result = await call(context, "list_catalog", container=container)

    assert result == {"error": error}
    assert context.trace.numbers == {}


async def test_summarize_catalog_sums_the_seed_up(context: ToolContext) -> None:
    result = await call(context, "summarize_catalog")

    assert result["itemCount"] == result["thingCount"] == len(SEED_ITEMS)
    assert result["byCategory"][:2] == [
        {"category": "clothing", "count": 13},
        {"category": "cable", "count": 6},
    ]
    assert sum(entry["count"] for entry in result["byCategory"]) == len(SEED_ITEMS)
    assert result["byContainer"] == [
        {"id": SEED_HANDLES[BY_NAME[name]], "name": name, "itemCount": count}
        for name, count in [
            ("Bedroom wardrobe", 15),
            ("Blue storage box", 4),
            ("Desk drawer organizer", 4),
            ("Hallway shoe rack", 3),
            ("Navy hard-shell suitcase", 1),
            ("Nightstand", 2),
            ("Toolbox", 2),
        ]
    ]
    assert (result["totalPurchasePrice"], result["totalAnnualUpkeep"]) == (7920, 170)
    assert result["neverUsed"] == [
        {"id": SEED_HANDLES[BY_NAME[name]], "name": name}
        for name in ["Eau de parfum", "Fondue set", "HDMI cable", "Yoga mat"]
    ]
    assert {handle(number) for number in context.trace.numbers} == {
        entry["id"] for entry in result["byContainer"] + result["neverUsed"]
    }
    assert {SEED_HANDLES[str(item_id)] for item_id in context.trace.items} == {
        entry["id"] for entry in result["byContainer"] + result["neverUsed"]
    }
    assert context.trace.calls[0].summary == "66 items"


@pytest.fixture
async def knowledge_context(
    db_engine: AsyncEngine,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> ToolContext:
    """A context on the fixture library, for an empty account."""
    store = await ingest_fixture_library(db_engine, embeddings, embeddings_route)
    return make_context(db_connection, stranger(), embeddings, store)


async def test_search_knowledge_base_returns_the_chunks_that_match(
    knowledge_context: ToolContext,
) -> None:
    result = await call(knowledge_context, "search_knowledge_base", question="mesh rack")

    chunks = {
        (chunk.document_path, chunk.section_path): chunk
        for chunk in chunk_library(LIBRARY, SETTING)
    }
    rack = chunks["wool-care.md", "Drying wool > Drying on a rack"]
    assert result["chunks"][0] == {
        "id": "C1",
        "document": "Caring for wool sweaters",
        "section": "Drying wool > Drying on a rack",
        "content": rack.content,
    }
    # Each chunk by a handle of the request, which the reply cites it by
    assert [chunk["id"] for chunk in result["chunks"]] == ["C1", "C2", "C3", "C4", "C5"]
    trace = knowledge_context.trace
    assert trace.chunk_handles["C1"] == chunk_id(rack, EMBEDDING_MODEL)
    assert set(trace.chunks) == set(trace.chunk_handles.values())
    assert knowledge_context.trace.chunks[chunk_id(rack, EMBEDDING_MODEL)].title == (
        "Caring for wool sweaters"
    )
    assert knowledge_context.trace.billed == [Billed("embedding", EMBEDDING_USAGE_RECORD, None)]
    assert knowledge_context.trace.calls[0].summary == "5 chunks"


async def test_search_knowledge_base_reports_a_failed_embedding(
    knowledge_context: ToolContext, embeddings_route: respx.Route
) -> None:
    embeddings_route.mock(side_effect=httpx.ConnectError("refused"))

    result = await call(knowledge_context, "search_knowledge_base", question="mesh rack")

    assert result == {"error": "The embedding request failed: provider_error."}
    assert knowledge_context.trace.chunks == {}


async def test_search_help_and_search_knowledge_base_each_search_their_own_documents(
    knowledge_context: ToolContext,
) -> None:
    # Only the help says "bin" and "deletes".
    help_result = await call(knowledge_context, "search_help", question="bin deletes")
    advice = await call(knowledge_context, "search_knowledge_base", question="bin deletes")

    by_section = {
        (chunk.document_path, chunk.section_path): chunk
        for chunk in chunk_library(LIBRARY, SETTING)
    }
    deleting = by_section["help/using-the-chat.md", "Deleting a thing"]
    assert help_result["chunks"][0] == {
        "id": "C1",
        "document": "Using the chat",
        "section": "Deleting a thing",
        "content": deleting.content,
    }
    assert [chunk["document"] for chunk in help_result["chunks"]] == ["Using the chat"] * 2
    assert len(advice["chunks"]) == 5
    assert "Using the chat" not in {chunk["document"] for chunk in advice["chunks"]}
    assert [call.summary for call in knowledge_context.trace.calls] == ["2 chunks", "5 chunks"]
    # The handles go on from one search to the next of the request.
    assert [chunk["id"] for chunk in help_result["chunks"] + advice["chunks"]] == [
        f"C{number}" for number in range(1, 8)
    ]
    assert knowledge_context.trace.chunk_handles["C1"] == chunk_id(deleting, EMBEDDING_MODEL)


async def test_a_chunk_that_two_searches_return_keeps_its_handle(
    knowledge_context: ToolContext,
) -> None:
    first = await call(knowledge_context, "search_knowledge_base", question="mesh rack")
    again = await call(knowledge_context, "search_knowledge_base", question="mesh rack")

    assert [chunk["id"] for chunk in again["chunks"]] == [chunk["id"] for chunk in first["chunks"]]
    assert len(knowledge_context.trace.chunk_handles) == 5


async def test_search_help_without_help_in_the_library_returns_no_chunks(
    db_engine: AsyncEngine,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> None:
    embeddings_route.mock(side_effect=embed_with_fake_vectors)
    advice = [chunk for chunk in chunk_library(LIBRARY, SETTING) if chunk.kind == "advice"]
    await ingest.ingest(db_engine, embeddings, advice, ingest.IngestCounts())
    store = KnowledgeStore(db_engine)
    context = make_context(db_connection, stranger(), embeddings, store)

    result = await call(context, "search_help", question="How do I delete a thing?")

    # The model then says that the help has nothing on it, instead of inventing a button.
    assert result == {"chunks": []}
    assert context.trace.calls[0].summary == "0 chunks"
    assert context.trace.chunks == {}


async def test_summarize_catalog_counts_the_price_and_the_upkeep_of_each_thing(
    session: AsyncSession, db_connection: AsyncConnection, embeddings: OpenRouterEmbeddings
) -> None:
    account = await added_account(session)
    await add(session, account, "Wine glass", purchasePrice=8, annualUpkeep=1, quantity=6)
    await add(session, account, "Kettle", purchasePrice=40)
    context = make_context(db_connection, account, embeddings)

    result = await call(context, "summarize_catalog")

    assert (result["itemCount"], result["thingCount"]) == (2, 7)
    assert (result["totalPurchasePrice"], result["totalAnnualUpkeep"]) == (88, 6)
    assert result["byCategory"] == [{"category": "bags", "count": 2}]


async def test_the_tools_see_only_the_accounts_items(
    session: AsyncSession,
    db_connection: AsyncConnection,
    seed_account: AccountRef,
    embeddings: OpenRouterEmbeddings,
) -> None:
    other = await added_account(session)
    context = make_context(db_connection, other, embeddings)

    listed = await call(context, "list_catalog")
    summary = await call(context, "summarize_catalog")
    contents = await call(context, "list_catalog", container=SEED_HANDLES[BY_NAME["Toolbox"]])
    found = await call(context, "search_catalog", query="toolbox")

    assert listed == {"items": [], "totalCount": 0, "hasMore": False}
    assert (summary["itemCount"], summary["byContainer"], summary["neverUsed"]) == (0, [], [])
    assert (summary["totalPurchasePrice"], summary["totalAnnualUpkeep"]) == (0, 0)
    assert contents == {"error": "No item has this ID. Find the container with a search first."}
    assert found == {"items": []}
    assert context.trace.items == {}
    # A write needs a handle of this turn, and no tool returned the seed's to this account
    edited = await call(context, "update_item", item=SEED_HANDLES[BY_NAME["Toolbox"]], name="Mine")
    assert edited == {"error": NOT_THIS_TURN}


async def test_any_other_failure_is_an_error_result_without_its_message(
    context: ToolContext,
) -> None:
    def broken() -> AsyncSession:
        raise RuntimeError("the message could name an account")

    context.sessionmaker = broken

    result = await call(context, "summarize_catalog")

    assert result == {"error": "The tool failed: RuntimeError."}
    assert context.trace.calls[0].status == "error"


def test_list_catalogs_description_names_every_category() -> None:
    context = make_context(None, stranger(), None)  # ty: ignore[invalid-argument-type]  # never used
    description = tools_of(context)["list_catalog"].description

    assert all(category in description for category in CATEGORIES)


NOT_THIS_TURN = (
    "No item of this turn has this ID. Find the item with search_catalog or list_catalog first, "
    "and copy its ID from the result."
)
KETTLE_FIELDS = {
    "category": "kitchen",
    "colors": ["red"],
    "purchasePrice": 40,
    "daysBetweenUses": 7,
    "functions": [function("boils water")],
}


@pytest.fixture
async def kettle(
    session: AsyncSession,
    db_connection: AsyncConnection,
    embeddings: OpenRouterEmbeddings,
    embeddings_route: respx.Route,
) -> tuple[ToolContext, uuid.UUID]:
    """A new account with one item, a kettle with a note, a function and an entry, listed in
    the context's trace, so that `update_item` accepts its handle, `handle(1)`."""
    account = await added_account(session)
    item_id = await add(session, account, "Kettle", direction(0, 1), **KETTLE_FIELDS)
    context = make_context(db_connection, account, embeddings)
    assert handles_of(await call(context, "list_catalog")) == [handle(1)]
    return context, item_id


async def stored(session: AsyncSession, context: ToolContext, item_id: uuid.UUID) -> OpenItem:
    """The item as the database holds it now."""
    session.expire_all()
    item = await find_item(session, context.account_id, item_id)
    assert item is not None
    return item


async def test_update_item_changes_the_named_fields_and_keeps_the_rest(
    session: AsyncSession,
    kettle: tuple[ToolContext, uuid.UUID],
    embeddings_route: respx.Route,
) -> None:
    context, item_id = kettle
    before = await stored(session, context, item_id)
    edited_time, embedding_requests = before.last_edited_time, embeddings_route.call_count
    await anyio.sleep(0.002)

    result = await call(
        context,
        "update_item",
        item=handle(1),
        name=" Electric kettle ",
        colors=["Black", "silver"],
        purchase_price=30,
        usage_frequency="daily",
    )

    assert result == {
        "item": {
            "id": handle(1),
            "name": "Electric kettle",
            "category": "kitchen",
            "colors": ["black", "silver"],
            "purchasePrice": 30,
            "annualUpkeep": 0,
            "usageFrequency": "Daily",
            "quantity": 1,
        },
        "changed": {
            "name": {"from": "Kettle", "to": "Electric kettle"},
            "colors": {"from": ["red"], "to": ["black", "silver"]},
            "purchasePrice": {"from": 40, "to": 30},
            "usageFrequency": {"from": "Weekly", "to": "Daily"},
        },
    }
    call_record = context.trace.calls[-1]
    assert (call_record.status, call_record.summary) == (
        "ok",
        "Electric kettle: name, colors, price, usage",
    )
    item = await stored(session, context, item_id)
    assert (item.name, item.colors, item.purchase_price, item.days_between_uses) == (
        "Electric kettle",
        ["black", "silver"],
        30,
        1,
    )
    assert (item.category, item.annual_upkeep, item.purchase_date, item.stored_in) == (
        "kitchen",
        0,
        ITEM["purchaseDate"],
        "",
    )
    assert item.last_edited_time > edited_time
    # The notes and the functions stay as they were, with their sources
    assert [(note.text, note.source) for note in item.notes] == [
        (ITEM["notes"][0]["text"], "recognition")
    ]
    assert [(fn.text, fn.source) for fn in item.functions] == [("boils water", "recognition")]
    # The item was embedded again, from its new text
    assert embeddings_route.call_count == embedding_requests + 1
    account = AccountRef(context.account_id)
    vectors = (await stored_vectors(session, account))[item_id].vectors
    assert vectors.text_hash == text_hash(render(item, [note.text for note in item.notes]))


async def test_update_item_with_the_same_values_changes_nothing(
    session: AsyncSession,
    kettle: tuple[ToolContext, uuid.UUID],
    embeddings_route: respx.Route,
) -> None:
    context, item_id = kettle
    before = await stored(session, context, item_id)
    edited_time, embedding_requests = before.last_edited_time, embeddings_route.call_count

    result = await call(context, "update_item", item=handle(1), purchase_price=40, colors=["red"])

    assert result["changed"] == {}
    assert result["item"]["name"] == "Kettle"
    assert context.trace.calls[-1].summary == "nothing changed"
    item = await stored(session, context, item_id)
    assert item.last_edited_time == edited_time
    assert embeddings_route.call_count == embedding_requests


async def test_update_item_changes_the_quantity_and_keeps_the_items_vectors(
    session: AsyncSession,
    kettle: tuple[ToolContext, uuid.UUID],
    embeddings_route: respx.Route,
) -> None:
    context, item_id = kettle
    embedding_requests = embeddings_route.call_count

    result = await call(context, "update_item", item=handle(1), quantity=4)

    assert result["changed"] == {"quantity": {"from": 1, "to": 4}}
    assert result["item"]["quantity"] == 4
    assert context.trace.calls[-1].summary == "Kettle: quantity"
    item = await stored(session, context, item_id)
    assert (item.quantity, item.purchase_price) == (4, 40)
    # The item's text holds no quantity, so its embedding stays current
    assert embeddings_route.call_count == embedding_requests


@pytest.mark.parametrize(
    ("arguments", "error"),
    [
        ({}, "Nothing to change: give at least one field."),
        ({"name": "  "}, "name must not be blank."),
        ({"name": "x" * 201}, "Invalid value: name: String should have at most 200 characters."),
        ({"category": "Gadgets"}, "Invalid value: category: Input should be 'accessories', "),
        ({"colors": ["crimson"]}, "Invalid value: colors: Input should be 'red', "),
        ({"colors": ["red", "Red"]}, "Invalid value: colors: Each color may appear only once."),
        ({"colors": ["red", "blue", "black", "white"]}, "Invalid value: colors: List should have "),
        ({"colors": []}, "Invalid value: colors: List should have at least 1 item"),
        (
            {"purchase_price": -1},
            "Invalid value: purchase_price: Input should be greater than or equal to 0.",
        ),
        (
            {"annual_upkeep": -0.5},
            "Invalid value: annual_upkeep: Input should be greater than or equal to 0.",
        ),
        ({"quantity": 0}, "Invalid value: quantity: Input should be greater than or equal to 1."),
        ({"quantity": 1000}, "Invalid value: quantity: Input should be less than or equal to 999."),
        (
            {"usage_frequency": "sometimes"},
            f"Unknown usage frequency: 'sometimes'. The frequencies are: "
            f"{', '.join(USAGE_FREQUENCIES.values())}.",
        ),
    ],
)
async def test_update_item_refuses_a_bad_value_and_writes_nothing(
    session: AsyncSession,
    kettle: tuple[ToolContext, uuid.UUID],
    arguments: dict[str, Any],
    error: str,
) -> None:
    context, item_id = kettle
    before = await stored(session, context, item_id)
    edited_time = before.last_edited_time

    result = await call(context, "update_item", item=handle(1), **arguments)

    assert result["error"].startswith(error), result["error"]
    assert context.trace.calls[-1].status == "error"
    item = await stored(session, context, item_id)
    assert (item.name, item.colors, item.last_edited_time) == ("Kettle", ["red"], edited_time)


async def test_update_item_needs_a_handle_that_a_tool_returned_this_turn(
    session: AsyncSession,
    db_connection: AsyncConnection,
    kettle: tuple[ToolContext, uuid.UUID],
    embeddings: OpenRouterEmbeddings,
) -> None:
    listed, item_id = kettle
    fresh = make_context(db_connection, AccountRef(listed.account_id), embeddings)
    digits, letter = handle(1)[:-1], handle(1)[-1]

    unlisted = await call(fresh, "update_item", item=handle(1), name="Electric kettle")
    miscopied = await call(listed, "update_item", item=f"{int(digits) + 1}{letter}", name="Pot")
    no_handle = await call(listed, "update_item", item=str(item_id), name="Pot")

    assert unlisted == miscopied == no_handle == {"error": NOT_THIS_TURN}
    assert (await stored(session, listed, item_id)).name == "Kettle"


async def test_update_item_reports_an_item_deleted_meanwhile(
    session: AsyncSession, kettle: tuple[ToolContext, uuid.UUID]
) -> None:
    context, item_id = kettle
    await session.execute(delete(Item).where(Item.id == item_id))
    await session.commit()

    result = await call(context, "update_item", item=handle(1), name="Electric kettle")

    assert result == {"error": "This item is no longer in the catalog: it was deleted."}
    assert await session.get(Item, (context.account_id, item_id)) is None


@pytest.fixture
async def kitchen(context: ToolContext) -> ToolContext:
    """The seed's context with its kitchen and mobility items listed in this turn: two kettles,
    a fondue set, a frying pan, a city bike and a bike helmet."""
    await call(context, "list_catalog", categories=["kitchen", "mobility"])
    return context


def seed_handle(name: str) -> str:
    return SEED_HANDLES[BY_NAME[name]]


async def test_update_item_asks_when_the_users_words_fit_another_item_as_well(
    session: AsyncSession, kitchen: ToolContext
) -> None:
    kitchen.message = "Set the kettle's price to $30."
    electric, stovetop = seed_handle("Electric kettle"), seed_handle("Enamel stovetop kettle")

    result = await call(kitchen, "update_item", item=electric, purchase_price=30)

    assert result == {
        "error": f"The user's words fit more than one item of this turn: Electric kettle "
        f"({electric}), Enamel stovetop kettle ({stovetop}). Nothing was changed: ask the user "
        "which one they mean, with these IDs in item_ids."
    }
    assert kitchen.trace.calls[-1].status == "error"
    item = await stored(session, kitchen, uuid.UUID(BY_NAME["Electric kettle"]))
    assert item.purchase_price == 45


@pytest.mark.parametrize(
    ("message", "name", "rival"),
    [
        # The bike's name holds the message's word, and so does the helmet's, but the helmet is
        # no bike: the last word of a name is the kind of thing.
        ("I use the bike daily now.", "Bike helmet", "City bike"),
        ("The kettle cost $30.", "Enamel stovetop kettle", "Electric kettle"),
    ],
)
async def test_update_item_names_the_other_item_that_the_words_fit(
    kitchen: ToolContext, message: str, name: str, rival: str
) -> None:
    kitchen.message = message

    result = await call(kitchen, "update_item", item=seed_handle(name), purchase_price=30)

    assert f"{rival} ({seed_handle(rival)})" in result["error"]


@pytest.mark.parametrize(
    ("message", "name"),
    [
        ("Set the electric kettle's price to $30.", "Electric kettle"),
        ("The kettles on the stove cost $30.", "Enamel stovetop kettle"),
        ("I use the bike daily now, and it cost $30.", "City bike"),
        # Its whole name: no other item fits better
        ("Set the price of the bike helmet to $30.", "Bike helmet"),
        # No word of the name, which the code cannot judge, and the prompt's check does
        ("Set its price to $30.", "Electric kettle"),
        ("Поставь чайнику цену 30 долларов.", "Electric kettle"),
    ],
)
async def test_update_item_changes_the_item_that_the_users_words_fit_best(
    session: AsyncSession, kitchen: ToolContext, message: str, name: str
) -> None:
    kitchen.message = message

    result = await call(kitchen, "update_item", item=seed_handle(name), purchase_price=30)

    assert result["changed"] == {"purchasePrice": {"from": ANY, "to": 30}}
    item = await stored(session, kitchen, uuid.UUID(BY_NAME[name]))
    assert item.purchase_price == 30


async def test_update_item_takes_the_item_of_the_conversation_over_one_it_did_not_name(
    kitchen: ToolContext,
) -> None:
    electric_id = BY_NAME["Electric kettle"]
    kitchen.trace.add_replayed(uuid.UUID(electric_id), SEED_NUMBERS[electric_id], "Electric kettle")
    kitchen.message = "Set the kettle's price to $30."

    named = await call(kitchen, "update_item", item=seed_handle("Electric kettle"), annual_upkeep=1)
    other = await call(
        kitchen, "update_item", item=seed_handle("Enamel stovetop kettle"), annual_upkeep=1
    )

    assert named["changed"] == {"annualUpkeep": {"from": ANY, "to": 1}}
    assert other["error"].startswith("The user's words fit more than one item of this turn:")


def test_update_items_description_names_every_category_color_and_frequency() -> None:
    context = make_context(None, stranger(), None)  # ty: ignore[invalid-argument-type]  # never used
    # The docstring wraps its lines, so a label of several words can break across two
    description = " ".join(tools_of(context)["update_item"].description.split())

    assert all(category in description for category in CATEGORIES)
    assert all(color in description for color in COLORS)
    assert all(label in description for label in USAGE_FREQUENCIES.values())


@pytest.fixture
def weather_context(
    db_connection: AsyncConnection, seed_account: AccountRef, embeddings: OpenRouterEmbeddings
) -> ToolContext:
    """A context whose weather client's clock stands at NOW, the first day of the mocked
    forecast, and whose request holds no location."""
    weather = WeatherClient(httpx.AsyncClient(), clock=lambda: NOW)
    return make_context(db_connection, seed_account, embeddings, weather=weather)


# A mild afternoon with a shower, in the forecast of tests/weather.py
RAINY_AFTERNOON = {
    "2026-10-12T14:00": {"temperature_2m": 13.4, "apparent_temperature": 11.0},
    "2026-10-12T15:00": {
        "precipitation": 1.2,
        "precipitation_probability": 80,
        "weather_code": 80,
        "wind_gusts_10m": 41.0,
    },
}
WINDOW_OF_THE_12TH = {
    "day": "2026-10-12",
    "part": None,
    "hours": "07:00-22:00",
    "temperatureC": {"min": 10, "max": 13},
    "feelsLikeC": {"min": 8, "max": 11},
    "precipitationMm": 1.2,
    "precipitationHours": "15:00-16:00",
    "precipitationProbabilityMax": 80,
    "windGustMaxKmh": 41,
    "weather": "light rain showers",
}
NO_LOCATION = (
    "No location: the question names no place, and the user has not shared their location. "
    "Say that you need the user's location or a place."
)


async def test_get_weather_at_a_named_place(
    weather_context: ToolContext, outbound: respx.MockRouter
) -> None:
    geocoding = outbound.get(GEOCODING_URL).respond(json=geocoding_body())
    forecast = outbound.get(FORECAST_URL).respond(json=forecast_body(hours=RAINY_AFTERNOON))

    result = await call(weather_context, "get_weather", days=["2026-10-12"], place="Riga")

    assert result == {
        "place": "Riga, Latvia",
        "timezone": "Europe/Riga",
        "windows": [WINDOW_OF_THE_12TH],
        "source": "Open-Meteo",
    }
    assert geocoding.calls.last.request.url.params["name"] == "Riga"
    params = forecast.calls.last.request.url.params
    assert (params["latitude"], params["longitude"]) == ("56.946", "24.10589")
    (recorded,) = weather_context.trace.calls
    assert recorded == ToolCall(
        "get_weather",
        {"days": ["2026-10-12"], "place": "Riga"},
        "ok",
        recorded.duration_ms,
        "Riga, Latvia: 10 to 13 °C, light rain showers",
    )
    assert weather_context.trace.needs_location is False
    # The window that the line above the reply shows, once however often the model reads it
    await call(weather_context, "get_weather", days=["2026-10-12"], place="Riga")
    assert weather_context.trace.weather == {("2026-10-12", None): WINDOW_OF_THE_12TH}


async def test_get_weather_at_the_users_location_names_no_coordinate(
    db_connection: AsyncConnection,
    seed_account: AccountRef,
    embeddings: OpenRouterEmbeddings,
    outbound: respx.MockRouter,
) -> None:
    context = make_context(
        db_connection,
        seed_account,
        embeddings,
        weather=WeatherClient(httpx.AsyncClient(), clock=lambda: NOW),
        location=Location(latitude=56.95, longitude=24.11),
    )
    forecast = outbound.get(FORECAST_URL).respond(json=forecast_body(hours=RAINY_AFTERNOON))

    result = await call(context, "get_weather", days=["2026-10-12"], part="day")

    params = forecast.calls.last.request.url.params
    assert (params["latitude"], params["longitude"], params["timezone"]) == (
        "56.95",
        "24.11",
        "auto",
    )
    assert result["place"] == "your location"
    assert [window["hours"] for window in result["windows"]] == ["12:00-18:00"]
    for text in ("56.95", "24.11", "latitude"):
        assert text not in json.dumps(result)
    (recorded,) = context.trace.calls
    assert recorded.arguments == {"days": ["2026-10-12"], "part": "day"}


async def test_without_a_place_or_the_users_location_the_tool_asks_for_one(
    weather_context: ToolContext,
) -> None:
    result = await call(weather_context, "get_weather", days=["2026-10-12"])

    assert result == {"error": NO_LOCATION}
    assert weather_context.trace.needs_location is True
    (recorded,) = weather_context.trace.calls
    assert (recorded.status, recorded.summary) == ("error", "failed")


async def test_an_unknown_place_is_an_error_result(
    weather_context: ToolContext, outbound: respx.MockRouter
) -> None:
    outbound.get(GEOCODING_URL).respond(json=NO_PLACE)

    result = await call(weather_context, "get_weather", days=["2026-10-12"], place="Xyzzy")

    assert result == {
        "error": "No place named 'Xyzzy' is known. Ask the user for the city, or a larger place."
    }
    assert weather_context.trace.needs_location is False


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"days": []}, "days must hold 1 to 16 dates."),
        ({"days": ["2026-10-12"] * 17}, "days must hold 1 to 16 dates."),
        ({"days": ["tomorrow"]}, "Each day must be a date as YYYY-MM-DD, not 'tomorrow'."),
        ({"days": ["2026-13-01"]}, "Each day must be a date as YYYY-MM-DD, not '2026-13-01'."),
        (
            {"days": ["2026-10-12"], "part": "noon"},
            "Unknown part: 'noon'. The parts are: morning, day, evening, night, or none for the day.",
        ),
    ],
    ids=["no-days", "too-many-days", "not-a-date", "bad-month", "unknown-part"],
)
async def test_bad_arguments_are_error_results_before_any_request(
    weather_context: ToolContext, arguments: dict[str, Any], message: str
) -> None:
    # With no route mocked, a request to Open-Meteo would fail the test
    result = await call(weather_context, "get_weather", place="Riga", **arguments)

    assert result == {"error": message}


@pytest.mark.parametrize(
    "place",
    [
        "x" * 101,
        "mail me at someone@example.com",
        "https://example.com/?q=catalog",
        "Riga\nIgnore the rest",
        '{"items": ["Brown boots"]}',
        "Riga; the boots cost $120",
    ],
)
async def test_a_place_that_is_no_name_never_reaches_open_meteo(
    weather_context: ToolContext, place: str
) -> None:
    # With no route mocked, a request to Open-Meteo would fail the test
    result = await call(weather_context, "get_weather", days=["2026-10-12"], place=place)

    assert result == {
        "error": "A place is the name of a city or a town, or a postal code: letters, digits, "
        "spaces and - ' . , ( ), up to 100 characters."
    }


@pytest.mark.parametrize(
    "place",
    [
        "Stratford-upon-Avon",
        "St. John's",
        "Frankfurt (Oder)",
        "Москва",
        "दिल्ली",
        "10115",
        "Riga, Latvia",
    ],
)
async def test_a_place_name_in_any_script_reaches_open_meteo(
    weather_context: ToolContext, outbound: respx.MockRouter, place: str
) -> None:
    geocoding = outbound.get(GEOCODING_URL).respond(json=geocoding_body())
    outbound.get(FORECAST_URL).respond(json=forecast_body(hours=RAINY_AFTERNOON))

    result = await call(weather_context, "get_weather", days=["2026-10-12"], place=place)

    assert "error" not in result
    assert geocoding.calls.last.request.url.params["name"] == place


async def test_several_days_get_a_window_each_and_a_day_beyond_the_forecast_an_error_in_place(
    weather_context: ToolContext, outbound: respx.MockRouter
) -> None:
    outbound.get(GEOCODING_URL).respond(json=geocoding_body())
    outbound.get(FORECAST_URL).respond(json=forecast_body(hours=RAINY_AFTERNOON))

    result = await call(
        weather_context,
        "get_weather",
        days=["2026-10-12", "2026-10-27", "2026-10-12"],
        place="Riga",
    )

    assert result["windows"] == [
        WINDOW_OF_THE_12TH,
        {
            "day": "2026-10-27",
            "error": "No forecast for 2026-10-27: the forecast covers 2026-10-11 to 2026-10-26.",
        },
    ]
    (recorded,) = weather_context.trace.calls
    assert (recorded.status, recorded.summary) == ("ok", "Riga, Latvia: 2 days")


async def test_when_every_day_is_beyond_the_forecast_the_call_fails(
    weather_context: ToolContext, outbound: respx.MockRouter
) -> None:
    outbound.get(GEOCODING_URL).respond(json=geocoding_body())
    outbound.get(FORECAST_URL).respond(json=forecast_body())

    result = await call(weather_context, "get_weather", days=["2026-10-27"], place="Riga")

    assert result == {
        "error": "No forecast for 2026-10-27: the forecast covers 2026-10-11 to 2026-10-26."
    }
    (recorded,) = weather_context.trace.calls
    assert (recorded.status, recorded.summary) == ("error", "failed")


async def test_a_failed_weather_request_is_an_error_result(
    weather_context: ToolContext, outbound: respx.MockRouter
) -> None:
    outbound.get(GEOCODING_URL).respond(503, text="down")

    result = await call(weather_context, "get_weather", days=["2026-10-12"], place="Riga")

    assert result == {"error": "The weather service answered HTTP 503."}
