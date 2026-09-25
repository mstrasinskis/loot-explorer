"""The duplicate check of the capture review: the stored items that an unsaved one may be."""

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.embeddings import OpenRouterEmbeddings
from app.llm.model_catalog import EMBEDDING_MODELS
from app.models import ItemEmbedding
from app.schemas import Usage
from app.search.template import TemplateFields, render

MAX_CANDIDATES = 3


async def find_duplicates(
    session: AsyncSession,
    account_id: uuid.UUID,
    items: Sequence[TemplateFields],
    embeddings: OpenRouterEmbeddings,
) -> tuple[list[list[uuid.UUID]], Usage | None]:
    """The candidates of each item, in the items' order, with what the embedding request billed.

    The items are embedded in one request, as documents like the stored items, because both
    sides are item descriptions. An item's candidates are up to MAX_CANDIDATES of the account's
    items, best first, whose cosine similarity reaches the model's duplicate threshold. An item
    without an embedding yet is never one.

    Raises ApiError.
    """
    vectors, usage = await embeddings.embed([render(item) for item in items], input_type="document")
    threshold = EMBEDDING_MODELS[embeddings.model].duplicate_threshold
    candidates = []
    for vector in vectors:
        found = await find_candidates(session, account_id, vector, threshold)
        candidates.append([item_id for item_id, _ in found])
    return candidates, usage


async def find_candidates(
    session: AsyncSession, account_id: uuid.UUID, vector: list[float], threshold: float
) -> list[tuple[uuid.UUID, float]]:
    """Up to MAX_CANDIDATES of the account's items whose cosine similarity to `vector` reaches
    `threshold`, best first, each with its similarity. The eval reads the similarities."""
    similarity = 1 - ItemEmbedding.embedding.cosine_distance(vector)
    rows = await session.execute(
        select(ItemEmbedding.item_id, similarity)
        .where(ItemEmbedding.account_id == account_id, similarity >= threshold)
        .order_by(similarity.desc(), ItemEmbedding.item_id)
        .limit(MAX_CANDIDATES)
    )
    return [(item_id, value) for item_id, value in rows]
