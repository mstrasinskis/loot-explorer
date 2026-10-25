"""The vectors eval: what the searches lose when the stored vectors shrink, to fewer dimensions or
fewer bits per value, measured on the seed against the vectors as the app stores them now.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.vectors.run --max-cost-usd 0.05

It embeds with EMBEDDING_MODEL, as the app does: the seed's items and their functions as
documents, the catalog queries of cases.json as queries, and its recognitions of the two photos
of the recognition eval as documents, as the duplicate check embeds a capture. Each format then
stores the items' and the functions' vectors as it would keep them, and the app's own searches
run over them: the catalog search of each query, the duplicate check of each recognition, and
the replacements of each seed item. A format keeps a vector's first dimensions, which the
model's Matryoshka training allows, as 32-bit floats, 16-bit floats, or 8-bit integers scaled to
the vector's largest value. A query and a recognition are never stored, so they are only cut to
the format's dimensions.

The report compares each format with the vectors as stored now, 1024 32-bit floats, and with the
labels of cases.json: the items that each query expects, the seed item that each recognition
shows, and the replacements planted for decluttering in seed/README.md. It goes to
results/<date>-<model>.md, and the vectors to a .npz file beside it, which git ignores, so that
`--from` measures them again without a request.
"""

import argparse
import asyncio
import datetime
import json
import math
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx
import numpy as np

from app.catalog.schemas import ItemInput
from app.config import Settings
from app.errors import ApiError
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, InputType, OpenRouterEmbeddings
from app.models import EMBEDDING_DIMENSION
from app.search.catalog import MAX_RESULTS, rank_catalog
from app.search.duplicates import DUPLICATE_THRESHOLD, find_candidates
from app.search.replacements import find_replacements
from app.search.template import render
from app.search.vectors import AccountVectors, ItemVectors
from app.seed import read_seed_items

EVAL_DIR = Path(__file__).resolve().parent
RECALL_AT = 5

Dtype = Literal["float32", "float16", "int8"]
DTYPE_BYTES: dict[Dtype, int] = {"float32": 4, "float16": 2, "int8": 1}


@dataclass(frozen=True)
class Format:
    """How the stored vectors would be kept: their first `dimensions`, as `dtype`."""

    dimensions: int
    dtype: Dtype

    @property
    def name(self) -> str:
        return f"{self.dimensions} {self.dtype}"

    @property
    def vector_bytes(self) -> int:
        return self.dimensions * DTYPE_BYTES[self.dtype]

    def cut(self, vector: np.ndarray) -> np.ndarray:
        """A query's or a recognition's vector, which is never stored: its first dimensions."""
        return np.asarray(vector[: self.dimensions], dtype=np.float32)

    def store(self, vector: np.ndarray) -> np.ndarray:
        """A vector as the format would store it, read back as 32-bit floats."""
        cut = self.cut(vector)
        if self.dtype == "float16":
            return cut.astype(np.float16).astype(np.float32)
        if self.dtype == "int8":
            # One scale per vector, which the cosine ignores, so it would not be stored
            largest = float(np.abs(cut).max())
            scale = 127 / largest if largest else 0.0
            return np.round(cut * scale).astype(np.int8).astype(np.float32)
        return cut


STORED = Format(EMBEDDING_DIMENSION, "float32")
FORMATS = [
    Format(dimensions, dtype)
    for dimensions in (EMBEDDING_DIMENSION, 512, 256)
    for dtype in ("float32", "float16", "int8")
]


@dataclass(frozen=True)
class Query:
    id: str
    query: str
    expected: frozenset[uuid.UUID]
    # Items that count as neither found nor missed, such as the navy blazer for blue clothing
    acceptable: frozenset[uuid.UUID]


@dataclass(frozen=True)
class Recognition:
    """An object that the recognition found on a photo of the recognition eval, as the duplicate
    check gets it, with the seed item it shows, if any."""

    label: str
    name: str
    category: str
    colors: list[str]
    notes: list[str]
    item: uuid.UUID | None
    # Why the match is unclear. Such a recognition stays out of the scores.
    uncertain: str | None


@dataclass(frozen=True)
class Cases:
    items: list[tuple[uuid.UUID, ItemInput]]
    queries: list[Query]
    recognitions: list[Recognition]
    # Each target and trap of the answer key, with the replacement that the search must find
    planted: list[tuple[uuid.UUID, uuid.UUID]]

    def texts(self) -> dict[str, list[str]]:
        """What each group embeds, in its order, as the app renders it."""
        return {
            "items": [render(item, [note.text for note in item.notes]) for _, item in self.items],
            "functions": [function.text for _, item in self.items for function in item.functions],
            "queries": [query.query for query in self.queries],
            "recognitions": [render(found, found.notes) for found in self.recognitions],
        }


INPUT_TYPES: dict[str, InputType] = {
    "items": "document",
    "functions": "document",
    "queries": "query",
    "recognitions": "document",
}


def load_cases(eval_dir: Path) -> Cases:
    cases = json.loads((eval_dir / "cases.json").read_text(encoding="utf-8"))

    def ids(values: Sequence[str]) -> frozenset[uuid.UUID]:
        return frozenset(uuid.UUID(value) for value in values)

    return Cases(
        items=read_seed_items(),
        queries=[
            Query(case["id"], case["query"], ids(case["expected"]), ids(case.get("acceptable", [])))
            for case in cases["queries"]
        ],
        recognitions=[
            Recognition(
                label=case["label"],
                name=case["name"],
                category=case["category"],
                colors=case["colors"],
                notes=case["notes"],
                item=None if case["item"] is None else uuid.UUID(case["item"]),
                uncertain=case.get("uncertain"),
            )
            for case in cases["duplicates"]
        ],
        planted=[
            (uuid.UUID(case["item"]), uuid.UUID(case["replacement"]))
            for case in cases["replacements"]
        ],
    )


async def embed_cases(
    settings: Settings, cases: Cases, max_cost_usd: float
) -> tuple[dict[str, np.ndarray] | None, float]:
    """The vectors of every group's texts, with the spend, or None when the spend reached the cap
    before the last request. Raises ApiError."""
    spent, vectors = 0.0, {}
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        embeddings = OpenRouterEmbeddings(client, settings)
        for group, texts in cases.texts().items():
            rows: list[list[float]] = []
            for start in range(0, len(texts), MAX_TEXTS_PER_REQUEST):
                if spent >= max_cost_usd:
                    return None, spent
                batch, usage = await embeddings.embed(
                    texts[start : start + MAX_TEXTS_PER_REQUEST], input_type=INPUT_TYPES[group]
                )
                spent += usage.cost_cents / 100 if usage else 0.0
                rows.extend(batch)
            # As the app stores them
            vectors[group] = np.asarray(rows, dtype=np.float32)
    return vectors, spent


def save_vectors(
    path: Path, model: str, spent_usd: float, cases: Cases, vectors: dict[str, np.ndarray]
) -> None:
    """The vectors with the texts they were made from, so that a later run can tell whether they
    still fit the cases."""
    texts = cases.texts()
    np.savez_compressed(
        path,
        model=np.array(model),
        spent_usd=np.array(spent_usd),
        **{f"{group}_texts": np.array(texts[group]) for group in texts},
        **{f"{group}_vectors": vectors[group] for group in texts},
    )


def load_vectors(path: Path, cases: Cases) -> tuple[str, float, dict[str, np.ndarray]]:
    """The model, the spend and the vectors that `save_vectors()` saved. Raises ValueError when
    the file holds other texts than the seed and cases.json give now."""
    with np.load(path) as saved:
        vectors = {}
        for group, texts in cases.texts().items():
            if saved[f"{group}_texts"].tolist() != texts:
                raise ValueError(
                    f"{path.name} holds other {group} than the seed and cases.json give now. "
                    "Run the eval again."
                )
            vectors[group] = saved[f"{group}_vectors"]
        return str(saved["model"]), float(saved["spent_usd"]), vectors


@dataclass(frozen=True)
class Searches:
    """What the app's searches find over one format's vectors."""

    # The catalog search of each query, best first
    catalog: list[list[uuid.UUID]]
    # The duplicate check of each recognition, best first
    duplicates: list[list[uuid.UUID]]
    # The replacements of each seed item, as the decluttering run finds them
    replacements: dict[uuid.UUID, list[uuid.UUID]]
    # Every match that found a replacement: the item, its function, the other item, its function
    matches: set[tuple[uuid.UUID, str, uuid.UUID, str]]
    # The cosine similarities of each query to each item, of each recognition to each item, and of
    # each pair of two items' functions
    query_similarities: np.ndarray
    recognition_similarities: np.ndarray
    function_similarities: np.ndarray


def stored_account(cases: Cases, vectors: dict[str, np.ndarray], fmt: Format) -> AccountVectors:
    """The seed account's vectors as the format would store them, opened as the searches open
    them."""
    functions = iter(vectors["functions"])
    items = []
    for (item_id, item), embedding in zip(cases.items, vectors["items"], strict=True):
        stored = ItemVectors(embedding=fmt.store(embedding))
        for function in item.functions:
            stored.functions[function.text] = fmt.store(next(functions))
        items.append((item_id, item.name, stored))
    return AccountVectors.of(items)


def _unit(rows: Sequence[np.ndarray]) -> np.ndarray:
    matrix = np.asarray(rows, dtype=np.float64)
    return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def search(
    cases: Cases, vectors: dict[str, np.ndarray], fmt: Format, function_threshold: float
) -> Searches:
    """The app's searches over the vectors as `fmt` would store them."""
    account = stored_account(cases, vectors, fmt)
    queries = [fmt.cut(vector) for vector in vectors["queries"]]
    recognitions = [fmt.cut(vector) for vector in vectors["recognitions"]]
    replacements, matches = {}, set()
    for item_id, item in cases.items:
        found = find_replacements(
            account,
            item_id,
            [function.text for function in item.functions],
            threshold=function_threshold,
        )
        replacements[item_id] = [replacement.item_id for replacement in found.items]
        matches |= {
            (item_id, match.function, replacement.item_id, match.replacement_function)
            for replacement in found.items
            for match in replacement.matches
        }
    owners = np.array([str(item_id) for item_id in account.function_item_ids])
    pairs = np.triu(owners[:, None] != owners[None, :], k=1)
    return Searches(
        catalog=[rank_catalog(account, vector) for vector in queries],
        duplicates=[
            [
                item_id
                for item_id, _ in find_candidates(account, vector.tolist(), DUPLICATE_THRESHOLD)
            ]
            for vector in recognitions
        ],
        replacements=replacements,
        matches=matches,
        query_similarities=_unit(queries) @ account.embeddings.T,
        recognition_similarities=_unit(recognitions) @ account.embeddings.T,
        function_similarities=(account.functions @ account.functions.T)[pairs],
    )


def reaches(similarities: np.ndarray, threshold: float) -> np.ndarray:
    """Whether each similarity reaches `threshold`, compared as the searches compare it."""
    return 1 - np.clip(similarities, -1, 1) <= 1 - threshold


def equivalent_threshold(
    stored: np.ndarray, similarities: np.ndarray, threshold: float
) -> tuple[float, int]:
    """The threshold over `similarities` nearest to `threshold` whose decisions differ least from
    those of `threshold` over `stored`, the same pairs' similarities as the vectors are stored
    now, and the number of pairs whose decision still differs. It is `threshold` itself when the
    format's similarities need no other."""
    positive = reaches(stored, threshold)
    order = np.argsort(-similarities, kind="stable")
    ranked = similarities[order]
    # Accepting the k most similar pairs differs from the stored decisions on the positives left
    # out and on the negatives let in.
    hits = np.concatenate([[0], np.cumsum(positive[order])])
    accepted = np.arange(len(ranked) + 1)
    differ = (positive.sum() - hits) + (accepted - hits)
    # The thresholds that accept the k most similar pairs lie above the first pair left out and
    # up to the last pair in; the nearest of them to the stored threshold
    highest = np.concatenate([[1.0], ranked])
    lowest = np.nextafter(np.concatenate([ranked, [-1.0]]), 1)
    thresholds = np.clip(threshold, lowest, np.maximum(lowest, highest))
    tied = np.flatnonzero(differ == differ.min())
    best = int(tied[np.argmin(np.abs(thresholds[tied] - threshold))])
    return float(thresholds[best]), int(differ[best])


@dataclass(frozen=True)
class Scores:
    fmt: Format
    # The catalog search
    same_first: int
    top_overlap: float
    same_top: int
    recall_at_5: float
    mrr: float
    # The duplicate check
    duplicate_recall: float
    duplicate_precision: float
    same_candidates: int
    duplicate_threshold: tuple[float, int]
    # The replacements
    same_replacements: int
    matches_gained: int
    matches_lost: int
    planted_found: int
    function_threshold: tuple[float, int]
    # How far the cosine similarities moved from the stored ones, mean and largest
    item_drift: tuple[float, float]
    function_drift: tuple[float, float]


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else math.nan


def _drift(stored: np.ndarray, similarities: np.ndarray) -> tuple[float, float]:
    moved = np.abs(similarities - stored)
    return (float(moved.mean()), float(moved.max())) if moved.size else (math.nan, math.nan)


def score(
    cases: Cases, stored: Searches, found: Searches, fmt: Format, function_threshold: float
) -> Scores:
    recall, reciprocal = [], []
    for query, results in zip(cases.queries, found.catalog, strict=True):
        recall.append(len(query.expected & set(results[:RECALL_AT])) / len(query.expected))
        rank = next((n for n, item_id in enumerate(results, 1) if item_id in query.expected), None)
        reciprocal.append(1 / rank if rank else 0.0)
    scored = [
        (recognition, candidates)
        for recognition, candidates in zip(cases.recognitions, found.duplicates, strict=True)
        if recognition.uncertain is None
    ]
    shown = [
        (recognition, candidates)
        for recognition, candidates in scored
        if recognition.item is not None
    ]
    reported = [item_id for _, candidates in scored for item_id in candidates]
    correct = sum(recognition.item in candidates for recognition, candidates in scored)
    return Scores(
        fmt=fmt,
        same_first=sum(a[:1] == b[:1] for a, b in zip(stored.catalog, found.catalog, strict=True)),
        top_overlap=_mean(
            [
                len(set(a) & set(b)) / MAX_RESULTS
                for a, b in zip(stored.catalog, found.catalog, strict=True)
            ]
        ),
        same_top=sum(a == b for a, b in zip(stored.catalog, found.catalog, strict=True)),
        recall_at_5=_mean(recall),
        mrr=_mean(reciprocal),
        duplicate_recall=_mean([float(r.item in candidates) for r, candidates in shown]),
        duplicate_precision=correct / len(reported) if reported else math.nan,
        same_candidates=sum(
            set(a) == set(b) for a, b in zip(stored.duplicates, found.duplicates, strict=True)
        ),
        duplicate_threshold=equivalent_threshold(
            stored.recognition_similarities.ravel(),
            found.recognition_similarities.ravel(),
            DUPLICATE_THRESHOLD,
        ),
        same_replacements=sum(
            set(stored.replacements[item_id]) == set(found.replacements[item_id])
            for item_id in stored.replacements
        ),
        matches_gained=len(found.matches - stored.matches),
        matches_lost=len(stored.matches - found.matches),
        planted_found=sum(
            replacement in found.replacements[item_id] for item_id, replacement in cases.planted
        ),
        function_threshold=equivalent_threshold(
            stored.function_similarities, found.function_similarities, function_threshold
        ),
        item_drift=_drift(
            np.concatenate(
                [stored.query_similarities.ravel(), stored.recognition_similarities.ravel()]
            ),
            np.concatenate(
                [found.query_similarities.ravel(), found.recognition_similarities.ravel()]
            ),
        ),
        function_drift=_drift(stored.function_similarities, found.function_similarities),
    )


def differences(cases: Cases, stored: Searches, found: Searches) -> list[str]:
    """Where a format's searches differ from the stored format's, named for a reader: the
    queries whose first result changed, the recognitions whose candidates changed, and the
    planted replacements that one of them finds and the other does not."""
    names = {item_id: item.name for item_id, item in cases.items}

    def named(item_ids: Sequence[uuid.UUID]) -> str:
        return ", ".join(names[item_id] for item_id in item_ids) or "nothing"

    lines = [
        f"query `{query.id}`: first {named(a[:1])}, was {named(b[:1])}"
        for query, a, b in zip(cases.queries, found.catalog, stored.catalog, strict=True)
        if a[:1] != b[:1]
    ]
    lines += [
        f"recognition {recognition.label}: {named(a)}, was {named(b)}"
        for recognition, a, b in zip(
            cases.recognitions, found.duplicates, stored.duplicates, strict=True
        )
        if set(a) != set(b)
    ]
    for item_id, replacement in cases.planted:
        now = replacement in found.replacements[item_id]
        if now != (replacement in stored.replacements[item_id]):
            change = "finds" if now else "misses"
            lines.append(f"replacements: {change} {names[replacement]} for {names[item_id]}")
    return lines


def _percent(value: float) -> str:
    return "n/a" if math.isnan(value) else f"{value:.0%}"


def _megabytes(size: float) -> str:
    return f"{size / 1_000_000:.2f} MB"


def render_report(
    cases: Cases,
    vectors: dict[str, np.ndarray],
    model: str,
    spent_usd: float,
    function_threshold: float,
    source: str | None,
) -> str:
    """The report of every format against the stored one."""
    stored = search(cases, vectors, STORED, function_threshold)
    results = {fmt: search(cases, vectors, fmt, function_threshold) for fmt in FORMATS}
    scores = [score(cases, stored, results[fmt], fmt, function_threshold) for fmt in FORMATS]
    functions = len(vectors["functions"]) / len(cases.items)
    labelled = sum(r.item is not None and r.uncertain is None for r in cases.recognitions)
    queries, recognitions = len(cases.queries), len(cases.recognitions)
    lines = [
        f"# Vectors eval, {datetime.date.today().isoformat()}",
        "",
        f"- **Model:** {model}, {EMBEDDING_DIMENSION} dimensions as stored now",
        f"- **Embedded:** {len(cases.items)} seed items with {len(vectors['functions'])} "
        f"functions, {queries} queries and {recognitions} recognitions, "
        f"${spent_usd:.5f}" + (f", measured again from `{source}`" if source else ""),
        f"- **Thresholds:** the duplicate check {DUPLICATE_THRESHOLD}, the functions "
        f"{function_threshold}",
        "- **Formats:** a vector's first dimensions, as 32-bit floats, 16-bit floats or 8-bit "
        "integers scaled to the vector's largest value. The stored side alone takes the format: "
        "a query or a recognition is only cut to its dimensions.",
        "",
        "## Size and drift",
        "",
        f"The size of 1000 items with {functions:.1f} functions each, as the seed has, without "
        "the header and the seal. The catalog search, the duplicate check and Before you buy read "
        "the items' embeddings; the decluttering run reads the functions too. The drift is how "
        "far the cosine similarities moved from the stored ones, mean and largest.",
        "",
        "| Format | Vector | Embeddings | With functions | Item drift | Function drift |",
        "|---|---|---|---|---|---|",
    ]
    for row in scores:
        size = row.fmt.vector_bytes
        lines.append(
            f"| {row.fmt.name} | {size} B | {_megabytes(1000 * size)} "
            f"| {_megabytes(1000 * (1 + functions) * size)} "
            f"| {row.item_drift[0]:.4f} / {row.item_drift[1]:.4f} "
            f"| {row.function_drift[0]:.4f} / {row.function_drift[1]:.4f} |"
        )
    lines += [
        "",
        "## Catalog search",
        "",
        f"{queries} queries. The first result, the overlap of the top {MAX_RESULTS} and the same "
        f"top {MAX_RESULTS} in order compare with the stored format; recall@{RECALL_AT} and MRR "
        "with the expected items.",
        "",
        f"| Format | Same first | Top-{MAX_RESULTS} overlap | Same top {MAX_RESULTS} "
        f"| Recall@{RECALL_AT} | MRR |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {row.fmt.name} | {row.same_first} of {queries} | {_percent(row.top_overlap)} "
        f"| {row.same_top} of {queries} | {_percent(row.recall_at_5)} | {row.mrr:.3f} |"
        for row in scores
    ]
    lines += [
        "",
        "## Duplicate check",
        "",
        f"{recognitions} recognitions, {labelled} of them of a seed item. Recall and precision at "
        f"{DUPLICATE_THRESHOLD} against the labels; the candidates against the stored format's. "
        "The equivalent threshold is the nearest to the stored one whose decisions over every "
        "recognition and item differ least from the stored format's, with the pairs that still "
        "differ.",
        "",
        "| Format | Recall | Precision | Same candidates | Equivalent threshold | Pairs off |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {row.fmt.name} | {_percent(row.duplicate_recall)} "
        f"| {_percent(row.duplicate_precision)} | {row.same_candidates} of {recognitions} "
        f"| {row.duplicate_threshold[0]:.3f} | {row.duplicate_threshold[1]} |"
        for row in scores
    ]
    lines += [
        "",
        "## Replacements",
        "",
        f"The replacements of each of the {len(cases.items)} seed items at {function_threshold}, "
        "as the decluttering run finds them, against the stored format's, the matches of "
        f"functions that found them, and the {len(cases.planted)} replacements planted in the "
        "answer key. The equivalent threshold is over every pair of two items' functions.",
        "",
        "| Format | Same replacements | Matches gained / lost | Planted found "
        "| Equivalent threshold | Pairs off |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {row.fmt.name} | {row.same_replacements} of {len(cases.items)} "
        f"| {row.matches_gained} / {row.matches_lost} "
        f"| {row.planted_found} of {len(cases.planted)} "
        f"| {row.function_threshold[0]:.3f} | {row.function_threshold[1]} |"
        for row in scores
    ]
    lines += ["", "## Differences from the stored format", ""]
    for fmt in FORMATS:
        if fmt == STORED:
            continue
        found = differences(cases, stored, results[fmt])
        lines.append(f"- **{fmt.name}:**" + ("" if found else " none"))
        lines += [f"  - {line}" for line in found]
    return "\n".join(lines) + "\n"


def results_path(eval_dir: Path, model: str) -> Path:
    """A new report's path, because results are never overwritten. Its vectors go beside it."""
    name = f"{datetime.date.today().isoformat()}-{model.replace('/', '-').replace(':', '-')}"
    path, number = eval_dir / "results" / f"{name}.md", 1
    while path.exists() or path.with_suffix(".npz").exists():
        number += 1
        path = eval_dir / "results" / f"{name}-{number}.md"
    return path


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.vectors.run",
        description="Embed the seed and the cases, and measure the searches over smaller formats "
        "of the stored vectors. This spends OpenRouter credits, unless --from names saved vectors.",
    )
    parser.add_argument(
        "--max-cost-usd", type=float, help="make no further request once the spend reaches this"
    )
    parser.add_argument(
        "--from",
        dest="saved",
        type=Path,
        help="measure the vectors of an earlier run, its .npz file, without a request",
    )
    args = parser.parse_args(argv)
    if args.saved is None and args.max_cost_usd is None:
        parser.error("--max-cost-usd is required, unless --from names saved vectors")
    if args.max_cost_usd is not None and not (
        math.isfinite(args.max_cost_usd) and args.max_cost_usd > 0
    ):
        parser.error("--max-cost-usd must be positive")
    return args


def main(
    argv: list[str] | None = None, *, settings: Settings | None = None, eval_dir: Path = EVAL_DIR
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    cases = load_cases(eval_dir)
    if args.saved is not None:
        try:
            model, spent, vectors = load_vectors(args.saved, cases)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 1
        path = results_path(eval_dir, model)
    else:
        if not settings.openrouter_api_key:
            print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
            return 1
        model = settings.embedding_model
        try:
            embedded, spent = asyncio.run(embed_cases(settings, cases, args.max_cost_usd))
        except ApiError as error:
            print(f"A request failed: {error.code} ({error.message})", file=sys.stderr)
            return 1
        if embedded is None:
            print(
                f"The cost cap stopped the eval at ${spent:.5f}, before every text was embedded.",
                file=sys.stderr,
            )
            return 1
        vectors = embedded
        path = results_path(eval_dir, model)
        path.parent.mkdir(exist_ok=True)
        save_vectors(path.with_suffix(".npz"), model, spent, cases, vectors)
    source = None if args.saved is None else args.saved.name
    report = render_report(cases, vectors, model, spent, settings.function_match_threshold, source)
    path.parent.mkdir(exist_ok=True)
    path.write_text(report, encoding="utf-8")
    print(f"${spent:.5f} spent. Written to {path.relative_to(eval_dir)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
