"""The assistant's tools: four closures over the request's account, which only read the catalog
and the knowledge base. Each records its call in the request's trace, and returns an explicit
error result when it fails, so that the model can never mistake a failure for data."""

import json
import time
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any, Literal

from langchain_core.tools import BaseTool, tool
from langchain_postgres import PGVectorStore
from sqlalchemy import Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.catalog.fields import CATEGORIES, COLORS, USAGE_FREQUENCIES
from app.db import SessionFactory
from app.dependencies import RecordUsage
from app.errors import ApiError, ErrorCode
from app.knowledge.search import KnowledgeResult, search_by_vector
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item
from app.schemas import Usage
from app.search.catalog import search_catalog as nearest_items
from app.usage.service import UsageKind, with_usage

KNOWLEDGE_RESULTS = 5
# list_catalog returns at most this many items, and says when more follow.
MAX_LISTED = 50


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
    # Each chunk that the knowledge-base search returned, by ID
    chunks: dict[uuid.UUID, KnowledgeResult] = field(default_factory=dict)
    billed: list[Billed] = field(default_factory=list)
    model_calls: int = 0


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
    """What the tools are bound to: the request's account and trace, and the app's clients."""

    sessionmaker: SessionFactory
    account_id: uuid.UUID
    embeddings: OpenRouterEmbeddings
    store: PGVectorStore
    trace: Trace

    async def run(
        self, name: str, arguments: dict[str, Any], work: Awaitable[tuple[dict[str, Any], str]]
    ) -> str:
        """`run_tool()` on the request's trace."""
        return await run_tool(self.trace, name, arguments, work)

    async def embed_query(self, text: str) -> list[float]:
        """Embed a query, one model call, and note what it billed. Raises ApiError."""

        async def note(usage: Usage, error_code: ErrorCode | None) -> None:
            self.trace.billed.append(Billed("embedding", usage, error_code))

        vectors = await with_usage(self.embeddings.embed([text], input_type="query"), note)
        return vectors[0]


def describe_error(error: Exception) -> str:
    """Why a tool failed, in one sentence for the model, with nothing from upstream in it."""
    if isinstance(error, ToolError):
        return str(error)
    if isinstance(error, ApiError):
        return f"The embedding request failed: {error.code}."
    # A database error's message can hold an account ID.
    return f"The tool failed: {type(error).__name__}."


def build_tools(context: ToolContext) -> list[BaseTool]:
    """The four tools, bound to `context`. Their docstrings are what the model reads."""

    @tool
    async def search_catalog(query: str) -> str:
        """Find the user's items by meaning: the 10 items nearest to the query, which can be a
        name, a description or a kind of thing. Use it for a specific item, for a descriptive
        question, for things similar to something, and to find a container before listing its
        contents. Each result has the item's ID, name, category, colors with the dominant
        first, its notes, its purchase price and annual upkeep in dollars, how often it is
        used, and the container that holds it, with its ID, or null."""
        return await context.run("search_catalog", {"query": query}, _search(context, query))

    @tool
    async def list_catalog(
        categories: list[str] | None = None,
        colors: list[str] | None = None,
        container: str | None = None,
    ) -> str:
        """List the user's items that match every given filter exactly, without ranking. Use it
        for "show all", "which", "list" and "how many" questions about a category, a color or the
        contents of a container. `categories` holds exact values from: accessories, bags, cable,
        care, cleaning, clothing, electronics, footwear, furniture, hobbies, home, kitchen,
        mobility, paper, pets, sports, storage, textiles, tools, other. `colors` holds exact
        values from: red, orange, yellow, green, blue, purple, pink, brown, navy, olive, maroon,
        black, white, gray, beige, silver, gold, rose gold, transparent, multicolor; an item of
        several colors matches each of them. `container` is the ID of the item whose contents to
        list; find it with search_catalog first. The values of one filter combine with OR, and
        the filters with AND. Without filters, it lists the whole catalog. The result has the
        matching items, ordered by name, at most 50, each with its ID, name, category, colors
        with the dominant first, purchase price and annual upkeep in dollars, and how often it is
        used, with `totalCount` and `hasMore`, which says that the list is cut."""
        arguments = {"categories": categories, "colors": colors, "container": container}
        given = {name: value for name, value in arguments.items() if value is not None}
        return await context.run(
            "list_catalog", given, _list(context, categories, colors, container)
        )

    @tool
    async def search_knowledge_base(question: str) -> str:
        """Search the knowledge base of advice on belongings: care, cleaning, washing, storage,
        repair, batteries, pests, packing and decluttering. Use it for any how-to or advice
        question. It returns the 5 chunks that match best, each with its ID, document title,
        section and text. Put the IDs of the chunks that the answer draws on into chunk_ids."""
        return await context.run(
            "search_knowledge_base", {"question": question}, _search_knowledge(context, question)
        )

    @tool
    async def summarize_catalog() -> str:
        """Sum the user's whole catalog up: the number of items, the counts by category and by
        container, the total purchase price and the total annual upkeep in dollars, and the
        items that are never used, with their IDs. Use it for totals, worth, upkeep, counts over
        the whole catalog and "what do I never use". It takes no arguments."""
        return await context.run("summarize_catalog", {}, _summarize(context))

    return [search_catalog, list_catalog, search_knowledge_base, summarize_catalog]


def _count(number: int, noun: str) -> str:
    """A call's summary, such as `1 item` or `3 items`, which the response reports."""
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _brief(item: Item) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "name": item.name,
        "category": item.category,
        "colors": item.colors,
        "purchasePrice": item.purchase_price,
        "annualUpkeep": item.annual_upkeep,
        "usageFrequency": USAGE_FREQUENCIES.get(item.days_between_uses),
    }


async def _load_items(
    session: AsyncSession, account_id: uuid.UUID, ids: list[uuid.UUID]
) -> list[Item]:
    """The account's items with `ids`, in that order."""
    rows = await session.scalars(
        select(Item).where(Item.account_id == account_id, Item.id.in_(ids))
    )
    by_id = {item.id: item for item in rows}
    return [by_id[item_id] for item_id in ids if item_id in by_id]


async def _search(context: ToolContext, query: str) -> tuple[dict[str, Any], str]:
    vector = await context.embed_query(query)
    async with context.sessionmaker() as session:
        ids = await nearest_items(session, context.account_id, vector)
        items = await _load_items(session, context.account_id, ids)
        holder_ids = [uuid.UUID(item.stored_in) for item in items if item.stored_in]
        holders = {
            str(holder.id): holder
            for holder in await _load_items(session, context.account_id, holder_ids)
        }
    results = []
    for item in items:
        holder = holders.get(item.stored_in)
        stored_in = None if holder is None else {"id": str(holder.id), "name": holder.name}
        results.append(
            _brief(item) | {"notes": [note.text for note in item.notes], "storedIn": stored_in}
        )
    context.trace.items.update({item.id: item.name for item in [*items, *holders.values()]})
    return {"items": results}, _count(len(items), "item")


async def _find_container(session: AsyncSession, account_id: uuid.UUID, container: str) -> Item:
    try:
        container_id = uuid.UUID(container)
    except ValueError:
        raise ToolError("container must be an item ID, as search_catalog returns it.") from None
    holder = await session.get(Item, (account_id, container_id))
    if holder is None:
        raise ToolError("No item has this ID. Find the container with search_catalog first.")
    return holder


def _check_values(values: list[str] | None, known: tuple[str, ...], name: str) -> None:
    unknown = [value for value in values or [] if value not in known]
    if unknown:
        raise ToolError(
            f"Unknown {name}: {', '.join(unknown)}. The {name} are: {', '.join(known)}."
        )


async def _list(
    context: ToolContext,
    categories: list[str] | None,
    colors: list[str] | None,
    container: str | None,
) -> tuple[dict[str, Any], str]:
    _check_values(categories, CATEGORIES, "categories")
    _check_values(colors, COLORS, "colors")
    query = select(Item).where(Item.account_id == context.account_id)
    if categories:
        query = query.where(Item.category.in_(categories))
    if colors:
        query = query.where(Item.colors.overlap(colors))
    async with context.sessionmaker() as session:
        if container:
            holder = await _find_container(session, context.account_id, container)
            context.trace.items[holder.id] = holder.name
            query = query.where(Item.stored_in == str(holder.id))
        total = await session.scalar(select(func.count()).select_from(query.subquery()))
        items = list(await session.scalars(query.order_by(Item.name, Item.id).limit(MAX_LISTED)))
    context.trace.items.update({item.id: item.name for item in items})
    result = {
        "items": [_brief(item) for item in items],
        "totalCount": total,
        "hasMore": total > len(items),
    }
    return result, _count(total, "item")


async def _search_knowledge(context: ToolContext, question: str) -> tuple[dict[str, Any], str]:
    vector = await context.embed_query(question)
    results = await search_by_vector(context.store, question, vector, KNOWLEDGE_RESULTS)
    context.trace.chunks.update({result.chunk_id: result for result in results})
    chunks = [
        {
            "id": str(result.chunk_id),
            "document": result.title,
            "section": result.section_path,
            "content": result.content,
        }
        for result in results
    ]
    return {"chunks": chunks}, _count(len(results), "chunk")


async def _summarize(context: ToolContext) -> tuple[dict[str, Any], str]:
    account_id = context.account_id
    contents = aliased(Item)
    async with context.sessionmaker() as session:
        item_count = await session.scalar(
            select(func.count()).select_from(Item).where(Item.account_id == account_id)
        )
        by_category = await session.execute(
            select(Item.category, func.count())
            .where(Item.account_id == account_id)
            .group_by(Item.category)
            .order_by(func.count().desc(), Item.category)
        )
        by_container = await session.execute(
            select(Item.id, Item.name, func.count(contents.id))
            .outerjoin(
                contents,
                (contents.account_id == Item.account_id)
                & (contents.stored_in == cast(Item.id, Text)),
            )
            .where(Item.account_id == account_id, Item.is_container)
            .group_by(Item.id, Item.name)
            .order_by(Item.name, Item.id)
        )
        totals = await session.execute(
            select(
                func.coalesce(func.sum(Item.purchase_price), 0.0),
                func.coalesce(func.sum(Item.annual_upkeep), 0.0),
            ).where(Item.account_id == account_id)
        )
        never_used = await session.execute(
            select(Item.id, Item.name)
            .where(Item.account_id == account_id, Item.days_between_uses == 0)
            .order_by(Item.name, Item.id)
        )
    containers = by_container.all()
    unused = never_used.all()
    price, upkeep = totals.one()
    context.trace.items.update({container_id: name for container_id, name, _ in containers})
    context.trace.items.update({item_id: name for item_id, name in unused})
    result = {
        "itemCount": item_count,
        "byCategory": [{"category": category, "count": count} for category, count in by_category],
        "byContainer": [
            {"id": str(container_id), "name": name, "itemCount": count}
            for container_id, name, count in containers
        ],
        "totalPurchasePrice": price,
        "totalAnnualUpkeep": upkeep,
        "neverUsed": [{"id": str(item_id), "name": name} for item_id, name in unused],
    }
    return result, _count(item_count, "item")
