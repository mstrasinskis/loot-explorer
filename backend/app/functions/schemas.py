"""The events of the refresh of the functions, as `POST /api/functions/refresh` streams them."""

import uuid
from typing import Annotated, Literal

from pydantic import Field

from app.errors import ErrorDetail
from app.schemas import ApiModel, Usage

RefreshOutcome = Literal["generated", "current", "changed"]


class FunctionsRefreshItemEvent(ApiModel):
    """One item of the run, sent once it is done."""

    type: Literal["item"]
    index: int = Field(description="The item's place in the run, from 1")
    total: int = Field(description="How many items the run covers")
    item_id: uuid.UUID
    name: str
    outcome: RefreshOutcome = Field(
        description="`generated`: the model named the functions, which replaced the item's but "
        "the person's own; `current`: the model had read the item's text already, so it was not "
        "asked; `changed`: the item was edited during its call and keeps its functions until the "
        "next refresh"
    )
    function_count: int = Field(description="How many functions the item has now")


class FunctionsRefreshDoneEvent(ApiModel):
    """The last event of a run that reached its end."""

    type: Literal["done"]
    total: int = Field(description="How many items the run covered")
    generated: int
    current: int
    changed: int
    usage: Usage | None = Field(
        description="What the run billed in all, under the chat model's name, or null"
    )


class FunctionsRefreshErrorEvent(ApiModel):
    """The last event of a run that failed, with the API's error body."""

    type: Literal["error"]
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the run")


FunctionsRefreshEvent = Annotated[
    FunctionsRefreshItemEvent | FunctionsRefreshDoneEvent | FunctionsRefreshErrorEvent,
    Field(discriminator="type"),
]
