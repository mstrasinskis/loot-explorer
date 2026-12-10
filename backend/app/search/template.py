"""The text that an item's embedding is made from, for catalog search and the duplicate check."""

import hashlib
from collections.abc import Sequence
from typing import Protocol

from app.catalog.fields import CATEGORY_LABELS, Category

# Raise it with every change to the text, a category label's included. An entry of another
# version is stale, and the backfill replaces it.
TEMPLATE_VERSION = 3


class TemplateFields(Protocol):
    """What the template reads besides the notes: a saved item, its payload's fields, or an item
    that is not saved yet."""

    @property
    def name(self) -> str: ...
    @property
    def category(self) -> Category: ...
    @property
    def colors(self) -> Sequence[str]: ...


def _one_line(value: str) -> str:
    return " ".join(value.split())


def render(item: TemplateFields, notes: Sequence[str]) -> str:
    """One line per field, then one per note, without the empty ones. The category is its label,
    because a model knows "Bags & Luggage" better than `bags`. A link note renders as its text:
    the other item's name is not in it, so a rename there never makes this text stale."""
    lines = [
        ("Name", _one_line(item.name)),
        ("Category", CATEGORY_LABELS[item.category]),
        ("Color", ", ".join(item.colors)),
        *(("Note", _one_line(note)) for note in notes),
    ]
    return "\n".join(f"{label}: {value}" for label, value in lines if value)


def text_hash(text: str) -> bytes:
    """The SHA-256 digest that an entry keeps of its text."""
    return hashlib.sha256(text.encode()).digest()
