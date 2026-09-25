"""The text that an item's embedding is made from, for catalog search and the duplicate check."""

import hashlib
from collections.abc import Sequence
from typing import Protocol

from app.recognition.constants import CATEGORY_PROMPT_HINTS

# Raise it with every change to the text, a category label's included. An entry of another
# version is stale, and the backfill replaces it.
TEMPLATE_VERSION = 1


class TemplateFields(Protocol):
    """What the template reads: a saved item, a row of its columns, or a recognized item."""

    @property
    def name(self) -> str: ...
    @property
    def category(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def long_description(self) -> str | None: ...
    @property
    def tags(self) -> Sequence[str]: ...
    @property
    def color(self) -> str: ...
    @property
    def material(self) -> str: ...


def _one_line(value: str | None) -> str:
    return " ".join((value or "").split())


def render(item: TemplateFields) -> str:
    """One line per field, without the empty ones. The category is its label, because a model
    knows "Bags & Luggage" better than `bags`."""
    lines = [
        ("Name", _one_line(item.name)),
        ("Category", CATEGORY_PROMPT_HINTS[item.category][0]),
        ("Description", _one_line(item.description)),
        ("Details", _one_line(item.long_description)),
        ("Tags", ", ".join(tag for tag in map(_one_line, item.tags) if tag)),
        ("Color", _one_line(item.color)),
        ("Material", _one_line(item.material)),
    ]
    return "\n".join(f"{label}: {value}" for label, value in lines if value)


def text_hash(text: str) -> bytes:
    """The SHA-256 digest that an entry keeps of its text."""
    return hashlib.sha256(text.encode()).digest()
