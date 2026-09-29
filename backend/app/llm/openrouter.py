"""What every OpenRouter call shares: the title header, the cost in cents and the message of a
failed response."""

import httpx

# The header the TypeScript SDK sent for its appTitle option.
APP_TITLE = "Loot Explorer"

_MAX_UPSTREAM_MESSAGE_LENGTH = 300


def round_cents(usd: float) -> float:
    """Dollars to cents, rounded to six decimals."""
    return round(usd * 100, 6)


def upstream_error_message(response: httpx.Response, api_key: str) -> str:
    message = f"OpenRouter returned HTTP {response.status_code}"
    try:
        payload = response.json()
    except ValueError:
        return f"{message}."
    error = payload.get("error") if isinstance(payload, dict) else None
    detail = error.get("message") if isinstance(error, dict) else None
    if not isinstance(detail, str) or not detail:
        return f"{message}."
    detail = detail.replace(api_key, "<api key>")[:_MAX_UPSTREAM_MESSAGE_LENGTH]
    return f"{message}: {detail}"
