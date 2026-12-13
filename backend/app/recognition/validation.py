"""Check the model's recognition output and drop the unusable items.

Only an unusable item is bad, and _normalize_item() says what that means. The other flaws are
repaired: unknown enum values become the defaults, or are left out of the colors, negative numbers
become 0, the quantity becomes a whole number from 1 to MAX_QUANTITY, text is trimmed and clipped,
and blank or repeated notes and functions are left out.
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
    MAX_COLORS,
    MAX_FUNCTION_LENGTH,
    MAX_FUNCTIONS_PER_ITEM,
    MAX_NAME_LENGTH,
    MAX_NOTE_LENGTH,
    MAX_NOTES_PER_ITEM,
    MAX_QUANTITY,
    Color,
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


def _normalize_notes(value: object) -> list[str]:
    if not isinstance(value, list):
        raise InvalidModelOutputError("notes must be an array.")
    notes = [_normalize_text(note, "note", MAX_NOTE_LENGTH) for note in value]
    # Blank notes and repeated ones are removed, because the item API refuses them.
    return list(dict.fromkeys(note for note in notes if note))[:MAX_NOTES_PER_ITEM]


def _normalize_functions(value: object) -> list[str]:
    """The functions, cleaned as the notes are. A missing or null list is an empty one, for a
    provider that ignores the schema's `required`."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise InvalidModelOutputError("functions must be an array.")
    functions = [_normalize_text(function, "function", MAX_FUNCTION_LENGTH) for function in value]
    return list(dict.fromkeys(function for function in functions if function))[
        :MAX_FUNCTIONS_PER_ITEM
    ]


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


def _normalize_quantity(value: object) -> int:
    """How many identical items the photo shows, a whole number from 1 to MAX_QUANTITY. A count
    that is missing, as in Before you buy's output, or no number is 1, a fraction is rounded, and a
    count beyond the bounds is clipped, so that the count never costs the item."""
    number = _finite_number(value)
    if number is None:
        return 1
    return min(MAX_QUANTITY, max(1, round(number)))


def _normalize_item(value: object) -> DetectedItem:
    """Normalize one item, or raise if it is bad.

    An item is bad when it is not an object, when a field is missing or has the wrong type, when
    a number is not finite, when its box does not describe an area within the image, or when it
    has no name. Unknown enum values become the defaults, or are left out of the colors, negative
    numbers become 0, the quantity is kept within its bounds, text is clipped, and blank or
    repeated notes and functions are left out.
    """
    if not _is_record(value):
        raise InvalidModelOutputError("Each detected item must be an object.")

    # The checks run in this order, so an item with several problems reports the first one.
    return DetectedItem(
        box_2d=_normalize_box(value.get("box_2d")),
        name=_normalize_name(value.get("name")),
        quantity=_normalize_quantity(value.get("quantity")),
        notes=_normalize_notes(value.get("notes")),
        functions=_normalize_functions(value.get("functions")),
        category=_find_option(value.get("category"), CATEGORIES) or DEFAULT_CATEGORY,
        colors=_normalize_colors(value.get("colors")),
        purchase_price=_normalize_number(value.get("purchasePrice"), "purchasePrice"),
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
