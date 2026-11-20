"""The items' embeddings, kept current with the items' text, inside their sealed vectors
(app/search/vectors.py).

A save drops a stale embedding and embeds the item in a background task. The backfill and the seed
embed whole accounts. Every writer compares the embedded text with the item's text under the
database's write lock, so an item never holds an embedding of text that it no longer has.
"""

import json
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.commands import RequestCounts
from app.crypto import Key
from app.db import SessionFactory
from app.errors import ApiError, ErrorCode
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, OpenRouterEmbeddings
from app.schemas import Usage
from app.search.vectors import read_states, write_vectors
from app.usage.service import record_usage, with_usage

logger = logging.getLogger(__name__)


@dataclass
class EmbedCounts(RequestCounts):
    """What embedding accounts did, for the backfill's summary."""

    accounts: int = 0
    items: int = 0
    embedded: int = 0
    # Items that changed or went away during their request. Their next save or backfill embeds
    # them.
    changed: int = 0
    functions: int = 0


async def drop_stale_vectors(
    session: AsyncSession, key: Key, account_id: uuid.UUID, item_id: uuid.UUID, model: str
) -> str | None:
    """Drop the item's embedding unless it is current, and the embeddings of the functions it no
    longer has, and return the text to embed, or None for a current embedding.

    The write lock is held until the commit, so that a background task cannot write a vector
    between the comparison and the write. The caller has written the item's notes and functions,
    and commits.
    """
    [state] = await read_states(session, key, account_id, [item_id], model, lock=True)
    dropped = state.vectors.fit_embedding(state.text)
    dropped = state.vectors.fit_functions(state.functions) or dropped
    if dropped or state.other_model:
        await write_vectors(session, key, account_id, state, model)
    return None if state.vectors.is_current(state.text) else state.text


async def store_embeddings(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    model: str,
    embedded: Sequence[tuple[uuid.UUID, str, list[float]]],
) -> int:
    """Store the embeddings of the (item ID, text, vector) triples whose item still has the text,
    and return how many. The caller commits.

    The write lock is held until the commit, so a save cannot change an item between the
    comparison and the write.
    """
    states = await read_states(
        session, key, account_id, [item_id for item_id, _, _ in embedded], model, lock=True
    )
    by_id = {state.id: state for state in states}
    stored = 0
    for item_id, text, vector in embedded:
        state = by_id.get(item_id)
        if state is not None and state.text == text:
            state.vectors.set_embedding(vector, text)
            state.vectors.fit_functions(state.functions)
            await write_vectors(session, key, account_id, state, model)
            stored += 1
    return stored


async def embed_item(
    embeddings: OpenRouterEmbeddings,
    open_session: SessionFactory,
    key: Key,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    text: str,
) -> None:
    """A save's background task: embed the item's text, store the embedding and record the usage.

    A failure only logs its error code, and the backfill adds the embedding later. The request's
    log line is written by then, so this one is separate.
    """
    error_code: ErrorCode | None = None
    try:
        vectors, usage = await embeddings.embed([text], input_type="document")
    except ApiError as error:
        vectors, usage, error_code = [], error.usage, error.code
    fields = {} if error_code is None else {"embedding_error": error_code}
    if vectors or usage is not None:
        try:
            async with open_session() as session:
                if vectors:
                    await store_embeddings(
                        session, key, account_id, embeddings.model, [(item_id, text, vectors[0])]
                    )
                if usage is not None:
                    await record_usage(session, account_id, "embedding", usage, error_code)
                await session.commit()
        except Exception as error:
            # Only the type, because a database error's message can hold an account ID.
            fields["embedding_store_error"] = type(error).__name__
    if fields:
        logger.warning("item embedding %s", json.dumps(fields))


async def embed_account(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    key: Key,
    account_id: uuid.UUID,
    counts: EmbedCounts,
    *,
    everything: bool = False,
) -> None:
    """Embed the account's items whose embedding is missing or stale, or all of them, and record
    the usage of each request. It adds to `counts`, and commits after each request.

    A failed request raises its ApiError, after recording what it billed. The embeddings of the
    earlier requests stay.
    """
    states = await read_states(session, key, account_id, None, embeddings.model, lock=False)
    pending: list[tuple[uuid.UUID, str]] = []
    for state in states:
        counts.items += 1
        if everything or not state.vectors.is_current(state.text):
            pending.append((state.id, state.text))
    counts.accounts += 1
    # No transaction stays open during the requests.
    await session.commit()

    async def record(usage: Usage, error_code: ErrorCode | None) -> None:
        counts.add_usage(usage)
        await record_usage(session, account_id, "embedding", usage, error_code)

    for start in range(0, len(pending), MAX_TEXTS_PER_REQUEST):
        batch = pending[start : start + MAX_TEXTS_PER_REQUEST]
        counts.requests += 1
        vectors = await with_usage(
            embeddings.embed([text for _, text in batch], input_type="document"), record
        )
        embedded = [
            (item_id, text, vector) for (item_id, text), vector in zip(batch, vectors, strict=True)
        ]
        stored = await store_embeddings(session, key, account_id, embeddings.model, embedded)
        await session.commit()
        counts.embedded += stored
        counts.changed += len(batch) - stored
