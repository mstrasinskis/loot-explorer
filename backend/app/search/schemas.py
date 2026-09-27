"""The API models of the search routes."""

import uuid

from pydantic import Field, field_validator

from app.catalog.schemas import Description, LongDescription, Name, ShortText, StorableText, Tags
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST
from app.recognition.constants import Category
from app.recognition.js_compat import js_trim
from app.schemas import ApiModel, StrictApiModel
from app.search.query import MAX_QUERY_LENGTH, CatalogQuery


class SearchRequest(StrictApiModel):
    query: StorableText = Field(
        max_length=MAX_QUERY_LENGTH, description="What to look for, in the user's words. Not blank."
    )

    @field_validator("query")
    @classmethod
    def _check_not_blank(cls, value: str) -> str:
        # As the frontend's String.prototype.trim() sees it
        if not js_trim(value):
            raise ValueError("The query must not be blank")
        return value


class SearchResponse(ApiModel):
    item_ids: list[uuid.UUID] = Field(
        description="The matching items, best first. A query with filters only lists every "
        "item that passes them, by name."
    )
    query: CatalogQuery | None = Field(
        description="The query that the search applied. A container or similarTo that resolved "
        "to no item is null in it, with its words in the text. Null when the analysis failed or "
        "found nothing to set, and the search used the raw query."
    )


class UnsavedItem(StrictApiModel):
    """The embedding template's fields of an item that is not saved yet, with the types and
    limits of the item API."""

    key: ShortText = Field(description="The client's ID for the item. Its result repeats it.")
    name: Name
    description: Description
    long_description: LongDescription | None
    category: Category
    tags: Tags
    color: ShortText
    material: ShortText


class DuplicatesRequest(StrictApiModel):
    # One embedding request takes them all.
    items: list[UnsavedItem] = Field(
        min_length=1, max_length=MAX_TEXTS_PER_REQUEST, description="Each with a key of its own"
    )

    @field_validator("items")
    @classmethod
    def _check_unique_keys(cls, items: list[UnsavedItem]) -> list[UnsavedItem]:
        if len({item.key for item in items}) < len(items):
            raise ValueError("Each item needs a key of its own")
        return items


class Duplicates(ApiModel):
    key: str
    candidates: list[uuid.UUID] = Field(
        description="Up to three stored items that the item may be, the likeliest first"
    )


class DuplicatesResponse(ApiModel):
    results: list[Duplicates] = Field(description="One for each item, in the request's order")
