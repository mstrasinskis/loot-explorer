"""The replacements of an item: the account's other items that can do some of what it does,
found by the vectors of the functions (ADR-0022).

A function of the item matches a function of another item when their cosine similarity reaches
the threshold, FUNCTION_MATCH_THRESHOLD in the settings. Similarity finds possible
replacements; whether one really covers the function is the assessment's to judge, so every
replacement carries the matches that found it.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ItemFunction

# The nearest functions of other items that one function of the item keeps, and the replacements
# that the item keeps, those that cover the most of its functions first.
MAX_MATCHES_PER_FUNCTION = 5
MAX_REPLACEMENTS = 8


@dataclass(frozen=True)
class FunctionMatch:
    """A function of the item and the function of another item that lies near it."""

    function: str
    replacement_function: str
    similarity: float


@dataclass
class Replacement:
    """Another item that can do some of what the item does, with the matches that found it, the
    nearest first, one per function of the item."""

    item_id: uuid.UUID
    matches: list[FunctionMatch] = field(default_factory=list)

    @property
    def covered(self) -> list[str]:
        """The item's functions that the replacement matches, nearest first."""
        return [match.function for match in self.matches]

    @property
    def similarity(self) -> float:
        return self.matches[0].similarity


@dataclass
class Replacements:
    """What the search found for an item: the functions it searched, the functions without a
    current vector, which it could not search, and the replacements, those that cover the most
    of the searched functions first, the nearest first among equals."""

    searched: list[str]
    unsearchable: list[str]
    items: list[Replacement]

    @property
    def uncovered(self) -> list[str]:
        """The searched functions that no replacement matches."""
        covered = {match.function for replacement in self.items for match in replacement.matches}
        return [function for function in self.searched if function not in covered]


async def find_replacements(
    session: AsyncSession,
    account_id: uuid.UUID,
    item_id: uuid.UUID,
    *,
    model: str,
    threshold: float,
    excluded: Collection[uuid.UUID] = (),
) -> Replacements:
    """The replacements of the item: for each of its functions with a vector of `model`, the
    nearest functions of the account's other items with such a vector, up to
    MAX_MATCHES_PER_FUNCTION whose cosine similarity reaches `threshold`, grouped by item, with
    the best match per function and item, and the items in `excluded`, such as those in a trial,
    left out. Up to MAX_REPLACEMENTS items.

    The query filters and orders by the cosine distance itself, as the duplicate check does, and
    the similarity is computed from it here.
    """
    own = await session.scalars(
        select(ItemFunction)
        .where(ItemFunction.account_id == account_id, ItemFunction.item_id == item_id)
        .order_by(ItemFunction.position)
    )
    searched: list[str] = []
    unsearchable: list[str] = []
    by_item: dict[uuid.UUID, dict[str, FunctionMatch]] = {}
    for function in own:
        if function.embedding is None or function.embedding_model != model:
            unsearchable.append(function.text)
            continue
        searched.append(function.text)
        distance = ItemFunction.embedding.cosine_distance(function.embedding)
        rows = await session.execute(
            select(ItemFunction.item_id, ItemFunction.text, distance)
            .where(
                ItemFunction.account_id == account_id,
                ItemFunction.item_id != item_id,
                ItemFunction.item_id.not_in(list(excluded)),
                ItemFunction.embedding_model == model,
                distance <= 1 - threshold,
            )
            .order_by(distance, ItemFunction.item_id, ItemFunction.position)
            .limit(MAX_MATCHES_PER_FUNCTION)
        )
        for other_id, text, value in rows:
            matches = by_item.setdefault(other_id, {})
            # The nearest function of the item comes first, so the first match per function stays.
            matches.setdefault(function.text, FunctionMatch(function.text, text, 1 - value))
    replacements = [
        Replacement(other_id, sorted(matches.values(), key=lambda match: -match.similarity))
        for other_id, matches in by_item.items()
    ]
    replacements.sort(
        key=lambda replacement: (
            -len(replacement.matches),
            -replacement.similarity,
            replacement.item_id,
        )
    )
    return Replacements(searched, unsearchable, replacements[:MAX_REPLACEMENTS])
