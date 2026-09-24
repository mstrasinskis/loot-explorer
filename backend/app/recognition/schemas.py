"""The response models of POST /api/recognize, which openapi.json publishes."""

from pydantic import Field

from app.recognition.constants import (
    Category,
    Color,
    Compressibility,
    Material,
    Orientation,
    Size,
)
from app.schemas import ApiModel, Usage


class DimensionsCm(ApiModel):
    width: float
    height: float
    depth: float


class VolumeEstimate(ApiModel):
    dimensions_cm: DimensionsCm
    compressibility: Compressibility
    confidence: float = Field(description="From 0 to 1")


class DetectedItem(ApiModel):
    # to_camel() would name the key "box2D".
    box_2d: tuple[float, float, float, float] = Field(
        alias="box_2d", description="[ymin, xmin, ymax, xmax] on a 0-1000 scale"
    )
    name: str
    description: str
    long_description: str
    category: Category
    size: Size
    tags: list[str]
    color: Color
    material: Material
    weight: float = Field(description="Kilograms")
    purchase_price: float = Field(description="US dollars")
    volume_estimate: VolumeEstimate
    orientation: Orientation


class RecognizeResponse(ApiModel):
    items: list[DetectedItem]
    usage: Usage | None = Field(description="Null when the provider reported no usage")
