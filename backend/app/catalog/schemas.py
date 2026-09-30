"""The API models of the item routes, with the field names of the frontend's `Item`."""

import base64
import uuid
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints, field_validator
from pydantic_core import PydanticCustomError

from app.recognition.constants import (
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    Category,
)
from app.schemas import ApiModel, DimensionsCm, StrictApiModel

# The limit of the free-text fields that recognition does not fill. Recognition clips the other
# fields to the limits it shares with the item API, so a recognized item always fits.
MAX_SHORT_TEXT_LENGTH = 100
# The largest integer that a JavaScript number holds exactly.
MAX_SAFE_INTEGER = 2**53 - 1

# Days between uses, the options of the frontend's slider, with its labels. Zero means never.
USAGE_FREQUENCIES: dict[float, str] = {
    0: "Never",
    487: "Hardly ever",
    182.63: "Once or twice a year",
    91.31: "A few times a year",
    60.88: "Every few months",
    30.44: "Monthly",
    14: "Every couple of weeks",
    7: "Weekly",
    3.5: "A few times a week",
    2: "Almost every day",
    1: "Daily",
    0.25: "Many times a day",
}
DAYS_BETWEEN_USES_OPTIONS = tuple(USAGE_FREQUENCIES)

# An item ID as the API writes it, or empty
STORED_IN_PATTERN = r"^$|^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"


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


def _check_days_between_uses(value: float) -> float:
    if value not in DAYS_BETWEEN_USES_OPTIONS:
        options = ", ".join(str(option) for option in DAYS_BETWEEN_USES_OPTIONS)
        raise PydanticCustomError(
            "unknown_usage_frequency",
            "Must be one of the usage frequency options: {options}",
            {"options": options},
        )
    return value


DaysBetweenUses = Annotated[float, AfterValidator(_check_days_between_uses)]


class ItemFields(StrictApiModel):
    """The fields that a client sets. The columns of the `items` table have their names."""

    name: Name
    description: Description
    tags: Tags
    color: ShortText
    material: ShortText
    purchase_date: int = Field(
        ge=-MAX_SAFE_INTEGER,
        le=MAX_SAFE_INTEGER,
        description="Unix milliseconds, or -1 when unknown",
    )
    purchase_price: float = Field(ge=0, description="US dollars")
    annual_upkeep: float = Field(ge=0, description="US dollars a year")
    days_between_uses: DaysBetweenUses = Field(
        description="Days between uses, one of the options of the frontend's slider: "
        "0, 487, 182.63, 91.31, 60.88, 30.44, 14, 7, 3.5, 2, 1 or 0.25. 0 means never."
    )
    stored_in: str = Field(
        pattern=STORED_IN_PATTERN,
        description="The ID of the item that holds this one, never the item's own, or ''",
    )
    is_container: bool
    category: Category
    weight: float = Field(ge=0, description="Kilograms")
    dimensions_cm: DimensionsCm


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
