"""The JSON schema sent to the model as `response_format`.

It is a static dict, identical to the TypeScript schema, key order included. It is not
generated from Pydantic, because generated schemas bring in `$defs`, `$ref`, `title` keys and
`anyOf` wrappers that strict structured-output providers may reject.
"""

from typing import Any

from app.recognition.constants import (
    CATEGORIES,
    COLORS,
    COMPRESSIBILITY_VALUES,
    MATERIALS,
    ORIENTATIONS,
    SAFETY_REASONS,
    SIZES,
)

_VOLUME_ESTIMATE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["dimensions_cm", "compressibility", "confidence"],
    "properties": {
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
        "compressibility": {"type": "string", "enum": list(COMPRESSIBILITY_VALUES)},
        "confidence": {"type": "number"},
    },
}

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
                    "longDescription",
                    "category",
                    "tags",
                    "color",
                    "material",
                    "weight",
                    "size",
                    "purchasePrice",
                    "volume_estimate",
                    "orientation",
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
                    "longDescription": {"type": "string"},
                    "category": {"type": "string", "enum": list(CATEGORIES)},
                    "size": {"type": "string", "enum": list(SIZES)},
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 2,
                        "maxItems": 5,
                    },
                    "color": {"type": "string", "enum": list(COLORS)},
                    "material": {"type": "string", "enum": list(MATERIALS)},
                    "weight": {"type": "number"},
                    "purchasePrice": {"type": "number"},
                    "volume_estimate": _VOLUME_ESTIMATE_SCHEMA,
                    "orientation": {"type": "string", "enum": list(ORIENTATIONS)},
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
