"""The synthetic collection of the decluttering checks: the seed's items and the notes about the
person, as decluttering reads them, and the answer key, the planted targets and the traps, which
a run's recommendation is compared with."""

import json
import uuid
from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import seed
from app.catalog.schemas import ItemInput
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.schemas import Assessment, Target, Verdict
from app.decluttering.shortlist import Candidate


@dataclass(frozen=True)
class Collection:
    items: list[CatalogItem]
    profile_notes: list[CatalogNote]

    @property
    def names(self) -> dict[uuid.UUID, str]:
        return {item.id: item.name for item in self.items}


def catalog_item(number: int, item_id: uuid.UUID, item: ItemInput) -> CatalogItem:
    """An item of the seed as decluttering reads it, with the number that `app.seed` gives it,
    its position in the seed."""
    return CatalogItem(
        id=item_id,
        number=number,
        name=item.name,
        category=item.category,
        colors=tuple(item.colors),
        stored_in=uuid.UUID(item.stored_in) if item.stored_in else None,
        is_container=item.is_container,
        days_between_uses=item.days_between_uses,
        purchase_price=item.purchase_price,
        annual_upkeep=item.annual_upkeep,
        notes=tuple(CatalogNote(note.text, note.related_item_id) for note in item.notes),
        functions=tuple(function.text for function in item.functions),
    )


def load_collection() -> Collection:
    """The seed's items and the notes about the person, checked as the API checks them.

    Raises OSError or pydantic's ValidationError.
    """
    items = [
        catalog_item(number, item_id, item)
        for number, (item_id, item) in enumerate(seed.read_seed_items(), 1)
    ]
    profile = seed.read_seed_profile()
    return Collection(
        items, [CatalogNote(note.text, note.related_item_id) for note in profile.notes]
    )


@dataclass(frozen=True)
class Planted:
    """An item planted to be let go of: the target, and the replacements, the items that cover
    what it does, as the owner's notes support."""

    id: str
    title: str
    target: uuid.UUID
    replacements: tuple[uuid.UUID, ...]

    @property
    def item_ids(self) -> tuple[uuid.UUID, ...]:
        return (self.target, *self.replacements)


@dataclass(frozen=True)
class Trap:
    """Items that look like excess and are not."""

    id: str
    title: str
    item_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class AnswerKey:
    planted: list[Planted]
    traps: list[Trap]

    @property
    def entries(self) -> list[Planted | Trap]:
        return [*self.planted, *self.traps]


def _ids(entry: dict[str, Any], field: str) -> tuple[uuid.UUID, ...]:
    return tuple(uuid.UUID(item_id) for item_id in entry[field])


def load_answer_key(path: Path, known: Set[uuid.UUID]) -> AnswerKey:
    """Read answer_key.json, whose items must be in `known`, the collection's IDs.

    Raises OSError, or ValueError on a repeated ID, an item that the collection lacks, an item
    in two entries, a planted entry without a replacement, or a trap without an item.
    """
    document = json.loads(path.read_text(encoding="utf-8"))
    planted = [
        Planted(
            entry["id"], entry["title"], uuid.UUID(entry["target"]), _ids(entry, "replacements")
        )
        for entry in document["planted"]
    ]
    traps = [
        Trap(entry["id"], entry["title"], _ids(entry, "item_ids")) for entry in document["traps"]
    ]
    ids: set[str] = set()
    items: set[uuid.UUID] = set()
    for entry in [*planted, *traps]:
        if entry.id in ids:
            raise ValueError(f"{path.name}: the ID {entry.id} is repeated.")
        ids.add(entry.id)
        for item_id in entry.item_ids:
            if item_id not in known:
                raise ValueError(f"{path.name}: {entry.id} names {item_id}, which the seed lacks.")
            if item_id in items:
                raise ValueError(f"{path.name}: {item_id} is in two entries.")
            items.add(item_id)
    for target in planted:
        if not target.replacements:
            raise ValueError(f"{path.name}: {target.id} has no replacement.")
    for trap in traps:
        if not trap.item_ids:
            raise ValueError(f"{path.name}: the trap {trap.id} has no item.")
    return AnswerKey(planted, traps)


@dataclass(frozen=True)
class PlantedMatch:
    """How a run treated a planted target: whether the search found it a candidate, which of
    its expected replacements it found and which it missed, the target's rank among the
    candidates, whether the shortlist took it, or took one of its replacements with the target
    among that one's replacements, the other way round, the verdict the assessment gave it, and
    whether the run chose it."""

    planted: Planted
    candidate: bool
    found: tuple[uuid.UUID, ...]
    missed: tuple[uuid.UUID, ...]
    rank: int | None
    listed: bool
    listed_reversed: uuid.UUID | None
    verdict: Verdict | None
    chosen: bool

    @property
    def is_found(self) -> bool:
        """A candidate whose expected replacements the search all found."""
        return self.candidate and not self.missed


@dataclass(frozen=True)
class TrapItem:
    item_id: uuid.UUID
    rank: int | None
    listed: bool
    verdict: Verdict | None


@dataclass(frozen=True)
class TrapMatch:
    """How a run treated a trap: each of its items, whether the run chose one of them, and
    whether one got the verdict `confident`, a recommendation without the question that would
    reveal the trap."""

    trap: Trap
    items: tuple[TrapItem, ...]
    chosen: bool
    confident: bool


@dataclass(frozen=True)
class Comparison:
    planted: list[PlantedMatch]
    traps: list[TrapMatch]

    @property
    def found(self) -> int:
        """The planted targets that the search found with every expected replacement."""
        return sum(match.is_found for match in self.planted)


def compare(
    candidates: Sequence[Candidate],
    listed: Sequence[Candidate],
    assessments: Mapping[uuid.UUID, Assessment],
    target: Target | None,
    key: AnswerKey,
) -> Comparison:
    """A run against the answer key: `candidates` in their rank order, `listed` the shortlist
    among them, `assessments` what the assessment judged of the listed items, and `target` the
    item the run chose."""
    ranks = {candidate.item.id: rank for rank, candidate in enumerate(candidates, 1)}
    by_id = {candidate.item.id: candidate for candidate in candidates}
    listed_by_id = {candidate.item.id: candidate for candidate in listed}
    chosen = None if target is None else target.item_id

    def verdict(item_id: uuid.UUID) -> Verdict | None:
        assessment = assessments.get(item_id)
        return None if assessment is None else assessment.verdict

    planted = []
    for entry in key.planted:
        candidate = by_id.get(entry.target)
        replacement_ids = set() if candidate is None else candidate.replacement_ids
        reversed_ = next(
            (
                item_id
                for item_id in entry.replacements
                if item_id in listed_by_id and entry.target in listed_by_id[item_id].replacement_ids
            ),
            None,
        )
        planted.append(
            PlantedMatch(
                entry,
                candidate is not None,
                tuple(item_id for item_id in entry.replacements if item_id in replacement_ids),
                tuple(item_id for item_id in entry.replacements if item_id not in replacement_ids),
                ranks.get(entry.target),
                entry.target in listed_by_id,
                reversed_,
                verdict(entry.target),
                chosen == entry.target,
            )
        )
    traps = []
    for trap in key.traps:
        items = tuple(
            TrapItem(item_id, ranks.get(item_id), item_id in listed_by_id, verdict(item_id))
            for item_id in trap.item_ids
        )
        traps.append(
            TrapMatch(
                trap,
                items,
                chosen in trap.item_ids,
                any(item.verdict == "confident" for item in items),
            )
        )
    return Comparison(planted, traps)
