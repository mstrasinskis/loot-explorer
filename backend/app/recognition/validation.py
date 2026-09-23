"""Parse and normalize the model's recognition output.

A port of the TypeScript validation, quirks and error messages included. The golden
validation cases pin its behavior. Numbers come back as floats, the doubles JavaScript held.
"""

import math
from dataclasses import dataclass
from typing import TypedDict, TypeGuard

from app.recognition.constants import (
    BOX_SCALE,
    CATEGORIES,
    COLORS,
    COMPRESSIBILITY_VALUES,
    DEFAULT_CATEGORY,
    MATERIALS,
    MAX_DESCRIPTION_LENGTH,
    MAX_DIMENSION_CM,
    MAX_ITEMS,
    MAX_LONG_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_PURCHASE_PRICE_USD,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    MAX_WEIGHT_KG,
    MIN_BOX_SIDE,
    MIN_TAGS,
    ORIENTATIONS,
    SAFETY_REASONS,
    SIZES,
    Category,
    Color,
    Compressibility,
    Material,
    Orientation,
    SafetyReason,
    Size,
)
from app.recognition.js_compat import collapse_js_whitespace, js_number, js_trim, utf16_length


class DimensionsCm(TypedDict):
    width: float
    height: float
    depth: float


class VolumeEstimate(TypedDict):
    dimensionsCm: DimensionsCm
    compressibility: Compressibility
    confidence: float


class DetectedItem(TypedDict):
    """One item, with the keys of the API response and the TypeScript `DetectedItem`."""

    box_2d: list[float]
    name: str
    description: str
    longDescription: str
    category: Category
    size: Size
    tags: list[str]
    color: Color
    material: Material
    weight: float
    purchasePrice: float
    volumeEstimate: VolumeEstimate
    orientation: Orientation


@dataclass(frozen=True)
class SafetyBlock:
    reason: SafetyReason
    message: str | None


@dataclass(frozen=True)
class RecognitionOutput:
    items: list[DetectedItem]
    safety_block: SafetyBlock | None


class InvalidModelOutputError(ValueError):
    """The model output is not a valid recognition response. The message says why."""


def _is_record(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _find_option[T: str](value: object, options: tuple[T, ...]) -> T | None:
    for option in options:
        if value == option:
            return option
    return None


def _enum_value[T: str](value: object, options: tuple[T, ...], error: str) -> T:
    option = _find_option(value, options)
    if option is None:
        raise InvalidModelOutputError(error)
    return option


def _normalize_text(value: object, field_name: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise InvalidModelOutputError(f"{field_name} must be a string.")
    normalized = collapse_js_whitespace(js_trim(value))
    if not normalized:
        raise InvalidModelOutputError(f"{field_name} is required.")
    if utf16_length(normalized) > max_length:
        raise InvalidModelOutputError(f"{field_name} is too long.")
    return normalized


def _normalize_box(value: object) -> list[float]:
    if not isinstance(value, list) or len(value) != 4:
        raise InvalidModelOutputError("box_2d must be an array of four numbers.")
    coordinates: list[float] = []
    for entry in value:
        number = js_number(entry)
        if number is None or not math.isfinite(number):
            raise InvalidModelOutputError("box_2d must contain finite numbers.")
        coordinates.append(number)
    if not all(0 <= coordinate <= BOX_SCALE for coordinate in coordinates):
        raise InvalidModelOutputError("box_2d must stay within the 0-1000 range.")

    # Reversed corners are accepted and put in order.
    first_y, first_x, second_y, second_x = coordinates
    ymin, ymax = min(first_y, second_y), max(first_y, second_y)
    xmin, xmax = min(first_x, second_x), max(first_x, second_x)
    if ymax == ymin or xmax == xmin:
        raise InvalidModelOutputError("box_2d coordinates must describe a positive area.")
    if ymax - ymin < MIN_BOX_SIDE or xmax - xmin < MIN_BOX_SIDE:
        raise InvalidModelOutputError("box_2d is too small to trust.")
    return [ymin, xmin, ymax, xmax]


def _normalize_tags(value: object) -> list[str]:
    if not isinstance(value, list):
        raise InvalidModelOutputError("tags must be an array.")
    tags = [_normalize_text(tag, "tag", MAX_TAG_LENGTH).lower() for tag in value]
    # The count is checked before duplicates are removed, so a result can keep a single tag.
    if not MIN_TAGS <= len(tags) <= MAX_TAGS:
        raise InvalidModelOutputError("tags must contain between 2 and 5 values.")
    return list(dict.fromkeys(tags))


def _normalize_number(value: object, field_name: str, max_value: float) -> float:
    number = js_number(value)
    if number is None or not math.isfinite(number):
        raise InvalidModelOutputError(f"{field_name} must be a finite number.")
    if number < 0 or number > max_value:
        raise InvalidModelOutputError(f"{field_name} is outside the supported range.")
    return number


def _dimension(value: object) -> float | None:
    number = js_number(value)
    return number if number is not None and 0 <= number <= MAX_DIMENSION_CM else None


def _normalize_volume_estimate(value: object) -> VolumeEstimate:
    if not _is_record(value):
        raise InvalidModelOutputError("volume_estimate must be an object.")
    dimensions = value.get("dimensions_cm")
    if not _is_record(dimensions):
        raise InvalidModelOutputError("volume_estimate.dimensions_cm must be an object.")
    width = _dimension(dimensions.get("width"))
    height = _dimension(dimensions.get("height"))
    depth = _dimension(dimensions.get("depth"))
    if width is None or height is None or depth is None:
        raise InvalidModelOutputError("volume_estimate.dimensions_cm contains invalid values.")

    compressibility = _enum_value(
        value.get("compressibility"),
        COMPRESSIBILITY_VALUES,
        "volume_estimate.compressibility is invalid.",
    )
    confidence = js_number(value.get("confidence"))
    if confidence is None or confidence < 0 or confidence > 1:
        raise InvalidModelOutputError(
            "volume_estimate.confidence must be a number between 0 and 1."
        )
    return {
        "dimensionsCm": {"width": width, "height": height, "depth": depth},
        "compressibility": compressibility,
        "confidence": confidence,
    }


def _normalize_item(value: object) -> DetectedItem:
    if not _is_record(value):
        raise InvalidModelOutputError("Each detected item must be an object.")

    # The enum fields come first, then the other fields in the order TypeScript built the
    # item, so an item with several problems fails with the same message.
    size = _enum_value(value.get("size"), SIZES, "size is invalid.")
    color = _enum_value(value.get("color"), COLORS, "color is invalid.")
    material = _enum_value(value.get("material"), MATERIALS, "material is invalid.")
    orientation = _enum_value(value.get("orientation"), ORIENTATIONS, "orientation is invalid.")

    return {
        "box_2d": _normalize_box(value.get("box_2d")),
        "name": _normalize_text(value.get("name"), "name", MAX_NAME_LENGTH),
        "description": _normalize_text(
            value.get("description"), "description", MAX_DESCRIPTION_LENGTH
        ),
        "longDescription": _normalize_text(
            value.get("longDescription"), "longDescription", MAX_LONG_DESCRIPTION_LENGTH
        ),
        # Unknown categories become the default one instead of failing.
        "category": _find_option(value.get("category"), CATEGORIES) or DEFAULT_CATEGORY,
        "size": size,
        "tags": _normalize_tags(value.get("tags")),
        "color": color,
        "material": material,
        "weight": _normalize_number(value.get("weight"), "weight", MAX_WEIGHT_KG),
        "purchasePrice": _normalize_number(
            value.get("purchasePrice"), "purchasePrice", MAX_PURCHASE_PRICE_USD
        ),
        "volumeEstimate": _normalize_volume_estimate(value.get("volume_estimate")),
        "orientation": orientation,
    }


def parse_recognition_response(value: object) -> RecognitionOutput:
    """Validate parsed model output and normalize its items.

    Raises InvalidModelOutputError. One invalid item fails the whole response.
    """
    if not _is_record(value):
        raise InvalidModelOutputError("Recognition response must be an object.")
    items = value.get("items")
    if not isinstance(items, list):
        raise InvalidModelOutputError("Recognition response must contain an items array.")
    if len(items) > MAX_ITEMS:
        raise InvalidModelOutputError("Recognition response contains too many detected items.")

    # A missing and a null safety block both mean a normal result.
    safety_block = None
    raw_block = value.get("safetyBlock")
    if raw_block is not None:
        if not _is_record(raw_block):
            raise InvalidModelOutputError("safetyBlock must be an object.")
        reason = _enum_value(
            raw_block.get("reason"), SAFETY_REASONS, "safetyBlock reason is invalid."
        )
        message = raw_block.get("message")
        safety_block = SafetyBlock(reason, message if isinstance(message, str) else None)

    return RecognitionOutput([_normalize_item(item) for item in items], safety_block)
