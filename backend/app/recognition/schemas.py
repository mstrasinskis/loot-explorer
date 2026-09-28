"""The response models of POST /api/recognize, which openapi.json publishes."""

from pydantic import Field

from app.recognition.constants import Category, Color, Material
from app.schemas import ApiModel, DimensionsCm, Usage


class DetectedItem(ApiModel):
    # to_camel() would name the key "box2D".
    box_2d: tuple[float, float, float, float] = Field(
        alias="box_2d", description="[ymin, xmin, ymax, xmax] on a 0-1000 scale"
    )
    name: str
    description: str
    category: Category
    tags: list[str]
    color: Color
    material: Material
    weight: float = Field(description="Kilograms")
    purchase_price: float = Field(description="US dollars")
    dimensions_cm: DimensionsCm


class RecognizeResponse(ApiModel):
    items: list[DetectedItem]
    usage: Usage | None = Field(description="Null when the provider reported no usage")
