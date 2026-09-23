"""The ported recognition code against the outputs of the TypeScript implementation."""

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
from app.recognition.validation import (
    InvalidModelOutputError,
    RecognitionOutput,
    parse_recognition_response,
)
from tests.conftest import TEST_API_KEY
from tests.golden import GOLDEN_DIR, load_golden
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
    result: dict[str, Any] = {"items": [item.model_dump(mode="json") for item in output.items]}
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


def send_recognition(client: TestClient) -> httpx.Request:
    """Post a photo and return the request the backend sent to OpenRouter."""
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))
        )
        response = post_image(client)

    assert response.status_code == 200
    return route.calls.last.request


def test_request_body_matches_the_sdk(client: TestClient) -> None:
    body = json.loads(send_recognition(client).content)

    image = body["messages"][0]["content"][1]["image_url"]
    assert image["url"] == f"data:image/png;base64,{base64.b64encode(PNG_BYTES).decode()}"
    image["url"] = "<image data URL>"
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


@pytest.mark.parametrize("case", SERVICE_CASES, ids=[case["name"] for case in SERVICE_CASES])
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
        assert set(body) == {"items", "usage"}
        assert body["items"] == typescript["result"]["items"]
        # Key order too, so the items look exactly like the ones TypeScript built.
        assert [list(item) for item in body["items"]] == [
            list(item) for item in typescript["result"]["items"]
        ]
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
        assert set(body["error"]) == {"code", "message"}
        assert body["error"]["code"] == expected["code"]
        if expected["billed"]:
            assert body["usage"]["totalTokens"] == upstream_usage["total_tokens"]
        else:
            assert body["usage"] is None
