"""The discovery: one structured call to the chat model over the catalog, or over the part of it
that the person chose, which proposes groups of items that may hold excess. The model names the items by their numbers in the input,
and `parse_groups()` maps them to IDs and applies the caps."""

import json
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.catalog.fields import MAX_NOTE_LENGTH, MAX_SHORT_TEXT_LENGTH
from app.config import Settings
from app.decluttering.prompts import (
    DECLUTTERING_REASONING_EFFORT,
    DISCOVERY_OUTPUT_SCHEMA,
    DISCOVERY_PROMPT,
    build_discovery_input,
)
from app.decluttering.rendering import ActiveTrial, CatalogItem, CatalogNote
from app.decluttering.schemas import DeclutteringGroup, Purpose
from app.errors import ApiError
from app.llm.openrouter import completion_text, json_text, post, read_usage
from app.schemas import Usage

OUTPUT_SCHEMA_NAME = "excess_discovery"
# The caps on the model's answer: how many groups the result keeps, and how many purposes each.
MAX_GROUPS = 10
MAX_PURPOSES = 10
# The whole call. The catalog grows the input, and the model answers with reasoning, so this is
# longer than the recognition's timeout. The frontend's timeout for the analysis is longer still.
DISCOVERY_TIMEOUT_SECONDS = 120

_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Discovery:
    """The groups of one run, and what the call billed."""

    groups: list[DeclutteringGroup]
    usage: Usage | None
    # The groups of the answer that the mapping dropped, for the request log
    dropped_groups: int


class _RawPurpose(BaseModel):
    text: str
    inferred: bool


class _RawGroup(BaseModel):
    title: str
    purposes: list[_RawPurpose]
    why: str
    item_indexes: list[int]


class _RawOutput(BaseModel):
    """The answer as the schema describes it. A provider that ignores the schema can answer
    otherwise, and then the answer is invalid model output."""

    groups: list[_RawGroup]


def _clean(text: str, limit: int) -> str:
    """Text as the result stores it: one line, trimmed, clipped to `limit`."""
    return _WHITESPACE.sub(" ", text).strip()[:limit]


def parse_groups(
    output: object, items: Sequence[CatalogItem]
) -> tuple[list[DeclutteringGroup], int]:
    """The groups of the model's answer, mapped to the catalog: each number becomes the ID of
    the item at that position, an unknown or repeated number is dropped, and so is a group that
    is left with fewer than two items, or that has no title or no why. The texts are cleaned and
    clipped, each group keeps at most MAX_PURPOSES purposes, and the result keeps the first
    MAX_GROUPS groups. Returns the groups and the number of dropped ones.

    Raises ValueError when the answer does not have the schema's shape.
    """
    try:
        raw = _RawOutput.model_validate(output)
    except ValidationError as error:
        problem = error.errors()[0]
        location = ".".join(str(part) for part in problem["loc"]) or "the answer"
        raise ValueError(f"{location}: {problem['msg']}") from None
    groups: list[DeclutteringGroup] = []
    dropped = 0
    for group in raw.groups:
        item_ids: list[uuid.UUID] = []
        for index in group.item_indexes:
            if 1 <= index <= len(items) and items[index - 1].id not in item_ids:
                item_ids.append(items[index - 1].id)
        title = _clean(group.title, MAX_SHORT_TEXT_LENGTH)
        why = _clean(group.why, MAX_NOTE_LENGTH)
        if len(item_ids) < 2 or not title or not why:
            dropped += 1
            continue
        purposes = [
            Purpose(text=_clean(purpose.text, MAX_SHORT_TEXT_LENGTH), inferred=purpose.inferred)
            for purpose in group.purposes
            if purpose.text.strip()
        ][:MAX_PURPOSES]
        groups.append(DeclutteringGroup(title=title, purposes=purposes, why=why, item_ids=item_ids))
    dropped += max(0, len(groups) - MAX_GROUPS)
    return groups[:MAX_GROUPS], dropped


def build_request_body(model: str, reasoning_effort: str, catalog: str) -> dict[str, object]:
    return {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": DISCOVERY_PROMPT},
            {"role": "user", "content": catalog},
        ],
        "reasoning": {"effort": reasoning_effort},
        # OpenRouter then skips any provider that would ignore the structured output.
        "provider": {"require_parameters": True},
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": OUTPUT_SCHEMA_NAME,
                "strict": True,
                "schema": DISCOVERY_OUTPUT_SCHEMA,
            },
        },
    }


async def discover(
    client: httpx.AsyncClient,
    settings: Settings,
    items: Sequence[CatalogItem],
    profile_notes: Sequence[CatalogNote],
    trials: Sequence[ActiveTrial],
    today: date,
    log: dict[str, object],
    *,
    model: str | None = None,
    reasoning_effort: str = DECLUTTERING_REASONING_EFFORT,
    catalog_size: int | None = None,
) -> Discovery:
    """Send the items to the chat model, `model` or CHAT_MODEL, with the output schema enforced
    as the recognition enforces its own, and return the groups. The items are the whole catalog,
    or the part of it that the person chose, and then `catalog_size` is the size of the whole and
    the input says so. Raises ApiError, with the usage when the provider billed the call. Fills
    `log` with what the request log line reports, never the output itself.
    """
    model = model or settings.chat_model
    catalog = build_discovery_input(items, profile_notes, trials, today, catalog_size=catalog_size)
    body = build_request_body(model, reasoning_effort, catalog)
    payload = await post(
        client, settings, "chat/completions", body, timeout=DISCOVERY_TIMEOUT_SECONDS, log=log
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
    answer = json_text(text)
    if not answer:
        raise ApiError("invalid_model_output", "The model returned no output.", usage)
    try:
        output: Any = json.loads(answer)
    except json.JSONDecodeError as error:
        raise ApiError(
            "invalid_model_output", "The model output is not valid JSON.", usage
        ) from error
    try:
        groups, dropped = parse_groups(output, items)
    except ValueError as error:
        raise ApiError(
            "invalid_model_output", f"The model output is invalid: {error}", usage
        ) from error
    log["groups"] = len(groups)
    log["dropped_groups"] = dropped
    return Discovery(groups, usage, dropped)
