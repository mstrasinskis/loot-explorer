"""The thing that the person is thinking of buying, with the fields of an item: as the API returns
it, and as a client sends it."""

from typing import Annotated

from pydantic import AfterValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.catalog.fields import (
    MAX_COLORS,
    MAX_FUNCTIONS_PER_ITEM,
    MAX_NAME_LENGTH,
    MAX_NOTES_PER_ITEM,
    Category,
    Color,
    FunctionText,
    NoteText,
    Storable,
)
from app.schemas import ApiModel, StrictApiModel


def _check_name(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank", "A name must not be blank")
    return value


def _check_unique_colors(value: list[Color]) -> list[Color]:
    if len(set(value)) < len(value):
        raise PydanticCustomError("duplicate_color", "Each color may appear only once")
    return value


ThingName = Annotated[
    str, StringConstraints(max_length=MAX_NAME_LENGTH), Storable, AfterValidator(_check_name)
]


class BeforeYouBuyThing(ApiModel):
    """The thing that the person is thinking of buying, as the recognition or the chat described
    it, with the fields of an item."""

    name: str
    notes: list[str] = Field(
        description="One sentence each: what it is, its details and its purposes"
    )
    functions: list[str] = Field(
        default_factory=list, description="What it can do, a short phrase each"
    )
    category: Category
    colors: list[Color] = Field(description="The dominant color first, or none when unknown")
    purchase_price: float | None = Field(
        description="US dollars, from its tag or the screen, or estimated, or null when unknown"
    )


class BeforeYouBuyThingInput(StrictApiModel):
    """The thing as a client sends it: as the recognition found it, or as the chat's answer
    described it."""

    name: ThingName
    notes: list[NoteText] = Field(
        default_factory=list, max_length=MAX_NOTES_PER_ITEM, description="One sentence each"
    )
    functions: list[FunctionText] = Field(
        default_factory=list,
        max_length=MAX_FUNCTIONS_PER_ITEM,
        description="What it can do, a short phrase each",
    )
    category: Category
    colors: Annotated[
        list[Color],
        Field(
            default_factory=list,
            max_length=MAX_COLORS,
            description="The dominant color first, each once, or none when unknown",
        ),
        AfterValidator(_check_unique_colors),
    ]
    purchase_price: float | None = Field(
        default=None, ge=0, description="US dollars, or null when unknown"
    )
