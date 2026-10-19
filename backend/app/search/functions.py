"""The embeddings of the items' functions, one per function, by which the items that share a
function are found (ADR-0022).

A save writes a new function without an embedding and embeds it in a background task; the
refresh of the functions embeds what it wrote in its own run, and the backfill and the seed
embed what is left, item by item. A function's text never changes,
so an embedding is current while its model is the configured one, and every writer locks the
rows, so that a vector never lands on a function that a save deleted meanwhile.
"""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import RequestCounts
from app.db import SessionFactory
from app.errors import ApiError, ErrorCode
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item, ItemFunction
from app.schemas import Usage
from app.usage.service import record_usage, with_usage

logger = logging.getLogger(__name__)

RecordEmbedding = Callable[[Usage, ErrorCode | None], Awaitable[None]]


async def stale_functions(
    session: AsyncSession, account_id: uuid.UUID, item_id: uuid.UUID, model: str
) -> list[ItemFunction]:
    """The item's functions whose embedding is missing or of another model, in their order."""
    rows = await session.scalars(
        select(ItemFunction)
        .where(
            ItemFunction.account_id == account_id,
            ItemFunction.item_id == item_id,
            or_(ItemFunction.embedding.is_(None), ItemFunction.embedding_model != model),
        )
        .order_by(ItemFunction.position)
    )
    return list(rows)


async def store_function_embeddings(
    session: AsyncSession,
    account_id: uuid.UUID,
    model: str,
    embedded: Sequence[tuple[uuid.UUID, list[float]]],
) -> int:
    """Set the embeddings of the (function ID, vector) pairs whose function is still there, and
    return how many. The caller commits.

    The rows stay locked until the commit, so a save cannot delete one between the check and
    the write.
    """
    ids = [function_id for function_id, _ in embedded]
    rows = await session.scalars(
        select(ItemFunction)
        .where(ItemFunction.account_id == account_id, ItemFunction.id.in_(ids))
        .order_by(ItemFunction.id)
        .with_for_update()
    )
    by_id = {row.id: row for row in rows}
    stored = 0
    for function_id, vector in embedded:
        row = by_id.get(function_id)
        if row is not None:
            row.embedding, row.embedding_model = vector, model
            stored += 1
    await session.flush()
    return stored


async def embed_item_functions(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    record: RecordEmbedding,
) -> int:
    """Embed the item's functions whose embedding is missing or stale, in one request, store the
    vectors and return how many. `record` gets what the request billed. It commits before the
    request, so that no transaction is open during it, and after the write.

    Raises ApiError, after recording what the failed request billed. The functions then wait
    for the next save or refresh.
    """
    stale = await stale_functions(session, account_id, item_id, embeddings.model)
    texts = [(row.id, row.text) for row in stale]
    await session.commit()
    if not texts:
        return 0
    vectors = await with_usage(
        embeddings.embed([text for _, text in texts], input_type="document"), record
    )
    embedded = [
        (function_id, vector) for (function_id, _), vector in zip(texts, vectors, strict=True)
    ]
    stored = await store_function_embeddings(session, account_id, embeddings.model, embedded)
    await session.commit()
    return stored


async def embed_account_functions(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    account_id: uuid.UUID,
    counts: RequestCounts,
) -> int:
    """Embed the functions of the account's items whose embedding is missing or stale, one
    request per item that has any, for the backfill and the seed: record each request's usage,
    add it to `counts`, and return how many functions were embedded.

    Raises ApiError, after recording what the failed request billed. The functions of the
    earlier items keep their vectors.
    """
    item_ids = await session.scalars(
        select(Item.id).where(Item.account_id == account_id).order_by(Item.id)
    )

    async def record(usage: Usage, error_code: ErrorCode | None) -> None:
        counts.requests += 1
        counts.add_usage(usage)
        await record_usage(session, account_id, "embedding", usage, error_code)

    embedded = 0
    for item_id in list(item_ids):
        embedded += await embed_item_functions(session, embeddings, account_id, item_id, record)
    return embedded


async def embed_functions(
    embeddings: OpenRouterEmbeddings,
    open_session: SessionFactory,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
) -> None:
    """A save's background task: embed the item's functions that have no current embedding, and
    record the usage.

    A failure only logs its error code, and the next save or refresh embeds them. The request's
    log line is written by then, so this one is separate.
    """
    fields: dict[str, object] = {}

    async def record(usage: Usage, error_code: ErrorCode | None) -> None:
        async with open_session() as session:
            await record_usage(session, account_id, "embedding", usage, error_code)

    try:
        async with open_session() as session:
            await embed_item_functions(session, embeddings, account_id, item_id, record)
    except ApiError as error:
        fields["embedding_error"] = error.code
    except Exception as error:
        # Only the type, because a database error's message can hold an account ID.
        fields["embedding_store_error"] = type(error).__name__
    if fields:
        logger.warning("function embedding %s", json.dumps(fields))
