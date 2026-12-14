"""The API models of the item routes, with the field names of the frontend's `Item`. The rules
of the fields are in app/catalog/fields.py."""

import base64
import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, Field, field_validator
from pydantic_core import PydanticCustomError

from app.catalog.fields import (
    MAX_FUNCTIONS_PER_ITEM,
    MAX_NOTES_PER_ITEM,
    MAX_QUANTITY,
    MAX_SAFE_INTEGER,
    STORED_IN_PATTERN,
    Category,
    Colors,
    DaysBetweenUses,
    FunctionSource,
    FunctionText,
    Mark,
    Name,
    NoteSource,
    NoteText,
)
from app.schemas import ApiModel, StrictApiModel, unix_ms


class NoteInput(StrictApiModel):
    """A note as a client saves it. Within its list, an item's notes or the person's, a note is
    identified by its text and its related item: a save keeps the matching notes as they are, and
    writes the others anew."""

    text: NoteText = Field(description="One statement in free text")
    source: NoteSource = Field(
        description="Who wrote the note: the recognition, the user, or a decluttering session "
        "of an earlier version. A note that a save keeps also keeps its source."
    )
    related_item_id: uuid.UUID | None = Field(
        strict=False,
        description="The ID of the account's item that the note links to, never the item's own, "
        "or null",
    )


class Note(NoteInput):
    """A saved note."""

    created_at: int = Field(
        description="Unix milliseconds, set by the server when the note was first saved"
    )

    @field_validator("created_at", mode="before")
    @classmethod
    def created_at_as_unix_ms(cls, value: object) -> object:
        # The database holds a timestamp.
        if isinstance(value, datetime):
            return unix_ms(value)
        return value


def check_unique_notes(value: list[NoteInput]) -> list[NoteInput]:
    if len({(note.text, note.related_item_id) for note in value}) < len(value):
        raise PydanticCustomError(
            "duplicate_note", "Each note needs a text of its own, or another related item"
        )
    return value


Notes = Annotated[
    list[NoteInput],
    Field(max_length=MAX_NOTES_PER_ITEM, description="In the order they are shown"),
    AfterValidator(check_unique_notes),
]


class FunctionInput(StrictApiModel):
    """A function as a client saves it: one capability of the item as a short phrase. Within
    its item's list, a function is identified by its text: a save keeps the matching functions
    as they are, with their embeddings, and writes the others anew."""

    text: FunctionText = Field(
        description="A capability as a short phrase in English, such as `boils water`"
    )
    source: FunctionSource = Field(
        description="Who wrote the function: the recognition, the user or the refresh of the "
        "functions. A function that a save keeps also keeps its source."
    )


class Function(FunctionInput):
    """A saved function."""

    created_at: int = Field(
        description="Unix milliseconds, set by the server when the function was first saved"
    )

    @field_validator("created_at", mode="before")
    @classmethod
    def created_at_as_unix_ms(cls, value: object) -> object:
        # The database holds a timestamp.
        if isinstance(value, datetime):
            return unix_ms(value)
        return value


def check_unique_functions(value: list[FunctionInput]) -> list[FunctionInput]:
    if len({function.text for function in value}) < len(value):
        raise PydanticCustomError("duplicate_function", "Each function needs a text of its own")
    return value


Functions = Annotated[
    list[FunctionInput],
    Field(
        default_factory=list,
        max_length=MAX_FUNCTIONS_PER_ITEM,
        description="In the order they are shown. The recognition fills them at capture, the "
        "person edits them, and the refresh of the functions writes them from the item's text.",
    ),
    AfterValidator(check_unique_functions),
]


class ItemInput(StrictApiModel):
    """An item as a client saves it: the fields that a client sets. The columns of the `items`
    table have their names."""

    name: Name
    notes: Notes
    functions: Functions
    colors: Colors
    purchase_date: int = Field(
        ge=-MAX_SAFE_INTEGER,
        le=MAX_SAFE_INTEGER,
        description="Unix milliseconds, when the thing was bought",
    )
    purchase_price: float = Field(ge=0, description="US dollars, of one")
    annual_upkeep: float = Field(ge=0, description="US dollars a year, of one")
    days_between_uses: DaysBetweenUses = Field(
        description="Days between uses of one, one of the options of the frontend's slider: "
        "0, 487, 182.63, 91.31, 60.88, 30.44, 14, 7, 3.5, 2, 1 or 0.25. 0 means never."
    )
    quantity: int = Field(
        default=1,
        ge=1,
        le=MAX_QUANTITY,
        description="How many identical things the item stands for. The price, the upkeep and "
        "the use are those of one of them.",
    )
    stored_in: str = Field(
        pattern=STORED_IN_PATTERN,
        description="The ID of the item that holds this one, never the item's own, or ''",
    )
    is_container: bool
    category: Category
    mark: Mark | None = Field(
        default=None,
        description="What the person says of the item: `loved`, never to be let go, or "
        "`in_question`, a thing to rethink, or null. Only the person sets it.",
    )


def thumbnail_data_url(thumbnail: bytes) -> str:
    """The stored JPEG as the API returns it."""
    return "data:image/jpeg;base64," + base64.b64encode(thumbnail).decode("ascii")


class Item(ItemInput):
    """A saved item."""

    id: uuid.UUID
    # Each narrows its field, which pydantic allows and the list's invariance does not.
    notes: list[Note]  # ty: ignore[incompatible-attribute-override]  # the saved notes, with their times
    functions: list[Function]  # ty: ignore[incompatible-attribute-override]  # the saved functions, with their times
    mark: Mark | None = Field(description="`loved`, `in_question`, or null for no mark")
    quantity: int = Field(description="How many identical things the item stands for, 1 or more")
    creation_time: int = Field(description="Unix milliseconds, set by the server")
    last_edited_time: int = Field(description="Unix milliseconds, set by the server")
    photo_version: str | None = Field(
        description="Changes with each new photo, so that a client can keep the photo and its "
        "thumbnail under it, or null while the item has no photo"
    )
    original_photo_version: str | None = Field(
        description="The version of the photo as it was before its background was blurred, kept "
        "until it is restored, by which a client keeps it as it keeps the photo, or null while "
        "the photo is not blurred"
    )


class ItemListResponse(ApiModel):
    items: list[Item] = Field(description="Ordered by ID")
