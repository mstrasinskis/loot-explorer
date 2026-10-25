"""The duplicate check of the capture review: the stored items that an unsaved one may be."""

import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Key
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from app.search.schemas import UnsavedItem
from app.search.template import render
from app.search.vectors import AccountVectors, read_account_vectors

MAX_CANDIDATES = 3
# The cosine similarity from which the check reports a stored item. The search eval calibrated it
# for EMBEDDING_MODEL on template version 1, and versions 2 and 3 kept it (docs/backlog.md). A
# test compares the version below with TEMPLATE_VERSION, so the next template change fails it until
# the threshold is calibrated again.
DUPLICATE_THRESHOLD = 0.85
THRESHOLD_TEMPLATE_VERSION = 3


async def find_duplicates(
    session: AsyncSession,
    key: Key,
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
    stored = await read_account_vectors(session, key, account_id, embeddings.model)
    threshold = DUPLICATE_THRESHOLD
    candidates = [
        [item_id for item_id, _ in find_candidates(stored, vector, threshold)] for vector in vectors
    ]
    return candidates, usage


def find_candidates(
    stored: AccountVectors, vector: list[float], threshold: float
) -> list[tuple[uuid.UUID, float]]:
    """Up to MAX_CANDIDATES of the stored items whose cosine similarity to `vector` reaches
    `threshold`, best first, each with its similarity. The eval reads the similarities.

    The comparison is the cosine distance's, as pgvector's was: a distance up to 1 - `threshold`.
    """
    distances = stored.embedding_distances(vector)
    rows = [row for row, distance in enumerate(distances) if distance <= 1 - threshold]
    rows.sort(key=lambda row: (distances[row], stored.item_ids[row]))
    return [(stored.item_ids[row], 1 - float(distances[row])) for row in rows[:MAX_CANDIDATES]]
