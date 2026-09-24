"""Item normalization, ported from frontend/src/itemStore.ts and the domain files it calls.

The frontend keeps normalizing on read with the TypeScript, and the golden normalization cases
pin both sides to the same results. Items are JSON objects with the frontend's camelCase keys.
Like the TypeScript, the functions accept values of any type, because the 3b import reads
browser exports that can hold anything. Numbers that a normalizer checks come back as floats,
the doubles JavaScript held.
"""

import math
from typing import Literal, get_args

from app.recognition.constants import (
    CATEGORIES,
    COMPRESSIBILITY_VALUES,
    DEFAULT_CATEGORY,
    ORIENTATIONS,
    Category,
    Orientation,
)
from app.recognition.js_compat import js_number, js_round, js_trim

type JsonObject = dict[str, object]

PurchaseDateInput = Literal["unknown", "date", "owned-for"]
PURCHASE_DATE_INPUTS: tuple[PurchaseDateInput, ...] = get_args(PurchaseDateInput)
# LEGACY_PURCHASE_DATE_INPUT in the TypeScript, the fallback for unknown values.
LEGACY_PURCHASE_DATE_INPUT: PurchaseDateInput = "date"

# Days between uses, in the TypeScript's order. Zero means never.
ANNUAL_USAGE_FREQUENCY_OPTIONS: tuple[float, ...] = (
    0.0,
    487.0,
    182.63,
    91.31,
    60.88,
    30.44,
    14.0,
    7.0,
    3.5,
    2.0,
    1.0,
    0.25,
)
DEFAULT_ANNUAL_USAGE_FREQUENCY = 0.0
_ANNUAL_USAGE_FREQUENCY_EPSILON = 0.01

DEFAULT_ORIENTATION: Orientation = "neutral"
# storedIn of an item without a known storage location.
NO_STORED_IN_CONTAINER = ""

# ItemDetectedFieldKeys in frontend/src/db.ts: the fields of the recognition snapshot.
DETECTED_FIELDS = (
    "name",
    "description",
    "longDescription",
    "size",
    "tags",
    "color",
    "material",
    "weight",
    "category",
    "orientation",
)


def _option[T: str](value: object, options: tuple[T, ...], default: T) -> T:
    for option in options:
        if value == option:
            return option
    return default


def _finite_number(value: object) -> float | None:
    """The double of a number that Number.isFinite() accepts, else None."""
    number = js_number(value)
    return number if number is not None and math.isfinite(number) else None


def normalize_item_category(value: object) -> Category:
    return _option(value, CATEGORIES, DEFAULT_CATEGORY)


def normalize_item_orientation(value: object) -> Orientation:
    return _option(value, ORIENTATIONS, DEFAULT_ORIENTATION)


def normalize_purchase_date_input(value: object) -> PurchaseDateInput:
    return _option(value, PURCHASE_DATE_INPUTS, LEGACY_PURCHASE_DATE_INPUT)


def normalize_item_is_present(value: object) -> bool:
    return value is True


def normalize_item_purchase_price(purchase_price: object, is_present: bool) -> float:
    """A present costs nothing, and a price is never negative."""
    if is_present:
        return 0.0
    price = _finite_number(purchase_price)
    return max(0.0, price) if price is not None else 0.0


def normalize_annual_upkeep(value: object) -> float:
    """Rounded to a whole number as Math.round() rounds, and never negative."""
    number = js_number(value)
    if number is None:
        return 0.0
    return max(0.0, js_round(number if math.isfinite(number) else 0.0))


def normalize_annual_usage_frequency(value: object) -> float:
    """The first option within 0.01 of the value, else never."""
    number = _finite_number(value)
    if number is not None:
        for option in ANNUAL_USAGE_FREQUENCY_OPTIONS:
            if abs(option - number) < _ANNUAL_USAGE_FREQUENCY_EPSILON:
                return option
    return DEFAULT_ANNUAL_USAGE_FREQUENCY


def _seasonal_month(value: object) -> float:
    number = _finite_number(value)
    return number if number is not None and number >= 0 else 0.0


def normalize_usage_frequency_input(value: object) -> JsonObject:
    """A seasonal input needs 12 months. A month that is not a number of days becomes 0."""
    if isinstance(value, dict):
        mode = value.get("mode")
        if mode in ("never", "stable"):
            return {"mode": mode}
        months = value.get("months")
        if mode == "seasonal" and isinstance(months, list) and len(months) == 12:
            return {"mode": "seasonal", "months": [_seasonal_month(month) for month in months]}
    return {"mode": "never"}


def normalize_stored_in(value: object) -> str:
    """The container's item ID, trimmed as JavaScript trims."""
    return js_trim(value) if isinstance(value, str) else NO_STORED_IN_CONTAINER


def normalize_is_container(value: object) -> bool:
    return value is True


def default_volume_estimate() -> JsonObject:
    """DEFAULT_VOLUME_ESTIMATE, as a new object each time."""
    return {
        "dimensionsCm": {"width": 0.0, "height": 0.0, "depth": 0.0},
        "compressibility": "none",
        "confidence": 0.0,
    }


def _dimension(value: object) -> float | None:
    number = js_number(value)
    return number if number is not None and number >= 0 else None


def normalize_item_volume_estimate(value: object) -> JsonObject:
    """The default unless all three dimensions and the compressibility are valid."""
    if not isinstance(value, dict):
        return default_volume_estimate()
    dimensions = value.get("dimensionsCm")
    if not isinstance(dimensions, dict):
        return default_volume_estimate()
    width, height, depth = (_dimension(dimensions.get(key)) for key in ("width", "height", "depth"))
    compressibility = value.get("compressibility")
    if width is None or height is None or depth is None:
        return default_volume_estimate()
    if compressibility not in COMPRESSIBILITY_VALUES:
        return default_volume_estimate()
    confidence = js_number(value.get("confidence"))
    return {
        "dimensionsCm": {"width": width, "height": height, "depth": depth},
        "compressibility": compressibility,
        "confidence": confidence if confidence is not None and 0 <= confidence <= 1 else 0.5,
    }


def create_detected_snapshot(item: JsonObject) -> JsonObject:
    """The recognition fields, frozen when the item is created.

    A field the item lacks stays absent, as an undefined one disappears from JSON.
    """
    snapshot = {key: item[key] for key in DETECTED_FIELDS if key in item}
    snapshot["tags"] = list(item["tags"])
    snapshot["orientation"] = normalize_item_orientation(item.get("orientation"))
    return snapshot


def normalize_item(item: JsonObject, now_ms: float) -> JsonObject:
    """normalizeItem(). `now_ms` stands in for Date.now(), the last fallback for lastEditedTime.

    Keys it does not know pass through, and the legacy isDead field is dropped. It leaves size,
    purchaseDate, creationTime and the detected snapshot as they are.
    """
    is_present = normalize_item_is_present(item.get("isPresent"))
    last_edited_time = _finite_number(item.get("lastEditedTime"))
    if last_edited_time is None:
        creation_time = _finite_number(item.get("creationTime"))
        last_edited_time = creation_time if creation_time is not None else now_ms
    stored_in = normalize_stored_in(item.get("storedIn"))
    weight = js_number(item.get("weight"))
    detected = item["detected"]

    return {key: value for key, value in item.items() if key != "isDead"} | {
        "isPresent": is_present,
        "detected": {**detected, "tags": list(detected["tags"])},
        "lastEditedTime": last_edited_time,
        "purchaseDateInput": normalize_purchase_date_input(item.get("purchaseDateInput")),
        "purchasePrice": normalize_item_purchase_price(item.get("purchasePrice"), is_present),
        "annualUpkeep": normalize_annual_upkeep(item.get("annualUpkeep")),
        "annualUsageFrequency": normalize_annual_usage_frequency(item.get("annualUsageFrequency")),
        "usageFrequencyInput": normalize_usage_frequency_input(item.get("usageFrequencyInput")),
        "storedIn": NO_STORED_IN_CONTAINER if stored_in == item.get("id") else stored_in,
        "isContainer": normalize_is_container(item.get("isContainer")),
        "category": normalize_item_category(item.get("category")),
        "weight": weight if weight is not None else 0.0,
        "volumeEstimate": normalize_item_volume_estimate(item.get("volumeEstimate")),
        "orientation": normalize_item_orientation(item.get("orientation")),
    }
