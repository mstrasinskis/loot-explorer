"""The duplicate check of the capture review: the stored items that an unsaved one may be."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.embeddings import OpenRouterEmbeddings
from app.models import ItemEmbedding
from app.schemas import Usage
from app.search.schemas import UnsavedItem
from app.search.template import render

MAX_CANDIDATES = 3
# The cosine similarity from which the check reports a stored item. The search eval calibrated it
# for EMBEDDING_MODEL on template version 1, and versions 2 and 3 kept it (docs/backlog.md). A
# test compares the version below with TEMPLATE_VERSION, so the next template change fails it until
# the eval calibrates the threshold again.
DUPLICATE_THRESHOLD = 0.85
THRESHOLD_TEMPLATE_VERSION = 3


async def find_duplicates(
    session: AsyncSession,
    account_id: uuid.UUID,
    items: Sequence[UnsavedItem],
    embeddings: OpenRouterEmbeddings,
) -> tuple[list[list[uuid.UUID]], Usage | None]:
    """The candidates of each item, in the items' order, with what the embedding request billed.

    The items are embedded in one request, as documents like the stored items, because both
    sides are items. An item's candidates are up to MAX_CANDIDATES of the account's
    items, best first, whose cosine similarity reaches DUPLICATE_THRESHOLD. An item without an
    embedding yet is never one.

    Raises ApiError.
    """
    vectors, usage = await embeddings.embed(
        [render(item, item.notes) for item in items], input_type="document"
    )
    threshold = DUPLICATE_THRESHOLD
    candidates = []
    for vector in vectors:
        found = await find_candidates(session, account_id, vector, threshold)
        candidates.append([item_id for item_id, _ in found])
    return candidates, usage


async def find_candidates(
    session: AsyncSession, account_id: uuid.UUID, vector: list[float], threshold: float
) -> list[tuple[uuid.UUID, float]]:
    """Up to MAX_CANDIDATES of the account's items whose cosine similarity to `vector` reaches
    `threshold`, best first, each with its similarity. The eval reads the similarities.

    The query filters and orders by the cosine distance itself, and the similarity is computed
    from it here, because `ORDER BY embedding <=> query` is the only form that a pgvector index
    serves, should one ever be added. There is none today.
    """
    distance = ItemEmbedding.embedding.cosine_distance(vector)
    rows = await session.execute(
        select(ItemEmbedding.item_id, distance)
        .where(ItemEmbedding.account_id == account_id, distance <= 1 - threshold)
        .order_by(distance, ItemEmbedding.item_id)
        .limit(MAX_CANDIDATES)
    )
    return [(item_id, 1 - value) for item_id, value in rows]
