"""The response models of POST /api/recognize, which openapi.json publishes."""

from pydantic import Field

from app.catalog.fields import Category, Colors
from app.schemas import ApiModel, Usage


class DetectedItem(ApiModel):
    # to_camel() would name the key "box2D".
    box_2d: tuple[float, float, float, float] = Field(
        alias="box_2d", description="[ymin, xmin, ymax, xmax] on a 0-1000 scale"
    )
    name: str
    quantity: int = Field(
        description="How many identical items the photo shows, from 1 to 999, which the item "
        "API's quantity takes as it is. Before you buy's things are always 1."
    )
    notes: list[str] = Field(
        description="One sentence each, in the model's order: what the item is and what it is "
        "made of, then its visible details, then its purposes, one per note. They fit the item "
        "API's notes as they are."
    )
    functions: list[str] = Field(
        description="What the item can do, each a short phrase in English such as `boils water`, "
        "the main ones first, or none when the photo does not tell. They fit the item API's "
        "functions as they are."
    )
    category: Category
    colors: Colors
    purchase_price: float = Field(description="US dollars, of one")


class RecognizeResponse(ApiModel):
    items: list[DetectedItem]
    usage: Usage | None = Field(
        description="What the recognition billed. Null when the provider reported no usage"
    )
