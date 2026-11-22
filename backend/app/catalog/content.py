"""The content of an item, sealed by its account's key in its rows (ADR-0028): the payload, which
holds the fields that a client sets, but the container, with the item's functions; the
thumbnail; and the text of each note, in the note's row. The IDs, the number, the times, the
container and the photo's file stay open.

Every reader of the catalog opens an item once per row, with `open_item()`, and reads it as an
`OpenItem`. A new field of the item goes into the payload, under its name, with a default for the
payloads sealed before it.
"""

import uuid
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from typing import Any

from app import models
from app.crypto import Key, place, seal, seal_json, unseal, unseal_json


@dataclass
class StoredFunction:
    """One function of an item as its payload keeps it: a capability as a short phrase, such as
    `boils water` (ADR-0022). Its embedding lives in the item's vectors, under its text
    (app/search/vectors.py)."""

    text: str
    # A FunctionSource from app/catalog/fields.py
    source: str
    # Unix milliseconds, when the function was first saved
    created_at: int
    # SHA-256 of the item's text that the refresh read when it wrote or kept the function, by
    # which the next refresh knows the item's functions are current. None for a function that the
    # person wrote, or that the recognition read from the photo.
    source_hash: bytes | None = None


@dataclass
class ItemContent:
    """The fields of an item that its payload seals."""

    name: str
    colors: list[str]
    category: str
    # Unix milliseconds, or -1 when unknown
    purchase_date: int
    purchase_price: float
    annual_upkeep: float
    days_between_uses: float
    is_container: bool
    # A Mark from app/catalog/fields.py, or None
    mark: str | None
    # In the order they are shown
    functions: list[StoredFunction]


def _payload_place(item_id: uuid.UUID) -> bytes:
    return place("items", "payload", item_id)


def seal_content(key: Key, item_id: uuid.UUID, content: ItemContent) -> bytes:
    """The item's payload."""
    value: dict[str, Any] = asdict(content)
    for function in value["functions"]:
        digest = function["source_hash"]
        function["source_hash"] = None if digest is None else digest.hex()
    return seal_json(key, value, _payload_place(item_id))


def open_content(key: Key, item_id: uuid.UUID, payload: bytes) -> ItemContent:
    """The fields that `seal_content()` sealed. Raises SealError."""
    value = unseal_json(key, payload, _payload_place(item_id))
    # The payloads sealed before the mark have none
    value.setdefault("mark", None)
    functions = [_function(function) for function in value.pop("functions")]
    return ItemContent(**value, functions=functions)


def _function(value: dict[str, Any]) -> StoredFunction:
    digest = value.pop("source_hash")
    return StoredFunction(**value, source_hash=None if digest is None else bytes.fromhex(digest))


def seal_thumbnail(key: Key, item_id: uuid.UUID, jpeg: bytes) -> bytes:
    return seal(key, jpeg, place("items", "thumbnail", item_id))


def open_thumbnail(key: Key, item_id: uuid.UUID, sealed: bytes | None) -> bytes | None:
    """The JPEG that `seal_thumbnail()` sealed, or None for an item without a photo."""
    return None if sealed is None else unseal(key, sealed, place("items", "thumbnail", item_id))


def photo_version(photo_file: str | None) -> str | None:
    """The version of the photo in `photo_file`, which a client caches the photo and its thumbnail
    under: the random part of the file's name, new with each upload, or None for no photo."""
    return None if photo_file is None else photo_file.partition(".")[0]


def seal_note_text(key: Key, note_id: uuid.UUID, text: str) -> bytes:
    return seal(key, text.encode(), place("notes", "text", note_id))


def open_note_text(key: Key, note_id: uuid.UUID, sealed: bytes) -> str:
    return unseal(key, sealed, place("notes", "text", note_id)).decode()


@dataclass
class OpenNote:
    """A note with its text opened."""

    id: uuid.UUID
    item_id: uuid.UUID | None
    related_item_id: uuid.UUID | None
    text: str
    # A NoteSource from app/catalog/fields.py
    source: str
    created_at: datetime


def open_note(key: Key, note: models.Note) -> OpenNote:
    return OpenNote(
        id=note.id,
        item_id=note.item_id,
        related_item_id=note.related_item_id,
        text=open_note_text(key, note.id, note.text),
        source=note.source,
        created_at=note.created_at,
    )


@dataclass
class OpenItem(ItemContent):
    """An item opened: the fields of its payload, its open columns and its notes in their
    order. The thumbnail has a route of its own."""

    account_id: uuid.UUID
    id: uuid.UUID
    number: int
    creation_time: int
    last_edited_time: int
    # The container's item ID, or '' for none
    stored_in: str
    photo_file: str | None
    photo_type: str | None
    notes: list[OpenNote]

    @property
    def photo_version(self) -> str | None:
        return photo_version(self.photo_file)


def content_of(item: OpenItem) -> ItemContent:
    """The fields of the item's payload."""
    return ItemContent(**{field.name: getattr(item, field.name) for field in fields(ItemContent)})


def open_item(key: Key, item: models.Item) -> OpenItem:
    """The item with its notes, which its row loads with it. Raises SealError."""
    content = open_content(key, item.id, item.payload)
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
        notes=[open_note(key, note) for note in item.notes],
    )
