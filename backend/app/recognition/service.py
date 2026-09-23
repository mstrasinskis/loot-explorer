"""The OpenRouter call behind POST /api/recognize.

A port of the TypeScript analyzeImage(). The error codes replace its user-facing messages, and
the golden service cases pin the mapping.
"""

import asyncio
import base64
import math
import re

import httpx

from app.config import Settings
from app.recognition.js_compat import JsonParseError, js_number, js_trim, parse_json
from app.recognition.model_catalog import supports_temperature
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.schemas import ErrorCode, RecognizeResponse, Usage
from app.recognition.validation import InvalidModelOutputError, parse_recognition_response

OUTPUT_SCHEMA_NAME = "inventory_photo_analysis"
# The header the TypeScript SDK sent for its appTitle option.
APP_TITLE = "Saccus"

_FENCES = re.compile(r"```json|```")
_MAX_UPSTREAM_MESSAGE_LENGTH = 300


class RecognitionError(Exception):
    """A failed recognition. `usage` is set when the provider billed the request."""

    def __init__(self, code: ErrorCode, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.code: ErrorCode = code
        self.message = message
        self.usage = usage


def round_cents(usd: float) -> float:
    """roundCents(): dollars to cents, rounded to six decimals."""
    return _js_round(usd * 100 * 1_000_000) / 1_000_000


def _js_round(value: float) -> float:
    # Math.round() rounds halves toward +Infinity. Python's round() rounds them to even.
    if not math.isfinite(value):
        return value
    rounded = float(math.floor(value))
    return rounded + 1 if value - rounded >= 0.5 else rounded


def _decode_body(response: httpx.Response) -> object:
    # Like fetch(): UTF-8 whatever the declared charset, without a BOM, bad bytes replaced.
    return parse_json(response.content.decode("utf-8-sig", errors="replace"))


def _token_count(value: object) -> int:
    number = js_number(value)
    return int(number) if number is not None and number.is_integer() and number >= 0 else 0


def _cost_cents(value: object) -> float:
    cost = js_number(value)
    # TypeScript counted a missing or null cost as zero.
    if cost is None:
        return 0.0
    cents = round_cents(cost)
    return cents if math.isfinite(cents) else 0.0


def _read_usage(value: object, model: str) -> Usage | None:
    if not isinstance(value, dict):
        return None
    return Usage(
        model=model,
        prompt_tokens=_token_count(value.get("prompt_tokens")),
        completion_tokens=_token_count(value.get("completion_tokens")),
        total_tokens=_token_count(value.get("total_tokens")),
        cost_cents=_cost_cents(value.get("cost")),
    )


def _response_text(content: object) -> str:
    """getResponseText(): a string as is, or the text parts joined."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "".join(
        part["text"]
        for part in content
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )


def _upstream_error_message(response: httpx.Response, api_key: str) -> str:
    message = f"OpenRouter returned HTTP {response.status_code}"
    try:
        payload = _decode_body(response)
    except JsonParseError:
        return f"{message}."
    error = payload.get("error") if isinstance(payload, dict) else None
    detail = error.get("message") if isinstance(error, dict) else None
    if not isinstance(detail, str) or not detail:
        return f"{message}."
    detail = detail.replace(api_key, "<api key>")[:_MAX_UPSTREAM_MESSAGE_LENGTH]
    return f"{message}: {detail}"


def build_request_body(model: str, data_url: str) -> dict[str, object]:
    body: dict[str, object] = {
        "model": model,
        "stream": False,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": build_recognition_prompt()},
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                ],
            }
        ],
        "provider": {"require_parameters": True},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": OUTPUT_SCHEMA_NAME, "strict": True, "schema": OUTPUT_SCHEMA},
        },
    }
    if supports_temperature(model):
        body["temperature"] = 0
    return body


async def recognize_image(
    client: httpx.AsyncClient,
    settings: Settings,
    image: bytes,
    mime_type: str,
    log: dict[str, object],
) -> RecognizeResponse:
    """Send the photo to the recognition model and return the normalized items.

    Raises RecognitionError. Fills `log` with what the request log line reports.
    """
    api_key = settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else ""
    if not api_key:
        raise RecognitionError("not_configured", "OPENROUTER_API_KEY is not set.")

    model = settings.recognition_model
    data_url = f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"
    timeout = settings.openrouter_timeout_seconds
    try:
        # httpx applies its timeout to each phase. This one bounds the whole call, so the
        # frontend's longer timeout never fires first.
        async with asyncio.timeout(timeout):
            response = await client.post(
                f"{settings.openrouter_base_url.rstrip('/')}/chat/completions",
                json=build_request_body(model, data_url),
                headers={
                    "accept": "application/json",
                    "authorization": f"Bearer {api_key}",
                    "x-openrouter-title": APP_TITLE,
                },
                timeout=timeout,
            )
    except (TimeoutError, httpx.TimeoutException) as error:
        raise RecognitionError(
            "provider_timeout", f"OpenRouter did not answer within {timeout:g} seconds."
        ) from error
    except httpx.HTTPError as error:
        raise RecognitionError(
            "provider_error", f"Could not reach OpenRouter ({type(error).__name__})."
        ) from error

    log["upstream_status"] = response.status_code
    if not response.is_success:
        raise RecognitionError("provider_error", _upstream_error_message(response, api_key))
    try:
        payload = _decode_body(response)
    except JsonParseError as error:
        raise RecognitionError("provider_error", "OpenRouter returned unreadable JSON.") from error
    if not isinstance(payload, dict):
        raise RecognitionError("provider_error", "OpenRouter returned an unexpected response.")

    usage = _read_usage(payload.get("usage"), model)
    if usage is not None:
        log.update(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost_cents=usage.cost_cents,
        )

    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    if not isinstance(choice, dict):
        raise RecognitionError("provider_error", "OpenRouter returned no choices.", usage)
    message = choice.get("message")
    if not isinstance(message, dict):
        raise RecognitionError(
            "provider_error", "OpenRouter returned a choice without a message.", usage
        )
    if message.get("refusal"):
        raise RecognitionError("sensitive_content", "The model refused the request.", usage)
    if choice.get("finish_reason") == "content_filter":
        raise RecognitionError(
            "sensitive_content", "The provider filtered the model output.", usage
        )

    text = _response_text(message.get("content"))
    # Never log the output itself.
    log["output_chars"] = len(text)
    json_text = js_trim(_FENCES.sub("", text))
    if not json_text:
        raise RecognitionError("invalid_model_output", "The model returned no output.", usage)
    try:
        output = parse_recognition_response(parse_json(json_text))
    except JsonParseError as error:
        raise RecognitionError(
            "invalid_model_output", "The model output is not valid JSON.", usage
        ) from error
    except InvalidModelOutputError as error:
        raise RecognitionError(
            "invalid_model_output", f"The model output is invalid: {error}", usage
        ) from error

    if output.safety_block is not None:
        reason = output.safety_block.reason
        raise RecognitionError(reason, f"The model returned a {reason} safety block.", usage)
    return RecognizeResponse(items=output.items, usage=usage)
