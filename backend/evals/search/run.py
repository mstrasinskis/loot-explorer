"""The search eval: the catalog search, the knowledge base and the duplicate check, on the seed
catalog in a throwaway database.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/, with
Docker running, after the capture round:

    uv run python -m evals.search.run --max-cost-usd 0.05

The run starts a Postgres container from the image in compose.yaml and migrates it. It loads the
seed into a new account, searches each catalog query in each configuration, ingests the library at
each chunk setting and searches it, and checks the captured items for duplicates. It writes
metrics.json and summary.md to results/<date>-<hash>/, where the hash is that of the
configuration. Once the spend reaches the cap, the run makes no further calls and writes what it
has.
"""

import argparse
import asyncio
import hashlib
import json
import math
import sys
import tempfile
import time
import uuid
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app import seed
from app.accounts.service import find_account
from app.config import Settings
from app.db import create_engine
from app.errors import ApiError
from app.knowledge import store as knowledge_store
from app.knowledge.chunking import LIBRARY_DIR, Chunk, ChunkSetting, LibraryError, chunk_library
from app.knowledge.ingest import IngestCounts, ingest
from app.knowledge.search import search_by_vector, to_result
from app.llm.embeddings import MAX_TEXTS_PER_REQUEST, InputType, OpenRouterEmbeddings
from app.models import Item, ItemEmbedding, KnowledgeChunk
from app.schemas import Usage
from app.search import catalog as catalog_search
from app.search.duplicates import MAX_CANDIDATES, find_candidates
from app.search.query import SYSTEM_PROMPT, CatalogQuery, QueryAnalyzer
from app.search.template import TEMPLATE_VERSION, render
from evals.recognition.run import results_folder
from evals.search.capture import EVAL_DIR, Capture, CapturedItem, load_captures
from evals.search.database import migrate, throwaway_database
from evals.search.ground_truth import (
    QUERY_CLASSES,
    CatalogCase,
    DuplicatePair,
    KnowledgeCase,
    load_catalog_cases,
    load_duplicate_pairs,
    load_knowledge_cases,
)
from evals.search.scoring import (
    MRR_DEPTH,
    CatalogOutcome,
    CatalogRun,
    DuplicateItem,
    K,
    KnowledgeOutcome,
    KnowledgeRun,
    Section,
    score_catalog,
    score_knowledge,
    score_threshold,
    summarize_catalog,
    summarize_knowledge,
)

# The two settings that the eval compares. The second is CHUNK_SETTING for now.
CHUNK_SETTINGS = (ChunkSetting(size=500, overlap=50), ChunkSetting(size=1500, overlap=150))
# From 0.50 to 0.95. The candidates are found once, at the lowest.
THRESHOLDS = tuple(round(0.5 + 0.05 * step, 2) for step in range(10))

CONFIGURATION_LABELS = {
    "full_text": "Full text",
    "vector": "Vector",
    "fused": "Both, fused",
    "hybrid": "Hybrid",
}

CostKind = Literal[
    "seed", "catalog_query", "query_analysis", "knowledge_question", "library", "captured_items"
]
COST_KINDS: dict[CostKind, str] = {
    "seed": "Seed item embeddings",
    "catalog_query": "Catalog query embeddings",
    "query_analysis": "Query analysis",
    "knowledge_question": "Question embeddings",
    "library": "Library embeddings",
    "captured_items": "Captured item embeddings",
}


class CostCapReached(Exception):
    """The spend has reached --max-cost-usd, so the run makes no further calls."""


@dataclass
class Spend:
    requests: int = 0
    tokens: int = 0
    cost_usd: float = 0.0


class Meter:
    """What a run has spent, by kind of call, and its cap."""

    def __init__(self, max_cost_usd: float) -> None:
        self.max_cost_usd = max_cost_usd
        self.spend = {kind: Spend() for kind in COST_KINDS}

    @property
    def spent_usd(self) -> float:
        return sum(spend.cost_usd for spend in self.spend.values())

    def check(self) -> None:
        """Raise CostCapReached once the spend has reached the cap."""
        if self.spent_usd >= self.max_cost_usd:
            raise CostCapReached

    def add(self, kind: CostKind, usage: Usage | None) -> None:
        """Count a request, and what it billed. A request without usage counts as free."""
        spend = self.spend[kind]
        spend.requests += 1
        if usage is not None:
            spend.tokens += usage.total_tokens
            spend.cost_usd += usage.cost_cents / 100


class MeteredEmbeddings(OpenRouterEmbeddings):
    """The embeddings, checking the cap before each request and metering what it billed."""

    def __init__(
        self, http_client: httpx.AsyncClient, settings: Settings, meter: Meter, kind: CostKind
    ) -> None:
        super().__init__(http_client, settings)
        self._meter = meter
        self._kind = kind

    async def embed(
        self, texts: Sequence[str], *, input_type: InputType
    ) -> tuple[list[list[float]], Usage | None]:
        self._meter.check()
        try:
            vectors, usage = await super().embed(texts, input_type=input_type)
        except ApiError as error:
            self._meter.add(self._kind, error.usage)
            raise
        self._meter.add(self._kind, usage)
        return vectors, usage


class MeteredAnalyzer(QueryAnalyzer):
    """The query analysis, checking the cap before each call and metering what it billed."""

    def __init__(self, http_client: httpx.AsyncClient, settings: Settings, meter: Meter) -> None:
        super().__init__(http_client, settings)
        self._meter = meter

    async def analyze(self, query: str) -> tuple[CatalogQuery | None, Usage | None]:
        self._meter.check()
        try:
            parsed, usage = await super().analyze(query)
        except ApiError as error:
            self._meter.add("query_analysis", error.usage)
            raise
        self._meter.add("query_analysis", usage)
        return parsed, usage


@dataclass(frozen=True)
class _Call[T]:
    """A model call that the searches go on without: its result, or the code of its error."""

    result: T | None
    error: str | None
    seconds: float


async def _call[T](call: Awaitable[tuple[T, Usage | None]]) -> _Call[T]:
    started = time.perf_counter()
    try:
        result, _ = await call
    except ApiError as error:
        return _Call(None, error.code, time.perf_counter() - started)
    return _Call(result, None, time.perf_counter() - started)


@dataclass(frozen=True)
class Inputs:
    """What a run reads before it starts the database."""

    catalog: list[CatalogCase]
    knowledge: list[KnowledgeCase]
    pairs: list[DuplicatePair]
    captures: dict[str, Capture]
    # The library's chunks at each setting, by the setting's version
    chunks: dict[str, list[Chunk]]


def load_inputs(eval_dir: Path, library_dir: Path) -> Inputs:
    """Read the cases, the captures and the library, and check that they fit together.

    Raises OSError, ValueError or LibraryError.
    """
    cases_dir = eval_dir / "cases"
    catalog = load_catalog_cases(cases_dir / "catalog.json")
    knowledge = load_knowledge_cases(cases_dir / "knowledge.json")
    pairs = load_duplicate_pairs(cases_dir / "duplicates.json")
    captures = load_captures(eval_dir / "captures")
    uncaptured = sorted({pair.photo for pair in pairs} - captures.keys())
    if uncaptured:
        raise ValueError(
            f"No capture of {', '.join(uncaptured)}. "
            "`uv run python -m evals.search.capture` makes them."
        )
    chunks = {setting.version: chunk_library(library_dir, setting) for setting in CHUNK_SETTINGS}
    # Every setting splits the library into the same sections.
    sections = {
        (chunk.document_path, chunk.section_path) for chunk in chunks[CHUNK_SETTINGS[0].version]
    }
    for case in knowledge:
        unknown = sorted(case.expected - sections)
        if unknown:
            document, section = unknown[0]
            raise ValueError(
                f"knowledge.json: {case.id} expects {section or 'the introduction'} of "
                f"{document}, which the library lacks."
            )
    return Inputs(catalog, knowledge, pairs, captures, chunks)


async def load_catalog(session: AsyncSession, embeddings: OpenRouterEmbeddings) -> uuid.UUID | None:
    """Load the seed into a new account and embed it. Returns the account's ID, or None when an
    item has no embedding, because the request failed."""
    # The photos are saved too, but the eval never reads them.
    with tempfile.TemporaryDirectory() as photo_dir:
        token = await seed.load_seed(session, Path(photo_dir), embeddings)
    account = await find_account(session, token)
    if account is None:
        raise RuntimeError("The seed's account is missing.")
    missing = await session.scalar(
        select(func.count())
        .select_from(Item)
        .outerjoin(ItemEmbedding)
        .where(Item.account_id == account.id, ItemEmbedding.item_id.is_(None))
    )
    return None if missing else account.id


async def run_catalog(
    session: AsyncSession,
    account_id: uuid.UUID,
    cases: Sequence[CatalogCase],
    analyzer: QueryAnalyzer,
    embeddings: OpenRouterEmbeddings,
    runs: list[CatalogRun],
    report: Callable[[str], None],
) -> None:
    """Search each catalog query in each configuration, and add a run for each to `runs`.

    The analysis and the query's embedding run at once, as in POST /api/search, and a failed
    call leaves the searches without it. Full text, vector and fused search the query as typed.
    Only the hybrid search applies the analysis, so only it has the name channel.
    """
    for number, case in enumerate(cases, start=1):
        started = time.perf_counter()
        analysis, embedding = await asyncio.gather(
            _call(analyzer.analyze(case.query)),
            _call(embeddings.embed([case.query], input_type="query")),
        )
        both_seconds = time.perf_counter() - started
        vector = embedding.result[0] if embedding.result else None
        as_typed = CatalogQuery.text_only(case.query)
        # The query, its embedding, whether the full-text channel runs, and how long the calls
        # that the configuration waits for took
        searches = {
            "full_text": (as_typed, None, True, 0.0),
            "vector": (as_typed, vector, False, embedding.seconds),
            "fused": (as_typed, vector, True, embedding.seconds),
            "hybrid": (analysis.result or as_typed, vector, True, both_seconds),
        }
        outcomes: dict[str, CatalogOutcome] = {}
        applied = as_typed
        for configuration, (query, query_vector, full_text, waited) in searches.items():
            search_started = time.perf_counter()
            result = await catalog_search.search_catalog(
                session, account_id, query, query_vector, full_text=full_text
            )
            latency = waited + time.perf_counter() - search_started
            returned = [str(item_id) for item_id in result.item_ids]
            outcomes[configuration] = CatalogOutcome(
                returned, score_catalog(case, returned), round(latency, 3)
            )
            if configuration == "hybrid":
                applied = result.query
        runs.append(
            CatalogRun(
                case=case.id,
                query_class=case.query_class,
                analysis_error=analysis.error,
                embedding_error=embedding.error,
                applied_query=applied.model_dump(mode="json"),
                configurations=outcomes,
            )
        )
        failures = [
            f"{call} failed: {code}"
            for call, code in (("analysis", analysis.error), ("embedding", embedding.error))
            if code is not None
        ]
        seconds = time.perf_counter() - started
        report(", ".join([f"[{number}/{len(cases)}] {case.id}: {seconds:.1f} s", *failures]))


async def _full_text(engine: AsyncEngine, question: str) -> list[Section]:
    """The store's full-text channel alone: the K chunks that hold every word of `question`,
    ranked by ts_rank_cd as in its hybrid search."""
    tsquery = func.plainto_tsquery(knowledge_store.hybrid_search_config().tsv_lang, question)
    async with engine.connect() as connection:
        rows = await connection.execute(
            select(KnowledgeChunk.document_path, KnowledgeChunk.section_path)
            .where(KnowledgeChunk.content_tsv.bool_op("@@")(tsquery))
            .order_by(
                func.ts_rank_cd(KnowledgeChunk.content_tsv, tsquery).desc(), KnowledgeChunk.id
            )
            .limit(K)
        )
        return [(row.document_path, row.section_path) for row in rows]


def _knowledge_outcome(
    returned: list[Section], expected: frozenset[Section], latency: float
) -> KnowledgeOutcome:
    hit, reciprocal_rank = score_knowledge(returned, expected)
    return KnowledgeOutcome(returned, hit, reciprocal_rank, round(latency, 3))


async def run_knowledge(
    engine: AsyncEngine,
    cases: Sequence[KnowledgeCase],
    chunks: dict[str, list[Chunk]],
    question_embeddings: OpenRouterEmbeddings,
    library_embeddings: OpenRouterEmbeddings,
    runs: list[KnowledgeRun],
    report: Callable[[str], None],
) -> None:
    """Embed each question once, then ingest the library at each chunk setting and search it in
    each configuration. It adds a run for each question to `runs`, and to each run the outcomes
    of each setting that it finishes.

    A question whose embedding failed gets no vector or hybrid results, because
    search_knowledge() would fail. A failed ingestion raises its ApiError.
    """
    started = time.perf_counter()
    questions: list[tuple[KnowledgeCase, KnowledgeRun, list[float] | None]] = []
    for case in cases:
        call = await _call(question_embeddings.embed([case.question], input_type="query"))
        run = KnowledgeRun(case.id, call.error, round(call.seconds, 3), {})
        runs.append(run)
        questions.append((case, run, call.result[0] if call.result else None))
    failed = sum(run.embedding_error is not None for _, run, _ in questions)
    report(
        f"Embedded {len(cases)} questions, {failed} failed, {time.perf_counter() - started:.1f} s"
    )

    for version, setting_chunks in chunks.items():
        started = time.perf_counter()
        counts = IngestCounts()
        # It also deletes the chunks of the other setting.
        await ingest(engine, library_embeddings, setting_chunks, counts)
        store = await knowledge_store.open_store(engine, library_embeddings)
        for case, run, vector in questions:
            search_started = time.perf_counter()
            full_text = await _full_text(engine, case.question)
            full_text_seconds = time.perf_counter() - search_started
            dense: list[Section] = []
            hybrid: list[Section] = []
            dense_seconds = hybrid_seconds = 0.0
            if vector is not None:
                search_started = time.perf_counter()
                documents = await store.asimilarity_search_by_vector(
                    vector, k=K, hybrid_search_config=None
                )
                dense_seconds = time.perf_counter() - search_started
                dense = [(r.document_path, r.section_path) for r in map(to_result, documents)]
                search_started = time.perf_counter()
                results = await search_by_vector(store, case.question, vector, K)
                hybrid_seconds = time.perf_counter() - search_started
                hybrid = [(r.document_path, r.section_path) for r in results]
            run.settings[version] = {
                "full_text": _knowledge_outcome(full_text, case.expected, full_text_seconds),
                "vector": _knowledge_outcome(
                    dense, case.expected, run.embedding_seconds + dense_seconds
                ),
                "hybrid": _knowledge_outcome(
                    hybrid, case.expected, run.embedding_seconds + hybrid_seconds
                ),
            }
        report(
            f"{version}: {len(setting_chunks)} chunks, {counts.added} embedded, "
            f"{len(questions)} questions searched, {time.perf_counter() - started:.1f} s"
        )


@dataclass(frozen=True)
class DuplicatesRun:
    items: list[DuplicateItem]
    # The captured items that are left out: those that match no golden label, and those of an
    # uncertain pair
    unmatched: int
    uncertain: int
    # The certain pairs whose label no captured item matches, as {photo, label}
    labels_without_capture: list[dict[str, str]]
    embedding_seconds: float
    database_seconds: float


async def run_duplicates(
    session: AsyncSession,
    account_id: uuid.UUID,
    captures: dict[str, Capture],
    pairs: Sequence[DuplicatePair],
    embeddings: OpenRouterEmbeddings,
    report: Callable[[str], None],
) -> DuplicatesRun:
    """Embed the captured items as the duplicate check does, and find each one's candidates at
    the lowest threshold.

    An item that matches no golden label, or the label of an uncertain pair, is left out, because
    nothing says which seed item it shows. A failed request raises its ApiError.
    """
    pair_of = {(pair.photo, pair.label): pair for pair in pairs}
    scored: list[tuple[str, str, CapturedItem, str | None]] = []
    unmatched = uncertain = 0
    for photo, capture in captures.items():
        for item in capture.items:
            if item.label is None:
                unmatched += 1
                continue
            pair = pair_of.get((photo, item.label))
            if pair is not None and pair.uncertain is not None:
                uncertain += 1
                continue
            scored.append((photo, item.label, item, pair.item_id if pair else None))
    captured = {
        (photo, item.label) for photo, capture in captures.items() for item in capture.items
    }
    labels_without_capture = [
        {"photo": pair.photo, "label": pair.label}
        for pair in pairs
        if pair.uncertain is None and (pair.photo, pair.label) not in captured
    ]

    started = time.perf_counter()
    vectors: list[list[float]] = []
    for start in range(0, len(scored), MAX_TEXTS_PER_REQUEST):
        batch = scored[start : start + MAX_TEXTS_PER_REQUEST]
        batch_vectors, _ = await embeddings.embed(
            [render(item) for _, _, item, _ in batch], input_type="document"
        )
        vectors.extend(batch_vectors)
    embedding_seconds = time.perf_counter() - started
    started = time.perf_counter()
    items: list[DuplicateItem] = []
    for (photo, label, _, expected), vector in zip(scored, vectors, strict=True):
        found = await find_candidates(session, account_id, vector, THRESHOLDS[0])
        candidates = [(str(item_id), similarity) for item_id, similarity in found]
        items.append(DuplicateItem(photo, label, expected, candidates))
    database_seconds = time.perf_counter() - started
    report(
        f"Checked {len(items)} captured items for duplicates, "
        f"{embedding_seconds + database_seconds:.1f} s"
    )
    return DuplicatesRun(
        items=items,
        unmatched=unmatched,
        uncertain=uncertain,
        labels_without_capture=labels_without_capture,
        embedding_seconds=round(embedding_seconds, 3),
        database_seconds=round(database_seconds, 3),
    )


@dataclass
class Results:
    catalog: list[CatalogRun] = field(default_factory=list)
    knowledge: list[KnowledgeRun] = field(default_factory=list)
    duplicates: DuplicatesRun | None = None
    # Why the run stopped early: "cost_cap", or the code of a request that a phase needed
    stopped: str | None = None


async def run_phases(
    session: AsyncSession,
    engine: AsyncEngine,
    http_client: httpx.AsyncClient,
    settings: Settings,
    inputs: Inputs,
    meter: Meter,
    report: Callable[[str], None],
) -> Results | None:
    """Load the seed, then run the catalog, knowledge-base and duplicate phases on `session` and
    `engine`, which must be migrated.

    Returns None when a seed item has no embedding. The cost cap, or a failed request that a
    phase needs, stops the run, and the results hold what it did before.
    """

    def embeddings(kind: CostKind) -> MeteredEmbeddings:
        return MeteredEmbeddings(http_client, settings, meter, kind)

    account_id = await load_catalog(session, embeddings("seed"))
    if account_id is None:
        return None
    report("Loaded the seed and embedded its items")
    results = Results()
    try:
        await run_catalog(
            session,
            account_id,
            inputs.catalog,
            MeteredAnalyzer(http_client, settings, meter),
            embeddings("catalog_query"),
            results.catalog,
            report,
        )
        await run_knowledge(
            engine,
            inputs.knowledge,
            inputs.chunks,
            embeddings("knowledge_question"),
            embeddings("library"),
            results.knowledge,
            report,
        )
        results.duplicates = await run_duplicates(
            session,
            account_id,
            inputs.captures,
            inputs.pairs,
            embeddings("captured_items"),
            report,
        )
    except CostCapReached:
        results.stopped = "cost_cap"
        report("The cost cap stopped the run.")
    except ApiError as error:
        results.stopped = error.code
        report(f"A request failed, so the run stopped: {error.code} ({error.message})")
    return results


async def run_eval(
    settings: Settings, inputs: Inputs, meter: Meter, report: Callable[[str], None]
) -> Results | None:
    """Migrate the database of `settings`, and run the phases on it."""
    engine = create_engine(settings)
    try:
        await migrate(engine)
        async with (
            httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as http_client,
            # As the app's sessions, because the service functions read objects after a commit.
            AsyncSession(engine, expire_on_commit=False) as session,
        ):
            return await run_phases(session, engine, http_client, settings, inputs, meter, report)
    finally:
        await engine.dispose()


def _inputs_hash(paths: Sequence[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        content = path.read_bytes()
        digest.update(f"{path.parent.name}/{path.name}\n{len(content)}\n".encode())
        digest.update(content)
    return digest.hexdigest()


def describe_configuration(settings: Settings, eval_dir: Path, library_dir: Path) -> dict[str, Any]:
    """What decides a run's results, so that runs of different configurations never share a
    results folder."""
    analysis = SYSTEM_PROMPT + json.dumps(CatalogQuery.model_json_schema(), sort_keys=True)
    inputs = [
        *sorted((eval_dir / "cases").glob("*.json")),
        *sorted((eval_dir / "captures").glob("*.json")),
        seed.SEED_DIR / "items.json",
        *sorted(library_dir.glob("*.md")),
    ]
    return {
        "chat_model": settings.chat_model,
        "embedding_model": settings.embedding_model,
        "analysis_prompt": hashlib.sha256(analysis.encode()).hexdigest(),
        "template_version": TEMPLATE_VERSION,
        "chunk_settings": [setting.version for setting in CHUNK_SETTINGS],
        "catalog": {
            "name_threshold": catalog_search.NAME_THRESHOLD,
            "rrf_k": catalog_search.RRF_K,
            "full_text_depth": catalog_search.FULL_TEXT_DEPTH,
            "vector_depth": catalog_search.VECTOR_DEPTH,
            "max_results": catalog_search.MAX_RESULTS,
        },
        "knowledge": {
            "rrf_k": knowledge_store.RRF_K,
            "full_text_depth": knowledge_store.FULL_TEXT_DEPTH,
            "vector_depth": knowledge_store.VECTOR_DEPTH,
        },
        "k": K,
        "mrr_depth": MRR_DEPTH,
        "max_candidates": MAX_CANDIDATES,
        "thresholds": list(THRESHOLDS),
        "inputs": _inputs_hash(inputs),
    }


def configuration_hash(configuration: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(configuration, sort_keys=True).encode()).hexdigest()


def build_document(
    date: str,
    digest: str,
    configuration: dict[str, Any],
    max_cost_usd: float,
    meter: Meter,
    inputs: Inputs,
    results: Results,
) -> dict[str, Any]:
    """What metrics.json holds: the configuration, the cost, and the metrics and cases of each
    phase."""
    duplicates = results.duplicates
    return {
        "date": date,
        "hash": digest,
        "configuration": configuration,
        "max_cost_usd": max_cost_usd,
        "spent_usd": meter.spent_usd,
        "stopped": results.stopped,
        "cost": {kind: asdict(spend) for kind, spend in meter.spend.items()},
        "catalog": {
            "metrics": summarize_catalog(results.catalog),
            "cases": [asdict(run) for run in results.catalog],
        },
        "knowledge": {
            "chunks": {version: len(chunks) for version, chunks in inputs.chunks.items()},
            "metrics": summarize_knowledge(results.knowledge),
            "cases": [asdict(run) for run in results.knowledge],
        },
        "duplicates": None
        if duplicates is None
        else {
            "items": len(duplicates.items),
            "with_seed_item": sum(item.expected is not None for item in duplicates.items),
            "unmatched": duplicates.unmatched,
            "uncertain": duplicates.uncertain,
            "labels_without_capture": duplicates.labels_without_capture,
            "embedding_seconds": duplicates.embedding_seconds,
            "database_seconds": duplicates.database_seconds,
            "thresholds": [
                asdict(score_threshold(duplicates.items, threshold)) for threshold in THRESHOLDS
            ],
            "results": [asdict(item) for item in duplicates.items],
        },
    }


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _score(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _latency(metrics: dict[str, Any]) -> str:
    return f"{metrics['latency_median_seconds']:.2f} / {metrics['latency_max_seconds']:.2f} s"


def _catalog_summary(
    catalog: dict[str, Any], queries: dict[str, str], names: dict[str, str]
) -> list[str]:
    metrics = catalog["metrics"]
    lines = ["", "## Catalog search"]
    if not metrics:
        return [*lines, "", "No query was searched."]
    classes = " | ".join(query_class.capitalize() for query_class in QUERY_CLASSES)
    for title, key, formatted in (
        ("Recall@5", "recall_at_5", _percent),
        ("MRR@10", "mrr_at_10", _score),
    ):
        lines += [
            "",
            f"{title} by query class:",
            "",
            f"| Configuration | {classes} | All |",
            "|---------------|" + "---:|" * (len(QUERY_CLASSES) + 1),
        ]
        for configuration, values in metrics.items():
            by_class = [formatted(values[key][c]) for c in [*QUERY_CLASSES, "all"]]
            lines.append(f"| {CONFIGURATION_LABELS[configuration]} | {' | '.join(by_class)} |")
    lines += [
        "",
        "Listing queries over the whole list, and the latency of every query:",
        "",
        "| Configuration | Listing precision | Listing recall | Latency median / max |",
        "|---------------|------------------:|---------------:|---------------------:|",
    ]
    for configuration, values in metrics.items():
        lines.append(
            f"| {CONFIGURATION_LABELS[configuration]} | {_percent(values['listing_precision'])} "
            f"| {_percent(values['listing_recall'])} | {_latency(values)} |"
        )

    def named(item_ids: list[str]) -> str:
        return ", ".join(names.get(item_id, item_id) for item_id in item_ids)

    failures = []
    for run in catalog["cases"]:
        score = run["configurations"]["hybrid"]["score"]
        if not (score["missed"] or score["irrelevant"]):
            continue
        case = run["case"]
        parts = [f'- `{case}`, "{queries[case]}":']
        if score["missed"]:
            parts.append(f"missed {named(score['missed'])}.")
        if score["irrelevant"]:
            parts.append(f"Irrelevant: {named(score['irrelevant'])}.")
        for call in ("analysis", "embedding"):
            if run[f"{call}_error"] is not None:
                parts.append(f"The {call} failed: `{run[f'{call}_error']}`.")
        failures.append(" ".join(parts))
    lines += ["", "### Hybrid search failures", ""]
    lines += failures or ["None."]
    return lines


def _knowledge_summary(knowledge: dict[str, Any]) -> list[str]:
    metrics = knowledge["metrics"]
    lines = ["", "## Knowledge base"]
    if not metrics:
        return [*lines, "", "No question was searched."]
    lines += [
        "",
        "| Chunk setting | Chunks | Configuration | Recall@5 | MRR@5 | Latency median / max |",
        "|---------------|-------:|---------------|---------:|------:|---------------------:|",
    ]
    for version, configurations in metrics.items():
        for configuration, values in configurations.items():
            lines.append(
                f"| `{version}` | {knowledge['chunks'][version]} "
                f"| {CONFIGURATION_LABELS[configuration]} | {_percent(values['recall_at_5'])} "
                f"| {_score(values['mrr_at_5'])} | {_latency(values)} |"
            )
    lines += ["", "Questions that the hybrid search misses:", ""]
    for version in metrics:
        missed = [
            f"`{run['case']}`"
            for run in knowledge["cases"]
            if version in run["settings"] and not run["settings"][version]["hybrid"]["hit"]
        ]
        lines.append(f"- `{version}`: {', '.join(missed) or 'none'}")
    return lines


def _duplicates_summary(duplicates: dict[str, Any] | None) -> list[str]:
    lines = ["", "## Duplicate check", ""]
    if duplicates is None:
        return [*lines, "The run stopped before the duplicate check."]
    lines.append(
        f"{duplicates['items']} captured items are scored, {duplicates['with_seed_item']} of them "
        f"showing a seed item. {duplicates['unmatched']} items match no golden label and "
        f"{duplicates['uncertain']} an uncertain pair, and they are left out."
    )
    if duplicates["labels_without_capture"]:
        labels = ", ".join(
            f"{label['label']} ({label['photo']})" for label in duplicates["labels_without_capture"]
        )
        lines.append(f"No captured item matches these labels of certain pairs: {labels}.")
    lines += [
        "",
        "| Threshold | Candidates | Found | Recall | Precision |",
        "|----------:|-----------:|------:|-------:|----------:|",
    ]
    for row in duplicates["thresholds"]:
        lines.append(
            f"| {row['threshold']:.2f} | {row['candidates']} | {row['found']} "
            f"| {_percent(row['recall'])} | {_percent(row['precision'])} |"
        )
    return lines


def render_summary(document: dict[str, Any], queries: dict[str, str], names: dict[str, str]) -> str:
    """summary.md, from what metrics.json holds. `queries` gives each catalog case's query, and
    `names` each seed item's name."""
    configuration = document["configuration"]
    duplicates = document["duplicates"]
    lines = [
        f"# Search eval, {document['date']}",
        "",
        f"- **Hash:** `{document['hash']}`",
        f"- **Models:** `{configuration['chat_model']}` for the analysis, "
        f"`{configuration['embedding_model']}` for the embeddings",
        f"- **Searched:** {len(document['catalog']['cases'])} catalog queries, "
        f"{len(document['knowledge']['cases'])} knowledge-base questions, and "
        f"{duplicates['items'] if duplicates else 0} captured items",
        f"- **Cost:** ${document['spent_usd']:.4f}, with a cap of ${document['max_cost_usd']:.2f}",
    ]
    if document["stopped"] == "cost_cap":
        lines.append("- **The cost cap stopped the eval early.**")
    elif document["stopped"] is not None:
        lines.append(f"- **A failed request stopped the eval early:** `{document['stopped']}`")
    lines += _catalog_summary(document["catalog"], queries, names)
    lines += _knowledge_summary(document["knowledge"])
    lines += _duplicates_summary(duplicates)
    lines += [
        "",
        "## Cost",
        "",
        "| Calls | Requests | Tokens | Cost |",
        "|-------|---------:|-------:|-----:|",
    ]
    for kind, spend in document["cost"].items():
        lines.append(
            f"| {COST_KINDS[kind]} | {spend['requests']} | {spend['tokens']} "
            f"| ${spend['cost_usd']:.4f} |"
        )
    spends = document["cost"].values()
    lines.append(
        f"| **Total** | {sum(spend['requests'] for spend in spends)} "
        f"| {sum(spend['tokens'] for spend in spends)} | ${document['spent_usd']:.4f} |"
    )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.search.run",
        description="Run the search eval on the seed catalog in a throwaway database, and write "
        "the results. This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        default=0.05,
        help="make no further calls once the spend reaches this (default: 0.05)",
    )
    args = parser.parse_args(argv)
    if not (math.isfinite(args.max_cost_usd) and args.max_cost_usd > 0):
        parser.error("--max-cost-usd must be a positive number")
    return args


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
    library_dir: Path = LIBRARY_DIR,
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    try:
        inputs = load_inputs(eval_dir, library_dir)
    except (OSError, ValueError, LibraryError) as error:
        print(f"The eval cannot start: {error}", file=sys.stderr)
        return 1
    configuration = describe_configuration(settings, eval_dir, library_dir)
    meter = Meter(args.max_cost_usd)
    with throwaway_database(settings) as database_settings:
        results = asyncio.run(run_eval(database_settings, inputs, meter, print))
    print(f"Spent ${meter.spent_usd:.4f}")
    if results is None:
        print("A seed item has no embedding, so the eval stopped.", file=sys.stderr)
        return 1
    digest = configuration_hash(configuration)
    folder = results_folder(eval_dir, digest)
    document = build_document(
        folder.name[:10], digest, configuration, args.max_cost_usd, meter, inputs, results
    )
    queries = {case.id: case.query for case in inputs.catalog}
    names = {str(item_id): item.name for item_id, item in seed.read_seed_items()}
    folder.mkdir(parents=True)
    (folder / "metrics.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    (folder / "summary.md").write_text(render_summary(document, queries, names), encoding="utf-8")
    print(f"Wrote {folder / 'summary.md'}")
    return 0 if results.stopped in (None, "cost_cap") else 1


if __name__ == "__main__":
    sys.exit(main())
