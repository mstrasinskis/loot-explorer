"""The assessment: one structured call to the chat model over the shortlist, which judges for
each item whether its replacements cover what it does for the person, and the choice of the
target among the assessed items. The model names the items by their handles
(docs/adr/0019-item-handles.md), and `parse_assessments()` maps them to the candidates and drops
what it cannot place."""

import json
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from app.catalog.fields import MAX_FUNCTION_LENGTH, MAX_FUNCTIONS_PER_ITEM, MAX_NOTE_LENGTH
from app.catalog.handles import parse_handle
from app.config import Settings
from app.decluttering.prompts import (
    ASSESSMENT_OUTPUT_SCHEMA,
    ASSESSMENT_PROMPT,
    DECLUTTERING_REASONING_EFFORT,
    build_assessment_input,
)
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.schemas import (
    Assessment,
    CoveredFunction,
    MatchedFunction,
    Replacement,
    Target,
    Verdict,
)
from app.decluttering.shortlist import Candidate
from app.errors import ApiError
from app.llm.openrouter import completion_text, json_text, post, read_usage
from app.schemas import Usage

OUTPUT_SCHEMA_NAME = "replacement_assessment"
# The whole call. The input is a few items with their replacements, and the model answers with
# reasoning.
ASSESSMENT_TIMEOUT_SECONDS = 120
# Up to five assessments, each with its why, its functions and its doubt, and the reasoning
ASSESSMENT_MAX_TOKENS = 16384

_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class Assessed:
    """What one call assessed: an assessment per candidate it placed, what the call billed, and
    how many assessments of the answer named no candidate, or one twice, or had no why."""

    assessments: dict[uuid.UUID, Assessment]
    usage: Usage | None
    dropped: int


class _RawCovered(BaseModel):
    function: str
    replacement_ids: list[str]


class _RawAssessment(BaseModel):
    item_id: str
    covered: list[_RawCovered]
    uncovered: list[str]
    doubt: str | None
    verdict: Verdict
    why: str


class _RawOutput(BaseModel):
    """The answer as the schema describes it. A provider that ignores the schema can answer
    otherwise, and then the answer is invalid model output."""

    assessments: list[_RawAssessment]


def _clean(text: str, limit: int) -> str:
    """Text as the result stores it: one line, trimmed, clipped to `limit`."""
    return _WHITESPACE.sub(" ", text).strip()[:limit]


def _item_id(text: str, by_number: Mapping[int, uuid.UUID]) -> uuid.UUID | None:
    number = parse_handle(text)
    return None if number is None else by_number.get(number)


def _covered(
    raw: Sequence[_RawCovered], candidate: Candidate, by_number: Mapping[int, uuid.UUID]
) -> list[CoveredFunction]:
    """The covered functions of an assessment that the candidate has, each once, with the
    replacements of the candidate that the answer names, dropping one left without any."""
    functions = {
        _clean(function, MAX_FUNCTION_LENGTH).casefold(): function
        for function in candidate.item.functions
    }
    replacement_ids = candidate.replacement_ids
    covered: dict[str, CoveredFunction] = {}
    for entry in raw:
        function = functions.get(_clean(entry.function, MAX_FUNCTION_LENGTH).casefold())
        if function is None or function in covered:
            continue
        ids: list[uuid.UUID] = []
        for text in entry.replacement_ids:
            item_id = _item_id(text, by_number)
            if item_id is not None and item_id in replacement_ids and item_id not in ids:
                ids.append(item_id)
        if ids:
            covered[function] = CoveredFunction(function=function, replacement_ids=ids)
    return list(covered.values())


def parse_assessments(
    output: object, candidates: Sequence[Candidate], items: Sequence[CatalogItem]
) -> tuple[dict[uuid.UUID, Assessment], int]:
    """The assessments of the model's answer, mapped to the candidates by their handles, each
    candidate's first. An assessment whose handle is no candidate's, or a second one for a
    candidate, or one without a why, is dropped and counted. The texts are cleaned and clipped,
    a covered function that the candidate lacks, or that none of its replacements is named for,
    is left out, and the uncovered functions are capped at MAX_FUNCTIONS_PER_ITEM. Returns the
    assessments by item and the number of dropped ones.

    Raises ValueError when the answer does not have the schema's shape.
    """
    try:
        raw = _RawOutput.model_validate(output)
    except ValidationError as error:
        problem = error.errors()[0]
        location = ".".join(str(part) for part in problem["loc"]) or "the answer"
        raise ValueError(f"{location}: {problem['msg']}") from None
    by_number = {item.number: item.id for item in items}
    by_id = {candidate.item.id: candidate for candidate in candidates}
    assessments: dict[uuid.UUID, Assessment] = {}
    dropped = 0
    for entry in raw.assessments:
        item_id = _item_id(entry.item_id, by_number)
        candidate = by_id.get(item_id) if item_id is not None else None
        why = _clean(entry.why, MAX_NOTE_LENGTH)
        if candidate is None or candidate.item.id in assessments or not why:
            dropped += 1
            continue
        uncovered = [_clean(text, MAX_FUNCTION_LENGTH) for text in entry.uncovered]
        doubt = _clean(entry.doubt, MAX_NOTE_LENGTH) if entry.doubt else ""
        assessments[candidate.item.id] = Assessment(
            verdict=entry.verdict,
            why=why,
            covered=_covered(entry.covered, candidate, by_number),
            uncovered=[text for text in uncovered if text][:MAX_FUNCTIONS_PER_ITEM],
            doubt=doubt or None,
        )
    return assessments, dropped


def build_request_body(model: str, reasoning_effort: str, content: str) -> dict[str, object]:
    return {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": ASSESSMENT_PROMPT},
            {"role": "user", "content": content},
        ],
        "reasoning": {"effort": reasoning_effort},
        "max_tokens": ASSESSMENT_MAX_TOKENS,
        # OpenRouter then skips any provider that would ignore the structured output.
        "provider": {"require_parameters": True},
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": OUTPUT_SCHEMA_NAME,
                "strict": True,
                "schema": ASSESSMENT_OUTPUT_SCHEMA,
            },
        },
    }


async def assess(
    client: httpx.AsyncClient,
    settings: Settings,
    candidates: Sequence[Candidate],
    items: Sequence[CatalogItem],
    profile_notes: Sequence[CatalogNote],
    today: date,
    log: dict[str, object],
    *,
    model: str | None = None,
    reasoning_effort: str = DECLUTTERING_REASONING_EFFORT,
) -> Assessed:
    """Send the candidates with their replacements to the chat model, `model` or CHAT_MODEL,
    with the output schema enforced as the recognition enforces its own, and return the
    assessments by item. `items` is the whole catalog, for the replacements' names, functions and
    notes. Raises ApiError, with the usage when the provider billed the call. Fills `log` with
    what the request log line reports, never the output itself.
    """
    model = model or settings.chat_model
    content = build_assessment_input(candidates, items, profile_notes, today)
    body = build_request_body(model, reasoning_effort, content)
    payload = await post(
        client, settings, "chat/completions", body, timeout=ASSESSMENT_TIMEOUT_SECONDS, log=log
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
        assessments, dropped = parse_assessments(output, candidates, items)
    except ValueError as error:
        raise ApiError(
            "invalid_model_output", f"The model output is invalid: {error}", usage
        ) from error
    log["assessed"] = len(assessments)
    log["dropped_assessments"] = dropped
    return Assessed(assessments, usage, dropped)


def target_of(candidate: Candidate, assessment: Assessment) -> Target:
    """The candidate as a session's target: with its replacements and their matches, and the
    assessment."""
    return Target(
        item_id=candidate.item.id,
        replacements=[
            Replacement(
                item_id=replacement.item_id,
                matches=[
                    MatchedFunction(
                        function=match.function,
                        replacement_function=match.replacement_function,
                        similarity=match.similarity,
                    )
                    for match in replacement.matches
                ],
            )
            for replacement in candidate.replacements.items
        ],
        assessment=assessment,
    )


def choose_target(
    candidates: Sequence[Candidate], assessments: Mapping[uuid.UUID, Assessment]
) -> Target | None:
    """The target among the candidates: the first, in the shortlist's order, with the verdict
    `confident`, else the first with `tentative`, else none. A candidate without an assessment
    is passed over."""
    for verdict in ("confident", "tentative"):
        for candidate in candidates:
            assessment = assessments.get(candidate.item.id)
            if assessment is not None and assessment.verdict == verdict:
                return target_of(candidate, assessment)
    return None
