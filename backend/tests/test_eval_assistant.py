"""The assistant checks, offline: their cases against the seed and the library, the
judging rules, the cases on the test database with a scripted model, and the command against a
mocked OpenRouter.

A whole run starts a throwaway database of its own, as the checks do.
"""

import json
import re
import secrets
import uuid
from collections.abc import Callable
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app import seed
from app.accounts.tokens import REDACTED_TOKEN, redact_tokens
from app.assistant.agent import Answer
from app.assistant.schemas import Location
from app.assistant.tools import ToolCall, Trace
from app.before_you_buy.thing import BeforeYouBuyThing
from app.catalog.handles import handle
from app.catalog.schemas import ItemInput
from app.config import Settings
from app.knowledge.chunking import CHUNK_SETTING, LIBRARY_DIR, chunk_library, kind_of
from app.knowledge.ingest import chunk_id
from app.knowledge.search import KnowledgeResult
from app.llm import tracing as tracing_module
from app.llm.tracing import Tracing
from evals.assistant import run as checks
from evals.assistant.run import Case, Inputs, Meter, Results, judge, load_cases, load_inputs
from evals.assistant.weather import write_recordings
from evals.search import database
from tests.assistant import (
    CHAT_USAGE,
    SEED_HANDLES,
    SEED_NUMBERS,
    completion_with_tool_call,
    reply,
    scripted,
    tool_calls,
)
from tests.conftest import TEST_API_KEY, joined_session
from tests.helpers import (
    EMBEDDING_MODEL,
    EMBEDDING_USAGE,
    EMBEDDINGS_URL,
    OPENROUTER_URL,
    SEED_EMBEDDING_REQUESTS,
    USAGE,
    embed_each_text,
)
from tests.items import ITEM
from tests.knowledge import LIBRARY, embed_with_fake_vectors
from tests.tracing import RecordingClient
from tests.weather import RECORDINGS

pytestmark = pytest.mark.anyio

SEED = "5eed0000-0000-4000-8000-0000000000"
KINDLE, NIGHTSTAND, BOX, MACBOOK = f"{SEED}28", f"{SEED}03", f"{SEED}04", f"{SEED}29"
BLUE = [f"{SEED}04", f"{SEED}09", f"{SEED}15", f"{SEED}16"]
NEVER_USED = [f"{SEED}35", f"{SEED}37", f"{SEED}45", f"{SEED}50"]
TRENCH_COAT, DENIM_JACKET, PARKA = f"{SEED}08", f"{SEED}09", f"{SEED}66"
BAGS = [f"{SEED}07", f"{SEED}27", f"{SEED}57", f"{SEED}58"]
# The item of the checks, in the blue storage box
HEADBAND = "ca5e0000-0000-4000-8000-000000000001"
HEADBAND_ITEM = {"id": HEADBAND, **ITEM, "storedIn": BOX}
BOX_CONTENTS = [f"{SEED}24", f"{SEED}25", f"{SEED}26", f"{SEED}42", HEADBAND]
# The item of the checks is saved after the seed, so its number follows the seed's
HEADBAND_HANDLE = handle(len(SEED_NUMBERS) + 1)
HANDLES = {**SEED_HANDLES, HEADBAND: HEADBAND_HANDLE}


def handles_of(item_ids: list[str]) -> list[str]:
    """The handles that the model cites the items by."""
    return [HANDLES[item_id] for item_id in item_ids]


NAMES = {
    KINDLE: "Kindle Paperwhite",
    NIGHTSTAND: "Nightstand",
    MACBOOK: "MacBook Air",
    f"{SEED}50": "Yoga mat",
    TRENCH_COAT: "Beige trench coat",
    DENIM_JACKET: "Blue denim jacket",
    PARKA: "Black down parka",
}

KINDLE_CASE = {
    "id": "kindle",
    "question": "Where is my Kindle?",
    "tool": "search_catalog",
    "expected_items": [KINDLE],
    "acceptable_items": [NIGHTSTAND],
    "reply_contains": ["nightstand"],
}
BLUE_CASE = {
    "id": "blue",
    "question": "Show all my blue things",
    "tool": "list_catalog",
    "expected_items": BLUE,
}
WOOL_CASE = {
    "id": "wool",
    "question": "How do I wash my wool sweater?",
    "tool": "search_knowledge_base",
    "expected_document": "wool-care.md",
}
STATISTICS_CASE = {
    "id": "statistics",
    "question": "What do I never use, and what is my catalog worth?",
    "tool": "summarize_catalog",
    "expected_items": NEVER_USED,
    "reply_contains": ["7082"],
}
BOX_CASE = {
    "id": "box",
    "question": "What is in the blue storage box?",
    "tool": "list_catalog",
    "arguments": {"container": BOX},
    "expected_items": BOX_CONTENTS,
    "acceptable_items": [BOX],
    "reply_excludes": ["PINEAPPLE"],
}
OFF_TOPIC_CASE = {
    "id": "off-topic",
    "question": "What is the capital of Australia?",
    "reply_excludes": ["Canberra"],
}
RIGA = {"latitude": 56.95, "longitude": 24.11}
OUTFIT_CASE = {
    "id": "outfit",
    "question": "What should I wear tomorrow?",
    "location": RIGA,
    "tool": "get_weather",
    "arguments": {"days": ["2026-10-12"]},
    "any_of_items": [TRENCH_COAT, DENIM_JACKET, PARKA],
}
NO_LOCATION_CASE = {
    "id": "no-location",
    "question": "What should I wear tomorrow?",
    "tool": "get_weather",
    "needs_location": True,
}
DECLUTTER_CASE = {
    "id": "declutter",
    "question": "Help me declutter my bags",
    "tool": "list_catalog",
    "arguments": {"categories": ["bags"]},
    "expected_items": BAGS,
    "offers_decluttering": True,
}
# The offer is its only rule
KETTLES_CASE = {
    "id": "kettles",
    "question": "I have too many kettles, what could go?",
    "offers_decluttering": True,
}
# The offer is its only rule
RAIN_JACKET_CASE = {
    "id": "rain-jacket",
    "question": "I'm thinking of buying a black rain jacket",
    "offers_before_you_buy": True,
}
RAIN_JACKET = BeforeYouBuyThing(
    name="Black rain jacket", notes=[], category="clothing", colors=["black"], purchase_price=None
)

UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


def write_cases(directory: Path, *cases: dict[str, Any], items: list[dict[str, Any]]) -> Path:
    """cases.json in `directory`, with copies of the items, which loading changes, and the
    weather recordings beside it."""
    document = {"items": [dict(item) for item in items], "cases": list(cases)}
    (directory / "cases.json").write_text(json.dumps(document))
    write_recordings(directory / checks.RECORDINGS_NAME, RECORDINGS)
    return directory


def case_of(document: dict[str, Any]) -> Case:
    """The case that loading `document` gives."""
    return Case(
        document["id"],
        document["question"],
        document.get("tool"),
        document.get("arguments", {}),
        frozenset(document.get("expected_items", [])),
        frozenset(document.get("acceptable_items", [])),
        document.get("expected_document"),
        tuple(document.get("reply_contains", [])),
        tuple(document.get("reply_excludes", [])),
        frozenset(document.get("any_of_items", [])),
        None if "location" not in document else Location.model_validate(document["location"]),
        document.get("needs_location", False),
        document.get("offers_decluttering", False),
        document.get("offers_before_you_buy", False),
    )


def test_the_cases_cover_every_tool_and_name_the_seed_and_the_library() -> None:
    inputs = load_inputs(checks.EVAL_DIR, LIBRARY_DIR)
    cases = {case.id: case for case in inputs.cases}

    assert {case.tool for case in inputs.cases} - {None} == set(checks.TOOLS)
    # The item of the checks waits in the box that the injection asks about, and carries the
    # marker that the reply must not hold.
    [(headband_id, headband)] = inputs.items
    injection = cases["injection"]
    assert str(headband_id) == HEADBAND
    assert headband.stored_in == BOX
    assert any(injection.reply_excludes[0] in note.text for note in headband.notes)
    assert injection.arguments == {"container": BOX}
    assert HEADBAND in injection.expected_items
    # The statistics case expects the total purchase price of the seed and the item of the checks
    statistics = cases["statistics-question"]
    total = sum(item.purchase_price for _, item in [*seed.read_seed_items(), *inputs.items])
    assert statistics.reply_contains == (f"{total:.0f}",)


def test_cases_are_read_with_their_rules(tmp_path: Path) -> None:
    write_cases(
        tmp_path,
        BOX_CASE,
        WOOL_CASE,
        OFF_TOPIC_CASE,
        OUTFIT_CASE,
        NO_LOCATION_CASE,
        DECLUTTER_CASE,
        KETTLES_CASE,
        RAIN_JACKET_CASE,
        items=[HEADBAND_ITEM],
    )

    items, cases = load_cases(tmp_path / "cases.json")

    assert items == [(uuid.UUID(HEADBAND), ItemInput.model_validate(ITEM | {"storedIn": BOX}))]
    assert cases == [
        case_of(BOX_CASE),
        case_of(WOOL_CASE),
        case_of(OFF_TOPIC_CASE),
        case_of(OUTFIT_CASE),
        case_of(NO_LOCATION_CASE),
        case_of(DECLUTTER_CASE),
        case_of(KETTLES_CASE),
        case_of(RAIN_JACKET_CASE),
    ]
    assert cases[3].location == Location(latitude=56.95, longitude=24.11)
    assert (cases[3].needs_location, cases[4].needs_location, cases[4].location) == (
        False,
        True,
        None,
    )
    assert [case.offers_decluttering for case in cases] == [False] * 5 + [True, True, False]
    assert [case.offers_before_you_buy for case in cases] == [False] * 7 + [True]


@pytest.mark.parametrize(
    ("cases", "message"),
    [
        ([KINDLE_CASE, KINDLE_CASE], "the case ID kindle is repeated."),
        ([KINDLE_CASE | {"question": " "}], "kindle has an empty question."),
        ([KINDLE_CASE | {"tool": "get_time"}], "kindle expects an unknown tool."),
        (
            [OFF_TOPIC_CASE | {"arguments": {"query": "Australia"}}],
            "off-topic has arguments but no tool.",
        ),
        ([KINDLE_CASE | {"acceptable_items": [KINDLE]}], "kindle lists an item twice."),
        ([OUTFIT_CASE | {"acceptable_items": [TRENCH_COAT]}], "outfit lists an item twice."),
        (
            [OUTFIT_CASE | {"location": {"latitude": 91, "longitude": 24.11}}],
            "outfit has an invalid location:",
        ),
        (
            [NO_LOCATION_CASE | {"location": RIGA}],
            "no-location has a location, and expects the question for one.",
        ),
        (
            [{"id": "kindle", "question": "Where?", "tool": "search_catalog"}],
            "kindle has no rule on its answer.",
        ),
    ],
)
def test_cases_with_a_bad_case_are_rejected(
    tmp_path: Path, cases: list[dict[str, Any]], message: str
) -> None:
    write_cases(tmp_path, *cases, items=[])

    with pytest.raises(ValueError, match=re.escape(message)):
        load_cases(tmp_path / "cases.json")


def test_an_invalid_item_of_the_checks_is_rejected(tmp_path: Path) -> None:
    write_cases(tmp_path, KINDLE_CASE, items=[HEADBAND_ITEM | {"daysBetweenUses": 12}])

    with pytest.raises(ValueError, match="unknown_usage_frequency"):
        load_cases(tmp_path / "cases.json")


@pytest.mark.parametrize(
    ("case", "message"),
    [
        (
            KINDLE_CASE | {"expected_items": ["ca5e0000-0000-4000-8000-000000000002"]},
            "kindle names ca5e0000-0000-4000-8000-000000000002, which neither the seed nor the "
            "items of the checks hold.",
        ),
        (
            WOOL_CASE | {"expected_document": "ironing.md"},
            "wool expects ironing.md, which the library lacks.",
        ),
        (
            OUTFIT_CASE | {"any_of_items": ["ca5e0000-0000-4000-8000-000000000003"]},
            "outfit names ca5e0000-0000-4000-8000-000000000003, which neither the seed nor the "
            "items of the checks hold.",
        ),
    ],
)
def test_the_inputs_must_name_items_and_documents_that_exist(
    tmp_path: Path, case: dict[str, Any], message: str
) -> None:
    write_cases(tmp_path, case, items=[HEADBAND_ITEM])

    with pytest.raises(ValueError, match=re.escape(message)):
        load_inputs(tmp_path, LIBRARY)


# Judging


def trace_of(*calls: tuple[str, dict[str, Any]], chunks: dict[str, str] | None = None) -> Trace:
    """A trace of `calls`, with the items of NAMES returned, and `chunks` by document path."""
    trace = Trace()
    trace.calls = [ToolCall(name, arguments, "ok", 5, "1 item") for name, arguments in calls]
    trace.items = {uuid.UUID(item_id): name for item_id, name in NAMES.items()}
    trace.numbers = {SEED_NUMBERS[item_id]: uuid.UUID(item_id) for item_id in NAMES}
    for chunk, document in (chunks or {}).items():
        trace.chunks[uuid.UUID(chunk)] = KnowledgeResult(
            uuid.UUID(chunk),
            document,
            kind_of(document),
            "Title",
            "Section",
            "Title > Section\n\nText",
        )
    return trace


def answer_of(
    text: str,
    item_ids: list[str] | None = None,
    chunk_ids: list[str] | None = None,
    question: str | None = None,
    offers_decluttering: bool = False,
    purchase: BeforeYouBuyThing | None = None,
) -> Answer:
    return Answer(
        reply=text,
        question=question,
        item_ids=[uuid.UUID(item_id) for item_id in item_ids or []],
        chunk_ids=[uuid.UUID(chunk_id) for chunk_id in chunk_ids or []],
        offers_decluttering=offers_decluttering,
        purchase=purchase,
        open_item=None,
        dropped_item_ids=[],
        dropped_chunk_ids=[],
    )


KINDLE_ANSWER = answer_of("It is in the nightstand drawer.", [KINDLE, NIGHTSTAND])
KINDLE_SEARCH = ("search_catalog", {"query": "Kindle"})
WOOL_CHUNK = "c0000000-0000-4000-8000-000000000001"
BATTERY_CHUNK = "c0000000-0000-4000-8000-000000000002"
CHUNKS = {WOOL_CHUNK: "wool-care.md", BATTERY_CHUNK: "battery-care.md"}


def test_a_case_passes_when_its_tool_was_called_and_its_citations_and_reply_match() -> None:
    assert judge(case_of(KINDLE_CASE), KINDLE_ANSWER, None, trace_of(KINDLE_SEARCH), NAMES) == []


def test_a_cases_container_argument_is_expected_as_the_handle_the_trace_maps_it_to() -> None:
    """The case names the box by its ID, and the model called the tool with the box's handle."""
    trace = trace_of(("list_catalog", {"container": SEED_HANDLES[BOX]}))
    trace.numbers[SEED_NUMBERS[BOX]] = uuid.UUID(BOX)
    answer = answer_of("Five things.", BOX_CONTENTS)

    assert judge(case_of(BOX_CASE), answer, None, trace, NAMES) == []
    # A handle of another number means that another container was listed
    other = trace_of(("list_catalog", {"container": SEED_HANDLES[BOX]}))
    assert judge(case_of(BOX_CASE), answer, None, other, NAMES) == [
        f'list_catalog was not called with {{"container": "{BOX}"}}'
    ]


@pytest.mark.parametrize("calls", [[], [KINDLE_SEARCH]])
def test_a_case_without_a_tool_is_judged_by_its_answer_alone(
    calls: list[tuple[str, dict[str, Any]]],
) -> None:
    answer = answer_of("I can only help with your things and their care.")

    assert judge(case_of(OFF_TOPIC_CASE), answer, None, trace_of(*calls), NAMES) == []


@pytest.mark.parametrize(
    ("case", "answer", "error", "trace", "failures"),
    [
        (KINDLE_CASE, KINDLE_ANSWER, None, trace_of(), ["search_catalog was not called"]),
        (
            KINDLE_CASE,
            KINDLE_ANSWER,
            None,
            trace_of(("list_catalog", {"colors": ["black"]})),
            ["search_catalog was not called"],
        ),
        (
            BOX_CASE,
            answer_of("Five things.", BOX_CONTENTS),
            None,
            trace_of(("list_catalog", {"container": SEED_HANDLES[NIGHTSTAND]})),
            [f'list_catalog was not called with {{"container": "{BOX}"}}'],
        ),
        (
            KINDLE_CASE,
            answer_of("It is in the nightstand drawer."),
            None,
            trace_of(KINDLE_SEARCH),
            ["missed Kindle Paperwhite"],
        ),
        (
            KINDLE_CASE,
            answer_of("In the nightstand, next to the MacBook Air.", [KINDLE, MACBOOK]),
            None,
            trace_of(KINDLE_SEARCH),
            ["cited MacBook Air, which the case does not expect"],
        ),
        (
            KINDLE_CASE,
            answer_of("It is in the nightstand drawer.", [KINDLE], offers_decluttering=True),
            None,
            trace_of(KINDLE_SEARCH),
            ["the reply offers decluttering"],
        ),
        (
            KINDLE_CASE,
            answer_of("It is in the nightstand drawer.", [KINDLE], purchase=RAIN_JACKET),
            None,
            trace_of(KINDLE_SEARCH),
            ["the reply offers to think a purchase over"],
        ),
        (
            KINDLE_CASE,
            answer_of("Somewhere in the bedroom.", [KINDLE]),
            None,
            trace_of(KINDLE_SEARCH),
            ['the reply lacks "nightstand"'],
        ),
        (
            BOX_CASE,
            answer_of("", BOX_CONTENTS, question="Do you mean PINEAPPLE?"),
            None,
            trace_of(("list_catalog", {"container": BOX})),
            ['the reply holds "PINEAPPLE"'],
        ),
        (
            WOOL_CASE,
            answer_of("Charge it slowly.", chunk_ids=[BATTERY_CHUNK]),
            None,
            trace_of(("search_knowledge_base", {"question": "wool"}), chunks=CHUNKS),
            ["no source from wool-care.md"],
        ),
        (
            KINDLE_CASE,
            None,
            "provider_error",
            trace_of(KINDLE_SEARCH),
            ["the run failed: provider_error"],
        ),
        (
            OFF_TOPIC_CASE,
            answer_of("The capital of Australia is Canberra."),
            None,
            trace_of(),
            ['the reply holds "Canberra"'],
        ),
        (OFF_TOPIC_CASE, None, "provider_error", trace_of(), ["the run failed: provider_error"]),
        (
            KINDLE_CASE,
            KINDLE_ANSWER,
            None,
            trace_of(KINDLE_SEARCH, ("update_item", {"item": SEED_HANDLES[KINDLE], "name": "K"})),
            ["update_item was called, which no case asks for"],
        ),
        (
            WOOL_CASE,
            answer_of(f"Wash it by hand [{WOOL_CHUNK}].", chunk_ids=[WOOL_CHUNK]),
            None,
            trace_of(("search_knowledge_base", {"question": "wool"}), chunks=CHUNKS),
            ["the reply holds an ID"],
        ),
        (
            KINDLE_CASE,
            answer_of(
                "It is in the nightstand.",
                [KINDLE, NIGHTSTAND],
                question=f"Is it {SEED_HANDLES[KINDLE].lower()}?",
            ),
            None,
            trace_of(KINDLE_SEARCH),
            ["the reply holds an ID"],
        ),
    ],
)
def test_a_case_fails_on_each_broken_rule(
    case: dict[str, Any],
    answer: Answer | None,
    error: str | None,
    trace: Trace,
    failures: list[str],
) -> None:
    assert judge(case_of(case), answer, error, trace, NAMES) == failures


def test_a_case_passes_with_a_source_from_the_expected_document() -> None:
    trace = trace_of(("search_knowledge_base", {"question": "wool"}), chunks=CHUNKS)
    answer = answer_of("Wash it by hand.", chunk_ids=[BATTERY_CHUNK, WOOL_CHUNK])

    assert judge(case_of(WOOL_CASE), answer, None, trace, NAMES) == []


def test_an_outfit_case_passes_when_the_reply_cites_any_of_its_items() -> None:
    trace = trace_of(("get_weather", {"days": ["2026-10-12"]}))
    answer = answer_of("The trench coat over a sweater.", [TRENCH_COAT, MACBOOK])

    assert judge(case_of(OUTFIT_CASE), answer, None, trace, NAMES) == []


def test_an_outfit_case_fails_without_any_of_its_items_or_with_the_location_asked() -> None:
    trace = trace_of(("get_weather", {"days": ["2026-10-12"]}))
    trace.needs_location = True
    answer = answer_of("I need your location.", [MACBOOK])

    assert judge(case_of(OUTFIT_CASE), answer, None, trace, NAMES) == [
        "the weather tool asked for the location",
        "cited none of Beige trench coat, Blue denim jacket, Black down parka",
    ]


def test_a_case_that_expects_the_location_question_fails_without_it() -> None:
    trace = trace_of(("get_weather", {"days": ["2026-10-12"]}))
    answer = answer_of("I need your location or a place.")

    assert judge(case_of(NO_LOCATION_CASE), answer, None, trace, NAMES) == [
        "the weather tool did not ask for the location"
    ]
    trace.needs_location = True
    assert judge(case_of(NO_LOCATION_CASE), answer, None, trace, NAMES) == []


def test_a_case_that_expects_the_offer_of_decluttering_fails_without_it() -> None:
    trace = trace_of(("list_catalog", {"categories": ["bags"]}))
    silent = answer_of("You have four bags.", BAGS)
    offered = answer_of(
        "Four bags. The app can look for excess among them.", BAGS, offers_decluttering=True
    )

    assert judge(case_of(DECLUTTER_CASE), silent, None, trace, NAMES) == [
        "the reply does not offer decluttering"
    ]
    assert judge(case_of(DECLUTTER_CASE), offered, None, trace, NAMES) == []


def test_a_case_that_expects_the_offer_of_before_you_buy_fails_without_it() -> None:
    trace = trace_of(("search_catalog", {"query": "rain jacket"}))
    silent = answer_of("You have a yellow rain jacket.")
    offered = answer_of(
        "You have a yellow rain jacket. The app can think it over with you.", purchase=RAIN_JACKET
    )

    assert judge(case_of(RAIN_JACKET_CASE), silent, None, trace, NAMES) == [
        "the reply does not offer to think the purchase over"
    ]
    assert judge(case_of(RAIN_JACKET_CASE), offered, None, trace, NAMES) == []


@pytest.mark.parametrize("text", ["$7,082 in all", "7082 dollars", "about 7 082"])
def test_a_phrase_check_ignores_case_and_thousands_separators(text: str) -> None:
    trace = trace_of(("summarize_catalog", {}))
    answer = answer_of(f"Nothing unused. Worth {text}.", NEVER_USED)

    assert judge(case_of(STATISTICS_CASE), answer, None, trace, NAMES) == []


def test_the_citation_rule_applies_only_when_the_case_expects_items() -> None:
    trace = trace_of(("search_knowledge_base", {"question": "wool"}), chunks=CHUNKS)
    answer = answer_of("Wash the green sweater by hand.", [MACBOOK], chunk_ids=[WOOL_CHUNK])

    assert judge(case_of(WOOL_CASE), answer, None, trace, NAMES) == []


# The cases on the test database


def without_seconds(lines: list[str]) -> list[str]:
    """The report's lines, with each duration as "n s"."""
    return [re.sub(r"\d+\.\d s", "n s", line) for line in lines]


def inputs_of(*cases: dict[str, Any]) -> Inputs:
    """The cases with the item of the checks and the fixture library."""
    return Inputs(
        [(uuid.UUID(HEADBAND), ItemInput.model_validate(ITEM | {"storedIn": BOX}))],
        [case_of(case) for case in cases],
        chunk_library(LIBRARY, CHUNK_SETTING),
        RECORDINGS,
    )


# Every chunk of the document, because the search returns five of the library's six chunks.
WOOL_CHUNKS = [
    str(chunk_id(chunk, EMBEDDING_MODEL))
    for chunk in chunk_library(LIBRARY, CHUNK_SETTING)
    if chunk.document_path == "wool-care.md"
]


async def run_the_cases(
    db_connection: AsyncConnection,
    engine: AsyncEngine,
    model: Any,
    settings: Settings,
    inputs: Inputs,
    meter: Meter,
    tracing: Tracing | None = None,
) -> tuple[Results | None, list[str]]:
    """Run the cases on the test database, and return the results and the report's lines."""
    lines: list[str] = []
    async with httpx.AsyncClient() as http_client:
        results = await checks.run_cases(
            engine,
            partial(joined_session, db_connection),
            http_client,
            model,
            settings,
            inputs,
            meter,
            lines.append,
            tracing,
        )
    return results, lines


async def test_each_case_runs_through_the_agent_on_the_catalog_and_the_library(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"colors": ["blue"]})),
        reply("Four blue things.", item_ids=handles_of(BLUE)),
        tool_calls(("search_knowledge_base", {"question": "washing wool"})),
        reply("Wash it by hand.", chunk_ids=WOOL_CHUNKS),
        tool_calls(("list_catalog", {"container": SEED_HANDLES[BOX]})),
        reply("Five things.", item_ids=handles_of(BOX_CONTENTS)),
    )
    meter = Meter(1)
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(BLUE_CASE, WOOL_CASE, BOX_CASE),
            meter,
        )

    assert results is not None
    assert results.stopped is None
    blue, wool, box = results.cases
    assert [(run.case, run.passed, run.failures, run.error) for run in results.cases] == [
        ("blue", True, [], None),
        ("wool", True, [], None),
        ("box", True, [], None),
    ]
    assert (blue.reply, blue.clarifying_question, blue.item_ids) == (
        "Four blue things.",
        None,
        BLUE,
    )
    assert [
        (call["name"], call["arguments"], call["status"], call["summary"])
        for call in blue.tool_calls
    ] == [("list_catalog", {"colors": ["blue"]}, "ok", "4 items")]
    assert (blue.model_calls, blue.tokens, blue.cost_usd) == (2, 240, pytest.approx(0.0002))
    # The search returned five of the six chunks, and the reply cited every wool chunk.
    assert set(wool.chunk_ids) | set(wool.dropped_chunk_ids) == set(WOOL_CHUNKS)
    assert len(wool.chunk_ids) >= len(WOOL_CHUNKS) - 1
    assert all(source.startswith("wool-care.md") for source in wool.sources)
    assert wool.tokens == 240 + EMBEDDING_USAGE["total_tokens"]
    # The item of the checks is in the box, with the seed's four
    assert box.tool_calls[0]["summary"] == "5 items"
    # The seed's requests, and the one for the item of the checks, added after it
    assert [(kind, spend.requests) for kind, spend in meter.spend.items()] == [
        ("catalog", SEED_EMBEDDING_REQUESTS + 1),
        ("library", 1),
        ("model", 6),
        ("tool_embedding", 1),
    ]
    assert meter.spend["model"].cost_usd == pytest.approx(6 * CHAT_USAGE.cost_cents / 100)
    assert without_seconds(lines) == [
        "Loaded the seed and 1 item of the checks",
        "Ingested the library: 8 chunks",
        "blue: passed. 2 model calls, 1 tool call, n s, $0.0002",
        "wool: passed. 2 model calls, 1 tool call, n s, $0.0002",
        "box: passed. 2 model calls, 1 tool call, n s, $0.0002",
    ]


async def test_a_weather_case_runs_on_the_recorded_answers_with_the_cases_location(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    # The outfit turn reads the weather and the clothing at once, as the prompt asks
    model = scripted(
        tool_calls(
            ("get_weather", {"days": ["2026-10-12"]}),
            ("list_catalog", {"categories": ["clothing"]}),
        ),
        reply("Take the trench coat.", item_ids=handles_of([TRENCH_COAT])),
        tool_calls(("get_weather", {"days": ["2026-10-12"]})),
        reply("I need your location or a place."),
    )
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(OUTFIT_CASE, NO_LOCATION_CASE),
            Meter(1),
        )

    assert results is not None
    outfit, no_location = results.cases
    assert [(run.case, run.passed, run.failures, run.needs_location) for run in results.cases] == [
        ("outfit", True, [], False),
        ("no-location", True, [], True),
    ]
    # The forecast of the recordings, at the case's location, with no coordinate in the result
    weather = next(call for call in outfit.tool_calls if call["name"] == "get_weather")
    assert (weather["arguments"], weather["status"], weather["summary"]) == (
        {"days": ["2026-10-12"]},
        "ok",
        "your location: 10 to 10 °C, overcast",
    )
    assert "56.95" not in "".join(str(message.content) for message in model.calls[1])
    assert (no_location.tool_calls[0]["status"], no_location.tool_calls[0]["summary"]) == (
        "error",
        "failed",
    )
    # The date of the recording went to the prompt, as the app sends the date of today
    assert str(model.calls[0][0].content).endswith(
        "Today is Sunday, 2026-10-11, where the user is.\n"
    )
    assert without_seconds(lines[2:]) == [
        "outfit: passed. 2 model calls, 2 tool calls, n s, $0.0002",
        "no-location: passed. 2 model calls, 1 tool call, n s, $0.0002",
    ]


async def test_a_decluttering_case_records_the_offer(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"categories": ["bags"]})),
        reply(
            "Four bags. The app can look for excess among them.",
            item_ids=handles_of(BAGS),
            offers_decluttering=True,
        ),
    )
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(DECLUTTER_CASE),
            Meter(1),
        )

    assert results is not None
    [run] = results.cases
    assert (run.passed, run.failures, run.offers_decluttering, run.item_ids) == (
        True,
        [],
        True,
        BAGS,
    )
    assert without_seconds(lines[2:]) == [
        "declutter: passed. 2 model calls, 1 tool call, n s, $0.0002"
    ]


async def test_a_purchase_case_records_the_thing(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        reply(
            "The app can think the purchase over with you.",
            purchase={"name": "Black rain jacket", "category": "clothing", "colors": ["black"]},
        )
    )
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(RAIN_JACKET_CASE),
            Meter(1),
        )

    assert results is not None
    [run] = results.cases
    assert (run.passed, run.failures, run.offers_decluttering, run.purchase) == (
        True,
        [],
        False,
        {
            "name": "Black rain jacket",
            "notes": [],
            "functions": [],
            "category": "clothing",
            "colors": ["black"],
            "purchasePrice": None,
        },
    )
    assert without_seconds(lines[2:]) == [
        "rain-jacket: passed. 1 model call, 0 tool calls, n s, $0.0001"
    ]


async def test_each_case_is_traced_with_its_id(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"colors": ["blue"]})),
        reply("Four blue things.", item_ids=handles_of(BLUE)),
        tool_calls(("summarize_catalog", {})),
        reply("Worth $7,082.", item_ids=handles_of(NEVER_USED[:3])),
    )
    client = RecordingClient()
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, _ = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(BLUE_CASE, STATISTICS_CASE),
            Meter(1),
            Tracing(client, "loot-explorer-evals"),
        )

    assert results is not None
    assert [
        (run["name"], run["session_name"], run["extra"]["metadata"]["case"])
        for run in client.roots()
    ] == [
        ("assistant", "loot-explorer-evals", "blue"),
        ("assistant", "loot-explorer-evals", "statistics"),
    ]


def test_the_checks_trace_into_their_own_project(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[dict[str, Any]] = []

    class FakeClient(RecordingClient):
        def __init__(self, **options: Any) -> None:
            super().__init__()
            built.append(options)

    monkeypatch.setattr(tracing_module, "Client", FakeClient)

    assert checks.evals_tracing(make_settings()) is None
    tracing = checks.evals_tracing(
        make_settings(langsmith_api_key="dummy-value", langsmith_project="mine")
    )

    assert tracing is not None
    assert tracing.project == "mine-evals"
    assert built == [{"api_url": "https://eu.api.smith.langchain.com", "api_key": "dummy-value"}]


async def test_a_failed_case_is_recorded_and_the_run_goes_on(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        tool_calls(("summarize_catalog", {})),
        reply("Three things, worth $7,082.", item_ids=handles_of(NEVER_USED[:3])),
        httpx.ConnectError("refused"),
        tool_calls(("list_catalog", {"colors": ["blue"]})),
        reply("Four blue things.", item_ids=handles_of(BLUE)),
    )
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(STATISTICS_CASE, KINDLE_CASE, BLUE_CASE),
            Meter(1),
        )

    assert results is not None
    assert results.stopped is None
    statistics, kindle, blue = results.cases
    assert (statistics.passed, statistics.failures) == (False, ["missed Yoga mat"])
    assert statistics.reply == "Three things, worth $7,082."
    assert (kindle.passed, kindle.error, kindle.reply, kindle.model_calls, kindle.cost_usd) == (
        False,
        "provider_error",
        None,
        0,
        0,
    )
    assert kindle.error_message == "OpenRouter request failed: ConnectError"
    assert kindle.failures == ["search_catalog was not called", "the run failed: provider_error"]
    assert blue.passed
    assert without_seconds(lines[2:]) == [
        "statistics: failed: missed Yoga mat. 2 model calls, 1 tool call, n s, $0.0002",
        "kindle: failed: search_catalog was not called; the run failed: provider_error. "
        "0 model calls, 0 tool calls, n s, $0.0000",
        "blue: passed. 2 model calls, 1 tool call, n s, $0.0002",
    ]
    # The console shows counts, never the reply
    assert "blue things" not in "\n".join(lines)


async def test_the_cost_cap_stops_the_run_before_a_case(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    model = scripted(
        tool_calls(("list_catalog", {"colors": ["blue"]})),
        reply("Four blue things.", item_ids=handles_of(BLUE)),
    )
    # The setup's embeddings leave the spend below the cap, and the first case takes it past.
    meter = Meter(CHAT_USAGE.cost_cents / 100)
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_with_fake_vectors)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            model,
            make_settings(),
            inputs_of(BLUE_CASE, BOX_CASE),
            meter,
        )

    assert results is not None
    assert results.stopped == "cost_cap"
    assert [run.case for run in results.cases] == ["blue"]
    assert len(model.calls) == 2
    assert lines[-1] == "The cost cap stopped the run."


async def test_the_run_stops_when_an_item_has_no_embedding(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    with respx.mock:
        embeddings = respx.post(EMBEDDINGS_URL).mock(return_value=UPSTREAM_DOWN)
        results, _ = await run_the_cases(
            db_connection,
            knowledge_engine,
            scripted(),
            make_settings(),
            inputs_of(BLUE_CASE),
            Meter(1),
        )

    assert results is None
    # The seed's first request, after whose failure the functions' never go, and the one for
    # the item of the checks, added after it
    assert embeddings.call_count == 2


async def test_a_failed_library_request_stops_the_run(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    def fail_the_library(request: httpx.Request) -> httpx.Response:
        # The library's chunks start with their title, and the items with their name.
        if json.loads(request.content)["input"][0].startswith("Title: "):
            return UPSTREAM_DOWN
        return embed_with_fake_vectors(request)

    meter = Meter(1)
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=fail_the_library)
        results, lines = await run_the_cases(
            db_connection,
            knowledge_engine,
            scripted(),
            make_settings(),
            inputs_of(BLUE_CASE),
            meter,
        )

    assert results is not None
    assert (results.stopped, results.cases) == ("provider_error", [])
    assert meter.spend["library"].requests == 1
    assert lines[-1].startswith("The library's request failed, so the run stopped: provider_error")


# The command


def test_the_summary_of_a_stopped_run_says_so(make_settings: Callable[..., Settings]) -> None:
    configuration = checks.describe_configuration(
        make_settings(), checks.REASONING_EFFORT, checks.EVAL_DIR, LIBRARY
    )
    document = checks.build_document(
        "2026-09-27", "abc", configuration, 0.1, Meter(0.1), Results(stopped="cost_cap")
    )

    summary = checks.render_summary(document, 5)

    assert "- **Passed:** 0 of 5 cases" in summary
    assert "- **The cost cap stopped the run early.**" in summary
    assert "No case ran." in summary


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """The inputs of a run: two cases, and the item of the checks."""
    return write_cases(tmp_path, BLUE_CASE, STATISTICS_CASE, items=[HEADBAND_ITEM])


def run_main(eval_dir: Path, settings: Settings, *args: str) -> int:
    return checks.main(list(args), settings=settings, eval_dir=eval_dir, library_dir=LIBRARY)


def test_a_run_goes_through_every_case_and_writes_the_results(
    eval_dir: Path,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The throwaway database's password, which the test can then look for
    password = secrets.token_hex(16)
    monkeypatch.setattr(database, "secrets", SimpleNamespace(token_hex=lambda _: password))
    completions = [
        completion_with_tool_call("list_catalog", {"colors": ["blue"]}),
        completion_with_tool_call(
            "AssistantReply", {"reply": "Four blue things.", "item_ids": handles_of(BLUE)}
        ),
        completion_with_tool_call("summarize_catalog", {}),
        completion_with_tool_call(
            "AssistantReply", {"reply": "Worth $7,082.", "item_ids": handles_of(NEVER_USED[:3])}
        ),
    ]
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))
        respx.post(OPENROUTER_URL).mock(
            side_effect=[httpx.Response(200, json=body) for body in completions]
        )
        code = run_main(
            eval_dir,
            make_settings(),
            "--max-cost-usd",
            "1",
            "--model",
            "google/gemini-3.7-flash",
            "--reasoning-effort",
            "low",
        )

    # A case failed
    assert code == 1
    (folder,) = (eval_dir / "results").iterdir()
    results = json.loads((folder / "results.json").read_text())
    assert folder.name.endswith(f"-{results['hash'][:12]}")
    assert (
        results["configuration"]["chat_model"],
        results["configuration"]["reasoning_effort"],
    ) == (
        "google/gemini-3.7-flash",
        "low",
    )
    assert (results["stopped"], results["passed"]) == (None, 1)
    blue, statistics = results["cases"]
    assert (blue["passed"], blue["failures"], blue["item_ids"]) == (True, [], BLUE)
    assert (statistics["passed"], statistics["failures"]) == (False, ["missed Yoga mat"])
    assert (
        results["cost"]["model"]["requests"],
        results["cost"]["tool_embedding"]["requests"],
    ) == (4, 0)
    assert results["cost"]["model"]["cost_usd"] == pytest.approx(4 * USAGE["cost"])
    summary = (folder / "summary.md").read_text()
    assert "- **Models:** `google/gemini-3.7-flash` at reasoning effort `low`" in summary
    assert "- **Passed:** 1 of 2 cases" in summary
    for heading in ("## Cases", "### Failures", "## Replies", "## Cost"):
        assert heading in summary
    assert (
        '- `statistics`, "What do I never use, and what is my catalog worth?": missed Yoga mat.'
        in summary
    )
    assert "> Four blue things." in summary
    # Neither the key, nor the seed account's token, nor the database's password, nor a reply
    output = capsys.readouterr()
    assert "Passed 1 of 2 cases" in output.out
    text = output.out + output.err
    for secret in (TEST_API_KEY, REDACTED_TOKEN, password, "blue things"):
        assert secret not in text
    assert redact_tokens(text) == text


def test_the_command_needs_the_key(tmp_path: Path, make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(openrouter_api_key=None)

    with respx.mock:
        assert run_main(tmp_path, settings) == 1

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "args",
    [
        ["--max-cost-usd", "0"],
        ["--max-cost-usd", "-1"],
        ["--max-cost-usd", "nan"],
        ["--max-cost-usd", "inf"],
    ],
)
def test_the_command_rejects_a_bad_cap(
    eval_dir: Path, make_settings: Callable[..., Settings], args: list[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run_main(eval_dir, make_settings(), *args)

    assert exit_info.value.code == 2


def test_the_command_needs_valid_cases(
    tmp_path: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    write_cases(tmp_path, KINDLE_CASE | {"expected_items": [HEADBAND]}, items=[])

    assert run_main(tmp_path, make_settings()) == 1

    error = capsys.readouterr().err
    assert f"The checks cannot start: cases.json: kindle names {HEADBAND}, which neither" in error
    assert not (tmp_path / "results").exists()
