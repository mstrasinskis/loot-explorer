"""The API models of the review: what the discovery proposes."""

import uuid

from pydantic import Field

from app.schemas import ApiModel


class Purpose(ApiModel):
    """One purpose that the items of a group share."""

    text: str
    inferred: bool = Field(
        description="True when no note states the purpose and the model inferred it"
    )


class ReviewGroup(ApiModel):
    """A hypothesis of the discovery: items that serve the same purpose, so that one of them may
    be excess. The review of the group decides that with the person."""

    title: str = Field(description="A few words")
    purposes: list[Purpose]
    why: str = Field(
        description="What the items share and why the group may hold excess, for the person"
    )
    item_ids: list[uuid.UUID] = Field(
        description="The group's items, at least two, in the model's order"
    )
