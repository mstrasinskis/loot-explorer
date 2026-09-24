"""Parse and normalize the model's recognition output.

A port of the TypeScript validation, which the golden validation cases pin, with one deliberate
change: only an unusable item is bad, and it is dropped instead of failing the whole response.
_normalize_item() defines a bad item, and tests/test_recognition_parity.py lists the golden cases
the change alters. Numbers come back as floats, the doubles JavaScript held.
"""

import math
from dataclasses import dataclass
from typing import TypeGuard

from app.recognition.constants import (
    BOX_SCALE,
    CATEGORIES,
    COLORS,
    COMPRESSIBILITY_VALUES,
    DEFAULT_CATEGORY,
    DEFAULT_COLOR,
    DEFAULT_COMPRESSIBILITY,
    DEFAULT_MATERIAL,
    DEFAULT_ORIENTATION,
    DEFAULT_SIZE,
    MATERIALS,
    MAX_DESCRIPTION_LENGTH,
    MAX_LONG_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    ORIENTATIONS,
    SAFETY_REASONS,
    SIZES,
    SafetyReason,
)
from app.recognition.js_compat import collapse_js_whitespace, js_number, js_trim
from app.recognition.schemas import DetectedItem
from app.schemas import DimensionsCm, VolumeEstimate


@dataclass(frozen=True)
class SafetyBlock:
    reason: SafetyReason
    message: str | None


@dataclass(frozen=True)
class RecognitionOutput:
    items: list[DetectedItem]
    safety_block: SafetyBlock | None
    # The bad items left out of `items`.
    dropped_items: int


class InvalidModelOutputError(ValueError):
    """The model output is not a valid recognition response. The message says why."""


def _is_record(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _find_option[T: str](value: object, options: tuple[T, ...]) -> T | None:
    for option in options:
        if value == option:
            return option
    return None


def _normalize_text(value: object, field_name: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise InvalidModelOutputError(f"{field_name} must be a string.")
    return collapse_js_whitespace(js_trim(value))[:max_length]


def _normalize_name(value: object) -> str:
    name = _normalize_text(value, "name", MAX_NAME_LENGTH)
    if not name:
        raise InvalidModelOutputError("name is required.")
    return name


def _normalize_box(value: object) -> tuple[float, float, float, float]:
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
    return (ymin, xmin, ymax, xmax)


def _normalize_tags(value: object) -> list[str]:
    if not isinstance(value, list):
        raise InvalidModelOutputError("tags must be an array.")
    tags = [_normalize_text(tag, "tag", MAX_TAG_LENGTH).lower() for tag in value]
    # Empty tags and duplicates are removed.
    return list(dict.fromkeys(tag for tag in tags if tag))[:MAX_TAGS]


def _normalize_number(value: object, field_name: str) -> float:
    """A finite number. Negative values become 0."""
    number = js_number(value)
    if number is None or not math.isfinite(number):
        raise InvalidModelOutputError(f"{field_name} must be a finite number.")
    return max(0.0, number)


def _dimension(value: object) -> float | None:
    number = js_number(value)
    return max(0.0, number) if number is not None and math.isfinite(number) else None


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

    compressibility = _find_option(value.get("compressibility"), COMPRESSIBILITY_VALUES)
    confidence = _normalize_number(value.get("confidence"), "volume_estimate.confidence")
    return VolumeEstimate(
        dimensions_cm=DimensionsCm(width=width, height=height, depth=depth),
        compressibility=compressibility or DEFAULT_COMPRESSIBILITY,
        confidence=min(1.0, confidence),
    )


def _normalize_item(value: object) -> DetectedItem:
    """Normalize one item, or raise if it is bad.

    An item is bad when it is not an object, when a field is missing or has the wrong type, when
    a number is not finite, when its box does not describe an area within the image, or when it
    has no name. Unknown enum values become the defaults, negative numbers become 0, a confidence
    over 1 becomes 1, and text is clipped.
    """
    if not _is_record(value):
        raise InvalidModelOutputError("Each detected item must be an object.")

    # Keyword arguments are evaluated in order. The checks that can fail run in the order
    # TypeScript ran them, so an item with several problems fails with the same message.
    return DetectedItem(
        box_2d=_normalize_box(value.get("box_2d")),
        name=_normalize_name(value.get("name")),
        description=_normalize_text(
            value.get("description"), "description", MAX_DESCRIPTION_LENGTH
        ),
        long_description=_normalize_text(
            value.get("longDescription"), "longDescription", MAX_LONG_DESCRIPTION_LENGTH
        ),
        category=_find_option(value.get("category"), CATEGORIES) or DEFAULT_CATEGORY,
        size=_find_option(value.get("size"), SIZES) or DEFAULT_SIZE,
        tags=_normalize_tags(value.get("tags")),
        color=_find_option(value.get("color"), COLORS) or DEFAULT_COLOR,
        material=_find_option(value.get("material"), MATERIALS) or DEFAULT_MATERIAL,
        weight=_normalize_number(value.get("weight"), "weight"),
        purchase_price=_normalize_number(value.get("purchasePrice"), "purchasePrice"),
        volume_estimate=_normalize_volume_estimate(value.get("volume_estimate")),
        orientation=_find_option(value.get("orientation"), ORIENTATIONS) or DEFAULT_ORIENTATION,
    )


def parse_recognition_response(value: object) -> RecognitionOutput:
    """Validate parsed model output, normalize its items and drop the bad ones.

    Raises InvalidModelOutputError when the response itself is invalid, or when every item is
    bad. The error is then the first item's.
    """
    if not _is_record(value):
        raise InvalidModelOutputError("Recognition response must be an object.")
    items = value.get("items")
    if not isinstance(items, list):
        raise InvalidModelOutputError("Recognition response must contain an items array.")

    # A missing and a null safety block both mean a normal result.
    safety_block = None
    raw_block = value.get("safetyBlock")
    if raw_block is not None:
        if not _is_record(raw_block):
            raise InvalidModelOutputError("safetyBlock must be an object.")
        reason = _find_option(raw_block.get("reason"), SAFETY_REASONS)
        if reason is None:
            raise InvalidModelOutputError("safetyBlock reason is invalid.")
        message = raw_block.get("message")
        safety_block = SafetyBlock(reason, message if isinstance(message, str) else None)

    normalized: list[DetectedItem] = []
    errors: list[InvalidModelOutputError] = []
    for item in items:
        try:
            normalized.append(_normalize_item(item))
        except InvalidModelOutputError as error:
            errors.append(error)
    if errors and not normalized:
        raise errors[0]
    return RecognitionOutput(normalized, safety_block, dropped_items=len(errors))
