"""The decluttering assessment: how the shortlist is rendered for the prompt, how the model's
answer is mapped to the candidates, the call against a mocked OpenRouter, and the choice of
the target."""

import json
import re
import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx
import pytest
import respx

from app.catalog.fields import MAX_FUNCTION_LENGTH, MAX_FUNCTIONS_PER_ITEM, MAX_NOTE_LENGTH
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.assessment import (
    ASSESSMENT_TIMEOUT_SECONDS,
    OUTPUT_SCHEMA_NAME,
    Assessed,
    assess,
    choose_target,
    parse_assessments,
    target_of,
)
from app.decluttering.prompts import (
    ASSESSMENT_OUTPUT_SCHEMA,
    ASSESSMENT_PROMPT,
    build_assessment_input,
)
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.schemas import (
    Assessment,
    CoveredFunction,
    MatchedFunction,
    Replacement,
    Target,
)
from app.decluttering.shortlist import Candidate
from app.errors import ApiError
from app.schemas import Usage
from app.search import replacements as search
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, completion

pytestmark = pytest.mark.anyio

ELECTRIC = uuid.UUID("5eed0000-0000-4000-8000-000000000043")
STOVETOP = uuid.UUID("5eed0000-0000-4000-8000-000000000060")
THERMOS = uuid.UUID("5eed0000-0000-4000-8000-000000000003")
TOASTER = uuid.UUID("5eed0000-0000-4000-8000-000000000005")
ELECTRIC_HANDLE, STOVETOP_HANDLE, THERMOS_HANDLE = handle(43), handle(60), handle(3)


def wrong_letter(item_handle: str) -> str:
    """The handle with another check letter, which no item has."""
    return item_handle[:-1] + ("B" if item_handle[-1] != "B" else "C")


TODAY = date(2026, 7, 15)


def item(
    item_id: uuid.UUID,
    number: int,
    name: str,
    *,
    days: float = 7,
    notes: tuple[CatalogNote, ...] = (),
    functions: tuple[str, ...] = (),
) -> CatalogItem:
    return CatalogItem(
        item_id, number, name, "kitchen", ("white",), None, False, days, 30, 0, notes, functions
    )


ITEMS = [
    item(
        THERMOS,
        3,
        "Steel thermos",
        days=30.44,
        notes=(CatalogNote("Comes along on hikes."),),
        functions=("keeps drinks hot", "carries a litre"),
    ),
    item(TOASTER, 5, "Toaster", functions=("toasts bread",)),
    item(
        ELECTRIC,
        43,
        "Electric kettle",
        notes=(
            CatalogNote("A white electric kettle."),
            CatalogNote("Sits beside the stove.", STOVETOP),
        ),
        functions=("boils water fast", "switches off when boiled", "makes tea and coffee"),
    ),
    item(
        STOVETOP,
        60,
        "Stovetop kettle",
        days=0,
        notes=(CatalogNote("A whistling kettle."),),
        functions=("heats water on a hob", "whistles when ready"),
    ),
]
PROFILE = [CatalogNote("I live alone."), CatalogNote("I drink tea all day.", ELECTRIC)]


def match(function: str, replacement_function: str, similarity: float) -> search.FunctionMatch:
    return search.FunctionMatch(function, replacement_function, similarity)


ELECTRIC_CANDIDATE = Candidate(
    ITEMS[2],
    search.Replacements(
        list(ITEMS[2].functions),
        [],
        [
            search.Replacement(
                STOVETOP,
                [
                    match("boils water fast", "heats water on a hob", 0.87),
                    match("switches off when boiled", "whistles when ready", 0.81),
                ],
            ),
            search.Replacement(THERMOS, [match("makes tea and coffee", "keeps drinks hot", 0.8)]),
        ],
    ),
)
STOVETOP_CANDIDATE = Candidate(
    ITEMS[3],
    search.Replacements(
        list(ITEMS[3].functions),
        [],
        [search.Replacement(ELECTRIC, [match("heats water on a hob", "boils water fast", 0.87)])],
    ),
)
CANDIDATES = [ELECTRIC_CANDIDATE, STOVETOP_CANDIDATE]

ASSESSMENT_INPUT = f"""\
Today is 2026-07-15.

# Items

## ID {ELECTRIC_HANDLE}: Electric kettle (kitchen; white; used weekly)
Functions: boils water fast; switches off when boiled; makes tea and coffee
- A white electric kettle.
- Sits beside the stove. (about ID {STOVETOP_HANDLE}, Stovetop kettle)

Could be replaced by:
- ID {STOVETOP_HANDLE}: Stovetop kettle (kitchen; white; never used)
  Functions: heats water on a hob; whistles when ready
  Near: boils water fast ≈ heats water on a hob; switches off when boiled ≈ whistles when ready
  - A whistling kettle.
- ID {THERMOS_HANDLE}: Steel thermos (kitchen; white; used monthly)
  Functions: keeps drinks hot; carries a litre
  Near: makes tea and coffee ≈ keeps drinks hot
  - Comes along on hikes.

## ID {STOVETOP_HANDLE}: Stovetop kettle (kitchen; white; never used)
Functions: heats water on a hob; whistles when ready
- A whistling kettle.

Could be replaced by:
- ID {ELECTRIC_HANDLE}: Electric kettle (kitchen; white; used weekly)
  Functions: boils water fast; switches off when boiled; makes tea and coffee
  Near: heats water on a hob ≈ boils water fast
  - A white electric kettle.
  - Sits beside the stove. (about ID {STOVETOP_HANDLE}, Stovetop kettle)

# About the person

- I live alone.
- I drink tea all day. (about ID {ELECTRIC_HANDLE}, Electric kettle)
"""


def assessment(**overrides: Any) -> dict[str, Any]:
    """The model's assessment of the electric kettle, as the schema shapes it."""
    return {
        "item_id": ELECTRIC_HANDLE,
        "covered": [
            {"function": "boils water fast", "replacement_ids": [STOVETOP_HANDLE]},
            {
                "function": "makes tea and coffee",
                "replacement_ids": [STOVETOP_HANDLE, THERMOS_HANDLE],
            },
        ],
        "uncovered": ["switches off when boiled"],
        "doubt": "Do you boil water while the hob is busy?",
        "verdict": "tentative",
        "why": "The stovetop kettle boils water too, more slowly.",
        **overrides,
    }


ELECTRIC_ASSESSMENT = Assessment(
    verdict="tentative",
    why="The stovetop kettle boils water too, more slowly.",
    covered=[
        CoveredFunction(function="boils water fast", replacement_ids=[STOVETOP]),
        CoveredFunction(function="makes tea and coffee", replacement_ids=[STOVETOP, THERMOS]),
    ],
    uncovered=["switches off when boiled"],
    doubt="Do you boil water while the hob is busy?",
)
STOVETOP_ASSESSMENT = Assessment(
    verdict="confident",
    why="The electric kettle heats water for everything you do.",
    covered=[CoveredFunction(function="heats water on a hob", replacement_ids=[ELECTRIC])],
    uncovered=[],
    doubt=None,
)
OUTPUT = {
    "assessments": [
        assessment(),
        {
            "item_id": STOVETOP_HANDLE,
            "covered": [{"function": "heats water on a hob", "replacement_ids": [ELECTRIC_HANDLE]}],
            "uncovered": [],
            "doubt": None,
            "verdict": "confident",
            "why": "The electric kettle heats water for everything you do.",
        },
    ]
}
ASSESSMENTS = {ELECTRIC: ELECTRIC_ASSESSMENT, STOVETOP: STOVETOP_ASSESSMENT}
USAGE_RECORD = Usage(
    model=CHAT_MODEL,
    prompt_tokens=1850,
    completion_tokens=420,
    total_tokens=2270,
    cost_cents=0.0321,
)


def test_the_input_lists_each_item_with_its_replacements_and_the_functions_near() -> None:
    assert build_assessment_input(CANDIDATES, ITEMS, PROFILE, TODAY) == ASSESSMENT_INPUT


def test_the_input_says_when_an_item_has_no_replacement() -> None:
    alone = Candidate(ITEMS[1], search.Replacements(["toasts bread"], [], []))

    text = build_assessment_input([alone], ITEMS, [], TODAY)

    assert text == (
        "Today is 2026-07-15.\n\n# Items\n\n"
        f"## ID {handle(5)}: Toaster (kitchen; white; used weekly)\nFunctions: toasts bread\n\n"
        "No other item has a function near its own.\n\n"
        "# About the person\n\nNothing is known about the person.\n"
    )


def test_a_replacement_the_catalog_lacks_is_left_out_of_the_input() -> None:
    gone = search.Replacement(uuid.uuid4(), [match("boils water fast", "boils water", 0.9)])
    candidate = Candidate(ITEMS[2], search.Replacements(["boils water fast"], [], [gone]))

    text = build_assessment_input([candidate], ITEMS, [], TODAY)

    assert "No other item has a function near its own." in text


def test_assessments_are_mapped_by_handle_with_their_texts_cleaned() -> None:
    output = {
        "assessments": [
            assessment(
                item_id=ELECTRIC_HANDLE.lower(),
                covered=[
                    {
                        "function": " Boils water fast\n",
                        "replacement_ids": [STOVETOP_HANDLE.lower()],
                    },
                    {
                        "function": "makes tea and coffee",
                        "replacement_ids": [STOVETOP_HANDLE, THERMOS_HANDLE],
                    },
                ],
                uncovered=["  switches off\twhen boiled "],
                doubt="Do you boil water\nwhile the hob is busy?  ",
                why="  The stovetop kettle boils water too,\nmore slowly. ",
            ),
            OUTPUT["assessments"][1],
        ]
    }

    assert parse_assessments(output, CANDIDATES, ITEMS) == (ASSESSMENTS, 0)


def test_a_blank_doubt_is_null() -> None:
    assessments, _ = parse_assessments(
        {"assessments": [assessment(doubt="  \n")]}, CANDIDATES, ITEMS
    )

    assert assessments[ELECTRIC].doubt is None


def test_a_covered_function_the_item_lacks_or_no_replacement_is_named_for_is_left_out() -> None:
    output = {
        "assessments": [
            assessment(
                covered=[
                    {"function": "boils water fast", "replacement_ids": [STOVETOP_HANDLE]},
                    # Not the kettle's function
                    {"function": "whistles when ready", "replacement_ids": [STOVETOP_HANDLE]},
                    # No replacement of the kettle: the toaster, a handle with a wrong letter,
                    # no handle, and the kettle itself
                    {
                        "function": "makes tea and coffee",
                        "replacement_ids": [
                            handle(5),
                            wrong_letter(STOVETOP_HANDLE),
                            "the thermos",
                            ELECTRIC_HANDLE,
                        ],
                    },
                    # A second entry of a function
                    {"function": "boils water fast", "replacement_ids": [THERMOS_HANDLE]},
                    # A named replacement among the unknown, each once
                    {
                        "function": "switches off when boiled",
                        "replacement_ids": [handle(5), STOVETOP_HANDLE, STOVETOP_HANDLE],
                    },
                ]
            )
        ]
    }

    assessments, _ = parse_assessments(output, CANDIDATES, ITEMS)

    assert assessments[ELECTRIC].covered == [
        CoveredFunction(function="boils water fast", replacement_ids=[STOVETOP]),
        CoveredFunction(function="switches off when boiled", replacement_ids=[STOVETOP]),
    ]


@pytest.mark.parametrize(
    "entry",
    [
        assessment(item_id=handle(5)),
        assessment(item_id=wrong_letter(ELECTRIC_HANDLE)),
        assessment(item_id="the kettle"),
        assessment(why="  "),
    ],
    ids=["no-candidate", "wrong-letter", "no-handle", "no-why"],
)
def test_an_unusable_assessment_is_dropped_and_counted(entry: dict[str, Any]) -> None:
    output = {"assessments": [entry, OUTPUT["assessments"][1]]}

    assert parse_assessments(output, CANDIDATES, ITEMS) == ({STOVETOP: STOVETOP_ASSESSMENT}, 1)


def test_a_second_assessment_of_a_candidate_is_dropped_and_counted() -> None:
    output = {"assessments": [assessment(), assessment(verdict="none")]}

    assert parse_assessments(output, CANDIDATES, ITEMS) == ({ELECTRIC: ELECTRIC_ASSESSMENT}, 1)


def test_texts_are_clipped_and_the_uncovered_capped() -> None:
    output = {
        "assessments": [
            assessment(
                uncovered=[f"function {index}" for index in range(MAX_FUNCTIONS_PER_ITEM + 2)]
                + ["x" * (MAX_FUNCTION_LENGTH + 1), " "],
                doubt="d" * (MAX_NOTE_LENGTH + 1),
                why="w" * (MAX_NOTE_LENGTH + 1),
            )
        ]
    }

    assessments, _ = parse_assessments(output, CANDIDATES, ITEMS)

    parsed = assessments[ELECTRIC]
    assert parsed.uncovered == [f"function {index}" for index in range(MAX_FUNCTIONS_PER_ITEM)]
    assert (parsed.doubt, parsed.why) == ("d" * MAX_NOTE_LENGTH, "w" * MAX_NOTE_LENGTH)


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ({"assessments": "none"}, "assessments: Input should be a valid list"),
        ([], "the answer: Input should be a valid dictionary or instance of _RawOutput"),
        (
            {"assessments": [assessment(verdict="maybe")]},
            "assessments.0.verdict: Input should be 'confident', 'tentative' or 'none'",
        ),
        (
            {"assessments": [assessment(covered=["boils water fast"])]},
            "assessments.0.covered.0: Input should be a valid dictionary or instance of _RawCovered",
        ),
    ],
    ids=["not-a-list", "not-an-object", "unknown-verdict", "covered-not-an-object"],
)
def test_an_answer_of_the_wrong_shape_is_rejected(output: object, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        parse_assessments(output, CANDIDATES, ITEMS)


async def assess_on(
    settings: Settings, response: httpx.Response, **kwargs: Any
) -> tuple[Assessed, dict[str, object], httpx.Request]:
    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(OPENROUTER_URL).mock(return_value=response)
        async with httpx.AsyncClient() as client:
            log: dict[str, object] = {}
            result = await assess(
                client, settings, CANDIDATES, ITEMS, PROFILE, TODAY, log, **kwargs
            )
    return result, log, route.calls[0].request


async def test_the_call_sends_the_items_with_the_schema_and_maps_the_answer(
    make_settings: Callable[..., Settings],
) -> None:
    result, log, request = await assess_on(
        make_settings(), httpx.Response(200, json=completion(OUTPUT))
    )

    assert json.loads(request.content) == {
        "model": CHAT_MODEL,
        "stream": False,
        "messages": [
            {"role": "system", "content": ASSESSMENT_PROMPT},
            {"role": "user", "content": ASSESSMENT_INPUT},
        ],
        "reasoning": {"effort": "low"},
        "max_tokens": 16384,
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
    assert request.extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), ASSESSMENT_TIMEOUT_SECONDS
    )
    assert result == Assessed(ASSESSMENTS, USAGE_RECORD, 0)
    assert log == {
        "upstream_status": 200,
        "prompt_tokens": 1850,
        "completion_tokens": 420,
        "total_tokens": 2270,
        "cost_cents": 0.0321,
        "output_chars": len(json.dumps(OUTPUT)),
        "assessed": 2,
        "dropped_assessments": 0,
    }


async def test_the_call_takes_another_model_and_effort(
    make_settings: Callable[..., Settings],
) -> None:
    result, _, request = await assess_on(
        make_settings(),
        httpx.Response(200, json=completion(OUTPUT)),
        model="acme/judge-1",
        reasoning_effort="high",
    )

    body = json.loads(request.content)
    assert (body["model"], body["reasoning"]) == ("acme/judge-1", {"effort": "high"})
    assert result.usage is not None
    assert result.usage.model == "acme/judge-1"


async def test_fences_around_the_answer_are_removed(
    make_settings: Callable[..., Settings],
) -> None:
    fenced = f"```json\n{json.dumps(OUTPUT)}\n```"

    result, _, _ = await assess_on(make_settings(), httpx.Response(200, json=completion(fenced)))

    assert result.assessments == ASSESSMENTS


@pytest.mark.parametrize(
    ("body", "code", "message"),
    [
        (completion(OUTPUT, refusal="No."), "sensitive_content", "The model refused the request."),
        (completion("not json"), "invalid_model_output", "The model output is not valid JSON."),
        (
            completion({"assessments": "none"}),
            "invalid_model_output",
            "The model output is invalid: assessments: Input should be a valid list",
        ),
        (completion(""), "invalid_model_output", "The model returned no output."),
        (
            completion(OUTPUT, finish_reason="length"),
            "invalid_model_output",
            "The model output reached its token limit.",
        ),
    ],
    ids=["refusal", "not-json", "wrong-shape", "empty", "cut-off"],
)
async def test_a_bad_answer_fails_with_its_code_and_the_usage(
    make_settings: Callable[..., Settings], body: dict[str, Any], code: str, message: str
) -> None:
    with pytest.raises(ApiError) as excinfo:
        await assess_on(make_settings(), httpx.Response(200, json=body))

    assert (excinfo.value.code, excinfo.value.message) == (code, message)
    assert excinfo.value.usage == USAGE_RECORD


ELECTRIC_TARGET = Target(
    item_id=ELECTRIC,
    replacements=[
        Replacement(
            item_id=STOVETOP,
            matches=[
                MatchedFunction(
                    function="boils water fast",
                    replacement_function="heats water on a hob",
                    similarity=0.87,
                ),
                MatchedFunction(
                    function="switches off when boiled",
                    replacement_function="whistles when ready",
                    similarity=0.81,
                ),
            ],
        ),
        Replacement(
            item_id=THERMOS,
            matches=[
                MatchedFunction(
                    function="makes tea and coffee",
                    replacement_function="keeps drinks hot",
                    similarity=0.8,
                )
            ],
        ),
    ],
    assessment=ELECTRIC_ASSESSMENT,
)


def test_the_target_carries_the_replacements_with_their_matches_and_the_assessment() -> None:
    assert target_of(ELECTRIC_CANDIDATE, ELECTRIC_ASSESSMENT) == ELECTRIC_TARGET


def test_the_target_is_the_first_confident_candidate_else_the_first_tentative_else_none() -> None:
    # The stovetop kettle is confident and the electric one tentative, whatever the order
    assert choose_target(CANDIDATES, ASSESSMENTS) == target_of(
        STOVETOP_CANDIDATE, STOVETOP_ASSESSMENT
    )
    tentative = {
        ELECTRIC: ELECTRIC_ASSESSMENT,
        STOVETOP: STOVETOP_ASSESSMENT.model_copy(update={"verdict": "tentative"}),
    }
    assert choose_target(CANDIDATES, tentative) == ELECTRIC_TARGET
    assert (
        choose_target(
            CANDIDATES, {STOVETOP: STOVETOP_ASSESSMENT.model_copy(update={"verdict": "none"})}
        )
        is None
    )
    assert choose_target(CANDIDATES, {}) is None
