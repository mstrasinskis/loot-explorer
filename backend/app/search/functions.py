"""The embeddings of the items' functions, one per function, by which the items that share a
function are found (ADR-0022). They live in the item's sealed vectors, under the function's text
(app/search/vectors.py).

A save writes a new function without an embedding and embeds it in a background task; the
refresh of the functions embeds what it wrote in its own run, and the backfill and the seed
embed what is left, item by item. A function's text never changes, so an embedding is current
while the item has the function and its vectors are of the configured model, and every writer
takes the database's write lock first, so that a vector never lands on a function that a save
deleted meanwhile.
"""

import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import RequestCounts
from app.crypto import Key
from app.db import SessionFactory
from app.errors import ApiError, ErrorCode
from app.llm.embeddings import OpenRouterEmbeddings
from app.models import Item
from app.schemas import Usage
from app.search.vectors import read_states, write_vectors
from app.usage.service import record_usage, with_usage

logger = logging.getLogger(__name__)

RecordEmbedding = Callable[[Usage, ErrorCode | None], Awaitable[None]]


async def fit_function_vectors(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID, model: str
) -> None:
    """Drop the embeddings of the functions that the item no longer has, after a write of its
    functions. The write lock is held until the caller commits."""
    states = await read_states(session, key, account_id, [item_id], model, lock=True)
    for state in states:
        if state.vectors.fit_functions(state.functions) or state.other_model:
            await write_vectors(session, key, account_id, state, model)


async def store_function_embeddings(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    model: str,
    embedded: Sequence[tuple[str, list[float]]],
) -> int:
    """Store the embeddings of the (function text, vector) pairs whose function the item still
    has, and return how many. The caller commits.

    The write lock is held until the commit, so a save cannot delete a function between the
    check and the write.
    """
    states = await read_states(session, key, account_id, [item_id], model, lock=True)
    if not states:
        return 0
    [state] = states
    stored = 0
    for text, vector in embedded:
        if text in state.functions:
            state.vectors.set_function(text, vector)
            stored += 1
    state.vectors.fit_functions(state.functions)
    await write_vectors(session, key, account_id, state, model)
    return stored


async def embed_item_functions(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    key: Key,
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
    states = await read_states(session, key, account_id, [item_id], embeddings.model, lock=False)
    texts = [
        text for state in states for text in state.functions if text not in state.vectors.functions
    ]
    await session.commit()
    if not texts:
        return 0
    vectors = await with_usage(embeddings.embed(texts, input_type="document"), record)
    stored = await store_function_embeddings(
        session,
        key,
        account_id,
        item_id,
        embeddings.model,
        list(zip(texts, vectors, strict=True)),
    )
    await session.commit()
    return stored


async def embed_account_functions(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    key: Key,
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
        embedded += await embed_item_functions(
            session, embeddings, key, account_id, item_id, record
        )
    return embedded


async def embed_functions(
    embeddings: OpenRouterEmbeddings,
    open_session: SessionFactory,
    key: Key,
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
            await embed_item_functions(session, embeddings, key, account_id, item_id, record)
    except ApiError as error:
        fields["embedding_error"] = error.code
    except Exception as error:
        # Only the type, because a database error's message can hold an account ID.
        fields["embedding_store_error"] = type(error).__name__
    if fields:
        logger.warning("function embedding %s", json.dumps(fields))
