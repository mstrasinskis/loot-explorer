"""The text that an item's embedding is made from, for catalog search and the duplicate check."""

import hashlib
from collections.abc import Sequence
from typing import Protocol

from app.catalog.fields import CATEGORY_LABELS

# Raise it with every change to the text, a category label's included. An entry of another
# version is stale, and the backfill replaces it.
TEMPLATE_VERSION = 2


class TemplateFields(Protocol):
    """What the template reads: a saved item, a row of its columns, or a recognized item."""

    @property
    def name(self) -> str: ...
    @property
    def category(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def tags(self) -> Sequence[str]: ...
    @property
    def colors(self) -> Sequence[str]: ...
    @property
    def material(self) -> str: ...


def _one_line(value: str) -> str:
    return " ".join(value.split())


def render(item: TemplateFields) -> str:
    """One line per field, without the empty ones. The category is its label, because a model
    knows "Bags & Luggage" better than `bags`."""
    lines = [
        ("Name", _one_line(item.name)),
        ("Category", CATEGORY_LABELS[item.category]),
        ("Description", _one_line(item.description)),
        ("Tags", ", ".join(tag for tag in map(_one_line, item.tags) if tag)),
        ("Color", ", ".join(item.colors)),
        ("Material", item.material),
    ]
    return "\n".join(f"{label}: {value}" for label, value in lines if value)


def text_hash(text: str) -> bytes:
    """The SHA-256 digest that an entry keeps of its text."""
    return hashlib.sha256(text.encode()).digest()
