"""The API models of the review: what the discovery proposes, and the analysis that holds it."""

import uuid

from pydantic import Field

from app.schemas import ApiModel, Usage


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


class ReviewAnalysis(ApiModel):
    """The account's latest analysis: when the discovery ran, on which model, and its groups."""

    created_at: int = Field(description="Unix milliseconds")
    model: str = Field(description="The chat model that proposed the groups")
    groups: list[ReviewGroup] = Field(
        description="The most likely excess first, at most ten. Empty when the model found none, "
        "or when the catalog had fewer than two items"
    )


class ReviewAnalysisResult(ReviewAnalysis):
    """The analysis that a run returns, with what the run billed."""

    usage: Usage | None = Field(
        description="Null when the provider reported no usage, or when the catalog was too small "
        "for a call"
    )
