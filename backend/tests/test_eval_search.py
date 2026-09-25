"""The Stage 4 search eval, offline: its ground truth, checked against the seed and the Stage 2
labels.

The eval itself never runs here, because it spends credits.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from app import seed
from evals.recognition import run as recognition_eval
from evals.search.ground_truth import (
    CASES_DIR,
    QUERY_CLASSES,
    CatalogCase,
    DuplicatePair,
    load_catalog_cases,
    load_duplicate_pairs,
)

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


def test_every_catalog_case_names_seed_items() -> None:
    cases = load_catalog_cases(CASES_DIR / "catalog.json")

    assert {case.query_class for case in cases} == set(QUERY_CLASSES)
    for case in cases:
        assert case.expected | case.acceptable <= SEED_IDS, case.id


def test_every_duplicate_pair_joins_a_golden_label_to_a_seed_item() -> None:
    labels = {
        photo.name: {item.label for item in photo.expected}
        for photo in recognition_eval.load_photos(recognition_eval.EVAL_DIR)
    }

    pairs = load_duplicate_pairs(CASES_DIR / "duplicates.json")

    assert pairs
    for pair in pairs:
        assert pair.label in labels.get(pair.photo, set()), (pair.photo, pair.label)
        assert pair.item_id in SEED_IDS, (pair.photo, pair.label)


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
