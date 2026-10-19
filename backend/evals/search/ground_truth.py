"""Ground truth for the search eval: the expected items of each catalog query, the sections that
answer each knowledge-base question, the seed item that each duplicate label shows, and the golden
labels of the photos with their boxes, which the capture round matches.

Items are named by their IDs in seed/items.json, which never change. Boxes are
[ymin, xmin, ymax, xmax] on the 0-1000 scale, like the model output.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from app.knowledge.chunking import KINDS, Kind, kind_of

CASES_DIR = Path(__file__).resolve().parent / "cases"
LABELS_DIR = CASES_DIR / "labels"

QueryClass = Literal["name", "listing", "descriptive", "similarity"]
QUERY_CLASSES: tuple[QueryClass, ...] = get_args(QueryClass)


@dataclass(frozen=True)
class CatalogCase:
    id: str
    query_class: QueryClass
    query: str
    expected: frozenset[str]
    # Items that count as neither missed nor irrelevant, such as the navy blazer for blue clothing
    acceptable: frozenset[str]


@dataclass(frozen=True)
class KnowledgeCase:
    id: str
    question: str
    # (document path, section path) pairs. A chunk of any of them answers the question.
    expected: frozenset[tuple[str, str]]
    # The documents the question is searched among, as the assistant's tools search them: the
    # advice on belongings, or the help with the app
    kind: Kind = "advice"


@dataclass(frozen=True)
class GoldenLabel:
    """An object on a photo, named as the duplicate pairs name it, with its box."""

    label: str
    box: tuple[float, ...]


@dataclass(frozen=True)
class DuplicatePair:
    """A golden label of a Stage 2 photo, and the seed item that it shows."""

    photo: str
    label: str
    item_id: str
    # Why the match is unclear. An uncertain pair is left out of the scores.
    uncertain: str | None


def load_catalog_cases(path: Path) -> list[CatalogCase]:
    """Read the catalog queries.

    Raises ValueError on a repeated case ID, an unknown class, an empty query, a case that expects
    no items, or an item listed twice, whether as expected or as acceptable.
    """
    cases: list[CatalogCase] = []
    for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
        case_id = case["id"]
        query = case["query"]
        expected = case["expected"]
        acceptable = case.get("acceptable", [])
        if any(c.id == case_id for c in cases):
            raise ValueError(f"{path.name}: the case ID {case_id} is repeated.")
        if case["class"] not in QUERY_CLASSES:
            raise ValueError(f"{path.name}: {case_id} has an unknown class.")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"{path.name}: {case_id} has an empty query.")
        if not expected:
            raise ValueError(f"{path.name}: {case_id} expects no items.")
        if len(set(expected + acceptable)) < len(expected + acceptable):
            raise ValueError(f"{path.name}: {case_id} lists an item twice.")
        cases.append(
            CatalogCase(case_id, case["class"], query, frozenset(expected), frozenset(acceptable))
        )
    return cases


def load_knowledge_cases(path: Path) -> list[KnowledgeCase]:
    """Read the knowledge-base questions.

    Raises ValueError on a repeated case ID, an empty question, a case that expects no section,
    a section listed twice, an unknown kind, or a section of a document outside the case's kind.
    """
    cases: list[KnowledgeCase] = []
    for case in json.loads(path.read_text(encoding="utf-8"))["cases"]:
        case_id = case["id"]
        question = case["question"]
        expected = [(section["document"], section["section"]) for section in case["expected"]]
        kind = case.get("kind", "advice")
        if any(c.id == case_id for c in cases):
            raise ValueError(f"{path.name}: the case ID {case_id} is repeated.")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"{path.name}: {case_id} has an empty question.")
        if not expected:
            raise ValueError(f"{path.name}: {case_id} expects no section.")
        if len(set(expected)) < len(expected):
            raise ValueError(f"{path.name}: {case_id} lists a section twice.")
        if kind not in KINDS:
            raise ValueError(f"{path.name}: {case_id} has an unknown kind.")
        outside = [document for document, _ in expected if kind_of(document) != kind]
        if outside:
            raise ValueError(f"{path.name}: {case_id} expects {outside[0]}, which is not {kind}.")
        cases.append(KnowledgeCase(case_id, question, frozenset(expected), kind))
    return cases


def load_duplicate_pairs(path: Path) -> list[DuplicatePair]:
    """Read the duplicate pairs.

    Raises ValueError on a repeated label, a seed item paired twice in one photo, or an uncertain
    pair without a reason.
    """
    pairs: list[DuplicatePair] = []
    for pair in json.loads(path.read_text(encoding="utf-8"))["pairs"]:
        photo = pair["photo"]
        label = pair["label"]
        item_id = pair["item"]
        uncertain = pair.get("uncertain")
        if any(p.photo == photo and p.label == label for p in pairs):
            raise ValueError(f"{path.name}: the label {label} of {photo} is repeated.")
        if any(p.photo == photo and p.item_id == item_id for p in pairs):
            raise ValueError(f"{path.name}: {photo} pairs the item {item_id} twice.")
        if uncertain is not None and (not isinstance(uncertain, str) or not uncertain.strip()):
            raise ValueError(f"{path.name}: the label {label} of {photo} has an empty reason.")
        pairs.append(DuplicatePair(photo, label, item_id, uncertain))
    return pairs


def load_labels(path: Path) -> list[GoldenLabel]:
    """Read the golden labels of a photo.

    Raises ValueError on an invalid box or a repeated label. Labels are unique, because the
    duplicate pairs and the captures name an object by its label.
    """
    labels: list[GoldenLabel] = []
    for item in json.loads(path.read_text(encoding="utf-8"))["items"]:
        label = item["label"]
        box = tuple(item["box_2d"])
        if len(box) != 4 or not (0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000):
            raise ValueError(f"{path.name}: {label} has an invalid box_2d.")
        if any(g.label == label for g in labels):
            raise ValueError(f"{path.name}: the label {label} is repeated.")
        labels.append(GoldenLabel(label, box))
    return labels
