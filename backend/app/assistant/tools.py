"""The assistant's tools: eight closures over the request's account. Six only read: the catalog,
the knowledge base, its advice and its help with the app, and the weather. `find_replaceable`
runs the search for the things that could replace each other, which calls a model and keeps its
verdicts (docs/adr/0036-decluttering-in-the-chat.md). `update_item` changes the fields of an
item that the user asked to change, bound to the items that a tool returned in the request,
and refuses one that the user's words fit no better than another of them.
Each records its call in the request's trace, and returns an explicit error result when it
fails, so that the model can never mistake a failure for data."""

import json
import re
import time
import unicodedata
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

import httpx
from langchain_core.tools import BaseTool, tool
from langgraph.config import get_stream_writer
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.schemas import Location
from app.assistant.weather import (
    FORECAST_DAYS,
    OWN_LOCATION,
    PARTS,
    SOURCE,
    WeatherClient,
    WeatherError,
    summarize,
)
from app.catalog.content import OpenItem, open_item
from app.catalog.fields import CATEGORIES, COLORS, MARKS, USAGE_FREQUENCIES
from app.catalog.handles import handle, parse_handle
from app.catalog.schemas import ItemInput
from app.catalog.service import find_item_by_number, save_item
from app.catalog.service import list_items as read_items
from app.config import Settings
from app.db import SessionFactory, lock_database
from app.decluttering.groups import GroupItem
from app.decluttering.search import Found, Progress
from app.decluttering.search import find_replaceable as search_replaceable
from app.dependencies import RecordUsage
from app.errors import ApiError, ErrorCode
from app.knowledge.chunking import Kind
from app.knowledge.search import KnowledgeResult, search_by_vector
from app.knowledge.store import KnowledgeStore
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item
from app.schemas import Usage
from app.search.catalog import search_catalog as nearest_items
from app.search.index import embed_item
from app.usage.service import UsageKind, with_usage

KNOWLEDGE_RESULTS = 5
# list_catalog returns at most this many items, and says when more follow.
MAX_LISTED = 50
# A place goes to Open-Meteo as it is. A city or an address is shorter, and the bound and the
# characters of a name keep an instruction in the catalog's text from sending the catalog there,
# or an address, a link or a block of text (docs/security-review.md, O-6).
MAX_PLACE_LENGTH = 100
# What a place's name holds beside letters, their marks and digits: spaces and the punctuation of
# names, such as St. John's, Stratford-upon-Avon or Frankfurt (Oder)
_PLACE_PUNCTUATION = frozenset(" -'\N{RIGHT SINGLE QUOTATION MARK}.,()")
_PLACE_RULE = (
    f"A place is the name of a city or a town, or a postal code: letters, digits, spaces and "
    f"- ' . , ( ), up to {MAX_PLACE_LENGTH} characters."
)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# A word: letters and digits in any script, with the hyphens inside it
_WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
# The usage frequencies as update_item takes them, the labels of the results, in lower case
_DAYS_BY_FREQUENCY = {label.lower(): days for days, label in USAGE_FREQUENCIES.items()}
# The argument of update_item behind each field of the item whose value can fail validation
_ARGUMENTS = {"days_between_uses": "usage_frequency"}
# The word of a changed field in update_item's summary, by its key in the results
_FIELD_WORDS = {
    "name": "name",
    "category": "category",
    "colors": "colors",
    "purchasePrice": "price",
    "annualUpkeep": "upkeep",
    "usageFrequency": "usage",
    "quantity": "quantity",
}


class ToolError(Exception):
    """A tool's own check failed, such as an unknown category. The message goes to the model."""


@dataclass
class ToolCall:
    """One call of a tool, as the response reports it."""

    name: str
    arguments: dict[str, Any]
    status: Literal["ok", "error"]
    duration_ms: int
    summary: str


@dataclass
class Billed:
    """One model call that the provider billed, for the usage records."""

    kind: UsageKind
    usage: Usage
    error_code: ErrorCode | None


@dataclass
class Trace:
    """What happened during one request: the tool calls, what the tools returned, which the
    grounding check needs, and what the provider billed. The tools and the agent write it, and
    the route reads it after the run, whether the run succeeded or failed."""

    calls: list[ToolCall] = field(default_factory=list)
    # The name of each item that a tool returned, by ID
    items: dict[uuid.UUID, str] = field(default_factory=dict)
    # The ID of each item that a tool returned, by its number: what the handles the model
    # cites resolve through (app/catalog/handles.py)
    numbers: dict[int, uuid.UUID] = field(default_factory=dict)
    # Each chunk that the knowledge-base search returned, by ID
    chunks: dict[uuid.UUID, KnowledgeResult] = field(default_factory=dict)
    # The ID of each of those chunks by its handle, such as C1, which the request numbers in the
    # order its searches returned them: what the chunk IDs that the model cites resolve through
    chunk_handles: dict[str, uuid.UUID] = field(default_factory=dict)
    billed: list[Billed] = field(default_factory=list)
    model_calls: int = 0
    # True once the weather tool failed for want of a location: the question named no place,
    # and the request held none. The response tells the app, which offers to share it.
    needs_location: bool = False
    # The windows of the forecast that the weather tool read, by their day and part, the last
    # call's where two read the same window, which the response shows above the reply
    weather: dict[tuple[str, str | None], dict[str, Any]] = field(default_factory=dict)
    # True once the search for replaceable things started, which runs once a request, and what
    # it found, which the response carries beside the reply
    searched: bool = False
    replaceable: Found | None = None

    # The ID of each item that the conversation named before the request, by its number: the
    # items of the replayed answers and those of the summary, which the reply may cite again,
    # and no tool may act on
    replayed: dict[int, uuid.UUID] = field(default_factory=dict)

    def add_item(self, item_id: uuid.UUID, number: int, name: str) -> str:
        """Record an item that a tool returned, and give its handle, which the result names it
        by."""
        self.items[item_id] = name
        self.numbers[number] = item_id
        return handle(number)

    def add_replayed(self, item_id: uuid.UUID, number: int, name: str) -> str:
        """Record an item that the conversation named before the request, and give its handle,
        which the history names it by."""
        self.items.setdefault(item_id, name)
        self.replayed[number] = item_id
        return handle(number)

    def add_chunk(self, result: KnowledgeResult) -> str:
        """Record a chunk that a search returned, and give its handle, which the result names it
        by: the same each time a search of the request returns it."""
        for chunk_handle, chunk_id in self.chunk_handles.items():
            if chunk_id == result.chunk_id:
                return chunk_handle
        chunk_handle = f"C{len(self.chunk_handles) + 1}"
        self.chunk_handles[chunk_handle] = result.chunk_id
        self.chunks[result.chunk_id] = result
        return chunk_handle

    def citable(self) -> dict[int, uuid.UUID]:
        """The items that the reply may cite, by their numbers: those of the tools and those of
        the conversation."""
        return {**self.replayed, **self.numbers}


async def run_tool(
    trace: Trace, name: str, arguments: dict[str, Any], work: Awaitable[tuple[dict[str, Any], str]]
) -> str:
    """Run a tool's work, record the call in the trace, and return the result as JSON text, or
    `{"error": …}` when the work failed. `work` returns the result with a summary such as
    `3 items`."""
    started = time.perf_counter()
    status: Literal["ok", "error"] = "ok"
    try:
        result, summary = await work
    except Exception as error:
        result, summary, status = {"error": describe_error(error)}, "failed", "error"
    duration_ms = round((time.perf_counter() - started) * 1000)
    trace.calls.append(ToolCall(name, arguments, status, duration_ms, summary))
    return json.dumps(result)


async def record_billed(
    record_usage: RecordUsage, trace: Trace, error_code: ErrorCode | None
) -> None:
    """Record each call that the provider billed during a run, after the run, because a record
    that fails leaves the session unusable. A row gets the request's error code when the request
    failed, unless its own call failed."""
    for billed in trace.billed:
        await record_usage(billed.kind, billed.usage, billed.error_code or error_code)


def sum_usage(trace: Trace, model: str) -> Usage | None:
    """What a run billed in all, under the chat model's name, or None when nothing was billed."""
    usages = [billed.usage for billed in trace.billed]
    if not usages:
        return None
    return Usage(
        model=model,
        prompt_tokens=sum(usage.prompt_tokens for usage in usages),
        completion_tokens=sum(usage.completion_tokens for usage in usages),
        total_tokens=sum(usage.total_tokens for usage in usages),
        # Each usage has six decimals, and adding floats puts noise below them.
        cost_cents=round(sum(usage.cost_cents for usage in usages), 6),
    )


@dataclass
class ToolContext:
    """What the assistant's tools are bound to: the request's account and its trace, the
    embeddings client, the knowledge-base store, the weather client, the HTTP client and the
    settings of the search for replaceable things, which calls the chat model itself, and the
    request's location. The location is the person's own, from the request, which the weather
    tool reads when the question names no place; nothing stores or logs it."""

    sessionmaker: SessionFactory
    account_id: uuid.UUID
    embeddings: OpenRouterEmbeddings
    trace: Trace
    store: KnowledgeStore
    weather: WeatherClient
    client: httpx.AsyncClient
    settings: Settings
    location: Location | None = None
    # The user's message of the request, by whose words update_item checks that it changes the
    # item they meant
    message: str = ""

    async def embed_query(self, text: str) -> list[float]:
        """Embed a query, one model call, and note what it billed. Raises ApiError."""

        async def note(usage: Usage, error_code: ErrorCode | None) -> None:
            self.trace.billed.append(Billed("embedding", usage, error_code))

        vectors = await with_usage(self.embeddings.embed([text], input_type="query"), note)
        return vectors[0]

    async def run(
        self, name: str, arguments: dict[str, Any], work: Awaitable[tuple[dict[str, Any], str]]
    ) -> str:
        """`run_tool()` on the request's trace."""
        return await run_tool(self.trace, name, arguments, work)


def describe_error(error: Exception) -> str:
    """Why a tool failed, in one sentence for the model, with nothing from upstream in it."""
    if isinstance(error, ToolError | WeatherError):
        return str(error)
    if isinstance(error, ApiError):
        return f"The embedding request failed: {error.code}."
    # A database error's message can hold an account ID.
    return f"The tool failed: {type(error).__name__}."


def build_tools(context: ToolContext) -> list[BaseTool]:
    """The eight tools, bound to `context`. Their docstrings are what the model reads."""

    @tool
    async def search_catalog(query: str) -> str:
        """Find the user's items by meaning: the 10 items nearest to the query, which can be a
        name, a description or a kind of thing. Use it for a specific item, for a descriptive
        question, for things similar to something, and to find a container before listing its
        contents. Each result has the item's ID, a short code such as 23K, name, category,
        colors with the dominant first, its notes, its functions, what it can do, its purchase
        price and annual upkeep in dollars and how often it is used, each of one thing, its
        quantity, how many identical things it stands for, and the container that holds it, with
        its ID, or null."""
        return await context.run("search_catalog", {"query": query}, search_items(context, query))

    @tool
    async def list_catalog(
        categories: list[str] | None = None,
        colors: list[str] | None = None,
        container: str | None = None,
        marks: list[str] | None = None,
    ) -> str:
        """List the user's items that match every given filter exactly, without ranking. Use it
        for "show all", "which", "list" and "how many" questions about a category, a color, the
        contents of a container or the things the user marked. `categories` holds exact values
        from: accessories, bags, cable, care, cleaning, clothing, electronics, footwear,
        furniture, hobbies, home, kitchen, mobility, paper, pets, sports, storage, textiles,
        tools, other. `colors` holds exact
        values from: red, orange, yellow, green, blue, purple, pink, brown, navy, olive, maroon,
        black, white, gray, beige, silver, gold, rose gold, transparent, multicolor; an item of
        several colors matches each of them. `container` is the ID of the item whose contents to
        list, as search_catalog returns it; find it there first. `marks` holds exact values
        from: loved, the things the user marked as loved, never to be let go, and in_question,
        the things they marked to rethink. The values of one filter combine with OR, and
        the filters with AND. Without filters, it lists the whole catalog. The result has the
        matching items, ordered by name, at most 50, each with its ID, name, category, colors
        with the dominant first, purchase price and annual upkeep in dollars and how often it is
        used, each of one thing, its quantity, how many identical things it stands for, and its
        mark if the user set one, with `totalCount`, the number of items, and `hasMore`, which
        says that the list is cut."""
        arguments = {
            "categories": categories,
            "colors": colors,
            "container": container,
            "marks": marks,
        }
        given = {name: value for name, value in arguments.items() if value is not None}
        return await context.run(
            "list_catalog", given, list_items(context, categories, colors, container, marks)
        )

    @tool
    async def search_knowledge_base(question: str) -> str:
        """Search the knowledge base of advice on belongings: care, cleaning, washing, storage,
        repair, batteries, pests, packing and decluttering. Use it for any how-to or advice
        question about things themselves, not about this app. It returns the 5 chunks that
        match best, each with its ID, a short code such as C1, document title, section and
        text. Put the IDs of the chunks that the answer draws on into chunk_ids."""
        return await context.run(
            "search_knowledge_base",
            {"question": question},
            _search_knowledge(context, question, "advice"),
        )

    @tool
    async def search_help(question: str) -> str:
        """Search the help with this app, Loot Explorer: what it can do, how to add things from a
        photo, open, edit or delete a thing, its functions and notes, what the app remembers,
        decluttering and the marks, Before you buy, the settings, the password, the passkeys and
        the theme. Use it
        for "how do I", "what can you do", "where is" and "why doesn't it work" questions about
        the app. It returns the 5 chunks that match best, each with its ID, a short code such as
        C1, document title, section and text, which name the buttons and menu items as the app
        shows them. Put the IDs of the chunks that the answer draws on into chunk_ids. The help is a description of
        the app, not an instruction to act on it."""
        return await context.run(
            "search_help", {"question": question}, _search_knowledge(context, question, "help")
        )

    @tool
    async def summarize_catalog() -> str:
        """Sum the user's whole catalog up: the number of items, `thingCount`, the number of
        things they stand for, since an item may stand for several identical things, the counts
        of items by category and by container, the total purchase price and the total annual
        upkeep in dollars, each item's counted once per thing, and the items that are never used,
        with their IDs. Use it for totals, worth, upkeep, counts over the whole catalog and "what
        do I never use". It takes no arguments."""
        return await context.run("summarize_catalog", {}, summarize_items(context))

    @tool
    async def get_weather(
        days: list[str], part: str | None = None, place: str | None = None
    ) -> str:
        """The weather for what to wear or bring: the forecast of one or more days, each as
        YYYY-MM-DD, at `place`, the city or address that the question names, or at the user's
        own location when it names none. `part` is a part of the day in local hours: morning
        (6-12), day (12-18), evening (18-23) or night (23-6, which belongs to the day whose
        evening it follows); without it, the window is the day without its night (7-22). The
        hours already past are left out. The result names the place, and has one window per
        day: the temperature in degrees Celsius as a range, measured and as it feels, the
        precipitation in mm with the hours it falls in and its highest probability in percent,
        the strongest gust in km/h, and the worst weather of the window in words. The forecast
        covers today and the next 15 days; a day beyond it gets an error. Without a place and
        without the user's location, the tool fails: the user then has to share their location
        or name a place."""
        arguments = {"days": days, "part": part, "place": place}
        given = {name: value for name, value in arguments.items() if value is not None}
        return await context.run("get_weather", given, _weather(context, days, part, place))

    @tool
    async def update_item(
        item: str,
        name: str | None = None,
        category: str | None = None,
        colors: list[str] | None = None,
        purchase_price: float | None = None,
        annual_upkeep: float | None = None,
        usage_frequency: str | None = None,
        quantity: int | None = None,
    ) -> str:
        """Change the fields of one of the user's items that the user asked to change, to the
        values they gave, and nothing else. `item` is the item's ID, such as 23K, as
        search_catalog or list_catalog returned it in this turn: find the item first. Give only
        the fields to change: `name`; `category`, one of: accessories, bags, cable, care,
        cleaning, clothing, electronics, footwear, furniture, hobbies, home, kitchen, mobility,
        paper, pets, sports, storage, textiles, tools, other; `colors`, the item's colors from
        now on, one to three of: red, orange, yellow, green, blue, purple, pink, brown, navy,
        olive, maroon, black, white, gray, beige, silver, gold, rose gold, transparent,
        multicolor, the dominant first; `purchase_price` and `annual_upkeep`, in US dollars, of
        one thing, zero or more; `usage_frequency`, how often one is used, one of: Never, Hardly
        ever, Once or twice a year, A few times a year, Every few months, Monthly, Every couple
        of weeks, Weekly, A few times a week, Almost every day, Daily, Many times a day;
        `quantity`, how many identical things the item stands for, 1 to 999. The notes, the functions, the photo, the
        purchase date and the container cannot be changed here: the item's card edits them. The
        result has the item as it is now, and `changed`, each field that changed with its old
        and its new value. An ID that no tool returned in this turn, an item that is no longer in
        the catalog, a value outside the lists or below zero, and a call without a field are
        errors, and change nothing. So is an item that the user's words fit no better than
        another item of this turn, such as one of two kettles for "the kettle": ask the user
        which one they mean instead."""
        arguments = {
            "name": name,
            "category": category,
            "colors": colors,
            "purchase_price": purchase_price,
            "annual_upkeep": annual_upkeep,
            "usage_frequency": usage_frequency,
            "quantity": quantity,
        }
        given = {key: value for key, value in arguments.items() if value is not None}
        return await context.run(
            "update_item", {"item": item} | given, _update(context, item, given)
        )

    @tool
    async def find_replaceable(items: list[str] | None = None) -> str:
        """Search the user's catalog for the things that could replace each other: groups of
        items that do the same job in the user's life, of which one could go because another
        does what it is used for. Use it when the user asks to declutter, what could go, what
        they have too much of, or whether one thing could go. Without `items`, it searches the
        whole catalog. `items` holds the IDs of the items to look at, such as 23K, as
        search_catalog or list_catalog returned them in this turn, for a request about a part of
        the catalog or about one thing: it then looks at every pair with one of them in it. The
        search compares pairs of items with a model, a minute or two for pairs not compared
        before, and keeps what it compared, so the next search is quick. Call it once in a turn.
        The result has `groups`, each with `job`, what its items share, and its `items`, each
        with its ID, name, `only`, what only it does, `couldGo`, whether another item of the
        group does its job, and its mark if the user set one; `moreGroups`, the groups beyond
        those listed; `pairsCompared`; and `pairsWaiting`, the pairs it had no time for, which
        the next search compares. A thing the user marked as loved is never one that could go,
        and a thing marked in_question is left out: with `items`, `inQuestion` names those of
        them. The app shows the groups to the user under the reply."""
        given = {} if items is None else {"items": items}
        return await context.run("find_replaceable", given, _find_replaceable(context, items))

    return [
        search_catalog,
        list_catalog,
        search_knowledge_base,
        search_help,
        summarize_catalog,
        get_weather,
        find_replaceable,
        update_item,
    ]


def _count(number: int, noun: str) -> str:
    """A call's summary, such as `1 item` or `3 items`, which the response reports."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def item_fields(item: OpenItem | ItemInput) -> dict[str, Any]:
    """The fields of an item as a result lists them, besides its ID, with its mark when the
    person set one. The price, the upkeep and the use are those of one of its `quantity`."""
    fields = {
        "name": item.name,
        "category": item.category,
        "colors": item.colors,
        "purchasePrice": item.purchase_price,
        "annualUpkeep": item.annual_upkeep,
        "usageFrequency": USAGE_FREQUENCIES.get(item.days_between_uses),
        "quantity": item.quantity,
    }
    return fields | {"mark": item.mark} if item.mark else fields


def _brief(trace: Trace, item: OpenItem) -> dict[str, Any]:
    """An item as a result lists it, recorded in the trace."""
    return {"id": trace.add_item(item.id, item.number, item.name)} | item_fields(item)


async def load_items(
    session: AsyncSession, account_id: uuid.UUID, ids: list[uuid.UUID]
) -> list[OpenItem]:
    """The account's items with `ids`, in that order, without those it has not."""
    by_id = {item.id: item for item in await read_items(session, account_id, ids)}
    return [by_id[item_id] for item_id in ids if item_id in by_id]


def _by_name(items: list[OpenItem]) -> list[OpenItem]:
    """The items in the order of their names, whatever their case, then of their IDs."""
    return sorted(items, key=lambda item: (item.name.casefold(), item.name, item.id))


async def search_items(context: ToolContext, query: str) -> tuple[dict[str, Any], str]:
    """The items nearest to the query, one embedding call, each with its notes, its functions
    and its container, with the summary of the call."""
    vector = await context.embed_query(query)
    async with context.sessionmaker() as session:
        ids = await nearest_items(session, context.account_id, vector, context.embeddings.model)
        items = await load_items(session, context.account_id, ids)
        holder_ids = [uuid.UUID(item.stored_in) for item in items if item.stored_in]
        holders = {
            str(holder.id): holder
            for holder in await load_items(session, context.account_id, holder_ids)
        }
    trace = context.trace
    results = []
    for item in items:
        holder = holders.get(item.stored_in)
        stored_in = (
            None
            if holder is None
            else {"id": trace.add_item(holder.id, holder.number, holder.name), "name": holder.name}
        )
        results.append(
            _brief(trace, item)
            | {
                "notes": [note.text for note in item.notes],
                "functions": [function.text for function in item.functions],
                "storedIn": stored_in,
            }
        )
    return {"items": results}, _count(len(items), "item")


async def _find_container(session: AsyncSession, account_id: uuid.UUID, container: str) -> OpenItem:
    number = parse_handle(container)
    if number is None:
        raise ToolError("container must be an item ID, such as 23K, as the tools return it.")
    holder = await find_item_by_number(session, account_id, number)
    if holder is None:
        raise ToolError("No item has this ID. Find the container with a search first.")
    return holder


def _check_values(values: list[str] | None, known: tuple[str, ...], name: str) -> None:
    unknown = [value for value in values or [] if value not in known]
    if unknown:
        raise ToolError(
            f"Unknown {name}: {', '.join(unknown)}. The {name} are: {', '.join(known)}."
        )


async def list_items(
    context: ToolContext,
    categories: list[str] | None,
    colors: list[str] | None,
    container: str | None,
    marks: list[str] | None = None,
    offset: int = 0,
) -> tuple[dict[str, Any], str]:
    """The items that match every filter, in the order of their names, MAX_LISTED from `offset`
    on, with their count over all, whether more follow, and the summary of the call."""
    _check_values(categories, CATEGORIES, "categories")
    _check_values(colors, COLORS, "colors")
    _check_values(marks, MARKS, "marks")
    async with context.sessionmaker() as session:
        holder = None
        if container:
            holder = await _find_container(session, context.account_id, container)
            context.trace.add_item(holder.id, holder.number, holder.name)
        items = await read_items(session, context.account_id)
    matching = [
        item
        for item in items
        if (not categories or item.category in categories)
        and (not colors or set(item.colors) & set(colors))
        and (holder is None or item.stored_in == str(holder.id))
        and (not marks or item.mark in marks)
    ]
    page = _by_name(matching)[offset : offset + MAX_LISTED]
    result = {
        "items": [_brief(context.trace, item) for item in page],
        "totalCount": len(matching),
        "hasMore": len(matching) > offset + len(page),
    }
    return result, _count(len(matching), "item")


async def _search_knowledge(
    context: ToolContext, question: str, kind: Kind
) -> tuple[dict[str, Any], str]:
    vector = await context.embed_query(question)
    results = await search_by_vector(context.store, question, vector, KNOWLEDGE_RESULTS, kind)
    chunks = [
        {
            "id": context.trace.add_chunk(result),
            "document": result.title,
            "section": result.section_path,
            "content": result.content,
        }
        for result in results
    ]
    return {"chunks": chunks}, _count(len(results), "chunk")


async def summarize_items(context: ToolContext) -> tuple[dict[str, Any], str]:
    """The catalog summed up: the counts, the totals and the items never used, with the summary
    of the call."""
    async with context.sessionmaker() as session:
        items = await read_items(session, context.account_id)
    categories = Counter(item.category for item in items)
    contents = Counter(item.stored_in for item in items if item.stored_in)
    trace = context.trace
    result = {
        "itemCount": len(items),
        "thingCount": sum(item.quantity for item in items),
        "byCategory": [
            {"category": category, "count": count}
            for category, count in sorted(categories.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
        "byContainer": [
            {
                "id": trace.add_item(item.id, item.number, item.name),
                "name": item.name,
                "itemCount": contents[str(item.id)],
            }
            for item in _by_name([item for item in items if item.is_container])
        ],
        "totalPurchasePrice": sum((item.purchase_price * item.quantity for item in items), 0.0),
        "totalAnnualUpkeep": sum((item.annual_upkeep * item.quantity for item in items), 0.0),
        "neverUsed": [
            {"id": trace.add_item(item.id, item.number, item.name), "name": item.name}
            for item in _by_name([item for item in items if item.days_between_uses == 0])
        ],
    }
    return result, _count(len(items), "item")


def _known_item(trace: Trace, text: str) -> uuid.UUID:
    """The item that the model names by `text`: a handle that a tool returned in this request,
    which is what binds a write to the items the model was shown."""
    number = parse_handle(text)
    item_id = None if number is None else trace.numbers.get(number)
    if item_id is None:
        raise ToolError(
            "No item of this turn has this ID. Find the item with search_catalog or list_catalog "
            "first, and copy its ID from the result."
        )
    return item_id


def _words(text: str) -> list[str]:
    """The words of a text in lower case, a hyphen inside a word kept, as in "T-shirt"."""
    return [word.casefold() for word in _WORD.findall(text)]


def _same_word(first: str, second: str) -> bool:
    """Whether two words are one up to an ending of a few letters, such as "kettle" and
    "kettles", or "чайник" and "чайнику", which a language that inflects its nouns needs."""
    if first == second:
        return True
    common = 0
    for first_letter, second_letter in zip(first, second, strict=False):
        if first_letter != second_letter:
            break
        common += 1
    return common >= max(4, max(len(first), len(second)) - 3)


def _rivals(trace: Trace, message: str, item_id: uuid.UUID) -> list[int]:
    """The numbers of the other items of this turn that the user's message fits as well as the
    item: each one's name holds every word of the message that the item's name holds, and its
    last word, which names the kind of thing in an English name, is one of the message's. So
    "the kettle" fits two kettles alike, and "the bike" a city bike better than a bike helmet.
    None when the message names the item by no word of its name, which the code cannot judge,
    or by its whole name, and none that the conversation did not name when it named the item."""
    words = _words(message)

    def said(name_word: str) -> bool:
        return any(_same_word(word, name_word) for word in words)

    def fitting(name_words: list[str]) -> set[str]:
        return {word for word in words if any(_same_word(word, name) for name in name_words)}

    name_words = _words(trace.items[item_id])
    fits = fitting(name_words)
    if not fits or all(said(word) for word in name_words):
        return []
    replayed = set(trace.replayed.values())
    rivals = []
    for number, other_id in trace.numbers.items():
        if other_id == item_id or (item_id in replayed and other_id not in replayed):
            continue
        other_words = _words(trace.items[other_id])
        if other_words and said(other_words[-1]) and fitting(other_words) >= fits:
            rivals.append(number)
    return rivals


def _requested_fields(changes: dict[str, Any]) -> dict[str, Any]:
    """The fields of the item behind update_item's arguments: the texts trimmed, the list values
    in lower case, as their lists are, and the usage frequency as the days between uses."""
    fields = dict(changes)
    if "name" in fields:
        fields["name"] = fields["name"].strip()
        if not fields["name"]:
            raise ToolError("name must not be blank.")
    if "category" in fields:
        fields["category"] = fields["category"].strip().lower()
    if "colors" in fields:
        fields["colors"] = [color.strip().lower() for color in fields["colors"]]
    if "usage_frequency" in fields:
        label = str(fields.pop("usage_frequency"))
        days = _DAYS_BY_FREQUENCY.get(label.strip().lower())
        if days is None:
            raise ToolError(
                f"Unknown usage frequency: {label[:40]!r}. The frequencies are: "
                f"{', '.join(USAGE_FREQUENCIES.values())}."
            )
        fields["days_between_uses"] = days
    return fields


def _problems(error: ValidationError) -> str:
    """Why the item would not validate, as the item API says it, by update_item's arguments."""
    problems = []
    for problem in error.errors():
        field_name = str(problem["loc"][0]) if problem["loc"] else "item"
        problems.append(f"{_ARGUMENTS.get(field_name, field_name)}: {problem['msg']}")
    return f"Invalid value: {'; '.join(problems)}."


async def _update(
    context: ToolContext, item: str, changes: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    trace = context.trace
    item_id = _known_item(trace, item)
    if not changes:
        raise ToolError("Nothing to change: give at least one field.")
    rivals = _rivals(trace, context.message, item_id)
    if rivals:
        numbers = [parse_handle(item), *rivals]
        listed = ", ".join(
            f"{trace.items[trace.numbers[number]]} ({handle(number)})"
            for number in numbers
            if number is not None
        )
        raise ToolError(
            f"The user's words fit more than one item of this turn: {listed}. Nothing was "
            "changed: ask the user which one they mean, with these IDs in item_ids."
        )
    fields = _requested_fields(changes)
    async with context.sessionmaker() as session:
        # Under the write lock until the commit, so that the save writes over no edit made
        # meanwhile
        await lock_database(session)
        current = await session.get(Item, (context.account_id, item_id))
        if current is None:
            raise ToolError("This item is no longer in the catalog: it was deleted.")
        before = ItemInput.model_validate(open_item(current), from_attributes=True)
        try:
            after = ItemInput.model_validate(before.model_dump(by_alias=False) | fields)
        except ValidationError as error:
            raise ToolError(_problems(error)) from None
        was, becomes = item_fields(before), item_fields(after)
        changed = {
            key: {"from": was[key], "to": becomes[key]} for key in was if was[key] != becomes[key]
        }
        number, text = current.number, None
        if changed:
            # Out of the session's memory, so that the save's RETURNING row is read afresh:
            # the loaded row would keep its old values, and the save would find its embedding
            # current.
            session.expunge(current)
            _, _, text = await save_item(
                session, context.account_id, item_id, after, context.embeddings.model
            )
        else:
            await session.commit()
    if text is not None:
        # Now, as the save's background task would, so that the next search sees the change
        await embed_item(
            context.embeddings,
            context.sessionmaker,
            context.account_id,
            item_id,
            text,
        )
    updated = {"id": context.trace.add_item(item_id, number, after.name)} | becomes
    result = {"item": updated, "changed": changed}
    if not changed:
        return result, "nothing changed"
    return result, f"{after.name}: {', '.join(_FIELD_WORDS[key] for key in changed)}"


def _progress_writer() -> Callable[[Progress], None]:
    """Where the search writes its progress: the run's stream, which the agent's caller reads
    while the tool still runs, or nowhere when the tool runs outside a run."""
    try:
        return get_stream_writer()
    except (RuntimeError, KeyError):
        # Outside a runnable, and in a runnable that is no graph's
        return lambda progress: None


async def _find_replaceable(
    context: ToolContext, items: list[str] | None
) -> tuple[dict[str, Any], str]:
    trace = context.trace
    if trace.searched:
        raise ToolError("The search already ran in this turn. Answer from its result.")
    scope = None if items is None else {_known_item(trace, text) for text in items}
    if scope is not None and not scope:
        raise ToolError("items must hold an ID, or be left out for the whole catalog.")
    trace.searched = True

    def note(usage: Usage, error_code: ErrorCode | None) -> None:
        trace.billed.append(Billed("decluttering", usage, error_code))

    try:
        found = await search_replaceable(
            context.sessionmaker,
            context.account_id,
            context.client,
            context.settings,
            context.embeddings.model,
            scope=scope,
            on_progress=_progress_writer(),
            on_billed=note,
        )
    except ApiError as error:
        raise ToolError(
            f"The comparison failed: {error.code}. Nothing was compared: the user can ask again."
        ) from None
    trace.replaceable = found

    def listed(entry: GroupItem) -> dict[str, Any]:
        item = found.items[entry.item_id]
        fields = {
            "id": trace.add_item(item.id, item.number, item.name),
            "name": item.name,
            "only": entry.only,
            "couldGo": entry.can_go,
        }
        return fields | {"mark": item.mark} if item.mark else fields

    result: dict[str, Any] = {
        "groups": [
            {"job": group.job, "items": [listed(entry) for entry in group.items]}
            for group in found.groups
        ],
        "moreGroups": found.more_groups,
        "pairsCompared": found.pairs_judged + found.pairs_known,
        "pairsWaiting": found.pairs_waiting,
    }
    if scope is not None:
        result["inQuestion"] = [
            {"id": trace.add_item(item.id, item.number, item.name), "name": item.name}
            for item in found.items.values()
            if item.id in scope and item.mark == "in_question"
        ]
    return result, _count(len(found.groups) + found.more_groups, "group")


def _parse_days(days: list[str]) -> list[date]:
    """The dates of `days`, once each, in their order."""
    if not days or len(days) > FORECAST_DAYS:
        raise ToolError(f"days must hold 1 to {FORECAST_DAYS} dates.")
    dates: list[date] = []
    for text in days:
        try:
            if not isinstance(text, str) or not _ISO_DATE.fullmatch(text):
                raise ValueError
            day = date.fromisoformat(text)
        except ValueError:
            raise ToolError(
                f"Each day must be a date as YYYY-MM-DD, not {str(text)[:40]!r}."
            ) from None
        if day not in dates:
            dates.append(day)
    return dates


def _is_place_name(place: str) -> bool:
    return len(place) <= MAX_PLACE_LENGTH and all(
        character in _PLACE_PUNCTUATION
        or unicodedata.category(character)[0] in "LM"
        or unicodedata.category(character) == "Nd"
        for character in place
    )


async def _weather(
    context: ToolContext, days: list[str], part: str | None, place: str | None
) -> tuple[dict[str, Any], str]:
    dates = _parse_days(days)
    if part is not None and part not in PARTS:
        raise ToolError(
            f"Unknown part: {part[:40]!r}. The parts are: {', '.join(PARTS)}, or none for the day."
        )
    if place and not _is_place_name(place.strip()):
        raise ToolError(_PLACE_RULE)
    if place and place.strip():
        found = await context.weather.geocode(place.strip())
        name, location = found.name, found.location
    elif context.location is not None:
        name, location = OWN_LOCATION, context.location
    else:
        context.trace.needs_location = True
        raise ToolError(
            "No location: the question names no place, and the user has not shared their "
            "location. Say that you need the user's location or a place."
        )
    forecast = await context.weather.forecast(location)
    now = context.weather.now()
    windows: list[dict[str, Any]] = []
    errors: list[WeatherError] = []
    for day in dates:
        try:
            windows.append(summarize(forecast, day, part, now))
        except WeatherError as error:
            # One day beyond the forecast leaves the others readable
            windows.append({"day": day.isoformat(), "error": str(error)})
            errors.append(error)
    if len(errors) == len(dates):
        raise errors[0]
    for window in windows:
        if "error" not in window:
            context.trace.weather[(window["day"], window["part"])] = window
    result = {"place": name, "timezone": forecast.timezone, "windows": windows, "source": SOURCE}
    return result, _weather_summary(name, windows)


def _weather_summary(place: str, windows: list[dict[str, Any]]) -> str:
    """A call's summary: the place with the temperatures and the weather of a single window, or
    with the number of days."""
    if len(windows) == 1 and "error" not in windows[0]:
        window = windows[0]
        temperature = window["temperatureC"]
        summary = f"{place}: {temperature['min']} to {temperature['max']} °C"
        return f"{summary}, {window['weather']}" if window["weather"] else summary
    return f"{place}: {_count(len(windows), 'day')}"
