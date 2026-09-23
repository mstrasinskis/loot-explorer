"""The ported recognition code against the outputs of the TypeScript implementation."""

import json
from typing import Any

import pytest

from app.recognition.js_compat import JsonParseError, parse_json
from app.recognition.model_catalog import (
    DEFAULT_RECOGNITION_MODEL,
    RECOGNITION_MODELS,
    supports_temperature,
)
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.validation import (
    InvalidModelOutputError,
    RecognitionOutput,
    parse_recognition_response,
)
from tests.golden import GOLDEN_DIR, load_golden

VALIDATION_CASES = load_golden("validation_cases.json")


def test_prompt_is_byte_identical() -> None:
    assert build_recognition_prompt().encode() == (GOLDEN_DIR / "prompt.txt").read_bytes()


def test_output_schema_is_identical_including_key_order() -> None:
    golden = load_golden("output_schema.json")

    assert golden == OUTPUT_SCHEMA
    assert json.dumps(golden) == json.dumps(OUTPUT_SCHEMA)


def test_model_catalog_has_the_same_models_and_flags() -> None:
    golden = load_golden("model_catalog.json")

    assert golden["default_model"] == DEFAULT_RECOGNITION_MODEL
    assert golden["models"] == [
        {"id": model, "supports_temperature": supports_temperature(model)}
        for model in RECOGNITION_MODELS
    ]


def as_typescript_result(output: RecognitionOutput) -> dict[str, Any]:
    """The shape parseRecognitionResponse() returned, without its undefined keys."""
    result: dict[str, Any] = {"items": output.items}
    if output.safety_block is not None:
        block = output.safety_block
        result["safetyBlock"] = {"reason": block.reason}
        if block.message is not None:
            result["safetyBlock"]["message"] = block.message
    return result


@pytest.mark.parametrize("case", VALIDATION_CASES, ids=[case["name"] for case in VALIDATION_CASES])
def test_validation_matches_typescript(case: dict[str, Any]) -> None:
    expected = case["expected"]
    if "text" in case:
        if expected.get("stage") == "json":
            with pytest.raises(JsonParseError):
                parse_json(case["text"])
            return
        value = parse_json(case["text"])
    else:
        value = case["input"]

    if expected["ok"]:
        assert as_typescript_result(parse_recognition_response(value)) == expected["result"]
    else:
        with pytest.raises(InvalidModelOutputError) as error:
            parse_recognition_response(value)
        assert str(error.value) == expected["error"]
