"""The replacements of an item: the account's other items that can do some of what it does,
found by the vectors of the functions (ADR-0022).

A function of the item matches a function of another item when their cosine similarity reaches
the threshold, FUNCTION_MATCH_THRESHOLD in the settings. Similarity finds possible
replacements; whether one really covers the function is the assessment's to judge, so every
replacement carries the matches that found it.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

import numpy as np

from app.search.vectors import AccountVectors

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


def find_replacements(
    vectors: AccountVectors,
    item_id: uuid.UUID,
    functions: Sequence[str],
    *,
    threshold: float,
    excluded: Collection[uuid.UUID] = (),
) -> Replacements:
    """The replacements of the item, whose functions are `functions`: for each of them with a
    vector in `vectors`, the nearest functions of the account's other items, up to
    MAX_MATCHES_PER_FUNCTION whose cosine similarity reaches `threshold`, grouped by item, with
    the best match per function and item, and the items in `excluded`, such as those in a trial,
    left out. Up to MAX_REPLACEMENTS items.

    One product of the item's vectors with every other function's gives all the similarities.
    The comparison is the cosine distance's, as pgvector's was, and the ties go to the item's ID,
    then to the function's place in its item's list.
    """
    rows = vectors.function_rows.get(item_id, {})
    searched = [text for text in functions if text in rows]
    unsearchable = [text for text in functions if text not in rows]
    by_item: dict[uuid.UUID, dict[str, FunctionMatch]] = {}
    if searched:
        others = np.array(
            [owner != item_id and owner not in excluded for owner in vectors.function_item_ids]
        )
        similarities = np.clip(
            vectors.functions[[rows[text] for text in searched]] @ vectors.functions.T, -1, 1
        )
        for text, row in zip(searched, similarities, strict=True):
            distances = 1 - row
            near = np.flatnonzero(others & (distances <= 1 - threshold)).tolist()
            near.sort(
                key=lambda column: (
                    distances[column],
                    vectors.function_item_ids[column],
                    vectors.function_positions[column],
                )
            )
            for column in near[:MAX_MATCHES_PER_FUNCTION]:
                matches = by_item.setdefault(vectors.function_item_ids[column], {})
                # The nearest function of the item comes first, so the first match per function
                # stays.
                matches.setdefault(
                    text,
                    FunctionMatch(
                        text, vectors.function_texts[column], 1 - float(distances[column])
                    ),
                )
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
