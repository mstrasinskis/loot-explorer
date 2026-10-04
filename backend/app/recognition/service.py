"""The OpenRouter call behind POST /api/recognize."""

import asyncio
import base64
import json
import math
import re

import httpx

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import APP_TITLE, round_cents, upstream_error_message
from app.recognition.model_catalog import supports_temperature
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.schemas import RecognizeResponse
from app.recognition.validation import InvalidModelOutputError, parse_recognition_response
from app.schemas import Usage

OUTPUT_SCHEMA_NAME = "inventory_photo_analysis"

_FENCES = re.compile(r"```json|```")


def _token_count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def _cost_cents(value: object) -> float:
    # A missing or null cost counts as zero.
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        return 0.0
    return round_cents(value)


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
    """The message's text: a string as is, or its text parts joined."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    return "".join(
        part["text"]
        for part in content
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )


def build_request_body(model: str, data_url: str, *, use_temperature: bool) -> dict[str, object]:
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
    if use_temperature:
        body["temperature"] = 0
    return body


async def recognize_image(
    client: httpx.AsyncClient,
    settings: Settings,
    model: str,
    image: bytes,
    mime_type: str,
    log: dict[str, object],
    *,
    use_temperature: bool | None = None,
) -> RecognizeResponse:
    """Send the photo to `model` and return the normalized items.

    The router passes RECOGNITION_MODEL, and the catalog says whether it accepts `temperature`.
    The recognition eval passes any model, with `use_temperature` from OpenRouter's model list,
    because the catalog knows only the configured one. Raises ApiError. Fills `log` with what the
    request log line reports.
    """
    if use_temperature is None:
        use_temperature = supports_temperature(model)
    api_key = settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else ""
    if not api_key:
        raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")

    data_url = f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"
    timeout = settings.openrouter_timeout_seconds
    try:
        # httpx applies its timeout to each phase. This one bounds the whole call, so the
        # frontend's longer timeout never fires first.
        async with asyncio.timeout(timeout):
            response = await client.post(
                f"{settings.openrouter_base_url.rstrip('/')}/chat/completions",
                json=build_request_body(model, data_url, use_temperature=use_temperature),
                headers={
                    "accept": "application/json",
                    "authorization": f"Bearer {api_key}",
                    "x-openrouter-title": APP_TITLE,
                },
                timeout=timeout,
            )
    except (TimeoutError, httpx.TimeoutException) as error:
        raise ApiError(
            "provider_timeout", f"OpenRouter did not answer within {timeout:g} seconds."
        ) from error
    except httpx.HTTPError as error:
        raise ApiError(
            "provider_error", f"Could not reach OpenRouter ({type(error).__name__})."
        ) from error

    log["upstream_status"] = response.status_code
    if not response.is_success:
        raise ApiError("provider_error", upstream_error_message(response, api_key))
    try:
        payload = response.json()
    except ValueError as error:
        raise ApiError("provider_error", "OpenRouter returned unreadable JSON.") from error
    if not isinstance(payload, dict):
        raise ApiError("provider_error", "OpenRouter returned an unexpected response.")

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
        raise ApiError("provider_error", "OpenRouter returned no choices.", usage)
    message = choice.get("message")
    if not isinstance(message, dict):
        raise ApiError("provider_error", "OpenRouter returned a choice without a message.", usage)
    if message.get("refusal"):
        raise ApiError("sensitive_content", "The model refused the request.", usage)
    if choice.get("finish_reason") == "content_filter":
        raise ApiError("sensitive_content", "The provider filtered the model output.", usage)

    text = _response_text(message.get("content"))
    # Never log the output itself.
    log["output_chars"] = len(text)
    json_text = _FENCES.sub("", text).strip()
    if not json_text:
        raise ApiError("invalid_model_output", "The model returned no output.", usage)
    try:
        output = parse_recognition_response(json.loads(json_text))
    except json.JSONDecodeError as error:
        raise ApiError(
            "invalid_model_output", "The model output is not valid JSON.", usage
        ) from error
    except InvalidModelOutputError as error:
        raise ApiError(
            "invalid_model_output", f"The model output is invalid: {error}", usage
        ) from error
    log["dropped_items"] = output.dropped_items

    if output.safety_block is not None:
        reason = output.safety_block.reason
        raise ApiError(reason, f"The model returned a {reason} safety block.", usage)
    return RecognizeResponse(items=output.items, usage=usage)
