"""The OpenRouter call behind POST /api/recognize."""

import base64
import json
import re

import httpx

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import post, read_usage
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.schemas import RecognizeResponse
from app.recognition.validation import InvalidModelOutputError, parse_recognition_response

OUTPUT_SCHEMA_NAME = "inventory_photo_analysis"

_FENCES = re.compile(r"```json|```")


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
    use_temperature: bool = True,
) -> RecognizeResponse:
    """Send the photo to `model` and return the normalized items.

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
        build_request_body(model, data_url, use_temperature=use_temperature),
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
