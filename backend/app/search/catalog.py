"""The catalog search: the account's items ranked by full text and by vector, fused."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Item, ItemEmbedding

# The Stage 4 eval kept these, as section 4.9 of its plan records.
RRF_K = 60
FULL_TEXT_DEPTH = 20
VECTOR_DEPTH = 20
MAX_RESULTS = 10


async def search_catalog(
    session: AsyncSession,
    account_id: uuid.UUID,
    query: str,
    embedding: list[float] | None,
    *,
    full_text: bool = True,
) -> list[uuid.UUID]:
    """The account's items that match `query`, best first, at most MAX_RESULTS.

    The full-text channel finds the items that have every word of the query, and the vector
    channel ranks the items by their distance to `embedding`, the query's. Without an embedding,
    the full text ranks alone. Reciprocal Rank Fusion orders the items from both rankings, and
    ties break by name.

    `full_text=False` leaves out the full-text channel, for the eval's vector-only configuration.
    """
    of_account = Item.account_id == account_id
    rankings = []
    if full_text:
        # An item needs every word. The Stage 4 eval chose that over any of the words, as section
        # 4.9 of its plan records.
        tsquery = func.plainto_tsquery("english", query)
        matching = await session.execute(
            select(Item.id, Item.name)
            .where(of_account, Item.search_tsv.bool_op("@@")(tsquery))
            .order_by(func.ts_rank_cd(Item.search_tsv, tsquery).desc(), Item.name, Item.id)
            .limit(FULL_TEXT_DEPTH)
        )
        rankings.append(matching.all())
    if embedding is not None:
        nearest = await session.execute(
            select(Item.id, Item.name)
            .join(ItemEmbedding)
            .where(of_account)
            .order_by(ItemEmbedding.embedding.cosine_distance(embedding), Item.name, Item.id)
            .limit(VECTOR_DEPTH)
        )
        rankings.append(nearest.all())

    scores: dict[uuid.UUID, float] = {}
    names: dict[uuid.UUID, str] = {}
    for ranking in rankings:
        for rank, (item_id, name) in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1 / (RRF_K + rank)
            names[item_id] = name
    fused = sorted(
        scores,
        key=lambda item_id: (-scores[item_id], names[item_id].casefold(), names[item_id], item_id),
    )
    return fused[:MAX_RESULTS]
