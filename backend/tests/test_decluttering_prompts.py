"""The prompts of decluttering: how an item is rendered for them, and the session prompt, built
around one target with its replacements and the assessment."""

import uuid
from collections.abc import Sequence
from datetime import date

import pytest

from app.catalog.handles import handle
from app.decluttering.prompts import SESSION_RULES, build_session_prompt
from app.decluttering.rendering import (
    ActiveTrial,
    CatalogItem,
    CatalogNote,
    frequency_phrase,
    item_summary,
)
from app.decluttering.schemas import (
    Assessment,
    CoveredFunction,
    MatchedFunction,
    Replacement,
    Target,
    Verdict,
)

WARDROBE = uuid.UUID("5eed0000-0000-4000-8000-000000000001")
SUITCASE = uuid.UUID("5eed0000-0000-4000-8000-000000000007")
DUFFEL = uuid.UUID("5eed0000-0000-4000-8000-000000000057")
BACKPACK = uuid.UUID("5eed0000-0000-4000-8000-000000000058")
# Their handles, from their numbers, which the session prompt names them by
WARDROBE_HANDLE, SUITCASE_HANDLE, DUFFEL_HANDLE, BACKPACK_HANDLE = (
    handle(1),
    handle(7),
    handle(57),
    handle(58),
)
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
    item(
        DUFFEL,
        57,
        "Gray weekender duffel",
        colors=("gray", "brown"),
        stored_in=WARDROBE,
        notes=(CatalogNote("A soft bag."),),
        functions=("packs for a few nights", "squashes flat for storage"),
    ),
    item(
        BACKPACK,
        58,
        "Olive roll-top backpack",
        colors=("olive",),
        days=0,
        functions=("carries clothes for a weekend", "holds a laptop"),
    ),
]
PROFILE = [
    CatalogNote("I live alone."),
    CatalogNote("I keep this suitcase for work trips.", SUITCASE),
]
TRIALS = [ActiveTrial(SUITCASE, date(2026, 8, 14), "the backpack")]


def assessment(verdict: Verdict = "tentative", **overrides: object) -> Assessment:
    fields: dict[str, object] = {
        "verdict": verdict,
        "why": "The backpack packs the same nights away.",
        "covered": [
            CoveredFunction(function="packs for a few nights", replacement_ids=[BACKPACK, SUITCASE])
        ],
        "uncovered": ["squashes flat for storage"],
        "doubt": "Do you ever take two bags?",
        **overrides,
    }
    return Assessment.model_validate(fields)


TARGET = Target(
    item_id=DUFFEL,
    replacements=[
        Replacement(
            item_id=BACKPACK,
            matches=[
                MatchedFunction(
                    function="packs for a few nights",
                    replacement_function="carries clothes for a weekend",
                    similarity=0.87,
                )
            ],
        ),
        Replacement(
            item_id=SUITCASE,
            matches=[
                MatchedFunction(
                    function="packs for a few nights",
                    replacement_function="carries clothes for a trip",
                    similarity=0.82,
                )
            ],
        ),
    ],
    assessment=assessment(),
)

SESSION_PROMPT = f"""\
{SESSION_RULES}
# The target

- ID {DUFFEL_HANDLE}: Gray weekender duffel (bags; gray, brown; in the Bedroom wardrobe; used a few \
times a year; bought for $149, upkeep $0 a year)
  Functions: packs for a few nights; squashes flat for storage
  - A soft bag.

# The replacements

- ID {BACKPACK_HANDLE}: Olive roll-top backpack (bags; olive; never used)
  Functions: carries clothes for a weekend; holds a laptop
  Near: packs for a few nights ≈ carries clothes for a weekend
- ID {SUITCASE_HANDLE}: Navy hard-shell suitcase (bags; navy; in the Bedroom wardrobe; used a few \
times a year)
  Functions: carries clothes for a trip; rolls on wheels
  Near: packs for a few nights ≈ carries clothes for a trip
  - A cabin-sized suitcase.
  - Packed for the same trips. (about ID {DUFFEL_HANDLE}, Gray weekender duffel)

# The assessment

The assessment is tentative: the replacements cover most of it, or a doubt remains.

The backpack packs the same nights away.

- Covered: packs for a few nights (ID {BACKPACK_HANDLE}, ID {SUITCASE_HANDLE})
- Uncovered: squashes flat for storage
- Doubt: Do you ever take two bags?

# The rest of the catalog

- ID {WARDROBE_HANDLE}: Bedroom wardrobe (furniture; white; a container; used daily)

# About the person

- I live alone.
- I keep this suitcase for work trips. (about ID {SUITCASE_HANDLE}, Navy hard-shell suitcase)

# Active trials

- ID {SUITCASE_HANDLE}, Navy hard-shell suitcase, until 2026-08-14; substitutes: the backpack

Today is 2026-07-15.
"""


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


# The session prompt


def test_the_session_prompt_holds_the_rules_the_target_the_replacements_and_the_rest() -> None:
    assert build_session_prompt(TARGET, ITEMS, PROFILE, TRIALS, TODAY) == SESSION_PROMPT


def test_the_session_prompt_says_what_the_catalog_no_longer_holds() -> None:
    gone = uuid.uuid4()
    target = TARGET.model_copy(
        update={
            "item_id": gone,
            "replacements": [TARGET.replacements[0].model_copy(update={"item_id": gone})],
            "assessment": assessment(
                covered=[CoveredFunction(function="packs for a few nights", replacement_ids=[gone])]
            ),
        }
    )

    prompt = build_session_prompt(target, ITEMS, [], [], TODAY)

    assert "# The target\n\nThe target is no longer in the catalog.\n\n" in prompt
    assert (
        "# The replacements\n\nNone found: no other item has a function near the target's.\n\n"
        in prompt
    )
    assert "\n- Covered: packs for a few nights (?)\n" in prompt
    # Every item is in the rest, since none is shown above
    assert prompt.count("\n- ID ") == len(ITEMS)
    assert "# About the person\n\nNothing is known about the person.\n" in prompt
    assert prompt.endswith("# Active trials\n\nNone.\n\nToday is 2026-07-15.\n")


def test_the_session_prompt_says_when_nothing_else_is_in_the_catalog() -> None:
    prompt = build_session_prompt(TARGET, ITEMS[1:], [], [], TODAY)

    assert "# The rest of the catalog\n\nNothing else.\n" in prompt


@pytest.mark.parametrize(
    ("verdict", "line"),
    [
        (
            "confident",
            "The assessment is confident that the replacements cover what the target does.",
        ),
        ("none", "The assessment is that a function that matters stays uncovered."),
    ],
)
def test_the_assessment_renders_its_verdict_and_says_when_it_lists_nothing(
    verdict: Verdict, line: str
) -> None:
    target = TARGET.model_copy(
        update={"assessment": assessment(verdict, covered=[], uncovered=[], doubt=None)}
    )

    prompt = build_session_prompt(target, ITEMS, PROFILE, TRIALS, TODAY)

    assert (
        f"# The assessment\n\n{line}\n\nThe backpack packs the same nights away.\n\n"
        "- Covered: nothing\n- Uncovered: nothing\n- Doubt: none\n\n# The rest of the catalog\n"
        in prompt
    )


def test_the_items_in_the_prompt_are_a_sequence() -> None:
    # The scripts pass lists and the app's service a tuple: both render the same.
    items: Sequence[CatalogItem] = tuple(ITEMS)

    assert build_session_prompt(TARGET, items, PROFILE, TRIALS, TODAY) == SESSION_PROMPT
