"""Check the model's recognition output and drop the unusable items.

Only an unusable item is bad, and _normalize_item() says what that means. The other flaws are
repaired: unknown enum values become the defaults, or are left out of the colors, negative numbers
become 0, and text is trimmed and clipped.
"""

import math
import re
from dataclasses import dataclass
from typing import TypeGuard

from app.catalog.fields import (
    CATEGORIES,
    COLORS,
    DEFAULT_CATEGORY,
    DEFAULT_COLOR,
    DEFAULT_MATERIAL,
    MATERIALS,
    MAX_COLORS,
    MAX_DESCRIPTION_LENGTH,
    MAX_NAME_LENGTH,
    MAX_TAG_LENGTH,
    MAX_TAGS,
    Color,
    DimensionsCm,
)
from app.recognition.constants import BOX_SCALE, SAFETY_REASONS, SafetyReason
from app.recognition.schemas import DetectedItem

_WHITESPACE = re.compile(r"\s+")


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


def _finite_number(value: object) -> float | None:
    """The value as a float if it is a finite number. A bool is not a number."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return None
    return float(value)


def _normalize_text(value: object, field_name: str, max_length: int) -> str:
    if not isinstance(value, str):
        raise InvalidModelOutputError(f"{field_name} must be a string.")
    return _WHITESPACE.sub(" ", value.strip())[:max_length]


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
        number = _finite_number(entry)
        if number is None:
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


def _normalize_colors(value: object) -> list[Color]:
    """The known colors in their order, each once and at most MAX_COLORS of them, or the
    default when none is known."""
    if not isinstance(value, list):
        raise InvalidModelOutputError("colors must be an array.")
    known = [color for color in (_find_option(entry, COLORS) for entry in value) if color]
    return list(dict.fromkeys(known))[:MAX_COLORS] or [DEFAULT_COLOR]


def _normalize_number(value: object, field_name: str) -> float:
    """A finite number. Negative values become 0."""
    number = _finite_number(value)
    if number is None:
        raise InvalidModelOutputError(f"{field_name} must be a finite number.")
    return max(0.0, number)


def _dimension(value: object) -> float | None:
    number = _finite_number(value)
    return None if number is None else max(0.0, number)


def _normalize_dimensions(value: object) -> DimensionsCm:
    if not _is_record(value):
        raise InvalidModelOutputError("dimensions_cm must be an object.")
    width = _dimension(value.get("width"))
    height = _dimension(value.get("height"))
    depth = _dimension(value.get("depth"))
    if width is None or height is None or depth is None:
        raise InvalidModelOutputError("dimensions_cm contains invalid values.")
    return DimensionsCm(width=width, height=height, depth=depth)


def _normalize_item(value: object) -> DetectedItem:
    """Normalize one item, or raise if it is bad.

    An item is bad when it is not an object, when a field is missing or has the wrong type, when
    a number is not finite, when its box does not describe an area within the image, or when it
    has no name. Unknown enum values become the defaults, or are left out of the colors, negative
    numbers become 0, and text is clipped.
    """
    if not _is_record(value):
        raise InvalidModelOutputError("Each detected item must be an object.")

    # The checks run in this order, so an item with several problems reports the first one.
    return DetectedItem(
        box_2d=_normalize_box(value.get("box_2d")),
        name=_normalize_name(value.get("name")),
        description=_normalize_text(
            value.get("description"), "description", MAX_DESCRIPTION_LENGTH
        ),
        category=_find_option(value.get("category"), CATEGORIES) or DEFAULT_CATEGORY,
        tags=_normalize_tags(value.get("tags")),
        colors=_normalize_colors(value.get("colors")),
        material=_find_option(value.get("material"), MATERIALS) or DEFAULT_MATERIAL,
        weight=_normalize_number(value.get("weight"), "weight"),
        purchase_price=_normalize_number(value.get("purchasePrice"), "purchasePrice"),
        dimensions_cm=_normalize_dimensions(value.get("dimensions_cm")),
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
