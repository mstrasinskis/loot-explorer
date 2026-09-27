"""The API models of the item routes, with the field names of the frontend's `Item`."""

import base64
import uuid
from typing import Annotated

from pydantic import BeforeValidator, Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.catalog.normalization import PurchaseDateInput
from app.recognition.constants import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    Category,
    Size,
)
from app.schemas import ApiModel, StrictApiModel, VolumeEstimate

# The limit of the free-text fields that recognition does not fill. Recognition clips the other
# fields to the limits it shares with the item API, so a recognized item always fits.
MAX_SHORT_TEXT_LENGTH = 100
# The largest integer that a JavaScript number holds exactly.
MAX_SAFE_INTEGER = 2**53 - 1


def _check_storable(value: object) -> object:
    """Reject text that Postgres cannot store: JSON can escape both a NUL character and an
    unpaired surrogate. It runs before Pydantic's own string checks, so that each rule fails
    with a code of its own, and leaves anything but a string to those checks."""
    if isinstance(value, str):
        if "\x00" in value:
            raise PydanticCustomError("nul_character", "Text must not contain NUL characters")
        try:
            value.encode()
        except UnicodeEncodeError:
            raise PydanticCustomError(
                "unpaired_surrogate", "Text must not contain unpaired surrogates"
            ) from None
    return value


Storable = BeforeValidator(_check_storable)
StorableText = Annotated[str, Storable]
Name = Annotated[str, StringConstraints(max_length=MAX_NAME_LENGTH), Storable]
Description = Annotated[str, StringConstraints(max_length=MAX_DESCRIPTION_LENGTH), Storable]
ShortText = Annotated[str, StringConstraints(max_length=MAX_SHORT_TEXT_LENGTH), Storable]
Tag = Annotated[str, StringConstraints(max_length=MAX_TAG_LENGTH), Storable]
Tags = Annotated[list[Tag], Field(max_length=MAX_TAGS)]


class ItemFields(StrictApiModel):
    """The fields that a client sets. The columns of the `items` table have their names."""

    name: Name
    description: Description
    size: Size
    tags: Tags
    color: ShortText
    material: ShortText
    purchase_date: int = Field(
        ge=-MAX_SAFE_INTEGER,
        le=MAX_SAFE_INTEGER,
        description="Unix milliseconds, or -1 when unknown",
    )
    purchase_date_input: PurchaseDateInput
    purchase_price: float = Field(description="US dollars. A negative price becomes 0.")
    annual_upkeep: float = Field(description="US dollars a year, rounded to a whole number")
    annual_usage_frequency: float = Field(
        description="Days between uses, snapped to one of the frontend's options. 0 means never."
    )
    stored_in: ShortText = Field(description="The ID of the item that holds this one, or ''")
    is_container: bool
    category: Category
    weight: float = Field(description="Kilograms")
    volume_estimate: VolumeEstimate


class ItemInput(ItemFields):
    """An item as a client saves it."""


class Item(ItemFields):
    """A saved item."""

    id: uuid.UUID
    creation_time: int = Field(description="Unix milliseconds, set by the server")
    last_edited_time: int = Field(description="Unix milliseconds, set by the server")
    thumbnail: str | None = Field(
        description="A `data:image/jpeg;base64,…` URL, or null while the item has no photo"
    )

    @field_validator("thumbnail", mode="before")
    @classmethod
    def thumbnail_as_data_url(cls, value: object) -> object:
        # The database holds the JPEG itself.
        if isinstance(value, bytes):
            return "data:image/jpeg;base64," + base64.b64encode(value).decode("ascii")
        return value


class ItemListResponse(ApiModel):
    items: list[Item] = Field(description="Ordered by ID")
