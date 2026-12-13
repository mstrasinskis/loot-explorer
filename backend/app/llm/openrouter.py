"""What every OpenRouter call shares: the key, the request, the usage it billed, the text of a
completion and the message of a failed response."""

import asyncio
import math
import re
from typing import Any

import httpx
from pydantic import AliasChoices, BaseModel, Field, ValidationError

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.schemas import Usage

# The title under which OpenRouter lists the app's calls
APP_TITLE = "Loot Explorer"

_MAX_UPSTREAM_MESSAGE_LENGTH = 300
_FENCES = re.compile(r"```json|```")


class _RawUsage(BaseModel):
    """The `usage` of an OpenRouter response. A transcription names its tokens `input_tokens`
    and `output_tokens`."""

    prompt_tokens: int = Field(
        default=0, validation_alias=AliasChoices("prompt_tokens", "input_tokens")
    )
    completion_tokens: int = Field(
        default=0, validation_alias=AliasChoices("completion_tokens", "output_tokens")
    )
    total_tokens: int = 0
    cost: float | None = None


def _key(settings: Settings) -> str:
    return settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else ""


def api_key(settings: Settings) -> str:
    """The key of the settings. Raises ApiError `not_configured` without one."""
    key = _key(settings)
    if not key:
        raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")
    return key


async def post(
    client: httpx.AsyncClient,
    settings: Settings,
    path: str,
    body: dict[str, Any],
    *,
    timeout: float,
    log: dict[str, object] | None = None,
) -> dict[str, Any]:
    """POST `body` to `path` under the base URL, and return the JSON object it answered with.

    `timeout` bounds the whole call, because httpx applies its own to each phase. With `log`, the
    response's status goes there as `upstream_status`, for the request log. Raises ApiError:
    `not_configured` without a key, `provider_timeout`, `out_of_credit` when the credit that would
    pay for the request is spent, and `provider_error` for another request that failed or an
    answer that is not a JSON object.
    """
    key = api_key(settings)
    try:
        async with asyncio.timeout(timeout):
            response = await client.post(
                f"{settings.openrouter_base_url.rstrip('/')}/{path}",
                json=body,
                headers={
                    "accept": "application/json",
                    "authorization": f"Bearer {key}",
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
    if log is not None:
        log["upstream_status"] = response.status_code
    if not response.is_success:
        raise upstream_error(response, settings)
    try:
        payload = response.json()
    except ValueError as error:
        raise ApiError("provider_error", "OpenRouter returned unreadable JSON.") from error
    if not isinstance(payload, dict):
        raise ApiError("provider_error", "OpenRouter returned an unexpected response.")
    return payload


def read_usage(payload: dict[str, Any], model: str) -> Usage | None:
    """What the response billed, under `model`, or None when it says nothing readable."""
    try:
        usage = _RawUsage.model_validate(payload.get("usage"))
    except ValidationError:
        return None
    return Usage(
        model=model,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
        cost_cents=cost_cents(usage.cost),
    )


def completion_text(payload: dict[str, Any], usage: Usage | None) -> str:
    """The text of the message of a chat completion. Raises ApiError, with `usage`:
    `provider_error` for a response without a choice or a message, `sensitive_content` when the
    model refused the request or the provider filtered its output, and `invalid_model_output`
    when the answer reached the call's `max_tokens`, which cuts it off."""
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
    if choice.get("finish_reason") == "length":
        raise ApiError("invalid_model_output", "The model output reached its token limit.", usage)
    return _message_text(message.get("content"))


def _message_text(content: object) -> str:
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


def json_text(text: str) -> str:
    """The JSON of a structured answer, without the Markdown fences that a model may add."""
    return _FENCES.sub("", text).strip()


def cost_cents(usd: object) -> float:
    """A cost in dollars as cents, rounded to six decimals. A missing cost counts as zero, and so
    does anything but a finite number."""
    if isinstance(usd, bool) or not isinstance(usd, int | float) or not math.isfinite(usd):
        return 0.0
    return round(usd * 100, 6)


def upstream_error(response: httpx.Response, settings: Settings) -> ApiError:
    """The error of a response that OpenRouter refused: `out_of_credit` when the credit that would
    pay for the request is spent, and `provider_error` otherwise."""
    code: ErrorCode = "out_of_credit" if _out_of_credit(response) else "provider_error"
    return ApiError(code, upstream_error_message(response, settings))


def _out_of_credit(response: httpx.Response) -> bool:
    """Whether OpenRouter refused because the account's credit, the key's own limit or a budget is
    spent. A 402 is a balance or a limit that cannot pay for the request. A 403 is a spent budget,
    the key's limit among them, only when its error names the limit in `metadata.limit_source`:
    a guardrail's or a moderation's 403 names none."""
    if response.status_code == 402:
        return True
    if response.status_code != 403:
        return False
    metadata = _upstream_error(response).get("metadata")
    return isinstance(metadata, dict) and isinstance(metadata.get("limit_source"), str)


def _upstream_error(response: httpx.Response) -> dict[str, Any]:
    """The `error` object of a refused response, empty when the body holds none."""
    try:
        payload = response.json()
    except ValueError:
        return {}
    error = payload.get("error") if isinstance(payload, dict) else None
    return error if isinstance(error, dict) else {}


def upstream_error_message(response: httpx.Response, settings: Settings) -> str:
    """Why OpenRouter refused, for the error body: the status, and the message of the response's
    error, with the key redacted, clipped to a sentence or two."""
    message = f"OpenRouter returned HTTP {response.status_code}"
    detail = _upstream_error(response).get("message")
    if not isinstance(detail, str) or not detail:
        return f"{message}."
    key = _key(settings)
    if key:
        detail = detail.replace(key, "<api key>")
    return f"{message}: {detail[:_MAX_UPSTREAM_MESSAGE_LENGTH]}"
