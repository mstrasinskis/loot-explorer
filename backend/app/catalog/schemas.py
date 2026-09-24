"""The API models of the item routes, with the field names of the frontend's `Item`."""

import base64
import uuid
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, field_validator

from app.catalog.normalization import PurchaseDateInput
from app.recognition.constants import (
    MAX_DESCRIPTION_LENGTH,
    MAX_LONG_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    Category,
    Orientation,
    Size,
)
from app.schemas import ApiModel, StrictApiModel, VolumeEstimate

# The limit of the free-text fields that recognition does not fill. Recognition clips the other
# fields to the limits it shares with the item API, so a recognized item always fits.
MAX_SHORT_TEXT_LENGTH = 100
# The largest integer that a JavaScript number holds exactly.
MAX_SAFE_INTEGER = 2**53 - 1


def _check_storable(text: str) -> str:
    # JSON can escape both, and Postgres text can hold neither.
    if "\x00" in text:
        raise ValueError("Text must not contain NUL characters")
    try:
        text.encode()
    except UnicodeEncodeError:
        raise ValueError("Text must not contain unpaired surrogates") from None
    return text


StorableText = Annotated[str, AfterValidator(_check_storable)]
Name = Annotated[StorableText, Field(max_length=MAX_NAME_LENGTH)]
Description = Annotated[StorableText, Field(max_length=MAX_DESCRIPTION_LENGTH)]
LongDescription = Annotated[StorableText, Field(max_length=MAX_LONG_DESCRIPTION_LENGTH)]
ShortText = Annotated[StorableText, Field(max_length=MAX_SHORT_TEXT_LENGTH)]
Tags = Annotated[
    list[Annotated[StorableText, Field(max_length=MAX_TAG_LENGTH)]], Field(max_length=MAX_TAGS)
]


class NeverUsage(StrictApiModel):
    mode: Literal["never"]


class StableUsage(StrictApiModel):
    mode: Literal["stable"]


class SeasonalUsage(StrictApiModel):
    mode: Literal["seasonal"]
    months: list[float] = Field(
        min_length=12,
        max_length=12,
        description="Days between uses in each month, from January. 0 means not used.",
    )


UsageFrequencyInput = Annotated[
    NeverUsage | StableUsage | SeasonalUsage, Field(discriminator="mode")
]


class DetectedFields(StrictApiModel):
    """The item's recognition fields as they were when it was created."""

    name: Name
    description: Description
    long_description: LongDescription | None
    size: Size
    tags: Tags
    color: ShortText
    material: ShortText
    weight: float = Field(description="Kilograms")
    category: Category
    orientation: Orientation


class ItemFields(StrictApiModel):
    """The fields that a client sets. The columns of the `items` table have their names."""

    name: Name
    description: Description
    long_description: LongDescription | None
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
    purchase_price: float = Field(description="US dollars. A present's price becomes 0.")
    annual_upkeep: float = Field(description="US dollars a year, rounded to a whole number")
    annual_usage_frequency: float = Field(
        description="Days between uses, snapped to one of the frontend's options. 0 means never."
    )
    usage_frequency_input: UsageFrequencyInput
    stored_in: ShortText = Field(description="The ID of the item that holds this one, or ''")
    is_container: bool
    is_present: bool
    category: Category
    weight: float = Field(description="Kilograms")
    volume_estimate: VolumeEstimate
    orientation: Orientation


class ItemInput(ItemFields):
    """An item as a client saves it."""

    detected: DetectedFields | None = Field(
        default=None,
        description="Only a create uses it. Without it, the server copies the item's own fields.",
    )


class Item(ItemFields):
    """A saved item."""

    id: uuid.UUID
    creation_time: int = Field(description="Unix milliseconds, set by the server")
    last_edited_time: int = Field(description="Unix milliseconds, set by the server")
    thumbnail: str | None = Field(
        description="A `data:image/jpeg;base64,…` URL, or null while the item has no photo"
    )
    detected: DetectedFields

    @field_validator("thumbnail", mode="before")
    @classmethod
    def thumbnail_as_data_url(cls, value: object) -> object:
        # The database holds the JPEG itself.
        if isinstance(value, bytes):
            return "data:image/jpeg;base64," + base64.b64encode(value).decode("ascii")
        return value


class ItemListResponse(ApiModel):
    items: list[Item] = Field(description="Ordered by ID")
