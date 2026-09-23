"""The response models of POST /api/recognize, which openapi.json publishes."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.recognition.constants import (
    Category,
    Color,
    Compressibility,
    Material,
    Orientation,
    Size,
)


class ApiModel(BaseModel):
    """A model with camelCase JSON keys, as the frontend already uses."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, serialize_by_alias=True
    )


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


class Usage(ApiModel):
    """What the provider billed for the request."""

    model: str = Field(description="The configured recognition model")
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_cents: float = Field(description="US cents, rounded to six decimals")


class RecognizeResponse(ApiModel):
    items: list[DetectedItem]
    usage: Usage | None = Field(description="Null when the provider reported no usage")


ErrorCode = Literal[
    "invalid_request",
    "forbidden",
    "unsupported_image",
    "image_too_large",
    "sensitive_content",
    "low_confidence",
    "unsupported_content",
    "invalid_model_output",
    "provider_error",
    "provider_timeout",
    "not_configured",
]

ERROR_STATUS: dict[ErrorCode, int] = {
    "invalid_request": 400,
    "forbidden": 403,
    "unsupported_image": 415,
    "image_too_large": 413,
    "sensitive_content": 422,
    "low_confidence": 422,
    "unsupported_content": 422,
    "invalid_model_output": 502,
    "provider_error": 502,
    "provider_timeout": 504,
    "not_configured": 503,
}


class ErrorDetail(ApiModel):
    code: ErrorCode
    message: str = Field(
        description="For developers. The frontend picks the user-facing text by code."
    )


class ErrorResponse(ApiModel):
    error: ErrorDetail
    usage: Usage | None = Field(description="Null unless the provider billed the request")
