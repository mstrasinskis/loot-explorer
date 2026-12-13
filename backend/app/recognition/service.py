"""The OpenRouter call behind POST /api/recognize."""

import base64
import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import completion_text, json_text, post, read_usage
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.schemas import DetectedItem
from app.recognition.validation import InvalidModelOutputError, parse_recognition_response
from app.schemas import Usage

OUTPUT_SCHEMA_NAME = "inventory_photo_analysis"
# The tokens that a recognition may write. An item takes about 200, so a crowded photo of some
# 160 items still fits, and the bound is on what one call costs.
RECOGNITION_MAX_TOKENS = 32768


@dataclass(frozen=True)
class Recognition:
    """The items that a recognition found, with what it billed."""

    items: list[DetectedItem]
    usage: Usage | None


def build_request_body(
    model: str,
    data_url: str,
    *,
    use_temperature: bool,
    prompt: str | None = None,
    output_schema: dict[str, Any] | None = None,
) -> dict[str, object]:
    """The request of a recognition, with `prompt` and `output_schema`, or the capture's without
    them."""
    body: dict[str, object] = {
        "model": model,
        "stream": False,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": build_recognition_prompt() if prompt is None else prompt,
                    },
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                ],
            }
        ],
        "max_tokens": RECOGNITION_MAX_TOKENS,
        "provider": {"require_parameters": True},
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": OUTPUT_SCHEMA_NAME,
                "strict": True,
                "schema": OUTPUT_SCHEMA if output_schema is None else output_schema,
            },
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
    use_temperature: bool = True,
    prompt: str | None = None,
    output_schema: dict[str, Any] | None = None,
) -> Recognition:
    """Send the photo to `model` and return the normalized items. `prompt` and `output_schema`
    are Before you buy's, or None for the capture's: both ask for the same output, but for the
    capture's quantity, which one parser reads as 1 where it is missing.

    The router passes RECOGNITION_MODEL, which accepts `temperature`. A switch to a model that
    rejects it, as OpenAI's reasoning models do, changes the default here. The recognition eval
    passes any model, with `use_temperature` from OpenRouter's model list. Raises ApiError. Fills
    `log` with what the request log line reports.
    """
    data_url = f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"
    payload = await post(
        client,
        settings,
        "chat/completions",
        build_request_body(
            model,
            data_url,
            use_temperature=use_temperature,
            prompt=prompt,
            output_schema=output_schema,
        ),
        # The whole call, so that the frontend's longer timeout never fires first
        timeout=settings.openrouter_timeout_seconds,
        log=log,
    )
    usage = read_usage(payload, model)
    if usage is not None:
        log.update(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.total_tokens,
            cost_cents=usage.cost_cents,
        )

    text = completion_text(payload, usage)
    # Never log the output itself.
    log["output_chars"] = len(text)
    answer = json_text(text)
    if not answer:
        raise ApiError("invalid_model_output", "The model returned no output.", usage)
    try:
        output = parse_recognition_response(json.loads(answer))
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
    return Recognition(items=output.items, usage=usage)
