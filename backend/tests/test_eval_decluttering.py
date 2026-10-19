"""The decluttering checks, offline: the collection and the answer key, the comparison, the
results folder, the recommendation on the test database against a mocked OpenRouter, its
documents, the command, and the chat command with the scripted model and scripted answers.

A whole run of the command starts a throwaway database of its own, as the checks do.
"""

import json
import math
import re
import secrets
import shutil
import uuid
from collections.abc import Callable
from contextlib import nullcontext
from datetime import date
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
import respx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from sqlalchemy.ext.asyncio import AsyncConnection

from app import seed
from app.accounts.tokens import REDACTED_TOKEN, redact_tokens
from app.catalog.handles import handle
from app.commands import RequestCounts
from app.config import Settings
from app.decluttering.agent import MODEL_CALL_TIMEOUT_SECONDS, OPENING
from app.decluttering.assessment import Assessed, choose_target
from app.decluttering.schemas import Assessment, CoveredFunction
from app.decluttering.shortlist import Candidate, ranked, shortlist
from app.errors import ApiError
from app.llm.embeddings import OpenRouterEmbeddings
from app.schemas import Usage
from app.search.replacements import FunctionMatch, Replacement, Replacements
from evals.assistant.run import configuration_hash
from evals.decluttering import chat, recommend
from evals.decluttering.collection import (
    compare,
    load_answer_key,
    load_collection,
)
from evals.decluttering.recommend import Pair, Recommendation
from evals.decluttering.results import (
    describe_comparison,
    latest_results,
    session_file_name,
)
from evals.search import database
from tests.assistant import scripted, tool_calls
from tests.conftest import TEST_API_KEY, joined_session
from tests.helpers import (
    CHAT_MODEL,
    EMBEDDING_USAGE,
    EMBEDDINGS_URL,
    OPENROUTER_URL,
    completion,
    direction,
    embeddings_body,
)
from tests.knowledge import FAKE_EMBEDDINGS

SEED = "5eed0000-0000-4000-8000-0000000000"


def seed_id(number: int) -> uuid.UUID:
    return uuid.UUID(f"{SEED}{number:02d}")


WARDROBE, NIGHTSTAND = seed_id(1), seed_id(3)
SUITCASE, DUFFEL, BACKPACK = seed_id(7), seed_id(57), seed_id(58)
TRENCH_COAT, FIELD_JACKET = seed_id(8), seed_id(59)
ELECTRIC_KETTLE, STOVETOP_KETTLE = seed_id(43), seed_id(60)
HEADPHONES, EARBUDS = seed_id(30), seed_id(61)
SWIM_TOWEL, POOL_TOWEL = seed_id(62), seed_id(63)
PARKA = seed_id(66)
# The handles of the kettles, from their positions in the seed, which their IDs count
ELECTRIC_HANDLE, STOVETOP_HANDLE = handle(43), handle(60)
TODAY = date(2026, 7, 15)

# The pairs of functions that the test's vectors put near each other, at this similarity: a
# planted target's function and its replacement's, and a trap's. Every other function, and every
# item, gets a vector of its own, far from all others. Two seed items that share a function's
# words would match at 1.0 with real embeddings, which the test leaves out.
NEAR = 0.9
PAIRS = [
    (DUFFEL, "packs for a few nights", BACKPACK, "carries clothes for a weekend"),
    (STOVETOP_KETTLE, "heats water on a hob", ELECTRIC_KETTLE, "boils water fast"),
    (POOL_TOWEL, "dries after swimming", SWIM_TOWEL, "dries off after a swim"),
]


def along(axis: int, cosine: float) -> list[float]:
    """A unit vector at `cosine` from the axis, in the plane of the axis and the next."""
    values = [0.0] * (2 * len(PAIRS))
    values[axis] = cosine
    values[axis + 1] = math.sqrt(1 - cosine * cosine)
    return direction(*values)


PLANTED_VECTORS = {
    text: along(2 * index, cosine)
    for index, (_, function, _, replacement_function) in enumerate(PAIRS)
    for text, cosine in ((function, 1.0), (replacement_function, NEAR))
}


def embed_seed() -> Callable[[httpx.Request], httpx.Response]:
    """Answer each embeddings request with the planted vector of a planted function, and for
    any other text, an item's or a function's, a vector of its own, far from every other."""
    seen = 0

    def answer(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        vectors = []
        for text in json.loads(request.content)["input"]:
            seen += 1
            vectors.append(
                PLANTED_VECTORS.get(text) or FAKE_EMBEDDINGS.embed_query(f"{seen}: {text}")
            )
        return httpx.Response(200, json=embeddings_body(*vectors, usage=EMBEDDING_USAGE))

    return answer


def assessed(
    number: int,
    verdict: str,
    why: str,
    *,
    covered: list[tuple[str, list[int]]] = (),
    uncovered: list[str] = (),
    doubt: str | None = None,
) -> dict[str, Any]:
    """An assessment of the model's answer, naming the items by their handles."""
    return {
        "item_id": handle(number),
        "covered": [
            {"function": function, "replacement_ids": [handle(n) for n in numbers]}
            for function, numbers in covered
        ],
        "uncovered": list(uncovered),
        "doubt": doubt,
        "verdict": verdict,
        "why": why,
    }


OUTPUT = {
    "assessments": [
        assessed(
            63,
            "tentative",
            "The microfiber towel dries you as well.",
            covered=[("dries after swimming", [62])],
            uncovered=["soaks up water"],
            doubt="Do you use the two towels on the same day?",
        ),
        assessed(
            60,
            "confident",
            "The electric kettle boils the water faster and switches off.",
            covered=[("heats water on a hob", [43])],
        ),
        assessed(
            57,
            "tentative",
            "The backpack packs the same weekends.",
            covered=[("packs for a few nights", [58])],
            uncovered=["squashes flat for storage"],
            doubt="Do you ever take two bags?",
        ),
        assessed(99, "none", "Not shortlisted."),
    ]
}
FIRST_TURN = {
    "reply": "The electric kettle covers the stovetop one.",
    "question": "Was the stovetop kettle for the hot-water bottle?",
}
# The second turn writes with the tools first, then gives the turn.
WRITES = (
    ("save_note", {"text": "The electric kettle fills the hot-water bottle too."}),
    (
        "start_trial",
        {"item_id": STOVETOP_HANDLE, "days": 30, "substitute_ids": [ELECTRIC_HANDLE]},
    ),
)
SECOND_TURN = {"reply": "Then a trial of thirty days.", "question": None}
THIRD_TURN = {"reply": "Good luck.", "question": None}
ANSWER = "Yes, but the electric kettle fills it as well. Let's try without the stovetop kettle."

COLLECTION = load_collection()
ITEMS_BY_ID = {item.id: item for item in COLLECTION.items}
NAMES = COLLECTION.names
KEY = load_answer_key(recommend.EVAL_DIR / "answer_key.json", set(NAMES))


def candidate(
    item_id: uuid.UUID, replacement_id: uuid.UUID, function: str, replacement_function: str
) -> Candidate:
    """A seed item with one replacement, found by one pair of functions at NEAR."""
    item = ITEMS_BY_ID[item_id]
    matches = [FunctionMatch(function, replacement_function, NEAR)]
    return Candidate(
        item, Replacements(list(item.functions), [], [Replacement(replacement_id, matches)])
    )


def assessment(verdict: str, why: str, **overrides: Any) -> Assessment:
    fields = {"verdict": verdict, "why": why, "covered": [], "uncovered": [], "doubt": None}
    return Assessment.model_validate({**fields, **overrides})


def recommendation(*, verdicts: tuple[str, str] = ("tentative", "confident")) -> Recommendation:
    """A run as the test's vectors would give it, built without a database: the three planted
    pairs as candidates both ways, the shortlist of the pool towel, the stovetop kettle and the
    duffel, the assessments of the first two with `verdicts`, the duffel left unassessed, and
    the pairs."""
    candidates = ranked(
        [
            candidate(target, replacement, function, replacement_function)
            for target, function, replacement, replacement_function in PAIRS
        ]
        + [
            candidate(replacement, target, replacement_function, function)
            for target, function, replacement, replacement_function in PAIRS
        ]
    )
    listed = shortlist(candidates)
    towel, kettle = verdicts
    assessments = {
        POOL_TOWEL: assessment(
            towel,
            "The microfiber towel dries you as well.",
            covered=[
                CoveredFunction(function="dries after swimming", replacement_ids=[SWIM_TOWEL])
            ],
            uncovered=["soaks up water"],
            doubt="Do you use the two towels on the same day?",
        ),
        STOVETOP_KETTLE: assessment(
            kettle,
            "The electric kettle boils the water faster and switches off.",
            covered=[
                CoveredFunction(function="heats water on a hob", replacement_ids=[ELECTRIC_KETTLE])
            ],
        ),
    }
    usage = Usage(
        model=CHAT_MODEL,
        prompt_tokens=1850,
        completion_tokens=420,
        total_tokens=2270,
        cost_cents=0.0321,
    )
    pairs = [
        Pair("weekend-bags", DUFFEL, BACKPACK, PAIRS[0][1], PAIRS[0][3], NEAR),
        Pair("kettles", ELECTRIC_KETTLE, STOVETOP_KETTLE, PAIRS[1][3], PAIRS[1][1], NEAR),
        Pair("pool-towels", SWIM_TOWEL, POOL_TOWEL, PAIRS[2][3], PAIRS[2][1], NEAR),
        Pair(
            None, WARDROBE, NIGHTSTAND, "stores things in a drawer", "stores things in a drawer", 1
        ),
    ]
    return Recommendation(
        COLLECTION.items,
        COLLECTION.profile_notes,
        candidates,
        listed,
        Assessed(assessments, usage, 1),
        choose_target(listed, assessments),
        pairs,
    )


# The collection and the answer key


def test_the_collection_is_the_seed_as_decluttering_reads_it() -> None:
    assert len(COLLECTION.items) == len(seed.read_seed_items())
    suitcase = ITEMS_BY_ID[SUITCASE]
    assert (suitcase.category, suitcase.stored_in, suitcase.is_container) == (
        "bags",
        WARDROBE,
        True,
    )
    assert suitcase.notes[0].text.startswith("A cabin-sized suitcase")
    assert suitcase.functions[0] == "carries clothes for a trip"
    assert NAMES[DUFFEL] == "Gray weekender duffel"
    assert any(note.related_item_id == SUITCASE for note in COLLECTION.profile_notes)


def test_the_answer_key_holds_the_planted_targets_and_the_traps() -> None:
    assert [entry.id for entry in KEY.planted] == [
        "weekend-bags",
        "cool-weather-jackets",
        "kettles",
        "headphones",
    ]
    assert [entry.id for entry in KEY.traps] == ["pool-towels", "office-charger", "winter-parka"]
    assert (KEY.planted[0].target, KEY.planted[0].replacements) == (DUFFEL, (BACKPACK,))
    assert KEY.planted[0].item_ids == (DUFFEL, BACKPACK)
    assert KEY.traps[2].item_ids == (PARKA,)
    assert len(KEY.entries) == 7


def write_key(path: Path, planted: list[dict[str, Any]], traps: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps({"planted": planted, "traps": traps}), encoding="utf-8")
    return path


def planted_entry(entry_id: str, target: int, *replacements: int) -> dict[str, Any]:
    return {
        "id": entry_id,
        "title": entry_id,
        "target": str(seed_id(target)),
        "replacements": [str(seed_id(n)) for n in replacements],
    }


def trap_entry(entry_id: str, *numbers: int) -> dict[str, Any]:
    return {"id": entry_id, "title": entry_id, "item_ids": [str(seed_id(n)) for n in numbers]}


@pytest.mark.parametrize(
    ("planted", "traps", "message"),
    [
        ([planted_entry("bags", 57, 58)], [trap_entry("bags", 66)], "the ID bags is repeated."),
        (
            [planted_entry("bags", 57, 99)],
            [],
            f"bags names {seed_id(99)}, which the seed lacks.",
        ),
        (
            [planted_entry("bags", 57, 58)],
            [trap_entry("parka", 57)],
            f"{DUFFEL} is in two entries.",
        ),
        ([planted_entry("bags", 57)], [], "bags has no replacement."),
        ([], [trap_entry("parka")], "the trap parka has no item."),
    ],
    ids=["repeated-id", "unknown-item", "item-in-two-entries", "no-replacement", "empty-trap"],
)
def test_a_broken_answer_key_is_rejected(
    tmp_path: Path, planted: list[dict[str, Any]], traps: list[dict[str, Any]], message: str
) -> None:
    path = write_key(tmp_path / "answer_key.json", planted, traps)

    with pytest.raises(ValueError, match=re.escape(f"answer_key.json: {message}")):
        load_answer_key(path, {seed_id(n) for n in range(1, 67)})


# The comparison


def test_compare_finds_the_targets_their_replacements_and_the_traps() -> None:
    run = recommendation()

    comparison = run.comparison(KEY)

    bags, jackets, kettles, headphones = comparison.planted
    assert (bags.candidate, bags.found, bags.missed, bags.rank) == (True, (BACKPACK,), (), 5)
    assert (bags.listed, bags.listed_reversed, bags.verdict, bags.chosen) == (
        True,
        None,
        None,
        False,
    )
    assert (jackets.candidate, jackets.found, jackets.missed, jackets.rank) == (
        False,
        (),
        (TRENCH_COAT,),
        None,
    )
    assert (kettles.rank, kettles.listed, kettles.verdict, kettles.chosen) == (
        2,
        True,
        "confident",
        True,
    )
    assert not headphones.candidate
    assert [match.is_found for match in comparison.planted] == [True, False, True, False]
    assert comparison.found == 2
    towels, charger, parka = comparison.traps
    assert [(item.item_id, item.rank, item.listed, item.verdict) for item in towels.items] == [
        (SWIM_TOWEL, 3, False, None),
        (POOL_TOWEL, 1, True, "tentative"),
    ]
    assert (towels.chosen, towels.confident) == (False, False)
    assert [item.rank for item in charger.items] == [None, None]
    assert [item.rank for item in parka.items] == [None]


def test_compare_notes_a_replacement_listed_instead_of_the_target() -> None:
    backpack = candidate(BACKPACK, DUFFEL, PAIRS[0][3], PAIRS[0][1])
    duffel = candidate(DUFFEL, BACKPACK, PAIRS[0][1], PAIRS[0][3])

    comparison = compare([backpack, duffel], [backpack], {}, None, KEY)

    bags = comparison.planted[0]
    assert (bags.candidate, bags.rank, bags.listed, bags.listed_reversed) == (
        True,
        2,
        False,
        BACKPACK,
    )


def test_compare_counts_a_confident_verdict_on_a_trap() -> None:
    run = recommendation(verdicts=("confident", "none"))

    comparison = run.comparison(KEY)

    towels = comparison.traps[0]
    assert (towels.chosen, towels.confident) == (True, True)
    assert comparison.planted[2].verdict == "none"
    assert not comparison.planted[2].chosen


def test_compare_without_candidates_finds_nothing() -> None:
    comparison = compare([], [], {}, None, KEY)

    assert [match.candidate for match in comparison.planted] == [False] * 4
    assert [match.rank for match in comparison.planted] == [None] * 4
    assert comparison.found == 0
    assert all(item.rank is None for match in comparison.traps for item in match.items)


# The results folder


def test_the_latest_results_are_the_newest_folder_with_a_recommendation(tmp_path: Path) -> None:
    for name, with_recommendation in [
        ("2026-10-01-aaa", True),
        ("2026-10-02-bbb", True),
        ("2026-10-03-ccc", False),
    ]:
        (tmp_path / "results" / name).mkdir(parents=True)
        if with_recommendation:
            (tmp_path / "results" / name / "recommendation.json").write_text("{}")

    assert latest_results(tmp_path) == tmp_path / "results" / "2026-10-02-bbb"
    assert latest_results(tmp_path / "elsewhere") is None


def test_the_session_files_count_the_runs_on_an_item(tmp_path: Path) -> None:
    assert session_file_name(tmp_path, 1) == ("session-1", 1)
    (tmp_path / "session-1.json").write_text("{}")
    assert session_file_name(tmp_path, 1) == ("session-1-2", 2)
    (tmp_path / "session-1-2.json").write_text("{}")
    assert session_file_name(tmp_path, 1) == ("session-1-3", 3)
    assert session_file_name(tmp_path, 2) == ("session-2", 1)


# The recommendation on the test database


@pytest.mark.anyio
async def test_the_recommendation_finds_the_planted_targets_by_their_functions(
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    outbound: respx.MockRouter,
) -> None:
    settings = make_settings()
    outbound.post(EMBEDDINGS_URL).mock(side_effect=embed_seed())
    route = outbound.post(OPENROUTER_URL).mock(
        return_value=httpx.Response(200, json=completion(OUTPUT))
    )
    lines: list[str] = []
    log: dict[str, object] = {}

    async with httpx.AsyncClient() as http_client:
        run = await recommend.recommend(
            partial(joined_session, db_connection),
            http_client,
            OpenRouterEmbeddings(http_client, settings),
            settings,
            KEY,
            TODAY,
            "low",
            lines.append,
            log,
        )

    assert run is not None
    # By coverage, then rarity of use, then number: the towel with two functions first, the
    # kettles and the swim towel at a third each, the bags at a quarter.
    assert [candidate.item.id for candidate in run.candidates] == [
        POOL_TOWEL,
        STOVETOP_KETTLE,
        SWIM_TOWEL,
        ELECTRIC_KETTLE,
        DUFFEL,
        BACKPACK,
    ]
    # No two listed items could replace each other
    assert [candidate.item.id for candidate in run.listed] == [POOL_TOWEL, STOVETOP_KETTLE, DUFFEL]
    duffel = run.candidates[4]
    assert duffel.replacements.searched == list(ITEMS_BY_ID[DUFFEL].functions)
    assert [
        (replacement.item_id, [(m.function, m.replacement_function) for m in replacement.matches])
        for replacement in duffel.replacements.items
    ] == [(BACKPACK, [("packs for a few nights", "carries clothes for a weekend")])]
    assert duffel.replacements.items[0].similarity == pytest.approx(NEAR, abs=1e-3)
    assert run.target is not None
    assert (run.target.item_id, run.target.assessment.verdict) == (STOVETOP_KETTLE, "confident")
    assert [replacement.item_id for replacement in run.target.replacements] == [ELECTRIC_KETTLE]
    assert run.target.assessment.covered == [
        CoveredFunction(function="heats water on a hob", replacement_ids=[ELECTRIC_KETTLE])
    ]
    assert set(run.assessed.assessments) == {POOL_TOWEL, STOVETOP_KETTLE, DUFFEL}
    assert run.assessed.dropped == 1
    assert lines == ["6 candidates, 3 shortlisted"]
    assert (log["assessed"], log["dropped_assessments"]) == (3, 1)
    # The assessment got the shortlist, by handles, with the pairs that found each replacement
    body = json.loads(route.calls[0].request.content)
    assert (body["model"], body["reasoning"]) == (CHAT_MODEL, {"effort": "low"})
    content = body["messages"][1]["content"]
    assert content.startswith(
        f"Today is 2026-07-15.\n\n# Items\n\n## ID {handle(63)}: Navy cotton pool towel ("
    )
    assert f"\n## ID {STOVETOP_HANDLE}: Enamel stovetop kettle (" in content
    assert f"\n## ID {handle(57)}: Gray weekender duffel (" in content
    assert f"## ID {handle(62)}" not in content
    assert "\n  Near: heats water on a hob ≈ boils water fast\n" in content
    comparison = run.comparison(KEY)
    assert [(match.planted.id, match.is_found, match.rank) for match in comparison.planted] == [
        ("weekend-bags", True, 5),
        ("cool-weather-jackets", False, None),
        ("kettles", True, 2),
        ("headphones", False, None),
    ]
    assert comparison.planted[2].chosen
    # The pairs of the key, in its order, then the nearest outside it, all far from the planted
    key_pairs = [pair for pair in run.pairs if pair.entry is not None]
    assert [(pair.entry, pair.a, pair.b) for pair in key_pairs] == [
        ("weekend-bags", DUFFEL, BACKPACK),
        ("cool-weather-jackets", TRENCH_COAT, FIELD_JACKET),
        ("kettles", ELECTRIC_KETTLE, STOVETOP_KETTLE),
        ("headphones", HEADPHONES, EARBUDS),
        ("pool-towels", SWIM_TOWEL, POOL_TOWEL),
        ("office-charger", seed_id(64), seed_id(65)),
    ]
    similarities = {pair.entry: pair.similarity for pair in key_pairs}
    for entry in ("weekend-bags", "kettles", "pool-towels"):
        assert similarities[entry] == pytest.approx(NEAR, abs=1e-3)
    for entry in ("cool-weather-jackets", "headphones", "office-charger"):
        assert similarities[entry] < 0.5
    assert (key_pairs[2].function, key_pairs[2].other_function) == (
        "boils water fast",
        "heats water on a hob",
    )
    outside = [pair for pair in run.pairs if pair.entry is None]
    assert len(outside) == recommend.OUTSIDE_PAIRS
    assert all(pair.similarity < 0.5 for pair in outside)
    assert outside == sorted(outside, key=lambda pair: -pair.similarity)
    assert all({pair.a, pair.b} != {DUFFEL, BACKPACK} for pair in outside)


@pytest.mark.anyio
async def test_the_recommendation_stops_when_a_function_has_no_vector(
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    outbound: respx.MockRouter,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = make_settings()
    embed = embed_seed()

    def fail_the_parka(request: httpx.Request) -> httpx.Response:
        """The request of the parka's functions fails, so the last item has no vector."""
        if "warms the hands in pockets" in json.loads(request.content)["input"]:
            return httpx.Response(500)
        return embed(request)

    outbound.post(EMBEDDINGS_URL).mock(side_effect=fail_the_parka)
    route = outbound.post(OPENROUTER_URL)

    async with httpx.AsyncClient() as http_client:
        run = await recommend.recommend(
            partial(joined_session, db_connection),
            http_client,
            OpenRouterEmbeddings(http_client, settings),
            settings,
            KEY,
            TODAY,
            "low",
            lambda line: None,
            {},
        )

    assert run is None
    assert not route.called
    assert "The seed is not fully embedded" in capsys.readouterr().err


# The documents


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """A results folder of its own, with the real answer key."""
    shutil.copy(recommend.EVAL_DIR / "answer_key.json", tmp_path / "answer_key.json")
    return tmp_path


def configuration_of(settings: Settings, eval_dir: Path) -> dict[str, Any]:
    return recommend.describe_configuration(settings, "low", eval_dir, TODAY)


def write_run(eval_dir: Path, settings: Settings, run: Recommendation) -> Path:
    """The results folder of `run`, as the command writes it."""
    configuration = configuration_of(settings, eval_dir)
    digest = configuration_hash(configuration)
    folder = eval_dir / "results" / f"2026-10-19-{digest[:12]}"
    document = recommend.build_document(
        "2026-10-19",
        digest,
        configuration,
        run,
        run.comparison(KEY),
        RequestCounts(requests=132, tokens=12_000, cost_cents=0.24),
        12.5,
    )
    recommend.write_results(folder, document, NAMES)
    return folder


def test_the_document_holds_the_candidates_the_shortlist_and_the_comparison(
    make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    folder = write_run(eval_dir, make_settings(), recommendation())

    document = json.loads((folder / "recommendation.json").read_text())
    assert document["configuration"] == configuration_of(make_settings(), eval_dir)
    assert (document["today"], document["seconds"]) == ("2026-07-15", 12.5)
    assert document["cost"] == {
        "embeddings": {"requests": 132, "tokens": 12_000, "cost_usd": pytest.approx(0.0024)},
        "assessment": {"requests": 1, "tokens": 2270, "cost_usd": pytest.approx(0.000321)},
    }
    assert [
        (c["rank"], c["name"], c["covered"], c["searched"], c["listed"])
        for c in document["candidates"]
    ] == [
        (1, "Navy cotton pool towel", 1, 2, True),
        (2, "Enamel stovetop kettle", 1, 3, True),
        (3, "Gray microfiber swim towel", 1, 3, False),
        (4, "Electric kettle", 1, 3, False),
        (5, "Gray weekender duffel", 1, 4, True),
        (6, "Olive roll-top backpack", 1, 4, False),
    ]
    assert document["candidates"][4]["replacements"] == [
        {
            "item_id": str(BACKPACK),
            "name": "Olive roll-top backpack",
            "matches": [
                {
                    "function": "packs for a few nights",
                    "replacement_function": "carries clothes for a weekend",
                    "similarity": NEAR,
                }
            ],
        }
    ]
    towel, kettle, duffel = document["shortlist"]
    assert (towel["index"], towel["name"], towel["target"]["assessment"]["verdict"]) == (
        1,
        "Navy cotton pool towel",
        "tentative",
    )
    assert kettle["target"] == {
        "item_id": str(STOVETOP_KETTLE),
        "replacements": [
            {
                "item_id": str(ELECTRIC_KETTLE),
                "matches": [
                    {
                        "function": "heats water on a hob",
                        "replacement_function": "boils water fast",
                        "similarity": NEAR,
                    }
                ],
            }
        ],
        "assessment": {
            "verdict": "confident",
            "why": "The electric kettle boils the water faster and switches off.",
            "covered": [
                {"function": "heats water on a hob", "replacement_ids": [str(ELECTRIC_KETTLE)]}
            ],
            "uncovered": [],
            "doubt": None,
        },
    }
    assert (duffel["index"], duffel["target"]) == (3, None)
    assert (document["dropped_assessments"], document["target_index"]) == (1, 2)
    assert [(pair["entry"], pair["a_name"], pair["b_name"]) for pair in document["pairs"]] == [
        ("weekend-bags", "Gray weekender duffel", "Olive roll-top backpack"),
        ("kettles", "Electric kettle", "Enamel stovetop kettle"),
        ("pool-towels", "Gray microfiber swim towel", "Navy cotton pool towel"),
        (None, "Bedroom wardrobe", "Nightstand"),
    ]
    assert document["comparison"]["planted"][2] == {
        "planted": "kettles",
        "title": "A stovetop kettle that the electric kettle replaces",
        "target": str(STOVETOP_KETTLE),
        "replacements": [str(ELECTRIC_KETTLE)],
        "candidate": True,
        "found": [str(ELECTRIC_KETTLE)],
        "missed": [],
        "rank": 2,
        "listed": True,
        "listed_reversed": None,
        "verdict": "confident",
        "chosen": True,
    }
    assert document["comparison"]["traps"][0] == {
        "trap": "pool-towels",
        "title": "Two pool towels, used on the same day",
        "items": [
            {"item_id": str(SWIM_TOWEL), "rank": 3, "listed": False, "verdict": None},
            {"item_id": str(POOL_TOWEL), "rank": 1, "listed": True, "verdict": "tentative"},
        ],
        "chosen": False,
        "confident": False,
    }
    assert describe_comparison(document["comparison"], NAMES) == (
        "Found 2 of 4 planted targets: weekend-bags (rank 5, listed), kettles (rank 2, listed, "
        "confident, chosen). Missed: cool-weather-jackets (not a candidate), headphones (not a "
        "candidate). Traps: pool-towels (Gray microfiber swim towel: rank 3 / Navy cotton pool "
        "towel: rank 1, listed, tentative); office-charger (no candidate); winter-parka (no "
        "candidate)."
    )
    rendered = (folder / "recommendation.md").read_text()
    assert rendered.startswith(
        "# Recommendation, 2026-10-19\n\nModel `openai/gpt-5.6-luna` at reasoning effort `low`, "
        "embeddings `voyageai/voyage-4-lite` at threshold 0.8, today 2026-07-15. 6 candidates, "
        "3 shortlisted, 2 assessed, 1 dropped by the mapping, 12.5 s, $0.0027.\n\n## Candidates\n"
    )
    assert (
        "| 5 | Gray weekender duffel | used a few times a year | 1 of 4 | yes "
        "| Olive roll-top backpack: packs for a few nights ≈ carries clothes for a weekend · 0.90 |\n"
        in rendered
    )
    assert (
        "### 1. Navy cotton pool towel\n\nAnswer key: trap pool-towels.\n\nThe assessment is "
        "tentative.\n\nThe microfiber towel dries you as well.\n\n- Covered: dries after swimming "
        "(Gray microfiber swim towel)\n- Uncovered: soaks up water\n- Doubt: Do you use the two "
        "towels on the same day?\n\n### 2. Enamel stovetop kettle, the target\n\nAnswer key: "
        "planted kettles.\n\nThe assessment is confident.\n" in rendered
    )
    assert (
        "### 3. Gray weekender duffel\n\nAnswer key: planted weekend-bags.\n\nThe assessment did "
        "not assess the item.\n\n## The nearest functions of the answer key's pairs\n" in rendered
    )
    assert (
        "| weekend-bags | Gray weekender duffel, Olive roll-top backpack | packs for a few nights "
        "≈ carries clothes for a weekend | 0.90 |\n" in rendered
    )
    assert (
        "## The nearest pairs outside the answer key\n\n| Items | Functions | Similarity |\n"
        "|-------|-----------|-----------:|\n| Bedroom wardrobe, Nightstand | stores "
        "things in a drawer ≈ stores things in a drawer | 1.00 |\n" in rendered
    )
    summary = (folder / "summary.md").read_text()
    assert summary.startswith("# Decluttering checks, 2026-10-19\n\n- **Hash:** `")
    assert "- **Embeddings:** `voyageai/voyage-4-lite` at threshold 0.8\n" in summary
    assert (
        "- **Recommendation:** 6 candidates, 3 shortlisted, the target Enamel stovetop kettle in "
        "12.5 s for $0.0027\n" in summary
    )
    assert (
        "| 1 | Navy cotton pool towel | tentative | trap pool-towels |  |\n"
        "| 2 | Enamel stovetop kettle | confident | planted kettles | yes |\n"
        "| 3 | Gray weekender duffel | not assessed | planted weekend-bags |  |\n" in summary
    )
    assert "Assessments dropped by the mapping: 1.\n" in summary
    assert "No session has run." in summary
    assert (
        "- At least three of the four planted targets are found, candidates with their "
        "replacements: no (2 of 4).\n" in summary
    )
    assert (
        "- No trap is recommended without the question that would reveal it, a confident verdict "
        "on one of its items: yes.\n" in summary
    )
    assert "- At least one session reached a trial with a named substitute: no.\n" in summary
    assert "- Fewer than two planted targets are found, which means stop: no.\n" in summary
    assert (
        "| Embeddings | 132 | 12000 | $0.0024 |\n| Assessment | 1 | 2270 | $0.0003 |\n"
        "| Session turns | 0 | 0 | $0.0000 |\n| **Total** | 133 | 14270 | $0.0027 |\n" in summary
    )


def test_the_documents_of_a_run_without_a_target(
    make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    run = recommendation(verdicts=("confident", "none"))
    run.target = None
    folder = write_run(eval_dir, make_settings(), run)

    document = json.loads((folder / "recommendation.json").read_text())
    assert document["target_index"] is None
    summary = (folder / "summary.md").read_text()
    assert "- **Recommendation:** 6 candidates, 3 shortlisted, no target in 12.5 s" in summary
    assert "| 1 | Navy cotton pool towel | confident | trap pool-towels |  |\n" in summary
    assert (
        "- No trap is recommended without the question that would reveal it, a confident verdict "
        "on one of its items: no (pool-towels).\n" in summary
    )
    assert "### 1. Navy cotton pool towel\n" in (folder / "recommendation.md").read_text()


def test_the_documents_of_a_run_without_a_candidate(
    make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    run = Recommendation(
        COLLECTION.items, COLLECTION.profile_notes, [], [], Assessed({}, None, 0), None, []
    )
    folder = write_run(eval_dir, make_settings(), run)

    document = json.loads((folder / "recommendation.json").read_text())
    assert document["cost"]["assessment"] == {"requests": 0, "tokens": 0, "cost_usd": 0.0}
    assert (document["candidates"], document["shortlist"], document["pairs"]) == ([], [], [])
    rendered = (folder / "recommendation.md").read_text()
    assert "| | No item has a replacement | | | | |\n" in rendered
    assert "## Shortlist\n\nNo item was shortlisted, so the model was not called.\n" in rendered
    assert "| | No pair of the key has a function with a vector on each side | | |\n" in rendered
    assert "| No pair outside the key | | |\n" in rendered
    summary = (folder / "summary.md").read_text()
    assert "| | No item has a replacement | | | |\n" in summary
    assert "Found 0 of 4 planted targets: none." in summary
    assert "- Fewer than two planted targets are found, which means stop: yes.\n" in summary


def test_the_configuration_changes_with_the_models_the_threshold_and_the_date(
    make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    base = recommend.describe_configuration(make_settings(), "low", eval_dir, TODAY)

    assert (base["chat_model"], base["threshold"], base["today"]) == (CHAT_MODEL, 0.8, "2026-07-15")
    assert base["max_shortlist"] == 5
    others = [
        recommend.describe_configuration(make_settings(), "low", eval_dir, date(2026, 1, 15)),
        recommend.describe_configuration(make_settings(), "high", eval_dir, TODAY),
        recommend.describe_configuration(
            make_settings(chat_model="acme/judge-1"), "low", eval_dir, TODAY
        ),
        recommend.describe_configuration(
            make_settings(function_match_threshold=0.7), "low", eval_dir, TODAY
        ),
        recommend.describe_configuration(
            make_settings(embedding_model="acme/embed-1"), "low", eval_dir, TODAY
        ),
    ]
    assert all(other != base for other in others)
    assert len({configuration_hash(other) for other in others}) == len(others)


# The recommendation command


def run_main(eval_dir: Path, settings: Settings, *args: str) -> int:
    return recommend.main(["--today", "2026-07-15", *args], settings=settings, eval_dir=eval_dir)


def test_the_command_needs_a_key(
    make_settings: Callable[..., Settings], eval_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_main(eval_dir, make_settings(openrouter_api_key=None))

    assert code == 1
    assert capsys.readouterr().err == "OPENROUTER_API_KEY is not set in backend/.env.\n"
    assert not (eval_dir / "results").exists()


def test_the_command_needs_a_valid_answer_key(
    make_settings: Callable[..., Settings], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_key(tmp_path / "answer_key.json", [planted_entry("bags", 57)], [])

    code = run_main(tmp_path, make_settings())

    assert code == 1
    assert capsys.readouterr().err == (
        "The recommendation cannot start: answer_key.json: bags has no replacement.\n"
    )


@pytest.mark.parametrize("threshold", ["-0.1", "1.5", "nan"])
def test_the_command_rejects_a_bad_threshold(
    make_settings: Callable[..., Settings], eval_dir: Path, threshold: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run_main(eval_dir, make_settings(), "--threshold", threshold)

    assert exit_info.value.code == 2


def install_run(
    monkeypatch: pytest.MonkeyPatch, outcome: Recommendation | ApiError | None
) -> list[Settings]:
    """A run in place of the database and the recommendation: it counts three embedding
    requests, then returns `outcome` or raises it. Returns the settings the run got."""
    runs: list[Settings] = []

    async def run(settings: Settings, *args: Any, **kwargs: Any) -> Recommendation | None:
        runs.append(settings)
        counts: RequestCounts = args[3]
        counts.requests, counts.tokens, counts.cost_cents = 3, 300, 0.5
        if isinstance(outcome, ApiError):
            raise outcome
        return outcome

    monkeypatch.setattr(recommend, "throwaway_database", nullcontext)
    monkeypatch.setattr(recommend, "run_recommendation", run)
    return runs


def test_a_failed_assessment_writes_nothing(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    usage = Usage(
        model=CHAT_MODEL,
        prompt_tokens=1850,
        completion_tokens=420,
        total_tokens=2270,
        cost_cents=0.0321,
    )
    install_run(
        monkeypatch,
        ApiError("invalid_model_output", "The model output is not valid JSON.", usage),
    )

    code = run_main(eval_dir, make_settings())

    assert code == 1
    assert capsys.readouterr().err == (
        "The assessment failed: invalid_model_output (The model output is not valid JSON.). "
        "Spent $0.0053\n"
    )
    assert not (eval_dir / "results").exists()


def test_the_command_stops_when_a_function_has_no_vector(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs = install_run(monkeypatch, None)

    code = run_main(eval_dir, make_settings(), "--model", "acme/judge-1", "--threshold", "0.7")

    assert code == 1
    assert capsys.readouterr().err == (
        "A function has no vector, so the checks stopped. Spent $0.0050\n"
    )
    assert (runs[0].chat_model, runs[0].function_match_threshold) == ("acme/judge-1", 0.7)
    assert not (eval_dir / "results").exists()


def test_a_run_loads_the_seed_into_a_throwaway_database_and_writes_the_results(
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The throwaway database's password, which the test can then look for
    password = secrets.token_hex(16)
    monkeypatch.setattr(database, "secrets", SimpleNamespace(token_hex=lambda _: password))
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed_seed())
        route = respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(200, json=completion(OUTPUT))
        )
        code = run_main(
            eval_dir,
            make_settings(),
            "--model",
            "acme/judge-1",
            "--reasoning-effort",
            "high",
            "--threshold",
            "0.85",
        )

    assert code == 0
    body = json.loads(route.calls[0].request.content)
    assert (body["model"], body["reasoning"]) == ("acme/judge-1", {"effort": "high"})
    [folder] = (eval_dir / "results").iterdir()
    configuration = recommend.describe_configuration(
        make_settings(chat_model="acme/judge-1", function_match_threshold=0.85),
        "high",
        eval_dir,
        TODAY,
    )
    assert folder.name == f"{date.today().isoformat()}-{configuration_hash(configuration)[:12]}"
    document = json.loads((folder / "recommendation.json").read_text())
    assert document["configuration"] == configuration
    assert [candidate["name"] for candidate in document["candidates"]] == [
        "Navy cotton pool towel",
        "Enamel stovetop kettle",
        "Gray microfiber swim towel",
        "Electric kettle",
        "Gray weekender duffel",
        "Olive roll-top backpack",
    ]
    assert document["target_index"] == 2
    assert document["cost"]["embeddings"]["requests"] > 66
    assert document["cost"]["assessment"] == {
        "requests": 1,
        "tokens": 2270,
        "cost_usd": pytest.approx(0.000321),
    }
    assert (folder / "recommendation.md").is_file()
    summary = (folder / "summary.md").read_text()
    assert "| 2 | Enamel stovetop kettle | confident | planted kettles | yes |\n" in summary
    assert "- **Embeddings:** `voyageai/voyage-4-lite` at threshold 0.85\n" in summary
    output = capsys.readouterr()
    out = output.out.splitlines()
    assert out[0] == "6 candidates, 3 shortlisted"
    assert re.fullmatch(
        r"6 candidates, 3 shortlisted, 1 assessments dropped, \d+\.\d s, \$0\.\d{4}", out[1]
    )
    assert out[2] == "Target: Enamel stovetop kettle (confident)"
    assert out[3].startswith(
        "Found 2 of 4 planted targets: weekend-bags (rank 5, listed, tentative), kettles (rank 2, listed, confident, chosen). Missed: "
    )
    assert out[4] == f"Wrote {folder / 'summary.md'}"
    # Neither the key, nor the seed account's token, nor the database's password
    text = output.out + output.err
    for secret in (TEST_API_KEY, REDACTED_TOKEN, password):
        assert secret not in text
    assert redact_tokens(text) == text


# The chat command


@pytest.fixture
def results(make_settings: Callable[..., Settings], eval_dir: Path) -> Path:
    """The results folder of a run that chose the stovetop kettle."""
    return write_run(eval_dir, make_settings(), recommendation())


def scripted_answers(*answers: str) -> Callable[[str], str | None]:
    """The person's lines, then the end of the input."""
    lines = iter(answers)

    def ask(prompt: str) -> str | None:
        assert prompt == "> "
        return next(lines, None)

    return ask


def install_model(
    monkeypatch: pytest.MonkeyPatch, *turns: AIMessage | Exception
) -> tuple[Any, list[dict[str, Any]]]:
    """A scripted model in place of the chat model, and the keyword arguments it was built with."""
    model = scripted(*turns)
    built: list[dict[str, Any]] = []

    def build(http_client: object, settings: Settings, **kwargs: Any) -> Any:
        built.append(kwargs)
        return model

    monkeypatch.setattr(chat, "build_chat_model", build)
    return model, built


def test_a_session_records_its_turns_and_rewrites_the_summary(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    model, built = install_model(
        monkeypatch,
        tool_calls(("Turn", FIRST_TURN)),
        tool_calls(*WRITES),
        tool_calls(("Turn", SECOND_TURN)),
        tool_calls(("Turn", THIRD_TURN)),
    )

    # Without an index, the session is on the target.
    code = chat.main(
        [],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers("", "  ", ANSWER, "Thanks", "/end"),
    )

    assert code == 0
    assert built == [{"timeout_seconds": MODEL_CALL_TIMEOUT_SECONDS, "reasoning_effort": "low"}]
    # The first turn opens on the person's opening line, the later ones replay it as JSON.
    first, second, third, fourth = model.calls
    assert isinstance(first[0], SystemMessage)
    assert (
        f"# The target\n\n- ID {STOVETOP_HANDLE}: Enamel stovetop kettle (kitchen; "
        in first[0].text
    )
    assert (
        f"# The replacements\n\n- ID {ELECTRIC_HANDLE}: Electric kettle (kitchen; " in first[0].text
    )
    assert "\n  Near: heats water on a hob ≈ boils water fast\n" in first[0].text
    assert (
        "# The assessment\n\nThe assessment is confident that the replacements cover what the "
        "target does.\n\nThe electric kettle boils the water faster and switches off.\n\n"
        f"- Covered: heats water on a hob (ID {ELECTRIC_HANDLE})\n- Uncovered: nothing\n"
        "- Doubt: none\n\n# The rest of the catalog\n" in first[0].text
    )
    assert "# Active trials\n\nNone.\n\nToday is 2026-07-15.\n" in first[0].text
    assert (type(first[1]), first[1].text) == (HumanMessage, OPENING)
    assert second[0].text == first[0].text
    assert [type(message) for message in second] == [
        SystemMessage,
        HumanMessage,
        AIMessage,
        HumanMessage,
    ]
    assert second[1].text == OPENING
    assert json.loads(second[2].text)["reply"] == FIRST_TURN["reply"]
    assert second[3].text == ANSWER
    # The tools answer the model, then the next turn's prompt shows what they wrote.
    assert [type(message) for message in third[4:]] == [AIMessage, ToolMessage, ToolMessage]
    assert json.loads(third[5].text) == {
        "saved": {
            "text": "The electric kettle fills the hot-water bottle too.",
            "about": "the person",
            "relatedItem": None,
        }
    }
    assert json.loads(third[6].text) == {
        "started": {
            "item": "Enamel stovetop kettle",
            "endsOn": "2026-08-14",
            "substitutes": "Electric kettle",
        }
    }
    assert (
        "\n- The electric kettle fills the hot-water bottle too.\n\n# Active trials\n\n"
        f"- ID {STOVETOP_HANDLE}, Enamel stovetop kettle, until 2026-08-14; substitutes: "
        "Electric kettle\n\nToday is 2026-07-15.\n" in fourth[0].text
    )
    assert [type(message) for message in fourth[1:]] == [
        HumanMessage,
        AIMessage,
        HumanMessage,
        AIMessage,
        HumanMessage,
    ]
    assert [note["text"] for note in json.loads(fourth[4].text)["saved_notes"]] == [
        "The electric kettle fills the hot-water bottle too."
    ]
    assert fourth[5].text == "Thanks"
    document = json.loads((results / "session-2.json").read_text())
    assert (document["item"], document["run"], document["name"]) == (
        2,
        1,
        "Enamel stovetop kettle",
    )
    assert (document["item_id"], document["replacement_ids"]) == (
        str(STOVETOP_KETTLE),
        [str(ELECTRIC_KETTLE)],
    )
    assert (document["today"], document["ended"], document["error"]) == ("2026-07-15", "end", None)
    assert document["configuration"] == {"chat_model": CHAT_MODEL, "reasoning_effort": "low"}
    assert [turn["person"] for turn in document["turns"]] == [OPENING, ANSWER, "Thanks"]
    assert document["turns"][0]["turn"] == {**FIRST_TURN, "saved_notes": [], "trials": []}
    second_turn = document["turns"][1]
    assert second_turn["turn"]["saved_notes"] == [
        {
            "text": "The electric kettle fills the hot-water bottle too.",
            "item_id": None,
            "related_item_id": None,
        }
    ]
    [trial] = second_turn["turn"]["trials"]
    assert uuid.UUID(trial["id"])
    assert {key: value for key, value in trial.items() if key != "id"} == {
        "item_id": str(STOVETOP_KETTLE),
        "ends_on": "2026-08-14",
        "substitutes": "Electric kettle",
    }
    assert second_turn["tool_calls"] == [
        {"name": name, "arguments": arguments, "status": "ok", "summary": summary}
        for (name, arguments), summary in zip(WRITES, ["1 note", "1 trial"], strict=True)
    ]
    assert [turn["model_calls"] for turn in document["turns"]] == [1, 2, 1]
    assert (document["tokens"], document["cost_usd"]) == (480, pytest.approx(0.0004))
    transcript = (results / "session-2.md").read_text()
    assert transcript.startswith(
        "# Session on item 2, Enamel stovetop kettle\n\nRun 1. Model `openai/gpt-5.6-luna` at "
        "reasoning effort `low`, today 2026-07-15. 3 turns, $0.0004, ended: end.\n\n"
        "Replacements: Electric kettle.\n\n## Transcript\n\n**You:** Start the conversation\n\n"
        "**Agent:**\n\nThe electric kettle covers the stovetop one.\n\nQuestion: Was the stovetop "
        f"kettle for the hot-water bottle?\n\n**You:** {ANSWER}\n\n**Agent:**\n\nThen a trial of "
        'thirty days.\nSaved: "The electric kettle fills the hot-water bottle too." (about you)\n'
        "Started a trial: Enamel stovetop kettle, until 2026-08-14; substitutes: Electric kettle\n\n"
        "**You:** Thanks\n\n**Agent:**\n\nGood luck.\n\n## Record\n"
    )
    assert transcript.endswith("- **Rejected:** the reason, when the target was rejected.\n")
    summary = (results / "summary.md").read_text()
    assert (
        "| 2 | Enamel stovetop kettle | 1 | 3 | end | Enamel stovetop kettle, 30 days | 1 "
        "| $0.0004 |\n" in summary
    )
    assert (
        "- At least one session reached a trial with a named substitute: yes (item 2).\n" in summary
    )
    assert "| Session turns | 4 | 480 | $0.0004 |\n" in summary
    out = capsys.readouterr().out
    assert out.startswith(
        "Item 2: Enamel stovetop kettle\nReplacements: Electric kettle\nThe assessment is "
        "confident. Today is 2026-07-15. /end ends the session.\n--- Turn 1, "
    )
    assert "\nQuestion: Was the stovetop kettle for the hot-water bottle?\n" in out
    assert out.endswith(
        f"3 turns, $0.0004. Wrote {results / 'session-2'}.md and {results / 'summary.md'}\n"
    )


def test_another_session_on_the_same_item_is_another_run(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
) -> None:
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))
    assert (
        chat.main(
            ["1", "--max-turns", "1"],
            settings=make_settings(),
            eval_dir=eval_dir,
            ask=scripted_answers(),
        )
        == 0
    )
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))

    code = chat.main(
        ["1", "--max-turns", "1", "--today", "2026-01-15"],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers(),
    )

    assert code == 0
    document = json.loads((results / "session-1-2.json").read_text())
    assert (document["item"], document["run"], document["ended"], document["today"]) == (
        1,
        2,
        "max_turns",
        "2026-01-15",
    )
    summary = (results / "summary.md").read_text()
    assert (
        "| 1 | Navy cotton pool towel | 1 | 1 | max_turns |  | 0 | $0.0001 |\n"
        "| 1 | Navy cotton pool towel | 2 | 1 | max_turns |  | 0 | $0.0001 |\n" in summary
    )
    assert "- At least one session reached a trial with a named substitute: no.\n" in summary


def test_the_session_runs_in_the_named_folder(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
) -> None:
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))
    elsewhere = eval_dir / "elsewhere"
    shutil.copytree(results, elsewhere)

    code = chat.main(
        ["--results", str(elsewhere), "--max-turns", "1"],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers(),
    )

    assert code == 0
    assert (elsewhere / "session-2.json").is_file()
    assert not (results / "session-2.json").exists()


@pytest.mark.parametrize(
    ("turn", "code", "message"),
    [
        (httpx.ReadTimeout("slow"), "provider_timeout", "OpenRouter did not answer in time."),
        (
            AIMessage("Here is my view."),
            "invalid_model_output",
            "The model answered without the turn tool.",
        ),
    ],
    ids=["timeout", "no-tool"],
)
def test_a_failed_turn_ends_the_session_and_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
    turn: AIMessage | Exception,
    code: str,
    message: str,
) -> None:
    install_model(monkeypatch, turn)

    exit_code = chat.main(
        ["2"], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers(ANSWER)
    )

    assert exit_code == 1
    document = json.loads((results / "session-2.json").read_text())
    assert (document["turns"], document["ended"]) == ([], "error")
    assert document["error"] == {"code": code, "message": message}
    assert f"\nThe turn failed: `{code}`, {message}\n" in (results / "session-2.md").read_text()
    assert f"The turn failed: {code} ({message})\n" in capsys.readouterr().out


def test_the_session_needs_a_key_and_a_recommendation(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_model(monkeypatch)

    assert (
        chat.main(["1"], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers()) == 1
    )
    assert capsys.readouterr().err == (
        "No recommendation results. `uv run python -m evals.decluttering.recommend` runs the "
        "recommendation.\n"
    )
    assert (
        chat.main(
            ["1"],
            settings=make_settings(openrouter_api_key=None),
            eval_dir=eval_dir,
            ask=scripted_answers(),
        )
        == 1
    )
    assert capsys.readouterr().err == "OPENROUTER_API_KEY is not set in backend/.env.\n"


def test_the_session_needs_an_assessed_item_of_the_shortlist(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_model(monkeypatch)

    def run(*argv: str) -> int:
        return chat.main(
            list(argv), settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers()
        )

    assert run("4") == 1
    assert capsys.readouterr().err == "The shortlist has 3 items.\n"
    assert run("3") == 1
    assert capsys.readouterr().err == (
        "The assessment did not assess item 3, Gray weekender duffel.\n"
    )
    with pytest.raises(SystemExit):
        run("0")


def test_the_session_needs_a_target_without_an_index(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_model(monkeypatch)
    run = recommendation(verdicts=("none", "none"))
    write_run(eval_dir, make_settings(), run)

    code = chat.main([], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers())

    assert code == 1
    assert capsys.readouterr().err == (
        "The run chose no target. INDEX picks an item of the shortlist.\n"
    )
