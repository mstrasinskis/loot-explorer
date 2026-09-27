"""The recognition code against its golden fixtures.

The prompt, the output schema and the request body are snapshots of this code. A deliberate
change to one of them regenerates its snapshot in the same commit, with
`uv run pytest tests/test_recognition_parity.py --update-golden`, so the diff shows the change.
The validation and service cases are the outputs of the TypeScript implementation and stay as
they are: the lists below hold what deliberate changes altered.
"""

import base64
import json
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.recognition.js_compat import JsonParseError, parse_json
from app.recognition.model_catalog import (
    DEFAULT_RECOGNITION_MODEL,
    RECOGNITION_MODELS,
    supports_temperature,
)
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.schemas import DetectedItem
from app.recognition.validation import (
    InvalidModelOutputError,
    RecognitionOutput,
    parse_recognition_response,
)
from tests.conftest import TEST_API_KEY
from tests.golden import GOLDEN_DIR, load_golden, save_golden
from tests.helpers import (
    ITEM_OUTPUT,
    OPENROUTER_URL,
    PNG_BYTES,
    completion,
    model_output,
    post_image,
)

VALIDATION_CASES = load_golden("validation_cases.json")
SERVICE_CASES = load_golden("service_cases.json")

# Golden cases that deliberate changes altered. The case files are never edited, so the new
# expectations live here.
#
# Dropping bad items: TypeScript failed the whole response on any invalid item, and limits and
# unknown enum values made an item invalid. Now only an unusable item is bad, and it is dropped.
#
# Removed fields: the fields in REMOVED_FIELDS are gone from the output. The cases still hold
# them, so the tests take them out of the expected items, and a bad value in one is ignored.
REMOVED_FIELDS = ("orientation", "longDescription")


def without_removed_fields(item: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in item.items() if key not in REMOVED_FIELDS}


def typescript_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items TypeScript built, without the fields that are gone."""
    return [without_removed_fields(item) for item in items]


# Cases that now pass. Each lists, per input item, the values that the result changes. The other
# values pass through as the model gave them.
NOW_VALID: dict[str, list[dict[str, Any]]] = {
    # The limits that are gone: lengths, tag counts, number ranges, box sides and the item count.
    "name_over_limit": [{}],
    "name_limit_counts_utf16_units_over": [{}],
    "description_over_limit": [{}],
    "tags_one": [{}],
    "tags_six": [{}],
    "tags_empty": [{}],
    "tag_over_limit": [{}],
    "weight_over_limit": [{}],
    "purchase_price_over_limit": [{}],
    "volume_width_over_limit": [{}],
    "box_height_below_8_units": [{}],
    "box_width_below_8_units": [{}],
    "items_over_limit": [{}] * 25,
    # Empty descriptions are kept, and empty tags are removed.
    "description_checked_before_long_description": [{}],
    "tag_empty": [{"tags": ["tote"]}],
    # Negative numbers become 0, and the confidence is clamped to 0-1.
    "weight_negative": [{"weight": 0}],
    "purchase_price_negative": [{"purchasePrice": 0}],
    "tags_checked_before_weight": [{"weight": 0}],
    "weight_checked_before_price": [{"weight": 0, "purchasePrice": 0}],
    "volume_height_negative": [{"volume_estimate": {"dimensions_cm": {"height": 0}}}],
    "volume_confidence_over_one": [{"volume_estimate": {"confidence": 1}}],
    "volume_confidence_negative": [{"volume_estimate": {"confidence": 0}}],
    # Unknown enum values become the defaults.
    "size_invalid": [{"size": "M"}],
    "size_lowercase": [{"size": "M"}],
    "size_array": [{"size": "M"}],
    "size_missing": [{"size": "M"}],
    "size_checked_before_box": [{"size": "M"}],
    "size_checked_before_color": [{"size": "M", "color": "multicolor"}],
    "color_invalid": [{"color": "multicolor"}],
    "color_uppercase": [{"color": "multicolor"}],
    "color_object": [{"color": "multicolor"}],
    "color_missing": [{"color": "multicolor"}],
    "color_checked_before_material": [{"color": "multicolor", "material": "mixed"}],
    "material_invalid": [{"material": "mixed"}],
    "material_missing": [{"material": "mixed"}],
    "material_checked_before_orientation": [{"material": "mixed"}],
    "volume_compressibility_invalid": [{"volume_estimate": {"compressibility": "none"}}],
    "volume_compressibility_uppercase": [{"volume_estimate": {"compressibility": "none"}}],
    "volume_compressibility_array": [{"volume_estimate": {"compressibility": "none"}}],
    "volume_compressibility_missing": [{"volume_estimate": {"compressibility": "none"}}],
    "one_invalid_item_fails_all": [{}, {"color": "multicolor"}],
    "safety_block_with_invalid_items": [{"color": "multicolor"}],
    # A removed field is ignored, whatever its value.
    "orientation_invalid": [{}],
    "orientation_missing": [{}],
    "long_description_over_limit": [{}],
    "long_description_missing": [{}],
    "long_description_checked_before_tags": [{}],
}
# Cases that still fail, with another message. The check that failed first is gone, or it is the
# confidence check, which now clamps a number to 0-1 and rejects only a value that is not a finite
# number.
NEW_ERRORS = {
    "box_checked_before_name": "name is required.",
    "orientation_checked_before_name": "name is required.",
    "price_checked_before_volume": "volume_estimate must be an object.",
    "items_over_limit_checked_first": "Each detected item must be an object.",
    "volume_confidence_string": "volume_estimate.confidence must be a finite number.",
    "volume_confidence_boolean": "volume_estimate.confidence must be a finite number.",
    "volume_confidence_missing": "volume_estimate.confidence must be a finite number.",
}
# The service case whose only item has an unknown color, which now becomes the default.
NOW_SUCCEEDS = {"json_failing_validation": [{"color": "multicolor"}]}

UNCHANGED_VALIDATION_CASES = [
    case for case in VALIDATION_CASES if case["name"] not in NOW_VALID.keys() | NEW_ERRORS.keys()
]
UNCHANGED_SERVICE_CASES = [case for case in SERVICE_CASES if case["name"] not in NOW_SUCCEEDS]


def test_prompt_is_the_snapshot(update_golden: bool) -> None:
    path = GOLDEN_DIR / "prompt.txt"
    if update_golden:
        path.write_bytes(build_recognition_prompt().encode())

    assert build_recognition_prompt().encode() == path.read_bytes()


def test_output_schema_is_the_snapshot_including_key_order(update_golden: bool) -> None:
    if update_golden:
        save_golden("output_schema.json", OUTPUT_SCHEMA)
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
    result: dict[str, Any] = {"items": [item.model_dump(mode="json") for item in output.items]}
    if output.safety_block is not None:
        block = output.safety_block
        result["safetyBlock"] = {"reason": block.reason}
        if block.message is not None:
            result["safetyBlock"]["message"] = block.message
    return result


def patched(value: Any, patch: Any) -> Any:
    """The value with the patch merged in, into nested objects too."""
    if isinstance(value, dict) and isinstance(patch, dict):
        return {**value, **{key: patched(value.get(key), change) for key, change in patch.items()}}
    return patch


def expected_result(output: dict[str, Any], patches: list[dict[str, Any]]) -> dict[str, Any]:
    """The result for model output whose items need only the given patches."""
    items = [
        DetectedItem.model_validate(patched(item, patch)).model_dump(mode="json")
        for item, patch in zip(output["items"], patches, strict=True)
    ]
    result: dict[str, Any] = {"items": items}
    if output.get("safetyBlock") is not None:
        result["safetyBlock"] = output["safetyBlock"]
    return result


@pytest.mark.parametrize(
    "case", UNCHANGED_VALIDATION_CASES, ids=[case["name"] for case in UNCHANGED_VALIDATION_CASES]
)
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
        result = expected["result"] | {"items": typescript_items(expected["result"]["items"])}
        assert as_typescript_result(parse_recognition_response(value)) == result
    else:
        with pytest.raises(InvalidModelOutputError) as error:
            parse_recognition_response(value)
        assert str(error.value) == expected["error"]


@pytest.mark.parametrize("name", [*NOW_VALID, *NEW_ERRORS])
def test_validation_differs_from_typescript_on_purpose(name: str) -> None:
    [value] = [case["input"] for case in VALIDATION_CASES if case["name"] == name]

    if name in NOW_VALID:
        result = as_typescript_result(parse_recognition_response(value))
        assert result == expected_result(value, NOW_VALID[name])
    else:
        with pytest.raises(InvalidModelOutputError) as error:
            parse_recognition_response(value)
        assert str(error.value) == NEW_ERRORS[name]


def send_recognition(client: TestClient) -> httpx.Request:
    """Post a photo and return the request the backend sent to OpenRouter."""
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))
        )
        response = post_image(client)

    assert response.status_code == 200
    return route.calls.last.request


def test_request_body_is_the_snapshot(client: TestClient, update_golden: bool) -> None:
    body = json.loads(send_recognition(client).content)

    image = body["messages"][0]["content"][1]["image_url"]
    assert image["url"] == f"data:image/png;base64,{base64.b64encode(PNG_BYTES).decode()}"
    image["url"] = "<image data URL>"
    if update_golden:
        save_golden("request_body.json", body)
    assert body == load_golden("request_body.json")
    # Strict structured output follows the schema's key order, so it must survive the trip.
    sent_schema = body["response_format"]["json_schema"]["schema"]
    assert json.dumps(sent_schema) == json.dumps(OUTPUT_SCHEMA)


def test_request_method_url_and_headers_match_the_sdk(client: TestClient) -> None:
    golden = load_golden("request_headers.json")

    request = send_recognition(client)

    assert request.method == golden["method"]
    assert str(request.url) == golden["url"]
    for name, value in golden["headers"].items():
        assert request.headers[name] == value.replace("<api key>", TEST_API_KEY)


def canned_response(response: dict[str, Any]) -> httpx.Response:
    content = response["body_text"] if "body_text" in response else json.dumps(response["body"])
    return httpx.Response(response["status"], headers=response["headers"], content=content.encode())


@pytest.mark.parametrize(
    "case", UNCHANGED_SERVICE_CASES, ids=[case["name"] for case in UNCHANGED_SERVICE_CASES]
)
def test_recognize_matches_typescript(client: TestClient, case: dict[str, Any]) -> None:
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(return_value=canned_response(case["response"]))
        response = post_image(client)

    assert route.call_count == case["fetch_calls"]
    expected = case["backend"]
    typescript = case["typescript"]
    upstream_body = case["response"].get("body")
    upstream_usage = upstream_body.get("usage") if isinstance(upstream_body, dict) else None
    body = response.json()
    assert response.status_code == expected["status"]

    if typescript["ok"]:
        items = typescript_items(typescript["result"]["items"])
        assert set(body) == {"items", "usage"}
        assert body["items"] == items
        # Key order too, so the items look exactly like the ones TypeScript built.
        assert [list(item) for item in body["items"]] == [list(item) for item in items]
        if "usage" in expected:
            assert body["usage"] is None
        else:
            assert body["usage"] == {
                "model": DEFAULT_RECOGNITION_MODEL,
                "promptTokens": upstream_usage["prompt_tokens"],
                "completionTokens": upstream_usage["completion_tokens"],
                "totalTokens": typescript["result"]["totalTokenCount"],
                "costCents": typescript["result"]["totalCents"],
            }
    else:
        assert set(body) == {"error", "usage"}
        assert set(body["error"]) == {"code", "message", "details"}
        assert body["error"]["code"] == expected["code"]
        assert body["error"]["details"] is None
        if expected["billed"]:
            assert body["usage"]["totalTokens"] == upstream_usage["total_tokens"]
        else:
            assert body["usage"] is None


@pytest.mark.parametrize("name", NOW_SUCCEEDS)
def test_recognize_differs_from_typescript_on_purpose(client: TestClient, name: str) -> None:
    [upstream] = [case["response"] for case in SERVICE_CASES if case["name"] == name]
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(return_value=canned_response(upstream))
        response = post_image(client)

    assert response.status_code == 200
    output = parse_json(upstream["body"]["choices"][0]["message"]["content"])
    assert response.json()["items"] == expected_result(output, NOW_SUCCEEDS[name])["items"]
