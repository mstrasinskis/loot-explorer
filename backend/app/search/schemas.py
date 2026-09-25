"""The API models of the search routes."""

import uuid

from pydantic import Field, field_validator

from app.catalog.schemas import StorableText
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
