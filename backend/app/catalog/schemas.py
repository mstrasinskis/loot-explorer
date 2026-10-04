"""The API models of the item routes, with the field names of the frontend's `Item`. The rules
of the fields are in app/catalog/fields.py."""

import base64
import uuid

from pydantic import Field, field_validator

from app.catalog.fields import (
    MAX_SAFE_INTEGER,
    STORED_IN_PATTERN,
    Category,
    Color,
    DaysBetweenUses,
    Description,
    DimensionsCm,
    Material,
    Name,
    Tags,
)
from app.schemas import ApiModel, StrictApiModel


class ItemFields(StrictApiModel):
    """The fields that a client sets. The columns of the `items` table have their names."""

    name: Name
    description: Description
    tags: Tags
    color: Color
    material: Material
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
