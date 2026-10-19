"""The shortlist of decluttering: the items that the account's other items could replace, picked
by rules that need no model call, so that the assessment judges a few items in one call and a
session takes one of them, the target.

An item is a candidate when it has functions with a current vector and a replacement, another
item with a function near one of its own (app/search/replacements.py). The rules rank the
candidates, and the shortlist takes the first MAX_SHORTLIST of them, no two of which could
replace each other:

1. The share of the item's searched functions that some replacement covers, the fullest first:
   an item whose every function another item can do is the clearest case.
2. How rarely the item is used, the rarest first, and an item that is never used before all:
   what the person does not use is the first to question.
3. The fewest replacements that cover all the covered functions together: one replacement is a
   simpler story than three.
4. The item's number, for a stable order.

An item in a trial is neither a candidate nor a replacement: the trial is the judgment. An item
that a session settled is no candidate, as the sessions decide, but replaces others still. An
item without functions, or whose functions have no vector yet, is no candidate either: nothing
is known of what it does, and a vector comes with the next embedding.
"""

import math
import uuid
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations

from sqlalchemy.ext.asyncio import AsyncSession

from app.decluttering.rendering import CatalogItem
from app.search.replacements import Replacements, find_replacements

# The candidates that the assessment judges in one call
MAX_SHORTLIST = 5


@dataclass(frozen=True)
class Candidate:
    """An item that other items could replace, with its replacements."""

    item: CatalogItem
    replacements: Replacements

    @property
    def coverage(self) -> float:
        """The share of the searched functions that some replacement covers."""
        searched = self.replacements.searched
        if not searched:
            return 0
        return 1 - len(self.replacements.uncovered) / len(searched)

    @property
    def replacers(self) -> int:
        """The fewest replacements that together cover every covered function."""
        return replacers_needed(self.replacements)

    @property
    def replacement_ids(self) -> set[uuid.UUID]:
        return {replacement.item_id for replacement in self.replacements.items}


def rarity(days_between_uses: float) -> float:
    """How rarely an item is used: the days between its uses, with never, zero in the catalog,
    rarer than any."""
    return math.inf if days_between_uses == 0 else days_between_uses


def replacers_needed(replacements: Replacements) -> int:
    """The fewest of the replacements that together cover every function any of them covers,
    found by trying the sets from the smallest, which the caps of the search keep few."""
    covered = {match.function for item in replacements.items for match in item.matches}
    for size in range(1, len(replacements.items) + 1):
        for chosen in combinations(replacements.items, size):
            if covered <= {function for item in chosen for function in item.covered}:
                return size
    return 0


async def read_candidates(
    session: AsyncSession,
    account_id: uuid.UUID,
    items: Sequence[CatalogItem],
    *,
    model: str,
    threshold: float,
    in_trials: Collection[uuid.UUID],
    settled: Collection[uuid.UUID],
) -> list[Candidate]:
    """The candidates among `items`, the catalog: every item that is in no trial, not settled, and
    has a replacement outside the trials by the vectors of `model` at `threshold`, with its
    replacements. One search per item with functions."""
    candidates = []
    for item in items:
        if not item.functions or item.id in in_trials or item.id in settled:
            continue
        replacements = await find_replacements(
            session, account_id, item.id, model=model, threshold=threshold, excluded=in_trials
        )
        if replacements.searched and replacements.items:
            candidates.append(Candidate(item, replacements))
    return candidates


def ranked(candidates: Iterable[Candidate]) -> list[Candidate]:
    """The candidates in the order of the rules: by coverage, rarity of use, replacers and
    number."""
    return sorted(
        candidates,
        key=lambda candidate: (
            -candidate.coverage,
            -rarity(candidate.item.days_between_uses),
            candidate.replacers,
            candidate.item.number,
        ),
    )


def shortlist(candidates: Iterable[Candidate], size: int = MAX_SHORTLIST) -> list[Candidate]:
    """The first `size` candidates by the rules. A candidate that a listed one could replace, or
    that could replace a listed one, waits for a later run: of two items that could replace each
    other, the list takes the one that ranks first."""
    listed: list[Candidate] = []
    listed_ids: set[uuid.UUID] = set()
    # The listed items and their replacements
    related: set[uuid.UUID] = set()
    for candidate in ranked(candidates):
        if len(listed) == size:
            break
        if candidate.item.id in related or candidate.replacement_ids & listed_ids:
            continue
        listed.append(candidate)
        listed_ids.add(candidate.item.id)
        related |= {candidate.item.id, *candidate.replacement_ids}
    return listed
