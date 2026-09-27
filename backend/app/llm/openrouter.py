"""What every OpenRouter call shares: the title header, the body decoding, the cost in cents
and the message of a failed response."""

import httpx

from app.recognition.js_compat import JsonParseError, js_round, parse_json

# The header the TypeScript SDK sent for its appTitle option.
APP_TITLE = "Saccus"

_MAX_UPSTREAM_MESSAGE_LENGTH = 300


def round_cents(usd: float) -> float:
    """roundCents(): dollars to cents, rounded to six decimals."""
    return js_round(usd * 100 * 1_000_000) / 1_000_000


def decode_body(response: httpx.Response) -> object:
    """The response's JSON. Raises JsonParseError."""
    # Like fetch(): UTF-8 whatever the declared charset, without a BOM, bad bytes replaced.
    return parse_json(response.content.decode("utf-8-sig", errors="replace"))


def upstream_error_message(response: httpx.Response, api_key: str) -> str:
    message = f"OpenRouter returned HTTP {response.status_code}"
    try:
        payload = decode_body(response)
    except JsonParseError:
        return f"{message}."
    error = payload.get("error") if isinstance(payload, dict) else None
    detail = error.get("message") if isinstance(error, dict) else None
    if not isinstance(detail, str) or not detail:
        return f"{message}."
    detail = detail.replace(api_key, "<api key>")[:_MAX_UPSTREAM_MESSAGE_LENGTH]
    return f"{message}: {detail}"
