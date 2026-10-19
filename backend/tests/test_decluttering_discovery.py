"""The decluttering discovery: how the catalog is rendered for the prompts, how the model's answer
is mapped to groups, the call against a mocked OpenRouter, and the session prompt."""

import json
import re
import uuid
from collections.abc import Callable, Sequence
from datetime import date
from typing import Any

import httpx
import pytest
import respx

from app.catalog.fields import MAX_NOTE_LENGTH, MAX_SHORT_TEXT_LENGTH
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.discovery import (
    DISCOVERY_TIMEOUT_SECONDS,
    MAX_GROUPS,
    MAX_PURPOSES,
    OUTPUT_SCHEMA_NAME,
    Discovery,
    discover,
    parse_groups,
)
from app.decluttering.prompts import (
    DISCOVERY_OUTPUT_SCHEMA,
    DISCOVERY_PROMPT,
    SESSION_RULES,
    build_discovery_input,
    build_session_prompt,
)
from app.decluttering.rendering import (
    ActiveTrial,
    CatalogItem,
    CatalogNote,
    frequency_phrase,
    item_summary,
)
from app.decluttering.schemas import DeclutteringGroup, Purpose
from app.errors import ApiError
from app.schemas import Usage
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, completion

pytestmark = pytest.mark.anyio

WARDROBE = uuid.UUID("5eed0000-0000-4000-8000-000000000001")
SUITCASE = uuid.UUID("5eed0000-0000-4000-8000-000000000007")
DUFFEL = uuid.UUID("5eed0000-0000-4000-8000-000000000057")
# Their handles, from their numbers, which the session prompt names them by
WARDROBE_HANDLE, SUITCASE_HANDLE, DUFFEL_HANDLE = handle(1), handle(7), handle(57)
TODAY = date(2026, 7, 15)


def item(
    item_id: uuid.UUID,
    number: int,
    name: str,
    category: str = "bags",
    colors: tuple[str, ...] = ("navy",),
    *,
    stored_in: uuid.UUID | None = None,
    is_container: bool = False,
    days: float = 91.31,
    notes: tuple[CatalogNote, ...] = (),
    functions: tuple[str, ...] = (),
) -> CatalogItem:
    return CatalogItem(
        item_id,
        number,
        name,
        category,
        colors,
        stored_in,
        is_container,
        days,
        149,
        0,
        notes,
        functions,
    )


ITEMS = [
    item(
        WARDROBE,
        1,
        "Bedroom wardrobe",
        "furniture",
        ("white",),
        is_container=True,
        days=1,
        notes=(CatalogNote("A white wardrobe."),),
    ),
    item(
        SUITCASE,
        7,
        "Navy hard-shell suitcase",
        stored_in=WARDROBE,
        notes=(
            CatalogNote("A cabin-sized suitcase."),
            CatalogNote("Packed for the same trips.", DUFFEL),
        ),
        functions=("carries clothes for a trip", "rolls on wheels"),
    ),
    item(DUFFEL, 57, "Gray weekender duffel", colors=("gray", "brown"), days=0),
]
PROFILE = [
    CatalogNote("I live alone."),
    CatalogNote("I keep this suitcase for work trips.", SUITCASE),
]
TRIALS = [ActiveTrial(DUFFEL, date(2026, 8, 14), "the backpack")]
GROUP = DeclutteringGroup(
    title="Two bags",
    purposes=[
        Purpose(text="weekend trips", inferred=False),
        Purpose(text="work trips", inferred=True),
    ],
    why="They cover the same trips.",
    item_ids=[SUITCASE, DUFFEL],
)

DISCOVERY_INPUT = """\
Today is 2026-07-15.

# Items

1. Bedroom wardrobe (furniture; white; a container; used daily)
   - A white wardrobe.
2. Navy hard-shell suitcase (bags; navy; in the Bedroom wardrobe; used a few times a year)
   Functions: carries clothes for a trip; rolls on wheels
   - A cabin-sized suitcase.
   - Packed for the same trips. (about item 3, Gray weekender duffel)
3. Gray weekender duffel (bags; gray, brown; never used)

# About the person

- I live alone.
- I keep this suitcase for work trips. (about item 2, Navy hard-shell suitcase)

# In a trial

- item 3, Gray weekender duffel, until 2026-08-14; substitutes: the backpack
"""

OUTPUT = {
    "groups": [
        {
            "title": "Two bags",
            "purposes": [{"text": "weekend trips", "inferred": False}],
            "why": "They cover the same trips.",
            "item_indexes": [2, 3],
        }
    ]
}
GROUPS = [
    DeclutteringGroup(
        title="Two bags",
        purposes=[Purpose(text="weekend trips", inferred=False)],
        why="They cover the same trips.",
        item_ids=[SUITCASE, DUFFEL],
    )
]
USAGE_RECORD = Usage(
    model=CHAT_MODEL,
    prompt_tokens=1850,
    completion_tokens=420,
    total_tokens=2270,
    cost_cents=0.0321,
)


# Rendering


@pytest.mark.parametrize(
    ("days", "phrase"),
    [(0, "never used"), (1, "used daily"), (91.31, "used a few times a year"), (12, "use unknown")],
)
def test_the_frequency_is_a_phrase(days: float, phrase: str) -> None:
    assert frequency_phrase(days) == phrase


def test_the_summary_names_the_container_and_with_cost_the_price() -> None:
    names = {item.id: item.name for item in ITEMS}

    assert (
        item_summary(ITEMS[1], names, with_cost=True)
        == "bags; navy; in the Bedroom wardrobe; used a few times a year; bought for $149, "
        "upkeep $0 a year"
    )
    assert (
        item_summary(ITEMS[0], names, with_cost=False)
        == "furniture; white; a container; used daily"
    )


def test_a_container_the_catalog_lacks_is_left_out_of_the_summary() -> None:
    orphan = item(SUITCASE, 7, "Suitcase", stored_in=uuid.uuid4())

    assert item_summary(orphan, {SUITCASE: "Suitcase"}, with_cost=False) == (
        "bags; navy; used a few times a year"
    )


def test_the_discovery_input_numbers_the_items_and_labels_the_links() -> None:
    assert build_discovery_input(ITEMS, PROFILE, TRIALS, TODAY) == DISCOVERY_INPUT


def test_the_discovery_input_says_when_nothing_is_known() -> None:
    text = build_discovery_input(ITEMS[:1], [], [], TODAY)

    assert "# About the person\n\nNothing is known about the person.\n" in text
    assert text.endswith("# In a trial\n\nNone.\n")


def test_the_discovery_input_says_when_the_items_are_a_part_of_the_catalog() -> None:
    text = build_discovery_input(ITEMS[:2], PROFILE, TRIALS, TODAY, catalog_size=5)

    assert text.startswith(
        f"Today is {TODAY.isoformat()}.\n"
        "The person chose these 2 items of their 5 for this run. "
        "The rest of the catalog is not shown.\n\n# Items\n\n1. "
    )


def test_a_link_to_an_item_the_catalog_lacks_renders_as_the_text_alone() -> None:
    text = build_discovery_input(ITEMS[:2], PROFILE, TRIALS, TODAY)

    assert "   - Packed for the same trips.\n" in text
    assert text.endswith("# In a trial\n\nNone.\n")


# The session prompt


def test_the_session_prompt_holds_the_rules_the_group_and_the_rest() -> None:
    expected = f"""\
{SESSION_RULES}
# The group

**Two bags**

- Purpose: weekend trips
- Purpose (inferred): work trips

They cover the same trips.

## Its items

- ID {SUITCASE_HANDLE}: Navy hard-shell suitcase (bags; navy; in the Bedroom wardrobe; used a few \
times a year; bought for $149, upkeep $0 a year)
  Functions: carries clothes for a trip; rolls on wheels
  - A cabin-sized suitcase.
  - Packed for the same trips. (about ID {DUFFEL_HANDLE}, Gray weekender duffel)
- ID {DUFFEL_HANDLE}: Gray weekender duffel (bags; gray, brown; never used; bought for $149, upkeep \
$0 a year)

# The rest of the catalog

- ID {WARDROBE_HANDLE}: Bedroom wardrobe (furniture; white; a container; used daily)

# About the person

- I live alone.
- I keep this suitcase for work trips. (about ID {SUITCASE_HANDLE}, Navy hard-shell suitcase)

# Active trials

- ID {DUFFEL_HANDLE}, Gray weekender duffel, until 2026-08-14; substitutes: the backpack

Today is 2026-07-15.
"""

    assert build_session_prompt(GROUP, ITEMS, PROFILE, TRIALS, TODAY) == expected


def test_the_session_prompt_leaves_out_a_group_item_the_catalog_lacks() -> None:
    group = GROUP.model_copy(update={"item_ids": [SUITCASE, uuid.uuid4()]})

    prompt = build_session_prompt(group, ITEMS, [], [], TODAY)

    assert prompt.count("\n- ID ") == 3
    assert (
        f"\n- ID {DUFFEL_HANDLE}: Gray weekender duffel (bags; gray, brown; never used)\n" in prompt
    )
    assert "# Active trials\n\nNone.\n" in prompt


def test_the_session_prompt_says_when_the_group_is_the_whole_catalog() -> None:
    prompt = build_session_prompt(GROUP, ITEMS[1:], [], [], TODAY)

    assert "# The rest of the catalog\n\nNothing else.\n" in prompt


# Mapping the answer


def test_groups_are_mapped_to_ids_with_their_texts_cleaned() -> None:
    output = {
        "groups": [
            {
                "title": "  Two \n bags ",
                "purposes": [
                    {"text": " weekend  trips ", "inferred": False},
                    {"text": " \n", "inferred": True},
                ],
                "why": "They\ncover the same trips.",
                "item_indexes": [2, 3, 2, 0, 4, -1],
            }
        ]
    }

    assert parse_groups(output, ITEMS) == (GROUPS, 0)


@pytest.mark.parametrize(
    "group",
    [
        {"title": "One item", "purposes": [], "why": "Why.", "item_indexes": [2]},
        {"title": "One known", "purposes": [], "why": "Why.", "item_indexes": [2, 9]},
        {"title": " ", "purposes": [], "why": "Why.", "item_indexes": [2, 3]},
        {"title": "No why", "purposes": [], "why": "\n", "item_indexes": [2, 3]},
    ],
    ids=["one-item", "one-known-item", "blank-title", "blank-why"],
)
def test_an_unusable_group_is_dropped_and_counted(group: dict[str, Any]) -> None:
    assert parse_groups({"groups": [group]}, ITEMS) == ([], 1)


def test_texts_are_clipped_and_the_lists_capped() -> None:
    long = "x" * (MAX_NOTE_LENGTH + 1)
    group = {
        "title": long,
        "purposes": [{"text": long, "inferred": True}] * (MAX_PURPOSES + 2),
        "why": long,
        "item_indexes": [1, 2],
    }

    groups, dropped = parse_groups({"groups": [group] * (MAX_GROUPS + 2)}, ITEMS)

    assert (len(groups), dropped) == (MAX_GROUPS, 2)
    assert len(groups[0].title) == MAX_SHORT_TEXT_LENGTH
    assert len(groups[0].why) == MAX_NOTE_LENGTH
    assert len(groups[0].purposes) == MAX_PURPOSES
    assert len(groups[0].purposes[0].text) == MAX_SHORT_TEXT_LENGTH


@pytest.mark.parametrize(
    ("output", "message"),
    [
        ({"groups": "none"}, "groups: Input should be a valid list"),
        ({"groups": [{"title": "x"}]}, "groups.0.purposes: Field required"),
        (
            {"groups": [{**OUTPUT["groups"][0], "item_indexes": ["two"]}]},
            "groups.0.item_indexes.0: Input should be a valid integer",
        ),
        ([], "the answer: Input should be a valid dictionary"),
    ],
)
def test_an_answer_of_the_wrong_shape_is_rejected(output: object, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        parse_groups(output, ITEMS)


# The call


async def discover_on(
    settings: Settings, response: httpx.Response, **kwargs: Any
) -> tuple[Discovery, dict[str, object], httpx.Request]:
    with respx.mock(assert_all_called=True) as mock:
        route = mock.post(OPENROUTER_URL).mock(return_value=response)
        async with httpx.AsyncClient() as client:
            log: dict[str, object] = {}
            result = await discover(client, settings, ITEMS, PROFILE, TRIALS, TODAY, log, **kwargs)
    return result, log, route.calls[0].request


async def test_the_discovery_sends_the_catalog_with_the_schema_and_maps_the_answer(
    make_settings: Callable[..., Settings],
) -> None:
    result, log, request = await discover_on(
        make_settings(), httpx.Response(200, json=completion(OUTPUT))
    )

    assert json.loads(request.content) == {
        "model": CHAT_MODEL,
        "stream": False,
        "messages": [
            {"role": "system", "content": DISCOVERY_PROMPT},
            {"role": "user", "content": DISCOVERY_INPUT},
        ],
        "reasoning": {"effort": "low"},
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
    assert request.extensions["timeout"] == dict.fromkeys(
        ("connect", "read", "write", "pool"), DISCOVERY_TIMEOUT_SECONDS
    )
    assert result == Discovery(GROUPS, USAGE_RECORD, 0)
    assert log == {
        "upstream_status": 200,
        "prompt_tokens": 1850,
        "completion_tokens": 420,
        "total_tokens": 2270,
        "cost_cents": 0.0321,
        "output_chars": len(json.dumps(OUTPUT)),
        "groups": 1,
        "dropped_groups": 0,
    }


async def test_the_call_takes_another_model_and_effort(
    make_settings: Callable[..., Settings],
) -> None:
    result, _, request = await discover_on(
        make_settings(),
        httpx.Response(200, json=completion(OUTPUT)),
        model="acme/judge-1",
        reasoning_effort="high",
    )

    body = json.loads(request.content)
    assert (body["model"], body["reasoning"]) == ("acme/judge-1", {"effort": "high"})
    assert result.usage is not None
    assert result.usage.model == "acme/judge-1"


async def test_the_call_says_when_the_items_are_a_part_of_the_catalog(
    make_settings: Callable[..., Settings],
) -> None:
    _, _, request = await discover_on(
        make_settings(), httpx.Response(200, json=completion(OUTPUT)), catalog_size=66
    )

    catalog = json.loads(request.content)["messages"][1]["content"]
    assert catalog.startswith(
        f"Today is {TODAY.isoformat()}.\n"
        f"The person chose these {len(ITEMS)} items of their 66 for this run. "
        "The rest of the catalog is not shown.\n\n# Items\n"
    )


async def test_fences_around_the_answer_are_removed(
    make_settings: Callable[..., Settings],
) -> None:
    fenced = f"```json\n{json.dumps(OUTPUT)}\n```"

    result, _, _ = await discover_on(make_settings(), httpx.Response(200, json=completion(fenced)))

    assert result.groups == GROUPS


@pytest.mark.parametrize(
    ("body", "code", "message"),
    [
        (completion(OUTPUT, refusal="No."), "sensitive_content", "The model refused the request."),
        (
            completion(OUTPUT, finish_reason="content_filter"),
            "sensitive_content",
            "The provider filtered the model output.",
        ),
        (
            {"choices": [], "usage": completion(OUTPUT)["usage"]},
            "provider_error",
            "OpenRouter returned no choices.",
        ),
        (completion("not json"), "invalid_model_output", "The model output is not valid JSON."),
        (
            completion({"groups": "none"}),
            "invalid_model_output",
            "The model output is invalid: groups: Input should be a valid list",
        ),
        (completion(""), "invalid_model_output", "The model returned no output."),
    ],
    ids=["refusal", "content-filter", "no-choices", "not-json", "wrong-shape", "empty"],
)
async def test_a_bad_answer_fails_with_its_code_and_the_usage(
    make_settings: Callable[..., Settings], body: dict[str, Any], code: str, message: str
) -> None:
    with pytest.raises(ApiError) as excinfo:
        await discover_on(make_settings(), httpx.Response(200, json=body))

    assert (excinfo.value.code, excinfo.value.message) == (code, message)
    assert excinfo.value.usage == USAGE_RECORD


def test_the_items_in_the_prompts_are_a_sequence() -> None:
    # The scripts pass lists and the app's service a tuple: both render the same.
    items: Sequence[CatalogItem] = tuple(ITEMS)

    assert build_discovery_input(items, PROFILE, TRIALS, TODAY) == DISCOVERY_INPUT
