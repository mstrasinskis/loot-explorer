"""Matching and metrics for the recognition eval.

Boxes are [ymin, xmin, ymax, xmax] on the 0-1000 scale, like the model output.
"""

import json
import statistics
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.recognition.constants import CATEGORIES

IOU_THRESHOLD = 0.5
# Failures before the model answered. The schema-valid rate leaves these runs out.
NO_ANSWER_CODES = frozenset({"provider_error", "provider_timeout", "not_configured"})


@dataclass(frozen=True)
class ExpectedItem:
    label: str
    box: tuple[float, ...]
    categories: frozenset[str]
    # The golden description: only what the photo shows, in one or two sentences
    description: str


@dataclass(frozen=True)
class Run:
    """One call of one model on one photo, as `metrics.json` stores it."""

    model: str
    photo: str
    round: int
    error: str | None
    error_message: str | None
    # Each returned item: expected_label and iou, the label of its match and the IoU of their
    # boxes or None, then its name, description, long_description, category and box_2d
    items: list[dict[str, Any]]
    dropped_items: int
    latency_seconds: float
    cost_usd: float
    expected: int
    matched: int
    category_correct: int


def load_case(path: Path) -> list[ExpectedItem]:
    """Read a ground-truth file.

    Raises ValueError on an invalid box, an unknown category, an empty description or a repeated
    label. Labels are unique, because the results name each matched item by its label.
    """
    expected: list[ExpectedItem] = []
    for item in json.loads(path.read_text(encoding="utf-8"))["items"]:
        label = item["label"]
        box = tuple(item["box_2d"])
        category = item["category"]
        categories = frozenset(category if isinstance(category, list) else [category])
        description = item["description"]
        if len(box) != 4 or not (0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000):
            raise ValueError(f"{path.name}: {label} has an invalid box_2d.")
        if not categories or not categories <= set(CATEGORIES):
            raise ValueError(f"{path.name}: {label} has an unknown category.")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"{path.name}: {label} has an empty description.")
        if any(e.label == label for e in expected):
            raise ValueError(f"{path.name}: the label {label} is repeated.")
        expected.append(ExpectedItem(label, box, categories, description))
    return expected


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    """Intersection over union of two boxes."""
    height = min(a[2], b[2]) - max(a[0], b[0])
    width = min(a[3], b[3]) - max(a[1], b[1])
    if height <= 0 or width <= 0:
        return 0.0
    overlap = height * width
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - overlap
    return overlap / union


def match(
    expected: Sequence[Sequence[float]], predicted: Sequence[Sequence[float]]
) -> list[tuple[int, int]]:
    """Pair predicted with expected boxes one to one, highest IoU first, with IoU >= 0.5.

    Returns (expected index, predicted index) pairs. So a box that merges two items matches one
    of them at most.
    """
    candidates = sorted(
        ((iou(e, p), i, j) for i, e in enumerate(expected) for j, p in enumerate(predicted)),
        key=lambda candidate: candidate[0],
        reverse=True,
    )
    pairs: list[tuple[int, int]] = []
    used_expected: set[int] = set()
    used_predicted: set[int] = set()
    for overlap, i, j in candidates:
        if overlap < IOU_THRESHOLD:
            break
        if i not in used_expected and j not in used_predicted:
            pairs.append((i, j))
            used_expected.add(i)
            used_predicted.add(j)
    return pairs


def score(
    expected: list[ExpectedItem], items: list[dict[str, Any]]
) -> tuple[list[str | None], list[float | None], int]:
    """Match the items to the expected ones.

    Returns the label of each item's match and the IoU of their boxes, or None for both, and the
    number of matched items with an accepted category.
    """
    boxes = [item["box_2d"] for item in items]
    pairs = match([e.box for e in expected], boxes)
    labels: list[str | None] = [None] * len(items)
    overlaps: list[float | None] = [None] * len(items)
    for i, j in pairs:
        labels[j] = expected[i].label
        overlaps[j] = iou(expected[i].box, boxes[j])
    category_correct = sum(items[j]["category"] in expected[i].categories for i, j in pairs)
    return labels, overlaps, category_correct


def summarize(runs: list[Run]) -> dict[str, dict[str, Any]]:
    """The metrics of each model, in the order the models first appear in `runs`."""
    by_model: dict[str, list[Run]] = {}
    for run in runs:
        by_model.setdefault(run.model, []).append(run)
    return {model: _metrics(model_runs) for model, model_runs in by_model.items()}


def _metrics(runs: list[Run]) -> dict[str, Any]:
    # A failed run returned no items, so it counts as a run that found nothing.
    expected = sum(run.expected for run in runs)
    predicted = sum(len(run.items) for run in runs)
    matched = sum(run.matched for run in runs)
    # Each expected item scores the IoU of its match, and a missed one scores 0. Extra boxes cost
    # nothing here, because an extra item is quick to delete. Precision counts them.
    overlap = sum(item["iou"] for run in runs for item in run.items if item["iou"] is not None)
    recall = matched / expected if expected else None
    precision = matched / predicted if predicted else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
    answered = [run for run in runs if run.error not in NO_ANSWER_CODES]
    valid = [run for run in answered if run.error != "invalid_model_output"]
    latencies = [run.latency_seconds for run in runs]
    cost = sum(run.cost_usd for run in runs)
    return {
        "runs": len(runs),
        "box_score": overlap / expected if expected else None,
        "f1": f1,
        "recall": recall,
        "precision": precision,
        "category_accuracy": (
            sum(run.category_correct for run in runs) / matched if matched else None
        ),
        "schema_valid_rate": len(valid) / len(answered) if answered else None,
        "failed_runs": dict(Counter(run.error for run in runs if run.error)),
        "dropped_items": sum(run.dropped_items for run in runs),
        "latency_median_seconds": statistics.median(latencies),
        "latency_max_seconds": max(latencies),
        "cost_mean_usd": cost / len(runs),
        "cost_total_usd": cost,
    }
