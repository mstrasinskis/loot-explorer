"""What the decluttering model calls read of the catalog: an item as the discovery and the session
prompt list it, the notes about the person, and the active trials, rendered as text."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from app.catalog.fields import USAGE_FREQUENCIES


@dataclass(frozen=True)
class CatalogNote:
    """A note's text, and the item it links to, if any."""

    text: str
    related_item_id: uuid.UUID | None = None


@dataclass(frozen=True)
class CatalogItem:
    """An item as decluttering reads it: the fields that the prompts render. The session
    prompt names the item by the handle of its number (docs/adr/0019-item-handles.md)."""

    id: uuid.UUID
    number: int
    name: str
    category: str
    colors: tuple[str, ...]
    stored_in: uuid.UUID | None
    is_container: bool
    days_between_uses: float
    purchase_price: float
    annual_upkeep: float
    notes: tuple[CatalogNote, ...]
    # What the item can do, a short phrase each (docs/adr/0022-item-functions.md)
    functions: tuple[str, ...] = ()
    # `loved`, `in_question` or none: what the person marked it as
    # (docs/adr/0036-decluttering-in-the-chat.md)
    mark: str | None = None


@dataclass(frozen=True)
class ActiveTrial:
    """A trial that is running: the person lives without the item until `ends_on`."""

    item_id: uuid.UUID
    ends_on: date
    substitutes: str


def frequency_phrase(days_between_uses: float) -> str:
    """How often the item is used, in words: `used weekly`, or `never used`."""
    label = USAGE_FREQUENCIES.get(days_between_uses)
    if label is None:
        return "use unknown"
    return "never used" if days_between_uses == 0 else f"used {label.lower()}"


def note_line(
    note: CatalogNote, names: Mapping[uuid.UUID, str], labels: Mapping[uuid.UUID, str]
) -> str:
    """A note's text, and for a link note the linked item's label and name, such as `(about
    item 7, Navy hard-shell suitcase)`, when the catalog still holds that item."""
    if note.related_item_id is None or note.related_item_id not in names:
        return note.text
    item_id = note.related_item_id
    return f"{note.text} (about {labels[item_id]}, {names[item_id]})"


def item_summary(item: CatalogItem, names: Mapping[uuid.UUID, str], *, with_cost: bool) -> str:
    """What stands in the parentheses after an item's name: its category, colors, whether it is
    a container, its container, how often it is used, and with `with_cost` its price and
    upkeep."""
    parts = [item.category, ", ".join(item.colors)]
    if item.is_container:
        parts.append("a container")
    if item.stored_in is not None and item.stored_in in names:
        parts.append(f"in the {names[item.stored_in]}")
    parts.append(frequency_phrase(item.days_between_uses))
    if with_cost:
        parts.append(f"bought for ${item.purchase_price:g}, upkeep ${item.annual_upkeep:g} a year")
    return "; ".join(parts)


def render_functions(item: CatalogItem, indent: str) -> list[str]:
    """The item's functions on one line under its own, `Functions: a; b`, or nothing without
    them."""
    return [f"{indent}Functions: {'; '.join(item.functions)}"] if item.functions else []


def render_person(
    notes: Sequence[CatalogNote], names: Mapping[uuid.UUID, str], labels: Mapping[uuid.UUID, str]
) -> list[str]:
    """The notes about the person, one bullet each, or a line that says there are none."""
    if not notes:
        return ["Nothing is known about the person."]
    return [f"- {note_line(note, names, labels)}" for note in notes]


def render_trials(
    trials: Sequence[ActiveTrial], names: Mapping[uuid.UUID, str], labels: Mapping[uuid.UUID, str]
) -> list[str]:
    """The active trials, one bullet each, for the items the catalog still holds, or `None.`"""
    lines = [
        f"- {labels[trial.item_id]}, {names[trial.item_id]}, until {trial.ends_on.isoformat()}; "
        f"substitutes: {trial.substitutes or 'none named'}"
        for trial in trials
        if trial.item_id in names
    ]
    return lines or ["None."]
