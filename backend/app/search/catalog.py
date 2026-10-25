"""The catalog search: the account's items nearest to a query's embedding."""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Key
from app.search.vectors import AccountVectors, distance_key, read_item_embeddings

MAX_RESULTS = 10


async def search_catalog(
    session: AsyncSession, key: Key, account_id: uuid.UUID, embedding: list[float], model: str
) -> list[uuid.UUID]:
    """The account's items nearest to `embedding`, a query's of `model`, by cosine distance: at
    most MAX_RESULTS, best first, with ties broken by name.

    An item without an embedding is missed until the backfill embeds it. There is no full-text
    channel: the search eval found that it changed no score, as docs/architecture.md records
    under "Catalog search".
    """
    return rank_catalog(await read_item_embeddings(session, key, account_id, model), embedding)


def rank_catalog(vectors: AccountVectors, embedding: Sequence[float]) -> list[uuid.UUID]:
    """The search of `search_catalog()` over vectors already opened. The vectors eval reads it."""
    distances = vectors.embedding_distances(embedding)
    rows = sorted(
        range(len(vectors.item_ids)),
        key=lambda row: (distance_key(distances[row]), vectors.names[row], vectors.item_ids[row]),
    )
    return [vectors.item_ids[row] for row in rows[:MAX_RESULTS]]
