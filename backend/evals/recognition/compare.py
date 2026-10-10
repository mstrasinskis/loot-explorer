"""Rows and figures for the recognition eval.

Boxes are [ymin, xmin, ymax, xmax] on the 0-1000 scale, like the model output. The eval has no
ground truth: the boxes of every call on a photo are grouped into rows, one per object, and the
flags of a row say where the calls disagree. The report shows the rows, and the eye decides.
"""

import statistics
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, fields
from typing import Any

from app.recognition.constants import MIN_NOTES

IOU_THRESHOLD = 0.5
# Two boxes of one object that overlap less than this count as different boxes
AGREEMENT_IOU = 0.8
# Failures before the model answered. The schema-valid rate leaves these calls out.
NO_ANSWER_CODES = frozenset({"provider_error", "provider_timeout", "not_configured"})
# The flags of one side on a row, and the flags between the sides
SIDE_FLAGS = ("missed", "unstable", "few notes")
PAIR_FLAGS = ("boxes differ", "category differs")
FIGURE_HEADERS = (
    "Calls",
    "Items per call",
    "Schema-valid",
    "Failed calls",
    "Dropped items",
    "Latency median / max",
    "Cost mean / total",
)

Box = Sequence[float]


@dataclass(frozen=True)
class Call:
    """One recognition call: one side of the comparison, on one photo, in one round.

    A side is a model, or a model in one run when the report puts two runs side by side.
    """

    side: str
    photo: str
    round: int
    error: str | None
    error_message: str | None
    # The items as the API returns them, with their camelCase keys
    items: list[dict[str, Any]]
    dropped_items: int
    latency_seconds: float
    cost_usd: float


def to_record(call: Call) -> dict[str, Any]:
    """The call as metrics.json stores it, with its side under "model"."""
    values = asdict(call)
    return {"model": values.pop("side"), **values}


def from_record(record: dict[str, Any], side: str) -> Call:
    """A call read from metrics.json, on the given side."""
    names = [field.name for field in fields(Call) if field.name != "side"]
    return Call(side=side, **{name: record[name] for name in names})


@dataclass(frozen=True)
class Cell:
    """What one call has for a row: its item, or nothing."""

    side: str
    round: int
    item: dict[str, Any] | None
    # The call's error code, when the call failed
    error: str | None


@dataclass(frozen=True)
class Row:
    """One object on a photo: the box that opened the row, and a cell per call."""

    anchor: tuple[float, ...]
    cells: list[Cell]
    # Per side, from SIDE_FLAGS
    side_flags: dict[str, frozenset[str]]
    # Between the sides, from PAIR_FLAGS
    flags: frozenset[str]
    # The lowest mean IoU between the boxes of two sides, when at least two found the object
    agreement: float | None

    def cells_of(self, side: str) -> list[Cell]:
        return [cell for cell in self.cells if cell.side == side]

    def items_of(self, side: str) -> list[dict[str, Any]]:
        return [cell.item for cell in self.cells_of(side) if cell.item is not None]

    @property
    def flagged(self) -> bool:
        return bool(self.flags) or any(self.side_flags.values())


def iou(a: Box, b: Box) -> float:
    """Intersection over union of two boxes."""
    height = min(a[2], b[2]) - max(a[0], b[0])
    width = min(a[3], b[3]) - max(a[1], b[1])
    if height <= 0 or width <= 0:
        return 0.0
    overlap = height * width
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - overlap
    return overlap / union


def match(reference: Sequence[Box], boxes: Sequence[Box]) -> list[tuple[int, int]]:
    """Pair boxes with reference boxes one to one, highest IoU first, with IoU >= 0.5.

    Returns (reference index, box index) pairs. So a box that merges two objects pairs with one
    of them at most.
    """
    candidates = sorted(
        ((iou(r, b), i, j) for i, r in enumerate(reference) for j, b in enumerate(boxes)),
        key=lambda candidate: candidate[0],
        reverse=True,
    )
    pairs: list[tuple[int, int]] = []
    used_reference: set[int] = set()
    used_boxes: set[int] = set()
    for overlap, i, j in candidates:
        if overlap < IOU_THRESHOLD:
            break
        if i not in used_reference and j not in used_boxes:
            pairs.append((i, j))
            used_reference.add(i)
            used_boxes.add(j)
    return pairs


def sides_of(calls: Iterable[Call]) -> list[str]:
    """The sides in the order they first appear."""
    return list(dict.fromkeys(call.side for call in calls))


def rows(calls: Sequence[Call]) -> list[Row]:
    """Group the boxes of the calls on one photo into rows, and flag each row.

    The calls are taken in order. Each box pairs with the row whose anchor it overlaps most, at
    IoU >= 0.5, one box per call and row, and a box that pairs with no row opens one. The rows
    come back top to bottom, then left to right, by their anchors.
    """
    anchors: list[tuple[float, ...]] = []
    # Per row, the index of each call's item, by (side, round)
    members: list[dict[tuple[str, int], int]] = []
    for call in calls:
        boxes = [item["box_2d"] for item in call.items]
        paired: set[int] = set()
        for i, j in match(anchors, boxes):
            members[i][call.side, call.round] = j
            paired.add(j)
        for j, box in enumerate(boxes):
            if j not in paired:
                anchors.append(tuple(box))
                members.append({(call.side, call.round): j})
    sides = sides_of(calls)
    result = []
    for anchor, found in zip(anchors, members, strict=True):
        cells = [
            Cell(
                call.side,
                call.round,
                call.items[found[call.side, call.round]]
                if (call.side, call.round) in found
                else None,
                call.error,
            )
            for call in calls
        ]
        result.append(_row(anchor, cells, sides))
    result.sort(key=lambda row: (row.anchor[0], row.anchor[1]))
    return result


def _row(anchor: tuple[float, ...], cells: list[Cell], sides: list[str]) -> Row:
    found = {
        side: [cell.item for cell in cells if cell.side == side and cell.item is not None]
        for side in sides
    }
    side_flags = {side: _side_flags(side, cells, found[side]) for side in sides}
    flags: set[str] = set()
    agreement = None
    present = [side for side in sides if found[side]]
    if len(present) > 1:
        agreement = min(
            statistics.fmean(
                iou(a["box_2d"], b["box_2d"]) for a in found[first] for b in found[second]
            )
            for first, second in _pairs(present)
        )
        if agreement < AGREEMENT_IOU:
            flags.add("boxes differ")
        if len({frozenset(item["category"] for item in found[side]) for side in present}) > 1:
            flags.add("category differs")
    return Row(anchor, cells, side_flags, frozenset(flags), agreement)


def _side_flags(side: str, cells: list[Cell], items: list[dict[str, Any]]) -> frozenset[str]:
    """The flags of one side on a row.

    A failed call says nothing about the object, so it does not make the side unstable.
    """
    if not items:
        return frozenset({"missed"})
    flags: set[str] = set()
    answered = [cell for cell in cells if cell.side == side and cell.error is None]
    boxes = [item["box_2d"] for item in items]
    if (
        len(items) < len(answered)
        or len({item["category"] for item in items}) > 1
        or any(iou(a, b) < AGREEMENT_IOU for a, b in _pairs(boxes))
    ):
        flags.add("unstable")
    if any(_few_notes(item) for item in items):
        flags.add("few notes")
    return frozenset(flags)


def _few_notes(item: dict[str, Any]) -> bool:
    """The prompt asks for three to six notes. A run from before the notes has a description
    instead, which the flag leaves alone."""
    return "notes" in item and len(item["notes"]) < MIN_NOTES


def _pairs[T](values: Sequence[T]) -> Iterable[tuple[T, T]]:
    return ((values[i], values[j]) for i in range(len(values)) for j in range(i + 1, len(values)))


@dataclass(frozen=True)
class PhotoComparison:
    """The rows of one photo."""

    photo: str
    rows: list[Row]

    @property
    def flagged(self) -> int:
        return sum(row.flagged for row in self.rows)

    def count(self, flag: str, side: str | None = None) -> int:
        """The rows with the flag: one of a side with `side`, one between the sides without."""
        if side is None:
            return sum(flag in row.flags for row in self.rows)
        return sum(flag in row.side_flags.get(side, ()) for row in self.rows)


def compare(calls: Sequence[Call]) -> list[PhotoComparison]:
    """The rows of each photo, in the order the photos first appear."""
    photos = list(dict.fromkeys(call.photo for call in calls))
    return [
        PhotoComparison(photo, rows([call for call in calls if call.photo == photo]))
        for photo in photos
    ]


def figures(calls: Sequence[Call]) -> dict[str, Any]:
    """The figures of one side over its calls, as metrics.json and summary.md show them."""
    answered = [call for call in calls if call.error not in NO_ANSWER_CODES]
    valid = [call for call in answered if call.error != "invalid_model_output"]
    latencies = [call.latency_seconds for call in calls]
    cost = sum(call.cost_usd for call in calls)
    return {
        "calls": len(calls),
        # A failed call found nothing, so it counts as a call of no items.
        "items_per_call": statistics.fmean(len(call.items) for call in calls) if calls else None,
        "schema_valid_rate": len(valid) / len(answered) if answered else None,
        "failed_calls": dict(Counter(call.error for call in calls if call.error)),
        "dropped_items": sum(call.dropped_items for call in calls),
        "latency_median_seconds": statistics.median(latencies) if latencies else None,
        "latency_max_seconds": max(latencies) if latencies else None,
        "cost_mean_usd": cost / len(calls) if calls else None,
        "cost_total_usd": cost,
    }


def figure_cells(values: dict[str, Any]) -> list[str]:
    """The figures as text, one per entry of FIGURE_HEADERS."""
    failed = ", ".join(f"{code}: {count}" for code, count in values["failed_calls"].items())
    return [
        str(values["calls"]),
        _number(values["items_per_call"], ".1f"),
        _percent(values["schema_valid_rate"]),
        failed or "none",
        str(values["dropped_items"]),
        f"{_number(values['latency_median_seconds'], '.1f')} / "
        f"{_number(values['latency_max_seconds'], '.1f')} s",
        f"${_number(values['cost_mean_usd'], '.4f')} / ${values['cost_total_usd']:.4f}",
    ]


def _number(value: float | None, spec: str) -> str:
    return "n/a" if value is None else format(value, spec)


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"
