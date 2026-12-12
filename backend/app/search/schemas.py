"""The API models of the duplicate check."""

import uuid

from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError

from app.catalog.fields import MAX_NOTES_PER_ITEM, Category, Colors, Name, NoteText, ShortText
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST
from app.schemas import ApiModel, StrictApiModel, Usage


class UnsavedItem(StrictApiModel):
    """The embedding template's fields of an item that is not saved yet, with the types and
    limits of the item API."""

    key: ShortText = Field(description="The client's ID for the item. Its result repeats it.")
    name: Name
    category: Category
    colors: Colors
    notes: list[NoteText] = Field(
        max_length=MAX_NOTES_PER_ITEM, description="The texts of the item's notes"
    )


class DuplicatesRequest(StrictApiModel):
    # One embedding request takes them all.
    items: list[UnsavedItem] = Field(
        min_length=1, max_length=MAX_TEXTS_PER_REQUEST, description="Each with a key of its own"
    )

    @field_validator("items")
    @classmethod
    def _check_unique_keys(cls, items: list[UnsavedItem]) -> list[UnsavedItem]:
        if len({item.key for item in items}) < len(items):
            raise PydanticCustomError("duplicate_key", "Each item needs a key of its own")
        return items


class Duplicates(ApiModel):
    key: str
    candidates: list[uuid.UUID] = Field(
        description="Up to three stored items that the item may be, the likeliest first"
    )


class DuplicatesResponse(ApiModel):
    results: list[Duplicates] = Field(description="One for each item, in the request's order")
    usage: Usage | None = Field(
        description="What the embedding request billed. Null when the provider reported no usage"
    )
