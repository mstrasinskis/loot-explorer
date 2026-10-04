"""What every OpenRouter call shares: the key, the request, the usage it billed and the message
of a failed response."""

import asyncio
import math
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.errors import ApiError
from app.schemas import Usage

# The title under which OpenRouter lists the app's calls
APP_TITLE = "Loot Explorer"

_MAX_UPSTREAM_MESSAGE_LENGTH = 300


class _RawUsage(BaseModel):
    """The `usage` of an OpenRouter response."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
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
    `not_configured` without a key, `provider_timeout`, and `provider_error` for a request that
    failed or an answer that is not a JSON object.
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
        raise ApiError("provider_error", upstream_error_message(response, settings))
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


def cost_cents(usd: object) -> float:
    """A cost in dollars as cents, rounded to six decimals. A missing cost counts as zero, and so
    does anything but a finite number."""
    if isinstance(usd, bool) or not isinstance(usd, int | float) or not math.isfinite(usd):
        return 0.0
    return round(usd * 100, 6)


def upstream_error_message(response: httpx.Response, settings: Settings) -> str:
    """Why OpenRouter refused, for the error body: the status, and the message of the response's
    error, with the key redacted, clipped to a sentence or two."""
    message = f"OpenRouter returned HTTP {response.status_code}"
    try:
        payload = response.json()
    except ValueError:
        return f"{message}."
    error = payload.get("error") if isinstance(payload, dict) else None
    detail = error.get("message") if isinstance(error, dict) else None
    if not isinstance(detail, str) or not detail:
        return f"{message}."
    key = _key(settings)
    if key:
        detail = detail.replace(key, "<api key>")
    return f"{message}: {detail[:_MAX_UPSTREAM_MESSAGE_LENGTH]}"
