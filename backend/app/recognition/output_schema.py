"""The JSON schema sent to the model as `response_format`.

It is a static dict, not generated from Pydantic, because generated schemas bring in `$defs`,
`$ref`, `title` keys and `anyOf` wrappers that strict structured-output providers may reject.
"""

from typing import Any

from app.catalog.fields import CATEGORIES, COLORS, MATERIALS, MAX_COLORS
from app.recognition.constants import SAFETY_REASONS

OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items", "safetyBlock"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "box_2d",
                    "name",
                    "description",
                    "category",
                    "tags",
                    "colors",
                    "material",
                    "weight",
                    "purchasePrice",
                    "dimensions_cm",
                ],
                "properties": {
                    "box_2d": {
                        "type": "array",
                        "description": "Bounding box corners [ymin, xmin, ymax, xmax] on a normalized 0-1000 scale; ymax must exceed ymin and xmax must exceed xmin.",
                        "items": {"type": "number"},
                        "minItems": 4,
                        "maxItems": 4,
                    },
                    "name": {"type": "string"},
                    "description": {"type": "string"},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 2,
                        "maxItems": 5,
                    },
                    "colors": {
                        "type": "array",
                        "items": {"type": "string", "enum": list(COLORS)},
                        "minItems": 1,
                        "maxItems": MAX_COLORS,
                    },
                    "material": {"type": "string", "enum": list(MATERIALS)},
                    "weight": {"type": "number"},
                    "purchasePrice": {"type": "number"},
                    "dimensions_cm": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["width", "height", "depth"],
                        "properties": {
                            "width": {"type": "number"},
                            "height": {"type": "number"},
                            "depth": {"type": "number"},
                        },
                    },
                },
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
