"""The API model of the import's answer. The archive's own models are in
app/archive/document.py."""

from pydantic import Field

from app.schemas import ApiModel, Usage


class CatalogImport(ApiModel):
    """What an import added to the catalog."""

    items: int = Field(description="The items added, each a new one")
    person_notes: int = Field(
        description="The notes about the person added, after those the catalog had, but the ones "
        "it had already, or with `replace` all of the archive's, which took the place of the "
        "catalog's"
    )
    embedded: bool = Field(
        description="Whether every item added and its functions got their embeddings. False when "
        "an embedding request failed: the items stay, and the searches miss those "
        "without one until their next save."
    )
    usage: Usage | None = Field(
        description="What the embedding requests billed in all, or null when nothing was billed"
    )
