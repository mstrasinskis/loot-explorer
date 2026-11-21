"""The pairs of an account's items that may replace each other, found by the vectors of their
functions (ADR-0022, ADR-0036).

A function of an item matches a function of another item when their cosine similarity reaches
the threshold, FUNCTION_MATCH_THRESHOLD in the settings. Similarity proposes a pair and proves
nothing: whether one of the two can stand in for the other is the judge's to say
(app/decluttering/judgment.py), so every pair carries the matches that found it.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass

import numpy as np

from app.search.vectors import AccountVectors

# The pairs of functions that a pair of items keeps as its reason, the nearest first
MAX_MATCHES_PER_PAIR = 3
# The rows of one product of the functions' vectors with all of them: a block keeps the memory
# of a large catalog's search bounded.
_BLOCK_ROWS = 512


@dataclass(frozen=True)
class PairMatch:
    """A function of the pair's first item and the function of its second that lies near it."""

    first_function: str
    second_function: str
    similarity: float


@dataclass(frozen=True)
class Pair:
    """Two items with functions that lie near each other, the first the one whose ID sorts
    first, with the matches that found them, the nearest first."""

    first: uuid.UUID
    second: uuid.UUID
    matches: tuple[PairMatch, ...]

    @property
    def similarity(self) -> float:
        return self.matches[0].similarity


def find_pairs(
    vectors: AccountVectors,
    *,
    threshold: float,
    items: Collection[uuid.UUID] | None = None,
    excluded: Collection[uuid.UUID] = (),
) -> list[Pair]:
    """The pairs of the account's items that may replace each other (ADR-0036): every two items
    with a function each whose cosine similarity in `vectors` reaches `threshold`, with up to
    MAX_MATCHES_PER_PAIR of such pairs of functions, the nearest first. With `items`, only the
    pairs that hold one of them; a pair with an item of `excluded` is left out.

    The pairs come the nearest first, and equals in the order of their IDs. Similarity proposes a
    pair and proves nothing: whether one of the two can stand in for the other is the judge's.
    """
    owners = vectors.function_item_ids
    wanted = None if items is None else set(items)
    left_out = set(excluded)
    found: dict[tuple[uuid.UUID, uuid.UUID], list[tuple[float, int, int]]] = {}
    for start in range(0, len(owners), _BLOCK_ROWS):
        block = vectors.functions[start : start + _BLOCK_ROWS] @ vectors.functions.T
        for row, column in np.argwhere(block >= threshold).tolist():
            row += start
            # Each pair of functions once, and never two of one item
            if row >= column or owners[row] == owners[column]:
                continue
            if owners[row] in left_out or owners[column] in left_out:
                continue
            if wanted is not None and owners[row] not in wanted and owners[column] not in wanted:
                continue
            similarity = float(min(block[row - start, column], 1.0))
            if owners[row] < owners[column]:
                key, match = (owners[row], owners[column]), (similarity, row, column)
            else:
                key, match = (owners[column], owners[row]), (similarity, column, row)
            found.setdefault(key, []).append(match)
    pairs = []
    for (first, second), matches in found.items():
        # The nearest first, and equals in the order of the functions in their items' lists
        matches.sort(
            key=lambda match: (
                -match[0],
                vectors.function_positions[match[1]],
                vectors.function_positions[match[2]],
            )
        )
        pairs.append(
            Pair(
                first,
                second,
                tuple(
                    PairMatch(
                        vectors.function_texts[row], vectors.function_texts[column], similarity
                    )
                    for similarity, row, column in matches[:MAX_MATCHES_PER_PAIR]
                ),
            )
        )
    pairs.sort(key=lambda pair: (-pair.similarity, pair.first, pair.second))
    return pairs
