"""Metrics for the search eval, and the records of its runs as metrics.json stores them.

Results are scored by their IDs and sections alone, so nothing here needs a database.
"""

import statistics
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from evals.search.ground_truth import QUERY_CLASSES, CatalogCase, QueryClass

# The results that recall reads, and the knowledge base's MRR
K = 5
# The results that the catalog's MRR reads
MRR_DEPTH = 10

Section = tuple[str, str]


@dataclass(frozen=True)
class CatalogScore:
    recall_at_k: float
    reciprocal_rank: float
    # Listing cases only, over the whole list. Precision is None for a list without results.
    list_precision: float | None
    list_recall: float | None
    # The expected items that the judged results lack, and the judged results that are neither
    # expected nor acceptable. A listing case is judged on its whole list, any other on the first
    # K results.
    missed: list[str]
    irrelevant: list[str]


@dataclass(frozen=True)
class CatalogOutcome:
    """A catalog case in one configuration."""

    # Item IDs, best first
    returned: list[str]
    score: CatalogScore
    # The model calls that the configuration waits for, then its search
    latency_seconds: float


@dataclass(frozen=True)
class CatalogRun:
    """A catalog case in every configuration."""

    case: str
    query_class: QueryClass
    # The failed calls that the searches went on without
    analysis_error: str | None
    embedding_error: str | None
    # The query that the hybrid search applied
    applied_query: dict[str, Any]
    configurations: dict[str, CatalogOutcome]


@dataclass(frozen=True)
class KnowledgeOutcome:
    """A knowledge-base question at one chunk setting, in one configuration."""

    # The document and section path of each chunk, best first
    returned: list[Section]
    hit: bool
    reciprocal_rank: float
    # The question's embedding, if the configuration needs it, then its search
    latency_seconds: float


@dataclass(frozen=True)
class KnowledgeRun:
    """A knowledge-base question, at each chunk setting that the run reached."""

    case: str
    embedding_error: str | None
    embedding_seconds: float
    # Chunk setting version -> configuration -> outcome
    settings: dict[str, dict[str, KnowledgeOutcome]]


@dataclass(frozen=True)
class DuplicateItem:
    """A captured item that the duplicate check scores."""

    photo: str
    label: str
    # The seed item that the label shows, or None when it shows none
    expected: str | None
    # Item ID and cosine similarity, best first, at the lowest threshold
    candidates: list[tuple[str, float]]


@dataclass(frozen=True)
class ThresholdScore:
    threshold: float
    candidates: int
    # The items whose seed item is among their candidates
    found: int
    recall: float | None
    precision: float | None


def mean(values: Iterable[float | None]) -> float | None:
    """The mean of the values that are not None, or None without any."""
    present = [value for value in values if value is not None]
    return statistics.fmean(present) if present else None


def score_catalog(case: CatalogCase, returned: Sequence[str]) -> CatalogScore:
    """Score the item IDs that a search returned for `case`, best first.

    The acceptable items are removed first, so they take no rank and count as neither found nor
    irrelevant.
    """
    ranked = [item_id for item_id in returned if item_id not in case.acceptable]
    hits = [item_id in case.expected for item_id in ranked]
    first = next((rank for rank, hit in enumerate(hits[:MRR_DEPTH], start=1) if hit), None)
    listing = case.query_class == "listing"
    judged = ranked if listing else ranked[:K]
    list_precision = sum(hits) / len(ranked) if listing and ranked else None
    return CatalogScore(
        recall_at_k=sum(hits[:K]) / len(case.expected),
        reciprocal_rank=1 / first if first else 0.0,
        list_precision=list_precision,
        list_recall=sum(hits) / len(case.expected) if listing else None,
        missed=sorted(case.expected.difference(judged)),
        irrelevant=[item_id for item_id in judged if item_id not in case.expected],
    )


def score_knowledge(
    returned: Sequence[Section], expected: frozenset[Section]
) -> tuple[bool, float]:
    """Whether a chunk of an expected section is among the first K results, and the reciprocal
    rank of the first one there, or 0."""
    first = next(
        (rank for rank, section in enumerate(returned[:K], start=1) if section in expected), None
    )
    return first is not None, 1 / first if first else 0.0


def score_threshold(items: Sequence[DuplicateItem], threshold: float) -> ThresholdScore:
    """The duplicate check at `threshold`.

    The check returns its best candidates first, so an item's candidates at `threshold` are those
    of the lowest threshold that reach it. Each candidate but the item's own seed item is a false
    positive.
    """
    candidates = found = positives = 0
    for item in items:
        kept = [item_id for item_id, similarity in item.candidates if similarity >= threshold]
        candidates += len(kept)
        if item.expected is not None:
            positives += 1
            found += item.expected in kept
    return ThresholdScore(
        threshold=threshold,
        candidates=candidates,
        found=found,
        recall=found / positives if positives else None,
        precision=found / candidates if candidates else None,
    )


def _latencies(outcomes: Sequence[CatalogOutcome | KnowledgeOutcome]) -> dict[str, float]:
    latencies = [outcome.latency_seconds for outcome in outcomes]
    return {
        "latency_median_seconds": statistics.median(latencies),
        "latency_max_seconds": max(latencies),
    }


def summarize_catalog(runs: Sequence[CatalogRun]) -> dict[str, dict[str, Any]]:
    """The metrics of each configuration: recall@K and MRR by query class and over all cases,
    the listing cases' precision and recall over the whole list, and the latency."""
    outcomes: dict[str, list[tuple[QueryClass, CatalogOutcome]]] = {}
    for run in runs:
        for configuration, outcome in run.configurations.items():
            outcomes.setdefault(configuration, []).append((run.query_class, outcome))
    metrics: dict[str, dict[str, Any]] = {}
    for configuration, pairs in outcomes.items():
        scores = [(query_class, outcome.score) for query_class, outcome in pairs]
        listing = [score for query_class, score in scores if query_class == "listing"]
        metrics[configuration] = {
            "cases": len(pairs),
            "recall_at_5": _by_class(scores, lambda score: score.recall_at_k),
            "mrr_at_10": _by_class(scores, lambda score: score.reciprocal_rank),
            "listing_precision": mean(score.list_precision for score in listing),
            "listing_recall": mean(score.list_recall for score in listing),
            **_latencies([outcome for _, outcome in pairs]),
        }
    return metrics


def _by_class(
    scores: Sequence[tuple[QueryClass, CatalogScore]],
    value: Callable[[CatalogScore], float | None],
) -> dict[str, float | None]:
    by_class = {
        query_class: mean(value(score) for c, score in scores if c == query_class)
        for query_class in QUERY_CLASSES
    }
    return by_class | {"all": mean(value(score) for _, score in scores)}


def summarize_knowledge(runs: Sequence[KnowledgeRun]) -> dict[str, dict[str, dict[str, Any]]]:
    """The metrics of each chunk setting and configuration: recall@K, MRR@K and the latency."""
    outcomes: dict[str, dict[str, list[KnowledgeOutcome]]] = {}
    for run in runs:
        for setting, configurations in run.settings.items():
            for configuration, outcome in configurations.items():
                outcomes.setdefault(setting, {}).setdefault(configuration, []).append(outcome)
    return {
        setting: {
            configuration: {
                "cases": len(results),
                "recall_at_5": mean(float(outcome.hit) for outcome in results),
                "mrr_at_5": mean(outcome.reciprocal_rank for outcome in results),
                **_latencies(results),
            }
            for configuration, results in configurations.items()
        }
        for setting, configurations in outcomes.items()
    }
