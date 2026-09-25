"""The catalog search: filters, then the items ranked by name, full text and vector."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, Float, Select, Text, cast, func, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Item, ItemEmbedding
from app.search.query import CatalogQuery

# The Stage 4 eval kept these, as section 4.9 of its plan records.
NAME_THRESHOLD = 0.5
RRF_K = 60
FULL_TEXT_DEPTH = 20
VECTOR_DEPTH = 20
MAX_RESULTS = 10


@dataclass(frozen=True)
class CatalogResult:
    item_ids: list[uuid.UUID]
    # A container or similarTo that resolved to nothing is None in it, with its words in the
    # text.
    query: CatalogQuery


def _name_score(names: Sequence[str], target: Any = Item.name) -> ColumnElement[float]:
    """How well the best of `names` matches `target`, the item name by default, from 0 to 1."""
    return func.greatest(*(func.word_similarity(name, target) for name in names), type_=Float)


def _best_match(statement: Select[Any], name: str) -> Select[Any]:
    """`statement`, narrowed to the item whose color and name match `name` best, if any does.

    The color tells items of one kind apart, as in "my white USB-C cable".
    """
    score = _name_score([name], func.concat_ws(" ", Item.color, Item.name))
    return (
        statement.where(score >= NAME_THRESHOLD).order_by(score.desc(), Item.name, Item.id).limit(1)
    )


async def search_catalog(
    session: AsyncSession,
    account_id: uuid.UUID,
    query: CatalogQuery,
    embedding: list[float] | None,
    *,
    full_text: bool = True,
) -> CatalogResult:
    """The account's items that match `query`, best first, and the query that was applied.

    `embedding` is the query's, for the vector channel, which it skips without one. Items whose
    name matches come first, and Reciprocal Rank Fusion orders the rest from the full-text and
    vector rankings. A query with names alone returns only their matches, when there are any. A
    query with filters only lists every item that passes them, by name.

    `full_text=False` leaves out the full-text channel, for the eval's vector-only configuration.
    """
    of_account = Item.account_id == account_id
    filters: list[ColumnElement[bool]] = [of_account]
    if query.categories:
        filters.append(Item.category.in_(query.categories))
    if query.colors:
        filters.append(func.lower(Item.color).in_(query.colors))
    applied: dict[str, object] = {}
    # The names that resolve to no item. Their words join the full-text query.
    unresolved: list[str] = []
    if query.container is not None:
        container_id = await session.scalar(
            _best_match(select(Item.id).where(of_account, Item.is_container), query.container)
        )
        if container_id is None:
            unresolved.append(query.container)
            applied["container"] = None
        else:
            filters.append(Item.stored_in == str(container_id))
    similar = False
    if query.similar_to is not None:
        result = await session.execute(
            _best_match(
                select(Item.id, ItemEmbedding.embedding).outerjoin(ItemEmbedding).where(of_account),
                query.similar_to,
            )
        )
        reference = result.first()
        if reference is None:
            unresolved.append(query.similar_to)
            applied["similar_to"] = None
        else:
            similar = True
            filters.append(Item.id != reference.id)
            if reference.embedding is not None:
                embedding = reference.embedding.tolist()
    text = query.text
    if unresolved:
        text = " ".join([text, *unresolved]).strip()
        applied["text"] = text
    applied_query = query.model_copy(update=applied)
    words = " ".join([*query.names, text])

    if not (words.strip() or similar):
        listed = await session.scalars(select(Item.id).where(*filters).order_by(Item.name, Item.id))
        return CatalogResult(list(listed), applied_query)

    name_matches: list[uuid.UUID] = []
    if query.names:
        score = _name_score(query.names)
        matched = await session.scalars(
            select(Item.id)
            .where(*filters, score >= NAME_THRESHOLD)
            .order_by(score.desc(), Item.name, Item.id)
            .limit(MAX_RESULTS)
        )
        name_matches = list(matched)
        # With nothing else to rank by, the other channels would only pad the name matches, and
        # the vector channel with items at any distance.
        if name_matches and not (text.strip() or similar):
            return CatalogResult(name_matches, applied_query)

    rankings = []
    if full_text and words.strip():
        # An item needs only some of the words.
        tsquery = cast(
            func.replace(cast(func.plainto_tsquery("english", words), Text), "&", "|"), TSQUERY
        )
        matching = await session.execute(
            select(Item.id, Item.name)
            .where(*filters, Item.search_tsv.bool_op("@@")(tsquery))
            .order_by(func.ts_rank_cd(Item.search_tsv, tsquery).desc(), Item.name, Item.id)
            .limit(FULL_TEXT_DEPTH)
        )
        rankings.append(matching.all())
    if embedding is not None:
        nearest = await session.execute(
            select(Item.id, Item.name)
            .join(ItemEmbedding)
            .where(*filters)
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
        (item_id for item_id in scores if item_id not in name_matches),
        key=lambda item_id: (-scores[item_id], names[item_id].casefold(), names[item_id], item_id),
    )
    return CatalogResult([*name_matches, *fused][:MAX_RESULTS], applied_query)
