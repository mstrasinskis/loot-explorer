"""The catalog search: the account's items nearest to a query's embedding."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Item, ItemEmbedding

MAX_RESULTS = 10


async def search_catalog(
    session: AsyncSession, account_id: uuid.UUID, embedding: list[float]
) -> list[uuid.UUID]:
    """The account's items nearest to `embedding`, a query's, by cosine distance: at most
    MAX_RESULTS, best first, with ties broken by name.

    An item without an embedding entry is missed until the backfill embeds it. There is no
    full-text channel: the search eval found that it changed no score, as docs/architecture.md
    records under "Catalog search".
    """
    nearest = await session.scalars(
        select(Item.id)
        .join(ItemEmbedding)
        .where(Item.account_id == account_id)
        .order_by(ItemEmbedding.embedding.cosine_distance(embedding), Item.name, Item.id)
        .limit(MAX_RESULTS)
    )
    return list(nearest)
