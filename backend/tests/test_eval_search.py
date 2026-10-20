"""The search eval, offline: its ground truth, its metrics, the capture round, its phases
on the test database, and the command, against a mocked OpenRouter.

A whole run starts a throwaway database of its own, as the eval does.
"""

import json
import math
import re
import secrets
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
from app.accounts.service import find_account
from app.accounts.tokens import REDACTED_TOKEN, redact_tokens
from app.config import Settings
from app.errors import ApiError
from app.knowledge.chunking import CHUNK_SETTING, LIBRARY_DIR, chunk_library
from app.llm.embeddings import OpenRouterEmbeddings
from app.uploads import detect_image_type
from evals.recognition import run as recognition_eval
from evals.search import capture
from evals.search import run as eval_run
from evals.search.capture import Capture, CapturedItem
from evals.search.ground_truth import (
    CASES_DIR,
    LABELS_DIR,
    QUERY_CLASSES,
    CatalogCase,
    DuplicatePair,
    KnowledgeCase,
    QueryClass,
    load_catalog_cases,
    load_duplicate_pairs,
    load_knowledge_cases,
    load_labels,
)
from evals.search.scoring import (
    CatalogOutcome,
    CatalogRun,
    CatalogScore,
    DuplicateItem,
    KnowledgeOutcome,
    KnowledgeRun,
    ThresholdScore,
    score_catalog,
    score_knowledge,
    score_threshold,
    summarize_catalog,
    summarize_knowledge,
)
from evals.smoke import database
from tests.conftest import TEST_API_KEY, create_account, joined_session
from tests.helpers import (
    EMBEDDING_USAGE,
    EMBEDDINGS_URL,
    ITEM_OUTPUT,
    JPEG_BYTES,
    OPENROUTER_URL,
    SEED_EMBEDDING_REQUESTS,
    completion,
    direction,
    embed_each_text,
    embeddings_body,
    model_output,
)
from tests.items import ITEM, new_id, note, put_item
from tests.knowledge import FAKE_EMBEDDINGS, LIBRARY

pytestmark = pytest.mark.anyio

SEED_IDS = {str(item_id) for item_id, _ in seed.read_seed_items()}
KINDLE = "5eed0000-0000-4000-8000-000000000028"
NOVEL = "5eed0000-0000-4000-8000-000000000048"
KINDLE_CASE = {
    "id": "kindle",
    "class": "name",
    "query": "Where is my Kindle?",
    "expected": [KINDLE],
}
BOOK_PAIR = {"photo": "demo-many-stuff-01", "label": "Book", "item": NOVEL}

# Sections of the fixture library
INTRODUCTION = ("wool-care.md", "")
WASHING = ("wool-care.md", "Washing wool")
DRYING = ("wool-care.md", "Drying wool")
ON_A_RACK = ("wool-care.md", "Drying wool > Drying on a rack")
CHARGING = ("battery-care.md", "Charging")
SPARE_PHONE = ("battery-care.md", "Storing a spare phone")
DELETING = ("help/using-the-chat.md", "Deleting a thing")
DRYING_CASE = {
    "id": "drying",
    "question": "How do I dry a wool sweater?",
    "expected": [{"document": "wool-care.md", "section": "Drying wool"}],
}

UPSTREAM_DOWN = httpx.Response(502, json={"error": {"code": 502, "message": "Upstream is down"}})


def without_seconds(lines: list[str]) -> list[str]:
    """The report's lines, with each duration as "n s"."""
    return [re.sub(r"\d+\.\d s", "n s", line) for line in lines]


def test_every_catalog_case_names_seed_items() -> None:
    cases = load_catalog_cases(CASES_DIR / "catalog.json")

    assert {case.query_class for case in cases} == set(QUERY_CLASSES)
    for case in cases:
        assert case.expected | case.acceptable <= SEED_IDS, case.id


def test_every_duplicate_pair_joins_a_golden_label_to_a_seed_item() -> None:
    labels = {
        path.stem: {item.label for item in load_labels(path)} for path in LABELS_DIR.glob("*.json")
    }

    pairs = load_duplicate_pairs(CASES_DIR / "duplicates.json")

    assert pairs
    for pair in pairs:
        assert pair.label in labels.get(pair.photo, set()), (pair.photo, pair.label)
        assert pair.item_id in SEED_IDS, (pair.photo, pair.label)


def test_every_eval_photo_is_a_jpeg_with_ground_truth() -> None:
    images = {path.stem for path in (recognition_eval.EVAL_DIR / "images").glob("*.jpg")}
    labels = {path.stem for path in LABELS_DIR.glob("*.json")}
    assert images
    assert images == labels
    for photo in recognition_eval.load_photos(recognition_eval.EVAL_DIR):
        assert detect_image_type(photo.data) == "image/jpeg"
    # load_labels() checks every box and label.
    for path in LABELS_DIR.glob("*.json"):
        assert load_labels(path)


SHOES = {"label": "Shoes", "box_2d": [0, 0, 100, 100]}


@pytest.mark.parametrize(
    ("items", "problem"),
    [
        ([SHOES | {"box_2d": [500, 0, 400, 100]}], "box_2d"),
        ([SHOES | {"box_2d": [0, 0, 100, 1001]}], "box_2d"),
        ([SHOES, SHOES | {"box_2d": [200, 0, 300, 100]}], "repeated"),
    ],
    ids=["inverted_box", "box_outside", "repeated_label"],
)
def test_golden_labels_with_a_bad_box_or_a_repeated_label_are_rejected(
    tmp_path: Path, items: list[dict[str, Any]], problem: str
) -> None:
    path = tmp_path / "labels.json"
    path.write_text(json.dumps({"items": items}))

    with pytest.raises(ValueError, match=problem):
        load_labels(path)


def test_every_knowledge_case_names_sections_of_the_library() -> None:
    cases = load_knowledge_cases(CASES_DIR / "knowledge.json")
    sections = {
        (chunk.document_path, chunk.section_path)
        for chunk in chunk_library(LIBRARY_DIR, CHUNK_SETTING)
    }

    assert cases
    for case in cases:
        assert case.expected <= sections, case.id


def test_catalog_cases_are_read_with_their_acceptable_items(tmp_path: Path) -> None:
    path = tmp_path / "catalog.json"
    reading = {
        "id": "reading",
        "class": "descriptive",
        "query": "something to read",
        "expected": [NOVEL],
        "acceptable": [KINDLE],
    }
    path.write_text(json.dumps({"cases": [KINDLE_CASE, reading]}))

    assert load_catalog_cases(path) == [
        CatalogCase("kindle", "name", "Where is my Kindle?", frozenset({KINDLE}), frozenset()),
        CatalogCase(
            "reading", "descriptive", "something to read", frozenset({NOVEL}), frozenset({KINDLE})
        ),
    ]


def test_knowledge_cases_are_read_with_their_alternative_sections(tmp_path: Path) -> None:
    path = tmp_path / "knowledge.json"
    care = {
        "id": "care",
        "question": "How should I look after wool?",
        "expected": [
            {"document": "wool-care.md", "section": ""},
            {"document": "wool-care.md", "section": "Washing wool"},
        ],
    }
    path.write_text(json.dumps({"cases": [DRYING_CASE, care]}))

    assert load_knowledge_cases(path) == [
        KnowledgeCase("drying", "How do I dry a wool sweater?", frozenset({DRYING})),
        KnowledgeCase("care", "How should I look after wool?", frozenset({INTRODUCTION, WASHING})),
    ]


def test_a_knowledge_case_of_the_help_is_read_with_its_kind(tmp_path: Path) -> None:
    path = tmp_path / "knowledge.json"
    deleting = {
        "id": "deleting",
        "question": "How do I delete a thing?",
        "kind": "help",
        "expected": [{"document": "help/using-the-chat.md", "section": "Deleting a thing"}],
    }
    path.write_text(json.dumps({"cases": [DRYING_CASE, deleting]}))

    assert load_knowledge_cases(path) == [
        KnowledgeCase("drying", "How do I dry a wool sweater?", frozenset({DRYING}), "advice"),
        KnowledgeCase("deleting", "How do I delete a thing?", frozenset({DELETING}), "help"),
    ]


def test_duplicate_pairs_are_read_with_their_doubts(tmp_path: Path) -> None:
    path = tmp_path / "duplicates.json"
    doubtful = BOOK_PAIR | {"photo": "shelf", "uncertain": "The photo hides the cover."}
    path.write_text(json.dumps({"pairs": [BOOK_PAIR, doubtful]}))

    assert load_duplicate_pairs(path) == [
        DuplicatePair("demo-many-stuff-01", "Book", NOVEL, None),
        DuplicatePair("shelf", "Book", NOVEL, "The photo hides the cover."),
    ]


@pytest.mark.parametrize(
    ("cases", "problem"),
    [
        ([KINDLE_CASE, KINDLE_CASE | {"query": "kindle"}], "repeated"),
        ([KINDLE_CASE | {"class": "names"}], "class"),
        ([KINDLE_CASE | {"query": " "}], "query"),
        ([KINDLE_CASE | {"expected": []}], "expects no items"),
        ([KINDLE_CASE | {"expected": [KINDLE, KINDLE]}], "twice"),
        ([KINDLE_CASE | {"acceptable": [KINDLE]}], "twice"),
    ],
    ids=[
        "repeated_id",
        "unknown_class",
        "blank_query",
        "nothing_expected",
        "repeated_item",
        "expected_and_acceptable",
    ],
)
def test_catalog_cases_with_a_bad_case_are_rejected(
    tmp_path: Path, cases: list[dict[str, Any]], problem: str
) -> None:
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps({"cases": cases}))

    with pytest.raises(ValueError, match=problem):
        load_catalog_cases(path)


@pytest.mark.parametrize(
    ("cases", "problem"),
    [
        ([DRYING_CASE, DRYING_CASE | {"question": "Can wool go in a dryer?"}], "repeated"),
        ([DRYING_CASE | {"question": " "}], "question"),
        ([DRYING_CASE | {"expected": []}], "expects no section"),
        ([DRYING_CASE | {"expected": DRYING_CASE["expected"] * 2}], "twice"),
        ([DRYING_CASE | {"kind": "tips"}], "unknown kind"),
        ([DRYING_CASE | {"kind": "help"}], "wool-care.md, which is not help"),
    ],
    ids=[
        "repeated_id",
        "blank_question",
        "nothing_expected",
        "repeated_section",
        "unknown_kind",
        "section_outside_the_kind",
    ],
)
def test_knowledge_cases_with_a_bad_case_are_rejected(
    tmp_path: Path, cases: list[dict[str, Any]], problem: str
) -> None:
    path = tmp_path / "knowledge.json"
    path.write_text(json.dumps({"cases": cases}))

    with pytest.raises(ValueError, match=problem):
        load_knowledge_cases(path)


@pytest.mark.parametrize(
    ("pairs", "problem"),
    [
        ([BOOK_PAIR, BOOK_PAIR | {"item": KINDLE}], "repeated"),
        ([BOOK_PAIR, BOOK_PAIR | {"label": "Novel"}], "twice"),
        ([BOOK_PAIR | {"uncertain": " "}], "reason"),
    ],
    ids=["repeated_label", "item_paired_twice", "blank_reason"],
)
def test_duplicate_pairs_with_a_bad_pair_are_rejected(
    tmp_path: Path, pairs: list[dict[str, Any]], problem: str
) -> None:
    path = tmp_path / "duplicates.json"
    path.write_text(json.dumps({"pairs": pairs}))

    with pytest.raises(ValueError, match=problem):
        load_duplicate_pairs(path)


def catalog_case(
    query_class: QueryClass, expected: list[str], acceptable: tuple[str, ...] = ()
) -> CatalogCase:
    return CatalogCase("case", query_class, "query", frozenset(expected), frozenset(acceptable))


def test_acceptable_results_take_no_rank_and_are_never_irrelevant() -> None:
    case = catalog_case("descriptive", ["tote", "backpack"], acceptable=("purse",))

    # Without the purse, the tote is second.
    assert score_catalog(case, ["purse", "lamp", "tote"]) == CatalogScore(
        recall_at_k=0.5,
        reciprocal_rank=0.5,
        list_precision=None,
        list_recall=None,
        missed=["backpack"],
        irrelevant=["lamp"],
    )


def test_a_query_is_judged_on_its_first_five_results_and_ranked_to_ten() -> None:
    case = catalog_case("name", ["kindle"])
    others = [f"other-{number}" for number in range(10)]

    sixth = score_catalog(case, [*others[:5], "kindle"])
    eleventh = score_catalog(case, [*others, "kindle"])

    assert (sixth.recall_at_k, sixth.reciprocal_rank) == (0, 1 / 6)
    assert (sixth.missed, sixth.irrelevant) == (["kindle"], others[:5])
    assert (eleventh.recall_at_k, eleventh.reciprocal_rank) == (0, 0)


def test_a_listing_is_judged_on_its_whole_list() -> None:
    case = catalog_case("listing", ["shirt", "jeans", "coat"])

    score = score_catalog(case, ["shirt", "lamp", "hat", "mug", "cup", "jeans"])
    empty = score_catalog(case, [])

    # The jeans are sixth, so recall@5 misses them, and the list's recall counts them.
    assert (score.recall_at_k, score.list_recall, score.list_precision) == (1 / 3, 2 / 3, 1 / 3)
    assert (score.missed, score.irrelevant) == (["coat"], ["lamp", "hat", "mug", "cup"])
    # An empty list has no precision.
    assert (empty.list_precision, empty.list_recall) == (None, 0)


def test_a_question_is_answered_by_any_of_its_sections_in_the_first_five() -> None:
    expected = frozenset({DRYING, ON_A_RACK})

    assert score_knowledge([WASHING, ON_A_RACK, DRYING], expected) == (True, 0.5)
    assert score_knowledge([*[WASHING] * 5, DRYING], expected) == (False, 0)


def test_each_threshold_keeps_the_candidates_that_reach_it() -> None:
    items = [
        DuplicateItem("shelf", "Tote bag", "tote", [("tote", 0.9), ("purse", 0.6)]),
        # The plant shows no seed item, so each of its candidates is a false positive.
        DuplicateItem("shelf", "Plant", None, [("fern", 0.7)]),
        DuplicateItem("shelf", "Mug", "mug", []),
    ]

    assert score_threshold(items, 0.5) == ThresholdScore(
        threshold=0.5, candidates=3, found=1, recall=0.5, precision=1 / 3
    )
    assert score_threshold(items, 0.8) == ThresholdScore(
        threshold=0.8, candidates=1, found=1, recall=0.5, precision=1
    )
    assert score_threshold(items, 0.95) == ThresholdScore(
        threshold=0.95, candidates=0, found=0, recall=0, precision=None
    )


def catalog_run(case: CatalogCase, returned: list[str], latency: float) -> CatalogRun:
    outcome = CatalogOutcome(returned, score_catalog(case, returned), latency)
    return CatalogRun(case.id, case.query_class, None, {"vector": outcome})


def test_catalog_metrics_are_means_by_query_class() -> None:
    name = catalog_case("name", ["kindle"])
    listing = catalog_case("listing", ["shirt", "jeans"])
    runs = [
        catalog_run(name, ["kindle"], latency=1),
        catalog_run(name, ["lamp", "kindle"], latency=4),
        catalog_run(listing, ["shirt", "lamp"], latency=2),
    ]

    # A class without cases has no mean.
    assert summarize_catalog(runs) == {
        "vector": {
            "cases": 3,
            "recall_at_5": {
                "name": 1,
                "listing": 0.5,
                "descriptive": None,
                "similarity": None,
                "all": pytest.approx(5 / 6),
            },
            "mrr_at_10": {
                "name": 0.75,
                "listing": 1,
                "descriptive": None,
                "similarity": None,
                "all": pytest.approx(5 / 6),
            },
            "listing_precision": 0.5,
            "listing_recall": 0.5,
            "latency_median_seconds": 2,
            "latency_max_seconds": 4,
        }
    }


def test_knowledge_metrics_are_means_by_chunk_setting_and_configuration() -> None:
    def outcome(reciprocal_rank: float, latency: float) -> KnowledgeOutcome:
        return KnowledgeOutcome([], reciprocal_rank > 0, reciprocal_rank, latency)

    runs = [
        KnowledgeRun(
            "drying",
            None,
            0.1,
            {"small": {"hybrid": outcome(1, 1)}, "large": {"hybrid": outcome(0, 2)}},
        ),
        KnowledgeRun(
            "charging",
            None,
            0.1,
            {"small": {"hybrid": outcome(0.5, 3)}, "large": {"hybrid": outcome(0.2, 4)}},
        ),
    ]

    assert summarize_knowledge(runs) == {
        "small": {
            "hybrid": {
                "cases": 2,
                "recall_at_5": 1,
                "mrr_at_5": 0.75,
                "latency_median_seconds": 2,
                "latency_max_seconds": 3,
            }
        },
        "large": {
            "hybrid": {
                "cases": 2,
                "recall_at_5": 0.5,
                "mrr_at_5": 0.1,
                "latency_median_seconds": 3,
                "latency_max_seconds": 4,
            }
        },
    }


@pytest.fixture
def recognition_dir(tmp_path: Path) -> Path:
    """Two eval photos, each with a tote bag where ITEM_OUTPUT has its box."""
    root = tmp_path / "recognition"
    (root / "images").mkdir(parents=True)
    (root / "labels").mkdir()
    tote = {"label": "Tote bag", "box_2d": ITEM_OUTPUT["box_2d"]}
    for name in ("first", "second"):
        (root / "images" / f"{name}.jpg").write_bytes(JPEG_BYTES)
        (root / "labels" / f"{name}.json").write_text(json.dumps({"items": [tote]}))
    return root


def test_the_capture_saves_each_photos_items_with_their_labels(
    tmp_path: Path,
    recognition_dir: Path,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    lamp = ITEM_OUTPUT | {"name": "Desk lamp", "box_2d": [700, 700, 800, 800]}
    settings = make_settings()
    with respx.mock:
        respx.post(OPENROUTER_URL).mock(
            side_effect=[
                httpx.Response(200, json=completion(model_output(ITEM_OUTPUT, lamp))),
                UPSTREAM_DOWN,
            ]
        )
        code = capture.main(
            [],
            settings=settings,
            eval_dir=tmp_path,
            recognition_dir=recognition_dir,
            labels_dir=recognition_dir / "labels",
        )

    # The second photo's call failed, so it has no capture.
    assert code == 1
    assert [path.name for path in (tmp_path / "captures").iterdir()] == ["first.json"]
    first = capture.load_captures(tmp_path / "captures")["first"]
    assert (first.model, first.prompt_hash) == (
        settings.recognition_model,
        recognition_eval.prompt_hash(),
    )
    # The tote's box is the golden one, and the lamp's matches no label.
    assert [(item.label, item.iou, item.name) for item in first.items] == [
        ("Tote bag", 1, "Canvas tote bag"),
        (None, None, "Desk lamp"),
    ]
    # The capture keeps what the embedding reads: the colors and the notes too.
    tote = first.items[0]
    assert (tote.colors, tote.notes) == (("beige",), tuple(ITEM_OUTPUT["notes"]))
    out = capsys.readouterr().out
    assert "first: 2 items, 1 of 1 golden labels matched" in out
    assert "second: provider_error" in out
    # The console shows counts, never the model output.
    assert ITEM_OUTPUT["name"] not in out


# The catalog phase's query. Only the tote mentions canvas or bags.
QUERY = "canvas bag"


def embed_by_first_line(
    vectors: dict[str, list[float]],
) -> Callable[[httpx.Request], httpx.Response]:
    """Embeddings that give each text the vector of its first line: a query, or an item's name."""

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        lines = [text.splitlines()[0].removeprefix("Name: ") for text in texts]
        return httpx.Response(200, json=embeddings_body(*(vectors[line] for line in lines)))

    return embed


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name, **fields})
    assert response.status_code == 201
    return item_id


async def catalog_of_three(
    api: httpx.AsyncClient, embeddings_route: respx.Route
) -> tuple[str, list[str]]:
    """A new account's token, and its tote bag, garden hose and Kindle. QUERY's embedding points
    at the hose, across the Kindle and away from the tote."""
    embeddings_route.mock(
        side_effect=embed_by_first_line(
            {
                QUERY: direction(1, 0),
                "Garden hose": direction(1, 0),
                "Kindle Paperwhite": direction(0, 1),
                "Canvas tote bag": direction(-1, 0),
            }
        )
    )
    token = await create_account(api)
    tote = await add_item(api, token, "Canvas tote bag")
    hose = await add_item(
        api,
        token,
        "Garden hose",
        notes=[note("A green garden hose"), note("Made of rubber")],
        category="tools",
        colors=["green"],
    )
    kindle = await add_item(
        api,
        token,
        "Kindle Paperwhite",
        notes=[note("An e-reader with a lit screen"), note("For reading")],
        category="electronics",
        colors=["black"],
    )
    return token, [tote, hose, kindle]


async def search_the_tote(
    db_connection: AsyncConnection, settings: Settings, token: str, tote: str
) -> tuple[CatalogRun, list[str]]:
    """Run the catalog phase on the account of `token`, with a case that searches QUERY for the
    tote. Returns the case's run and the report's lines."""
    case = CatalogCase("tote", "descriptive", QUERY, frozenset({tote}), frozenset())
    runs: list[CatalogRun] = []
    lines: list[str] = []
    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        account = await find_account(session, token)
        assert account is not None
        await eval_run.run_catalog(
            session,
            account.id,
            [case],
            OpenRouterEmbeddings(http_client, settings),
            runs,
            lines.append,
        )
    [run] = runs
    return run, lines


def returned(run: CatalogRun) -> dict[str, list[str]]:
    return {name: outcome.returned for name, outcome in run.configurations.items()}


async def test_the_catalog_phase_searches_by_the_querys_embedding(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    token, (tote, hose, kindle) = await catalog_of_three(api, embeddings_route)

    run, lines = await search_the_tote(db_connection, make_settings(), token, tote)

    # The query's embedding ranks the hose first and the tote last.
    assert returned(run) == {"vector": [hose, kindle, tote]}
    assert run.configurations["vector"].score.reciprocal_rank == 1 / 3
    assert run.embedding_error is None
    assert without_seconds(lines) == ["[1/1] tote: n s"]


async def test_a_failed_embedding_leaves_the_catalog_searches_without_the_vector(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    token, (tote, _, _) = await catalog_of_three(api, embeddings_route)
    embeddings_route.mock(return_value=UPSTREAM_DOWN)

    run, lines = await search_the_tote(db_connection, make_settings(), token, tote)

    # Without the embedding, there is nothing to search by.
    assert returned(run) == {"vector": []}
    assert run.embedding_error == "provider_error"
    assert without_seconds(lines) == ["[1/1] tote: n s, embedding failed: provider_error"]


async def test_each_question_is_searched_at_each_chunk_setting(
    knowledge_engine: AsyncEngine, make_settings: Callable[..., Settings]
) -> None:
    drying = KnowledgeCase("drying", "How do I dry a wool sweater?", frozenset({DRYING, ON_A_RACK}))
    heat = KnowledgeCase("heat", "How warm can a phone get while charging?", frozenset({CHARGING}))
    spare = KnowledgeCase("spare", "When should I top up a spare phone?", frozenset({SPARE_PHONE}))
    # A question to the help is searched among the help alone, as search_help searches.
    deleting = KnowledgeCase("deleting", "How do I delete it?", frozenset({DELETING}), "help")
    chunks = {
        setting.version: chunk_library(LIBRARY, setting) for setting in eval_run.CHUNK_SETTINGS
    }
    content = {
        (chunk.document_path, chunk.section_path): chunk.content for chunk in chunks["v1-500-50"]
    }
    # A question's vector is that of a chunk that answers it, which is the same at both settings.
    aims = {
        drying.question: content[DRYING],
        heat.question: content[CHARGING],
        deleting.question: content[DELETING],
    }

    def embed(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        if texts == [spare.question]:
            return UPSTREAM_DOWN
        vectors = FAKE_EMBEDDINGS.embed_documents([aims.get(text, text) for text in texts])
        return httpx.Response(200, json=embeddings_body(*vectors))

    runs: list[KnowledgeRun] = []
    lines: list[str] = []
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=embed)
        async with httpx.AsyncClient() as http_client:
            embeddings = OpenRouterEmbeddings(http_client, make_settings())
            await eval_run.run_knowledge(
                knowledge_engine,
                [drying, heat, spare, deleting],
                chunks,
                embeddings,
                embeddings,
                runs,
                lines.append,
            )

    assert [(run.case, run.embedding_error) for run in runs] == [
        ("drying", None),
        ("heat", None),
        ("spare", "provider_error"),
        ("deleting", None),
    ]
    # Hit and reciprocal rank, by configuration
    expected = {
        "drying": {"full_text": (True, 1), "vector": (True, 1), "hybrid": (True, 1)},
        # Full text needs every word of the question, and no chunk says "warm".
        "heat": {"full_text": (False, 0), "vector": (True, 1), "hybrid": (True, 1)},
        # Without its embedding, the question is searched by full text alone.
        "spare": {"full_text": (True, 1), "vector": (False, 0), "hybrid": (False, 0)},
        "deleting": {"full_text": (True, 1), "vector": (True, 1), "hybrid": (True, 1)},
    }
    for run in runs:
        assert list(run.settings) == list(chunks)
        for outcomes in run.settings.values():
            scores = {
                name: (outcome.hit, outcome.reciprocal_rank) for name, outcome in outcomes.items()
            }
            assert scores == expected[run.case], run.case
            # Each setting's ingestion deletes the other's chunks, so no section comes twice.
            for outcome in outcomes.values():
                assert len(set(outcome.returned)) == len(outcome.returned)
                # A search stays within its kind.
                assert {section[0].startswith("help/") for section in outcome.returned} <= {
                    run.case == "deleting"
                }
    assert without_seconds(lines) == [
        "Embedded 4 questions, 1 failed, n s",
        "v1-500-50: 8 chunks, 8 embedded, 4 questions searched, n s",
        "v1-1500-150: 8 chunks, 8 embedded, 4 questions searched, n s",
    ]


def captured_item(label: str | None, name: str) -> CapturedItem:
    return CapturedItem(
        label=label,
        iou=None if label is None else 0.9,
        box_2d=(0, 0, 100, 100),
        name=name,
        category="home",
        colors=("white",),
        notes=(f"A {name.lower()}.",),
    )


async def test_each_scored_captured_item_gets_its_candidates(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    embeddings_route: respx.Route,
    make_settings: Callable[..., Settings],
) -> None:
    embeddings_route.mock(
        side_effect=embed_by_first_line(
            {
                "Canvas tote bag": direction(1, 0, 0, 0),
                "Garden hose": direction(0, 1, 0, 0),
                "Desk lamp": direction(0, 0, 1, 0),
                "Coffee mug": direction(0, 0, 0, 1),
                "Beige tote": direction(0.9, math.sqrt(0.19)),
                "Potted plant": direction(0.6, 0.8),
            }
        )
    )
    token = await create_account(api)
    tote = await add_item(api, token, "Canvas tote bag")
    hose = await add_item(api, token, "Garden hose")
    lamp = await add_item(api, token, "Desk lamp")
    mug = await add_item(api, token, "Coffee mug")
    items = [
        captured_item("Tote bag", "Beige tote"),
        # It shows none of the account's items.
        captured_item("Plant", "Potted plant"),
        # Nothing says which item these two show.
        captured_item(None, "Blurry box"),
        captured_item("Mug", "White mug"),
    ]
    pairs = [
        DuplicatePair("shelf", "Tote bag", tote, None),
        DuplicatePair("shelf", "Mug", mug, "The photo hides the mug's print."),
        DuplicatePair("shelf", "Lamp", lamp, None),
    ]
    lines: list[str] = []

    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        account = await find_account(session, token)
        assert account is not None
        result = await eval_run.run_duplicates(
            session,
            account.id,
            {"shelf": Capture("model", "hash", items)},
            pairs,
            OpenRouterEmbeddings(http_client, make_settings()),
            lines.append,
        )

    assert result.items == [
        DuplicateItem("shelf", "Tote bag", tote, [(tote, pytest.approx(0.9))]),
        # Both of its candidates are false positives.
        DuplicateItem(
            "shelf", "Plant", None, [(hose, pytest.approx(0.8)), (tote, pytest.approx(0.6))]
        ),
    ]
    assert (result.unmatched, result.uncertain) == (1, 1)
    # No captured item shows the lamp.
    assert result.labels_without_capture == [{"photo": "shelf", "label": "Lamp"}]
    # Only the scored items are embedded, as documents.
    request = json.loads(embeddings_route.calls.last.request.content)
    assert request["input_type"] == "document"
    assert [text.splitlines()[0] for text in request["input"]] == [
        "Name: Beige tote",
        "Name: Potted plant",
    ]
    assert without_seconds(lines) == ["Checked 2 captured items for duplicates, n s"]


async def test_a_failed_request_counts_what_it_billed_toward_the_cap(
    make_settings: Callable[..., Settings],
) -> None:
    # The failed request bills more than the cap, so the next one is never sent.
    meter = eval_run.Meter(max_cost_usd=EMBEDDING_USAGE["cost"] / 2)
    # Billed, but with a vector too many
    billed_but_wrong = httpx.Response(
        200, json=embeddings_body(direction(1, 0), direction(1, 0), usage=EMBEDDING_USAGE)
    )
    with respx.mock:
        route = respx.post(EMBEDDINGS_URL).mock(return_value=billed_but_wrong)
        async with httpx.AsyncClient() as http_client:
            embeddings = eval_run.MeteredEmbeddings(
                http_client, make_settings(), meter, "catalog_query"
            )
            with pytest.raises(ApiError):
                await embeddings.embed([QUERY], input_type="query")
            with pytest.raises(eval_run.CostCapReached):
                await embeddings.embed([QUERY], input_type="query")

    assert route.call_count == 1
    assert meter.spend["catalog_query"] == eval_run.Spend(
        requests=1,
        tokens=EMBEDDING_USAGE["total_tokens"],
        cost_usd=pytest.approx(EMBEDDING_USAGE["cost"]),
    )


def kindle_case(case_id: str) -> CatalogCase:
    return CatalogCase(case_id, "name", "Where is my Kindle?", frozenset({KINDLE}), frozenset())


async def run_the_phases(
    db_connection: AsyncConnection,
    engine: AsyncEngine,
    settings: Settings,
    inputs: eval_run.Inputs,
    meter: eval_run.Meter,
) -> tuple[eval_run.Results | None, list[str]]:
    """Run every phase on the test database, and return the results and the report's lines."""
    lines: list[str] = []
    async with joined_session(db_connection) as session, httpx.AsyncClient() as http_client:
        results = await eval_run.run_phases(
            session, engine, http_client, settings, inputs, meter, lines.append
        )
    return results, lines


async def test_the_cost_cap_stops_the_run_and_keeps_what_it_did(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    inputs = eval_run.Inputs(
        catalog=[kindle_case("first"), kindle_case("second")],
        knowledge=[],
        pairs=[],
        captures={},
        chunks={},
    )
    # The seed's requests leave the spend below the cap, and the first query's takes it past.
    meter = eval_run.Meter(max_cost_usd=(SEED_EMBEDDING_REQUESTS + 0.5) * EMBEDDING_USAGE["cost"])
    with respx.mock:
        embeddings = respx.post(EMBEDDINGS_URL).mock(
            side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE)
        )
        results, lines = await run_the_phases(
            db_connection, knowledge_engine, make_settings(), inputs, meter
        )

    assert results is not None
    assert results.stopped == "cost_cap"
    assert [run.case for run in results.catalog] == ["first"]
    assert (results.knowledge, results.duplicates) == ([], None)
    # The second query's request was never sent.
    assert embeddings.call_count == SEED_EMBEDDING_REQUESTS + 1
    assert lines[-1] == "The cost cap stopped the run."


async def test_the_run_stops_before_its_phases_when_the_seed_has_no_embeddings(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    inputs = eval_run.Inputs(
        catalog=[kindle_case("kindle")], knowledge=[], pairs=[], captures={}, chunks={}
    )
    with respx.mock:
        embeddings = respx.post(EMBEDDINGS_URL).mock(return_value=UPSTREAM_DOWN)
        results, _ = await run_the_phases(
            db_connection, knowledge_engine, make_settings(), inputs, eval_run.Meter(1)
        )

    assert results is None
    # Only the seed's request was sent.
    assert embeddings.call_count == 1


async def test_a_failed_request_that_a_phase_needs_stops_the_run(
    db_connection: AsyncConnection,
    knowledge_engine: AsyncEngine,
    make_settings: Callable[..., Settings],
) -> None:
    question = KnowledgeCase("drying", "How do I dry a wool sweater?", frozenset({DRYING}))
    chunks = {
        setting.version: chunk_library(LIBRARY, setting) for setting in eval_run.CHUNK_SETTINGS
    }
    inputs = eval_run.Inputs(catalog=[], knowledge=[question], pairs=[], captures={}, chunks=chunks)

    def fail_the_library(request: httpx.Request) -> httpx.Response:
        # The library's chunks start with their title, and the seed's items with their name.
        if json.loads(request.content)["input"][0].startswith("Title: "):
            return UPSTREAM_DOWN
        return embed_each_text(request)

    meter = eval_run.Meter(1)
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=fail_the_library)
        results, lines = await run_the_phases(
            db_connection, knowledge_engine, make_settings(), inputs, meter
        )

    assert results is not None
    assert results.stopped == "provider_error"
    # The question was embedded, and no setting was searched.
    assert [(run.case, run.embedding_error, run.settings) for run in results.knowledge] == [
        ("drying", None, {})
    ]
    assert results.duplicates is None
    assert meter.spend["library"].requests == 1
    assert lines[-1].startswith("A request failed, so the run stopped: provider_error")


CAPTURED_BOOK = {
    "label": "Book",
    "iou": 0.8,
    "box_2d": [100, 100, 400, 300],
    "name": "Hardcover novel",
    "category": "paper",
    "colors": ["blue"],
    "notes": ["A hardcover novel with a blue jacket.", "Made of paper"],
}


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """The inputs of a run: a case of each kind, and the capture of the photo that the pair
    names."""
    capture_document = {
        "model": "google/gemini-3.5-flash-lite",
        "prompt_hash": "0" * 64,
        # The lamp matches no golden label.
        "items": [
            CAPTURED_BOOK,
            CAPTURED_BOOK | {"label": None, "iou": None, "name": "Desk lamp", "category": "home"},
        ],
    }
    files = {
        "cases/catalog.json": {"cases": [KINDLE_CASE]},
        "cases/knowledge.json": {"cases": [DRYING_CASE]},
        "cases/duplicates.json": {"pairs": [BOOK_PAIR]},
        f"captures/{BOOK_PAIR['photo']}.json": capture_document,
    }
    for name, document in files.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(document))
    return tmp_path


def test_a_capture_from_before_the_colors_list_names_one_color(tmp_path: Path) -> None:
    book = {key: value for key, value in CAPTURED_BOOK.items() if key != "colors"}
    document = {"model": "m", "prompt_hash": "0" * 64, "items": [book | {"color": "blue"}]}
    (tmp_path / "old.json").write_text(json.dumps(document))

    [captured] = capture.load_captures(tmp_path)["old"].items

    assert captured.colors == ("blue",)


def test_a_capture_from_before_the_notes_has_a_description(tmp_path: Path) -> None:
    book = {key: value for key, value in CAPTURED_BOOK.items() if key != "notes"}
    document = {
        "model": "m",
        "prompt_hash": "0" * 64,
        "items": [book | {"description": "A novel.", "tags": ["book"], "material": "paper"}],
    }
    (tmp_path / "old.json").write_text(json.dumps(document))

    [captured] = capture.load_captures(tmp_path)["old"].items

    assert captured.notes == ("A novel.",)


def run_main(eval_dir: Path, settings: Settings, *args: str) -> int:
    return eval_run.main(list(args), settings=settings, eval_dir=eval_dir, library_dir=LIBRARY)


def test_a_run_goes_through_every_phase_and_writes_the_results(
    eval_dir: Path,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The throwaway database's password, which the test can then look for
    password = secrets.token_hex(16)
    monkeypatch.setattr(database, "secrets", SimpleNamespace(token_hex=lambda _: password))
    with respx.mock:
        respx.post(EMBEDDINGS_URL).mock(side_effect=partial(embed_each_text, usage=EMBEDDING_USAGE))
        code = run_main(eval_dir, make_settings(), "--max-cost-usd", "1")

    assert code == 0
    (folder,) = (eval_dir / "results").iterdir()
    results = json.loads((folder / "metrics.json").read_text())
    assert folder.name.endswith(f"-{results['hash'][:12]}")
    assert results["stopped"] is None
    [kindle] = results["catalog"]["cases"]
    # Every text gets the same vector, so the search returns ten seed items, by name.
    assert list(kindle["configurations"]) == ["vector"]
    assert len(kindle["configurations"]["vector"]["returned"]) == 10
    assert results["knowledge"]["chunks"] == {"v1-500-50": 8, "v1-1500-150": 8}
    [drying] = results["knowledge"]["cases"]
    assert list(drying["settings"]) == ["v1-500-50", "v1-1500-150"]
    duplicates = results["duplicates"]
    assert (duplicates["items"], duplicates["with_seed_item"], duplicates["unmatched"]) == (1, 1, 1)
    assert [row["threshold"] for row in duplicates["thresholds"]] == list(eval_run.THRESHOLDS)
    # The seed's embedding requests, and one each for the query, the question, the library at
    # each setting, and the captured items
    assert results["spent_usd"] == pytest.approx(
        (SEED_EMBEDDING_REQUESTS + 5) * EMBEDDING_USAGE["cost"]
    )
    summary = (folder / "summary.md").read_text()
    for heading in ("## Catalog search", "## Knowledge base", "## Duplicate check", "## Cost"):
        assert heading in summary
    # Neither the key, nor the seed account's token, nor the database's password
    output = capsys.readouterr()
    text = output.out + output.err
    for secret in (TEST_API_KEY, REDACTED_TOKEN, password):
        assert secret not in text
    assert redact_tokens(text) == text


def test_the_commands_need_the_key(tmp_path: Path, make_settings: Callable[..., Settings]) -> None:
    settings = make_settings(openrouter_api_key=None)

    with respx.mock:
        assert capture.main([], settings=settings, eval_dir=tmp_path, recognition_dir=tmp_path) == 1
        assert eval_run.main([], settings=settings, eval_dir=tmp_path, library_dir=LIBRARY) == 1

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("cap", ["0", "-1", "nan", "inf"])
def test_the_run_rejects_a_cap_that_is_not_a_positive_number(
    eval_dir: Path, make_settings: Callable[..., Settings], cap: str
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        run_main(eval_dir, make_settings(), "--max-cost-usd", cap)

    assert exit_info.value.code == 2


def test_the_run_needs_a_capture_of_each_photo_that_a_pair_names(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    (eval_dir / "captures" / f"{BOOK_PAIR['photo']}.json").unlink()

    assert run_main(eval_dir, make_settings()) == 1

    assert f"No capture of {BOOK_PAIR['photo']}." in capsys.readouterr().err
    assert not (eval_dir / "results").exists()


def test_the_run_needs_each_expected_section_in_the_library(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    ironing = DRYING_CASE | {"expected": [{"document": "wool-care.md", "section": "Ironing wool"}]}
    (eval_dir / "cases" / "knowledge.json").write_text(json.dumps({"cases": [ironing]}))

    assert run_main(eval_dir, make_settings()) == 1

    error = capsys.readouterr().err
    assert "drying expects Ironing wool of wool-care.md, which the library lacks." in error
