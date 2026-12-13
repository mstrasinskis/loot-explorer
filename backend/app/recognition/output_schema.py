"""The JSON schema sent to the model as `response_format`.

It is a static dict, not generated from Pydantic, because generated schemas bring in `$defs`,
`$ref`, `title` keys and `anyOf` wrappers that strict structured-output providers may reject.
"""

from typing import Any

from app.catalog.fields import CATEGORIES, COLORS, MAX_COLORS
from app.functions.prompt import MAX_FUNCTIONS
from app.recognition.constants import MAX_NOTES, MIN_NOTES, SAFETY_REASONS

_ITEM_PROPERTIES: dict[str, Any] = {
    "box_2d": {
        "type": "array",
        "description": "Bounding box corners [ymin, xmin, ymax, xmax] on a normalized 0-1000 scale; ymax must exceed ymin and xmax must exceed xmin.",
        "items": {"type": "number"},
        "minItems": 4,
        "maxItems": 4,
    },
    "name": {"type": "string"},
    "notes": {
        "type": "array",
        "items": {"type": "string"},
        "minItems": MIN_NOTES,
        "maxItems": MAX_NOTES,
    },
    "functions": {
        "type": "array",
        "items": {"type": "string"},
        "minItems": 0,
        "maxItems": MAX_FUNCTIONS,
    },
    "category": {"type": "string", "enum": list(CATEGORIES)},
    "colors": {
        "type": "array",
        "items": {"type": "string", "enum": list(COLORS)},
        "minItems": 1,
        "maxItems": MAX_COLORS,
    },
    "purchasePrice": {"type": "number"},
}
# Right after the name, so that the model counts before it describes and prices one of them. No
# bounds: the parser keeps the count within the item API's.
_QUANTITY: dict[str, Any] = {"type": "integer"}


def _schema(item_properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["items", "safetyBlock"],
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": list(item_properties),
                    "properties": item_properties,
                },
            },
            "safetyBlock": {
                "anyOf": [
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["reason", "message"],
                        "properties": {
                            "reason": {"type": "string", "enum": list(SAFETY_REASONS)},
                            "message": {"type": "string"},
                        },
                    },
                    {"type": "null"},
                ],
            },
        },
    }


# The capture's, with the quantity of identical items
OUTPUT_SCHEMA: dict[str, Any] = _schema(
    {"box_2d": _ITEM_PROPERTIES["box_2d"], "name": _ITEM_PROPERTIES["name"], "quantity": _QUANTITY}
    | _ITEM_PROPERTIES
)
# Before you buy's, without a quantity: a thing to buy is one, and its parsed items count one.
BEFORE_YOU_BUY_OUTPUT_SCHEMA: dict[str, Any] = _schema(_ITEM_PROPERTIES)
