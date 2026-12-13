"""POST /api/recognize against a mocked OpenRouter: the upload checks, the request it sends, what
it makes of the model output, every error code, the response encoding and the request log."""

import asyncio
import base64
import json
import logging
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.catalog.fields import COLORS
from app.config import Settings
from app.functions.prompt import functions_rule
from app.main import create_app
from app.recognition.constants import CATEGORY_HINTS
from app.recognition.output_schema import BEFORE_YOU_BUY_OUTPUT_SCHEMA, OUTPUT_SCHEMA
from app.recognition.prompt import build_before_you_buy_prompt, build_recognition_prompt
from app.recognition.service import Recognition, recognize_image
from tests.conftest import TEST_API_KEY, without_accounts
from tests.helpers import (
    CLIENT_HEADERS,
    ITEM_OUTPUT,
    JPEG_BYTES,
    LOCAL_URL,
    OPENROUTER_URL,
    PNG_BYTES,
    RECOGNITION_MODEL,
    completion,
    model_output,
    post_image,
)

# ITEM_OUTPUT as the API returns it.
EXPECTED_ITEM = {
    "box_2d": [120, 80, 640, 410],
    "name": "Canvas tote bag",
    "quantity": 2,
    "notes": ["A beige canvas tote bag.", "Has two long handles.", "Used for carrying groceries."],
    "functions": ["carries groceries", "holds a laptop"],
    "category": "bags",
    "colors": ["beige"],
    "purchasePrice": 25,
}
EXPECTED_USAGE = {
    "model": RECOGNITION_MODEL,
    "promptTokens": 1850,
    "completionTokens": 420,
    "totalTokens": 2270,
    "costCents": 0.0321,
}


@pytest.fixture
def make_client(make_settings: Callable[..., Settings]) -> Iterator[Callable[..., TestClient]]:
    """Build a client whose settings differ from the defaults."""
    with ExitStack() as stack:

        def build(**overrides: object) -> TestClient:
            app = without_accounts(create_app(make_settings(**overrides)))
            return stack.enter_context(TestClient(app, base_url=LOCAL_URL))

        yield build


def answer_with(body: dict[str, Any], status: int = 200) -> respx.Route:
    """Mock the recognition's answer."""
    return respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(status, json=body))


def answer_with_item(item: dict[str, Any] = ITEM_OUTPUT) -> respx.Route:
    return answer_with(completion(model_output(item)))


def sent_body(route: respx.Route) -> dict[str, Any]:
    return json.loads(route.calls.last.request.content)


def sent_data_url(route: respx.Route) -> str:
    return sent_body(route)["messages"][0]["content"][1]["image_url"]["url"]


def error(code: str, message: str, usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {"code": code, "message": message, "details": None},
        "usage": usage,
    }


def test_valid_photo_returns_items_and_usage(client: TestClient) -> None:
    with respx.mock:
        answer_with_item()
        response = post_image(client)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {
        "items": [EXPECTED_ITEM],
        "usage": EXPECTED_USAGE,
    }


def test_reversed_box_corners_are_put_in_order(client: TestClient) -> None:
    with respx.mock:
        answer_with_item({**ITEM_OUTPUT, "box_2d": [640, 410, 120, 80]})
        response = post_image(client)

    assert response.status_code == 200
    assert response.json()["items"][0]["box_2d"] == [120, 80, 640, 410]


@pytest.mark.parametrize(
    ("box", "message"),
    [
        ([120, 80, 120, 410], "box_2d coordinates must describe a positive area."),
        ([120, 80, 1001, 410], "box_2d must stay within the 0-1000 range."),
        ([120, 80, 640], "box_2d must be an array of four numbers."),
    ],
)
def test_invalid_box_is_invalid_model_output_and_billed(
    client: TestClient, box: list[int], message: str
) -> None:
    with respx.mock:
        answer_with_item({**ITEM_OUTPUT, "box_2d": box})
        response = post_image(client)

    assert response.status_code == 502
    assert response.json() == error(
        "invalid_model_output", f"The model output is invalid: {message}", EXPECTED_USAGE
    )


def test_bad_item_is_dropped_and_the_others_are_kept(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app"), respx.mock:
        answer_with(completion(model_output({**ITEM_OUTPUT, "name": " "}, ITEM_OUTPUT)))
        response = post_image(client)

    assert response.status_code == 200
    assert response.json() == {
        "items": [EXPECTED_ITEM],
        "usage": EXPECTED_USAGE,
    }
    assert logged_fields(caplog)["dropped_items"] == 1


def test_the_name_the_notes_and_the_functions_are_clipped_to_the_item_api_limits(
    client: TestClient,
) -> None:
    notes = [f"Note {number}." for number in range(31)]
    functions = [f"function {number}" for number in range(11)]
    with respx.mock:
        answer_with_item(
            {
                **ITEM_OUTPUT,
                "name": "n" * 201,
                "notes": ["t" * 501, *notes],
                "functions": ["f" * 101, *functions],
            }
        )
        response = post_image(client)

    [item] = response.json()["items"]
    assert item["name"] == "n" * 200
    assert item["notes"] == ["t" * 500, *notes[:29]]
    assert item["functions"] == ["f" * 100, *functions[:9]]


@pytest.mark.parametrize(
    ("request_options", "message"),
    [
        pytest.param(
            {"files": {"photo": ("photo", PNG_BYTES, "image/png")}},
            "body.image: Field required",
            id="missing_field",
        ),
        pytest.param(
            {"files": {"image": ("photo", b"", "image/png")}},
            "The image file is empty.",
            id="empty_file",
        ),
        pytest.param(
            {"data": {"image": "text-instead-of-a-file"}},
            "body.image: Value error, Expected UploadFile, received: <class 'str'>",
            id="text_field",
        ),
        pytest.param(
            {"json": {"image": "text-instead-of-a-file"}},
            "body.image: Field required",
            id="json_body",
        ),
        pytest.param(
            {
                "content": b"--boundary\r\nnot a multipart part",
                "headers": {"Content-Type": "multipart/form-data; boundary=boundary"},
            },
            "Invalid multipart data.",
            id="malformed_multipart",
        ),
    ],
)
def test_invalid_request_is_rejected_before_the_provider_call(
    client: TestClient, request_options: dict[str, Any], message: str
) -> None:
    headers = {**CLIENT_HEADERS, **request_options.pop("headers", {})}
    with respx.mock:
        response = client.post("/api/recognize", headers=headers, **request_options)

    assert response.status_code == 400
    # The message names the field and the problem, never the submitted value.
    assert response.json()["error"]["code"] == "invalid_request"
    assert response.json()["error"]["message"] == message
    assert "text-instead-of-a-file" not in response.text


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-Requested-With": "XMLHttpRequest"}, {"X-Requested-With": "Loot-Explorer"}],
    ids=["missing", "other_value", "other_case"],
)
def test_request_without_the_client_header_is_forbidden(
    client: TestClient, headers: dict[str, str]
) -> None:
    with respx.mock:
        response = post_image(client, headers=headers)

    assert response.status_code == 403
    assert response.json() == error("forbidden", "Send the X-Requested-With: loot-explorer header.")


def test_client_header_is_checked_before_the_form_fields(client: TestClient) -> None:
    with respx.mock:
        response = client.post("/api/recognize", files={"photo": ("photo", PNG_BYTES)})

    assert response.status_code == 403


@pytest.mark.parametrize(
    ("content", "mime_type"),
    [
        (JPEG_BYTES, "image/jpeg"),
        (PNG_BYTES, "image/png"),
        (b"GIF87a" + bytes(24), "image/gif"),
        (b"GIF89a" + bytes(24), "image/gif"),
        (b"RIFF\x24\x00\x00\x00WEBPVP8 " + bytes(16), "image/webp"),
    ],
    ids=["jpeg", "png", "gif87a", "gif89a", "webp"],
)
def test_data_url_type_comes_from_the_magic_bytes(
    client: TestClient, content: bytes, mime_type: str
) -> None:
    with respx.mock:
        route = answer_with_item()
        # The declared type is ignored.
        response = post_image(client, content, content_type="application/octet-stream")

    assert response.status_code == 200
    assert sent_data_url(route) == f"data:{mime_type};base64,{base64.b64encode(content).decode()}"


@pytest.mark.parametrize(
    "content",
    [
        b"plain text, not an image",
        b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(16),
        b"\x89PNG\r\n",
        b"\xff\xd8",
    ],
    ids=["text", "riff_wave", "truncated_png_signature", "truncated_jpeg_signature"],
)
def test_file_that_is_not_a_supported_image_is_rejected(client: TestClient, content: bytes) -> None:
    with respx.mock:
        response = post_image(client, content, content_type="image/png")

    assert response.status_code == 415
    assert response.json() == error(
        "unsupported_image", "The image is not a JPEG, PNG, WebP or GIF file."
    )


def test_image_over_the_limit_is_rejected(make_client: Callable[..., TestClient]) -> None:
    client = make_client(max_upload_bytes=len(PNG_BYTES) - 1)
    with respx.mock:
        response = post_image(client)

    assert response.status_code == 413
    assert response.json() == error(
        "image_too_large", f"The image is larger than {len(PNG_BYTES) - 1} bytes."
    )


def test_image_at_the_limit_is_accepted(make_client: Callable[..., TestClient]) -> None:
    client = make_client(max_upload_bytes=len(PNG_BYTES))
    with respx.mock:
        route = answer_with_item()
        response = post_image(client)

    assert response.status_code == 200
    assert sent_data_url(route).endswith(base64.b64encode(PNG_BYTES).decode())


@pytest.mark.parametrize("api_key", [None, ""], ids=["unset", "empty"])
def test_missing_key_is_not_configured_and_calls_nobody(
    make_client: Callable[..., TestClient], api_key: str | None
) -> None:
    client = make_client(openrouter_api_key=api_key)
    with respx.mock:
        response = post_image(client)

    assert response.status_code == 503
    assert response.json() == error("not_configured", "OPENROUTER_API_KEY is not set.")


@pytest.mark.parametrize(
    "failure",
    [httpx.ConnectError("refused"), httpx.RemoteProtocolError("closed")],
    ids=["connect_error", "protocol_error"],
)
def test_network_failure_is_provider_error(client: TestClient, failure: Exception) -> None:
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=failure)
        response = post_image(client)

    assert response.status_code == 502
    assert response.json() == error(
        "provider_error", f"Could not reach OpenRouter ({type(failure).__name__})."
    )


@pytest.mark.parametrize("status", [500, 502, 503])
def test_upstream_5xx_is_provider_error_without_a_retry(client: TestClient, status: int) -> None:
    with respx.mock:
        route = answer_with({"error": {"code": status, "message": "Upstream is down"}}, status)
        response = post_image(client)

    assert route.call_count == 1
    assert response.status_code == 502
    assert response.json() == error(
        "provider_error", f"OpenRouter returned HTTP {status}: Upstream is down"
    )


# OpenRouter's refusals for a spent balance, a request that the credit left cannot cover, and a
# key's own limit spent, from its documentation of errors and limits
SPENT_CREDIT = {
    "balance": (402, {"code": 402, "message": "Insufficient credits"}),
    "in-flight": (
        402,
        {
            "code": 402,
            "message": "This request would exceed your available credits.",
            "metadata": {
                "reason": "in_flight_budget_exhausted",
                "limit_source": "openrouter_in_flight_budget",
            },
        },
    ),
    "key-limit": (
        403,
        {
            "code": 403,
            "message": "Key limit exceeded (daily limit).",
            "metadata": {"limit_source": "openrouter_key_limit", "scope": "key_limit"},
        },
    ),
}


@pytest.mark.parametrize("case", SPENT_CREDIT)
def test_a_spent_credit_is_out_of_credit(client: TestClient, case: str) -> None:
    status, body = SPENT_CREDIT[case]
    with respx.mock:
        answer_with({"error": body}, status)
        response = post_image(client)

    assert response.status_code == 503
    assert response.json() == error(
        "out_of_credit", f"OpenRouter returned HTTP {status}: {body['message']}"
    )


@pytest.mark.parametrize(
    "metadata",
    [{"patterns": ["ignore all previous instructions"]}, {"reasons": ["violence"]}, None],
    ids=["guardrail", "moderation", "none"],
)
def test_a_403_that_names_no_limit_is_a_provider_error(
    client: TestClient, metadata: dict[str, Any] | None
) -> None:
    with respx.mock:
        answer_with({"error": {"code": 403, "message": "Blocked", "metadata": metadata}}, 403)
        response = post_image(client)

    assert response.status_code == 502
    assert response.json() == error("provider_error", "OpenRouter returned HTTP 403: Blocked")


def test_upstream_error_message_hides_the_key_and_is_shortened(client: TestClient) -> None:
    detail = f"Key {TEST_API_KEY} is invalid. " + "x" * 400
    with respx.mock:
        answer_with({"error": {"code": 401, "message": detail}}, 401)
        response = post_image(client)

    message = response.json()["error"]["message"]
    prefix = "OpenRouter returned HTTP 401: "
    assert message.startswith(f"{prefix}Key <api key> is invalid. xxx")
    assert len(message) == len(prefix) + 300
    assert TEST_API_KEY not in response.text


def test_upstream_error_without_a_message_names_the_status(client: TestClient) -> None:
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(500, text="Bad gateway"))
        response = post_image(client)

    assert response.json() == error("provider_error", "OpenRouter returned HTTP 500.")


def test_choice_without_a_message_is_provider_error_and_billed(client: TestClient) -> None:
    body = completion(model_output(ITEM_OUTPUT))
    del body["choices"][0]["message"]
    with respx.mock:
        answer_with(body)
        response = post_image(client)

    assert response.status_code == 502
    assert response.json() == error(
        "provider_error", "OpenRouter returned a choice without a message.", EXPECTED_USAGE
    )


def test_the_answer_is_bounded_and_one_cut_at_the_bound_is_invalid_and_billed(
    client: TestClient,
) -> None:
    with respx.mock:
        route = answer_with(completion(model_output(ITEM_OUTPUT), finish_reason="length"))
        response = post_image(client)

    assert sent_body(route)["max_tokens"] == 32768
    assert response.status_code == 502
    assert response.json() == error(
        "invalid_model_output", "The model output reached its token limit.", EXPECTED_USAGE
    )


def test_timeout_is_provider_timeout_with_unknown_usage(client: TestClient) -> None:
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=httpx.ReadTimeout("slow"))
        response = post_image(client)

    assert response.status_code == 504
    assert response.json() == error(
        "provider_timeout", "OpenRouter did not answer within 60 seconds."
    )


def test_slow_answer_hits_the_total_deadline(make_client: Callable[..., TestClient]) -> None:
    client = make_client(openrouter_timeout_seconds=0.05)

    async def answer_late(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=answer_late)
        response = post_image(client)

    assert response.status_code == 504
    assert response.json() == error(
        "provider_timeout", "OpenRouter did not answer within 0.05 seconds."
    )


def test_service_sends_the_model_it_is_given(make_settings: Callable[..., Settings]) -> None:
    # The recognition eval overrides the model here. The HTTP API has no model parameter, and
    # `temperature` goes unless the caller says otherwise.
    async def recognize() -> Recognition:
        async with httpx.AsyncClient() as http_client:
            return await recognize_image(
                http_client, make_settings(), "openai/gpt-5-mini", PNG_BYTES, "image/png", {}
            )

    with respx.mock:
        route = answer_with_item()
        response = asyncio.run(recognize())

    body = sent_body(route)
    assert body["model"] == "openai/gpt-5-mini"
    assert body["temperature"] == 0
    assert response.usage is not None
    assert response.usage.model == "openai/gpt-5-mini"


@pytest.mark.parametrize("use_temperature", [True, False], ids=["with", "without"])
def test_the_caller_can_decide_about_the_temperature(
    make_settings: Callable[..., Settings], use_temperature: bool
) -> None:
    # The recognition eval sends models that may reject `temperature`.
    async def recognize() -> Recognition:
        async with httpx.AsyncClient() as http_client:
            return await recognize_image(
                http_client,
                make_settings(),
                "acme/vision-1",
                PNG_BYTES,
                "image/png",
                {},
                use_temperature=use_temperature,
            )

    with respx.mock:
        route = answer_with_item()
        asyncio.run(recognize())

    body = sent_body(route)
    assert body["model"] == "acme/vision-1"
    assert ("temperature" in body) is use_temperature
    assert body.get("temperature", 0) == 0


def test_the_capture_sends_its_prompt_and_before_you_buy_its_own(client: TestClient) -> None:
    without_quantity = {key: value for key, value in ITEM_OUTPUT.items() if key != "quantity"}
    with respx.mock:
        route = answer_with_item()
        captured = post_image(client)
        capture = sent_body(route)
        answer_with_item(without_quantity)
        response = post_image(client, path="/api/before-you-buy/recognize")
        before_you_buy = sent_body(route)

    assert capture["messages"][0]["content"][0]["text"] == build_recognition_prompt()
    assert before_you_buy["messages"][0]["content"][0]["text"] == build_before_you_buy_prompt()
    assert capture["response_format"]["json_schema"]["schema"] == OUTPUT_SCHEMA
    assert before_you_buy["response_format"]["json_schema"]["schema"] == (
        BEFORE_YOU_BUY_OUTPUT_SCHEMA
    )
    # Both ask for the same output but the capture's quantity, so one parser reads both answers,
    # and a thing to buy counts one.
    capture_item = OUTPUT_SCHEMA["properties"]["items"]["items"]
    thing = BEFORE_YOU_BUY_OUTPUT_SCHEMA["properties"]["items"]["items"]
    assert capture_item["required"] == ["box_2d", "name", "quantity", *thing["required"][2:]]
    assert capture_item["properties"] == thing["properties"] | {"quantity": {"type": "integer"}}
    for body in (capture, before_you_buy):
        body["response_format"] = body["messages"] = None
    assert before_you_buy == capture
    assert response.status_code == 200
    assert response.json() == {"items": [EXPECTED_ITEM | {"quantity": 1}], "usage": EXPECTED_USAGE}
    assert captured.json()["items"] == [EXPECTED_ITEM]


def test_the_before_you_buy_prompt_asks_for_the_products_and_the_tag_price() -> None:
    prompt = build_before_you_buy_prompt()

    assert prompt != build_recognition_prompt()
    assert "products in the photo that the person could buy" in prompt
    assert "When a price tag, a label or the screen shows its price, use that price" in prompt
    assert functions_rule("product") in prompt
    assert functions_rule("item") in build_recognition_prompt()
    # The capture's vocabulary, so a thing's fields are an item's
    for key in CATEGORY_HINTS:
        assert f'"{key}"' in prompt
    assert json.dumps(COLORS, separators=(",", ":")) in prompt


def test_lone_surrogate_in_the_model_output_reaches_the_client_escaped(
    client: TestClient,
) -> None:
    # JSON.parse() accepts an unpaired surrogate escape, and UTF-8 cannot encode one.
    name = f"Tote {chr(0xD800)} bag"
    with respx.mock:
        answer_with_item({**ITEM_OUTPUT, "name": name})
        response = post_image(client)

    assert response.status_code == 200
    assert response.content.isascii()
    assert json.dumps(name).encode() in response.content
    assert response.json()["items"][0]["name"] == name


def test_responses_carry_a_request_id(client: TestClient) -> None:
    with respx.mock:
        answer_with_item()
        first = post_image(client, headers=CLIENT_HEADERS)
        second = post_image(client, headers={})

    first_id = first.headers["x-request-id"]
    assert len(first_id) == 32
    assert first_id != second.headers["x-request-id"]
    assert second.status_code == 403


def logged_fields(caplog: pytest.LogCaptureFixture) -> dict[str, Any]:
    [record] = [record for record in caplog.records if record.name == "app.main"]
    return json.loads(record.getMessage().removeprefix("request "))


def test_request_log_has_the_usage_and_no_secrets(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    model_text = json.dumps(model_output(ITEM_OUTPUT))
    with caplog.at_level(logging.INFO, logger="app"), respx.mock:
        answer_with(completion(model_text))
        response = post_image(client)

    fields = logged_fields(caplog)
    assert fields == {
        "request_id": response.headers["x-request-id"],
        "method": "POST",
        "path": "/api/recognize",
        "status": 200,
        "latency_ms": fields["latency_ms"],
        "model": RECOGNITION_MODEL,
        "image_bytes": len(PNG_BYTES),
        "upstream_status": 200,
        "prompt_tokens": 1850,
        "completion_tokens": 420,
        "total_tokens": 2270,
        "cost_cents": 0.0321,
        "output_chars": len(model_text),
        "dropped_items": 0,
    }
    assert TEST_API_KEY not in caplog.text
    assert base64.b64encode(PNG_BYTES).decode() not in caplog.text
    assert "Canvas tote bag" not in caplog.text


def test_request_log_has_the_error_code(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app"), respx.mock:
        answer_with({"error": {"code": 401, "message": f"Key {TEST_API_KEY} is invalid."}}, 401)
        post_image(client)

    fields = logged_fields(caplog)
    assert fields["status"] == 502
    assert fields["upstream_status"] == 401
    assert fields["error_code"] == "provider_error"
    assert TEST_API_KEY not in caplog.text
