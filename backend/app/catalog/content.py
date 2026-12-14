"""The content of an item: the payload, a JSON column which holds the fields that a client sets,
but the container, with the item's functions. The IDs, the number, the times, the container, the
thumbnail and the photo's file have columns of their own, and each note a row.

Every reader of the catalog reads an item once per row, with `open_item()`, as an `OpenItem`. A
new field of the item goes into the payload, under its name, with a default for the payloads
stored before it.
"""

import uuid
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from typing import Any

from app import models
from app.catalog.fields import Category, Color, FunctionSource, Mark, NoteSource


@dataclass
class StoredFunction:
    """One function of an item as its payload keeps it: a capability as a short phrase, such as
    `boils water` (ADR-0022). Its embedding lives in the item's vectors, under its text
    (app/search/vectors.py)."""

    text: str
    source: FunctionSource
    # Unix milliseconds, when the function was first saved
    created_at: int
    # SHA-256 of the item's text that the refresh read when it wrote or kept the function, by
    # which the next refresh knows the item's functions are current. None for a function that the
    # person wrote, or that the recognition read from the photo.
    source_hash: bytes | None = None


@dataclass
class ItemContent:
    """The fields of an item that its payload holds."""

    name: str
    colors: list[Color]
    category: Category
    # Unix milliseconds, or -1 when unknown
    purchase_date: int
    purchase_price: float
    annual_upkeep: float
    days_between_uses: float
    is_container: bool
    mark: Mark | None
    # How many identical things the item stands for, each at its price, upkeep and use
    quantity: int
    # In the order they are shown
    functions: list[StoredFunction]


def dump_content(content: ItemContent) -> dict[str, Any]:
    """The item's payload, with each function's `source_hash` in hex."""
    value: dict[str, Any] = asdict(content)
    for function in value["functions"]:
        digest = function["source_hash"]
        function["source_hash"] = None if digest is None else digest.hex()
    return value


def load_content(payload: dict[str, Any]) -> ItemContent:
    """The fields that `dump_content()` wrote, without changing `payload`."""
    value: dict[str, Any] = {
        **payload,
        "functions": [_function(function) for function in payload["functions"]],
    }
    # The payloads stored before the mark have none, and those before the quantity stand for one
    value.setdefault("mark", None)
    value.setdefault("quantity", 1)
    return ItemContent(**value)


def _function(value: dict[str, Any]) -> StoredFunction:
    digest = value["source_hash"]
    stored: dict[str, Any] = {
        **value,
        "source_hash": None if digest is None else bytes.fromhex(digest),
    }
    return StoredFunction(**stored)


def photo_version(photo_file: str | None) -> str | None:
    """The version of the photo in `photo_file`, which a client caches the photo and its thumbnail
    under: the random part of the file's name, new with each upload, or None for no photo."""
    return None if photo_file is None else photo_file.partition(".")[0]


@dataclass
class OpenNote:
    """A note as the catalog's readers take it."""

    id: uuid.UUID
    item_id: uuid.UUID | None
    related_item_id: uuid.UUID | None
    text: str
    source: NoteSource
    created_at: datetime


def open_note(note: models.Note) -> OpenNote:
    return OpenNote(
        id=note.id,
        item_id=note.item_id,
        related_item_id=note.related_item_id,
        text=note.text,
        source=note.source,
        created_at=note.created_at,
    )


@dataclass
class OpenItem(ItemContent):
    """An item as the catalog's readers take it: the fields of its payload, its other columns and
    its notes in their order. The thumbnail has a route of its own."""

    account_id: uuid.UUID
    id: uuid.UUID
    number: int
    creation_time: int
    last_edited_time: int
    # The container's item ID, or '' for none
    stored_in: str
    photo_file: str | None
    photo_type: str | None
    # The photo before its background was blurred, while the photo is the blurred one
    original_photo_file: str | None
    notes: list[OpenNote]

    @property
    def photo_version(self) -> str | None:
        return photo_version(self.photo_file)

    @property
    def original_photo_version(self) -> str | None:
        return photo_version(self.original_photo_file)


def content_of(item: OpenItem) -> ItemContent:
    """The fields of the item's payload."""
    return ItemContent(**{field.name: getattr(item, field.name) for field in fields(ItemContent)})


def open_item(item: models.Item) -> OpenItem:
    """The item with its notes, which its row loads with it."""
    content = load_content(item.payload)
    return OpenItem(
        **{field.name: getattr(content, field.name) for field in fields(ItemContent)},
        account_id=item.account_id,
        id=item.id,
        number=item.number,
        creation_time=item.creation_time,
        last_edited_time=item.last_edited_time,
        stored_in=item.stored_in,
        photo_file=item.photo_file,
        photo_type=item.photo_type,
        original_photo_file=item.original_photo_file,
        notes=[open_note(note) for note in item.notes],
    )
