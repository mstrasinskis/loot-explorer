"""The privacy check of a photo: one call to PRIVACY_MODEL before the app recognizes a photo or
the photo editor stores one, which turns away a photo that shows personal data
(docs/adr/0026-photo-privacy-check.md).

The check fails closed. A photo is accepted only when the model's answer passes the schema and
names no personal data. Nothing logs the photo, the answer or what it found, only the categories.
"""

import base64
import json
from collections.abc import Awaitable, Callable
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.llm.openrouter import completion_text, json_text, post, read_usage
from app.privacy.prompt import OUTPUT_SCHEMA, OUTPUT_SCHEMA_NAME, PRIVACY_PROMPT
from app.privacy.schemas import PrivacyCategory
from app.schemas import Usage

# The answer is two fields, so a little reasoning is enough, and it keeps the check cheap.
PRIVACY_REASONING_EFFORT = "low"
# The privacy eval's answers took 30 to 700 tokens, the reasoning included.
PRIVACY_MAX_TOKENS = 4096


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    categories: list[PrivacyCategory]
    decision: Literal["accept", "reject"]


class UndecidedAnswerError(ValueError):
    """An answer that passes the schema but does not decide: a rejection without a category, an
    acceptance with one, or one that gives a field twice."""


def _refuse_repeats(pairs: list[tuple[str, object]]) -> dict[str, object]:
    # The parser keeps a repeated field's last value, so a rejection followed by an acceptance
    # would pass as the acceptance.
    keys = [key for key, _ in pairs]
    for key in keys:
        if keys.count(key) > 1:
            raise UndecidedAnswerError(f"an answer that gives {key} twice")
    return dict(pairs)


def build_request_body(model: str, data_url: str) -> dict[str, object]:
    return {
        "model": model,
        "stream": False,
        "messages": [
            # The instructions apart from the photo, whose text is only data
            {"role": "system", "content": PRIVACY_PROMPT},
            {
                "role": "user",
                "content": [
                    # The whole photo at full detail, for the small print in its background
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                ],
            },
        ],
        "temperature": 0,
        "reasoning": {"effort": PRIVACY_REASONING_EFFORT},
        "max_tokens": PRIVACY_MAX_TOKENS,
        # OpenRouter then skips any provider that would ignore the structured output.
        "provider": {"require_parameters": True},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": OUTPUT_SCHEMA_NAME, "strict": True, "schema": OUTPUT_SCHEMA},
        },
    }


def parse_answer(text: str) -> list[PrivacyCategory]:
    """The categories of personal data in the model's answer, without repeats, and none for an
    accepted photo. Raises ValidationError for an answer that is not the schema's, and
    UndecidedAnswerError for one that does not decide or gives a field twice."""
    answer = _Answer.model_validate_json(text)
    json.loads(text, object_pairs_hook=_refuse_repeats)
    categories = list(dict.fromkeys(answer.categories))
    if (answer.decision == "reject") != bool(categories):
        raise UndecidedAnswerError(
            f"a decision to {answer.decision} with {len(categories)} categories"
        )
    return categories


async def check_privacy(
    client: httpx.AsyncClient,
    settings: Settings,
    image: bytes,
    mime_type: str,
    log: dict[str, object],
    *,
    model: str | None = None,
) -> Usage | None:
    """Send the photo to `model`, or PRIVACY_MODEL, and return what the call billed when the
    photo shows no personal data.

    Raises ApiError: `personal_data` with the categories found, `invalid_model_output` for an
    answer that is not the schema's or does not decide, `sensitive_content` when the model
    refused or the provider filtered its answer, and the errors of `post()`. Fills `log` with
    what the request log line reports.
    """
    model = model or settings.privacy_model
    log["model"] = model
    data_url = f"data:{mime_type};base64,{base64.b64encode(image).decode('ascii')}"
    payload = await post(
        client,
        settings,
        "chat/completions",
        build_request_body(model, data_url),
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
    log["output_chars"] = len(text)
    try:
        categories = parse_answer(json_text(text))
    except ValidationError:
        # Not the error's text, which quotes the answer, and the answer could hold what the
        # photo shows
        log["decision"] = "invalid"
        raise ApiError(
            "invalid_model_output", "The privacy check's answer does not fit its schema.", usage
        ) from None
    except UndecidedAnswerError as error:
        log["decision"] = "undecided"
        raise ApiError(
            "invalid_model_output", f"The privacy check did not decide: {error}.", usage
        ) from None
    if categories:
        log.update(decision="reject", categories=categories)
        raise ApiError(
            "personal_data",
            f"The photo shows personal data: {', '.join(categories)}.",
            usage,
            categories=categories,
        )
    log["decision"] = "accept"
    return usage


async def check_photo(
    client: httpx.AsyncClient,
    settings: Settings,
    image: bytes,
    mime_type: str,
    log: dict[str, object],
    record: Callable[[Usage, ErrorCode | None], Awaitable[None]],
) -> Usage | None:
    """`check_privacy()` for a request, with what it billed handed to `record`, a failed call's
    with its code. Its fields go into `log` under `privacy`, apart from the recognition's."""
    privacy_log: dict[str, object] = {}
    log["privacy"] = privacy_log
    try:
        usage = await check_privacy(client, settings, image, mime_type, privacy_log)
    except ApiError as error:
        if error.usage is not None:
            await record(error.usage, error.code)
        raise
    if usage is not None:
        await record(usage, None)
    return usage
