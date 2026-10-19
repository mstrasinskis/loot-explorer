"""The synthetic collection of the decluttering checks: the seed's items and the notes about the
person, as decluttering reads them, and the answer key, the planted groups and the traps, which the proposed
groups are compared with."""

import json
import uuid
from collections.abc import Sequence, Set
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from app import seed
from app.catalog.schemas import ItemInput
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.schemas import DeclutteringGroup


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
    """A planted group, items that the discovery should group, or a trap, items that look like
    excess and are not."""

    id: str
    title: str
    item_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class AnswerKey:
    groups: list[Planted]
    traps: list[Planted]


def _planted(entry: dict[str, Any]) -> Planted:
    return Planted(
        entry["id"], entry["title"], tuple(uuid.UUID(item_id) for item_id in entry["item_ids"])
    )


def load_answer_key(path: Path, known: Set[uuid.UUID]) -> AnswerKey:
    """Read answer_key.json, whose items must be in `known`, the collection's IDs.

    Raises OSError, or ValueError on a repeated ID, an item that the collection lacks, an item
    in two entries, or a group with fewer than two items. A trap may be one item.
    """
    document = json.loads(path.read_text(encoding="utf-8"))
    groups = [_planted(entry) for entry in document["groups"]]
    traps = [_planted(entry) for entry in document["traps"]]
    ids: set[str] = set()
    items: set[uuid.UUID] = set()
    for entry in [*groups, *traps]:
        if entry.id in ids:
            raise ValueError(f"{path.name}: the ID {entry.id} is repeated.")
        ids.add(entry.id)
        for item_id in entry.item_ids:
            if item_id not in known:
                raise ValueError(f"{path.name}: {entry.id} names {item_id}, which the seed lacks.")
            if item_id in items:
                raise ValueError(f"{path.name}: {item_id} is in two entries.")
            items.add(item_id)
    for group in groups:
        if len(group.item_ids) < 2:
            raise ValueError(f"{path.name}: the group {group.id} has fewer than two items.")
    return AnswerKey(groups, traps)


Found = Literal["full", "partial", "none"]


@dataclass(frozen=True)
class GroupMatch:
    """How the proposed groups hold a planted group: `full` when one of them holds all its
    items, `partial` when one holds at least two of them, `none` otherwise."""

    planted: Planted
    found: Found
    # The number, from 1, of the proposed group that holds the most of the planted items
    proposed_index: int | None


@dataclass(frozen=True)
class TrapMatch:
    trap: Planted
    # The numbers, from 1, of the proposed groups that hold any of the trap's items
    proposed_indexes: list[int]


@dataclass(frozen=True)
class Comparison:
    groups: list[GroupMatch]
    traps: list[TrapMatch]

    @property
    def found(self) -> int:
        """The planted groups that the proposals include, in full or in part."""
        return sum(match.found != "none" for match in self.groups)


def compare(groups: Sequence[DeclutteringGroup], key: AnswerKey) -> Comparison:
    """The proposed groups against the answer key."""
    matches: list[GroupMatch] = []
    for planted in key.groups:
        wanted = set(planted.item_ids)
        best, best_overlap = None, 0
        for index, group in enumerate(groups, 1):
            overlap = len(wanted & set(group.item_ids))
            if overlap > best_overlap:
                best, best_overlap = index, overlap
        found: Found = "none"
        if best_overlap == len(wanted):
            found = "full"
        elif best_overlap >= 2:
            found = "partial"
        matches.append(GroupMatch(planted, found, best if found != "none" else None))
    traps = [
        TrapMatch(
            trap,
            [
                index
                for index, group in enumerate(groups, 1)
                if set(trap.item_ids) & set(group.item_ids)
            ],
        )
        for trap in key.traps
    ]
    return Comparison(matches, traps)
