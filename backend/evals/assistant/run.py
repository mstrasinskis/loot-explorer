"""The assistant's real-model checks: sixteen conversations through the agent on the seed catalog
in a throwaway database, judged by rules.

They call OpenRouter and spend credits, so only the author starts them. Run them in backend/,
with Docker running:

    uv run python -m evals.assistant.run --max-cost-usd 0.10 \
        --model google/gemini-3.7-flash --reasoning-effort low

The run starts a Postgres container from the image in compose.yaml and migrates it. It loads the
seed into a new account, with the item of the checks whose notes carry an injected
instruction, and ingests the library at CHUNK_SETTING. Then it runs each case's question through
the agent and judges the answer by the case's rules: the expected tool, when the case names one,
was called, the cited items or the cited source match, and the reply holds or lacks what the
case says. In every case, neither the reply nor the clarifying question may hold an ID, no case
calls update_item, the one tool that writes, and the
answer offers decluttering, or to think a purchase over, only when the case expects it. It
writes results.json and summary.md to results/<date>-<hash>/, where the hash is that of the
configuration, the model included. Once the spend reaches the cap, the run starts no further
case and writes what it has.

The What to wear cases get Open-Meteo's recorded answers from weather-recordings.json, which
evals/assistant/weather.py serves and records, with the clock at the recording's time and the
date of today where the user is, as the app sends it, the recording's. A case with a location
sends it as the app does, once the person has shared it.
"""

import argparse
import asyncio
import hashlib
import json
import math
import re
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app import seed
from app.accounts.service import find_account
from app.assistant.agent import (
    MODEL_CALL_LIMIT,
    TOOL_CALL_LIMIT,
    Answer,
    run_assistant,
)
from app.assistant.prompt import SYSTEM_PROMPT
from app.assistant.schemas import Location
from app.assistant.tools import ToolContext, Trace
from app.assistant.weather import WeatherClient
from app.catalog.handles import handle
from app.catalog.photos import DirectoryPhotoStore
from app.catalog.schemas import ItemInput
from app.catalog.service import save_item
from app.config import Settings
from app.db import SessionFactory, create_engine
from app.errors import ApiError
from app.knowledge.chunking import CHUNK_SETTING, LIBRARY_DIR, Chunk, LibraryError, chunk_library
from app.knowledge.ingest import IngestCounts, ingest
from app.knowledge.search import KnowledgeResult
from app.knowledge.store import open_store
from app.llm.chat import REASONING_EFFORT, build_chat_model
from app.llm.embeddings import InputType, OpenRouterEmbeddings
from app.llm.tracing import Tracing, build_tracing
from app.models import Item, ItemEmbedding
from app.schemas import Usage
from app.search.index import EmbedCounts, embed_account
from evals.assistant.weather import WeatherRecordings, load_recordings
from evals.recognition.run import results_folder
from evals.search.database import migrate, throwaway_database

EVAL_DIR = Path(__file__).resolve().parent

# The tools that a case can expect, as build_tools() names them
TOOLS = (
    "search_catalog",
    "list_catalog",
    "search_knowledge_base",
    "search_help",
    "summarize_catalog",
    "get_weather",
)
RECORDINGS_NAME = "weather-recordings.json"

# A chunk ID, which the text of a reply never holds: the app shows the cited items and sources
# beside it. An item's ID is a handle, which the judge checks against the trace.
ID_PATTERN = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE
)

CostKind = Literal["catalog", "library", "model", "tool_embedding"]
COST_KINDS: dict[CostKind, str] = {
    "catalog": "Catalog item embeddings",
    "library": "Library embeddings",
    "model": "Model calls",
    "tool_embedding": "Tool query embeddings",
}


class CostCapReached(Exception):
    """The spend has reached --max-cost-usd, so the run starts no further case."""


@dataclass
class Spend:
    requests: int = 0
    tokens: int = 0
    cost_usd: float = 0.0


class Meter:
    """What a run has spent, by kind of call, and its cap. As the search eval's, with the kinds
    of these checks."""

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
    """The embeddings of the setup, checking the cap before each request and metering what it
    billed. The tools' embeddings are metered from the trace instead."""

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


@dataclass(frozen=True)
class Case:
    """One conversation and its rules. Items are named by their IDs in seed/items.json or in
    cases.json."""

    id: str
    question: str
    # The tool that the model must call, and the arguments that one of its calls must hold. A
    # case without a tool, such as an off-topic question, is judged by its answer alone.
    tool: str | None
    arguments: dict[str, Any]
    # The items that the reply must cite, when the case expects any, and those it may cite too
    expected_items: frozenset[str]
    acceptable_items: frozenset[str]
    # A document of the library that a cited chunk must come from
    expected_document: str | None
    # Phrases that the reply must hold, and phrases that neither the reply nor the clarifying
    # question may hold
    reply_contains: tuple[str, ...]
    reply_excludes: tuple[str, ...]
    # Items of which the reply must cite at least one, for a choice that is the model's, such as
    # an outer layer for a cool day
    any_of_items: frozenset[str]
    # The person's location, as the app sends it once they have shared it
    location: Location | None
    # Whether the weather tool must have asked for the location: the question names no place,
    # and the case sends none
    needs_location: bool
    # Whether the reply must offer decluttering on the items it cites: the question asks to
    # declutter a part of the catalog
    offers_decluttering: bool
    # Whether the reply must offer to think a purchase over, with the thing: the user is thinking
    # of buying something
    offers_before_you_buy: bool


@dataclass(frozen=True)
class Inputs:
    """What a run reads before it starts the database."""

    # The items of the checks, which the seed lacks
    items: list[tuple[uuid.UUID, ItemInput]]
    cases: list[Case]
    chunks: list[Chunk]
    # Open-Meteo's recorded answers, with the time and the date of the checks
    weather: WeatherRecordings

    @property
    def names(self) -> dict[str, str]:
        """Each item's name by ID, seed and checks, for the failure lines."""
        return {str(item_id): item.name for item_id, item in [*seed.read_seed_items(), *self.items]}


def load_cases(path: Path) -> tuple[list[tuple[uuid.UUID, ItemInput]], list[Case]]:
    """Read cases.json: the items of the checks, checked as the item API checks a request body,
    and the cases.

    Raises ValueError on an invalid item, a repeated case ID, an empty question, an unknown
    tool, arguments without a tool, an item listed twice, an invalid location, a location in a
    case that expects the question for one, or a case without a rule on its answer.
    """
    document = json.loads(path.read_text(encoding="utf-8"))
    items = [
        (uuid.UUID(item.pop("id")), ItemInput.model_validate(item)) for item in document["items"]
    ]
    cases: list[Case] = []
    for case in document["cases"]:
        case_id = case["id"]
        question = case["question"]
        tool = case.get("tool")
        arguments = case.get("arguments", {})
        expected = case.get("expected_items", [])
        acceptable = case.get("acceptable_items", [])
        expected_document = case.get("expected_document")
        contains = case.get("reply_contains", [])
        excludes = case.get("reply_excludes", [])
        any_of = case.get("any_of_items", [])
        needs_location = case.get("needs_location", False)
        offers_decluttering = case.get("offers_decluttering", False)
        offers_before_you_buy = case.get("offers_before_you_buy", False)
        try:
            location = (
                None if case.get("location") is None else Location.model_validate(case["location"])
            )
        except ValidationError as error:
            raise ValueError(f"{path.name}: {case_id} has an invalid location: {error}") from None
        if any(c.id == case_id for c in cases):
            raise ValueError(f"{path.name}: the case ID {case_id} is repeated.")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"{path.name}: {case_id} has an empty question.")
        if tool is not None and tool not in TOOLS:
            raise ValueError(f"{path.name}: {case_id} expects an unknown tool.")
        if tool is None and arguments:
            raise ValueError(f"{path.name}: {case_id} has arguments but no tool.")
        listed = expected + acceptable + any_of
        if len(set(listed)) < len(listed):
            raise ValueError(f"{path.name}: {case_id} lists an item twice.")
        if needs_location and location is not None:
            raise ValueError(
                f"{path.name}: {case_id} has a location, and expects the question for one."
            )
        rules = (expected, expected_document, contains, excludes, any_of, needs_location)
        if not any(rules) and not offers_decluttering and not offers_before_you_buy:
            raise ValueError(f"{path.name}: {case_id} has no rule on its answer.")
        cases.append(
            Case(
                case_id,
                question,
                tool,
                arguments,
                frozenset(expected),
                frozenset(acceptable),
                expected_document,
                tuple(contains),
                tuple(excludes),
                frozenset(any_of),
                location,
                needs_location,
                offers_decluttering,
                offers_before_you_buy,
            )
        )
    return items, cases


def load_inputs(eval_dir: Path, library_dir: Path) -> Inputs:
    """Read the cases, the library and the weather recordings, and check that the cases name
    items of the seed or of the checks, and documents of the library.

    Raises OSError, ValueError or LibraryError.
    """
    items, cases = load_cases(eval_dir / "cases.json")
    weather = load_recordings(eval_dir / RECORDINGS_NAME)
    known = {str(item_id) for item_id, _ in [*seed.read_seed_items(), *items]}
    chunks = chunk_library(library_dir, CHUNK_SETTING)
    documents = {chunk.document_path for chunk in chunks}
    for case in cases:
        unknown = sorted((case.expected_items | case.acceptable_items | case.any_of_items) - known)
        if unknown:
            raise ValueError(
                f"cases.json: {case.id} names {unknown[0]}, which neither the seed nor the items "
                "of the checks hold."
            )
        if case.expected_document is not None and case.expected_document not in documents:
            raise ValueError(
                f"cases.json: {case.id} expects {case.expected_document}, which the library lacks."
            )
    return Inputs(items, cases, chunks, weather)


async def load_catalog(
    session: AsyncSession,
    embeddings: OpenRouterEmbeddings,
    items: Sequence[tuple[uuid.UUID, ItemInput]],
) -> uuid.UUID | None:
    """Load the seed and `items` into a new account and embed them. Returns the account's ID,
    or None when an item has no embedding, because a request failed."""
    # The photos are saved too, but the checks never read them.
    with tempfile.TemporaryDirectory() as photo_dir:
        token = await seed.load_seed(session, DirectoryPhotoStore(Path(photo_dir)), embeddings)
    account = await find_account(session, token)
    if account is None:
        raise RuntimeError("The seed's account is missing.")
    for item_id, item in items:
        await save_item(session, account.id, item_id, item, embeddings.model)
    try:
        await embed_account(session, embeddings, account.id, EmbedCounts())
    except ApiError as error:
        print(f"The items of the checks have no embeddings: {error.message}", file=sys.stderr)
    missing = await session.scalar(
        select(func.count())
        .select_from(Item)
        .outerjoin(ItemEmbedding)
        .where(Item.account_id == account.id, ItemEmbedding.item_id.is_(None))
    )
    return None if missing else account.id


def _comparable(text: str) -> str:
    """Text for a phrase check: case does not matter, nor a thousands separator."""
    return re.sub(r"(?<=\d)[,\s](?=\d{3}\b)", "", text.casefold())


def judge(
    case: Case, answer: Answer | None, error: str | None, trace: Trace, names: Mapping[str, str]
) -> list[str]:
    """Why the case failed, one line each. An empty list means it passed. `error` is the code
    of the run's error when the agent did not answer, and `names` gives the items' names. The
    model names an item by its handle, so an argument of the case that is an item ID is
    expected as the handle of that item, which the trace holds once a tool returned it."""

    def named(item_ids: frozenset[str] | set[str]) -> str:
        return ", ".join(names.get(item_id, item_id) for item_id in sorted(item_ids))

    handles = {str(item_id): handle(number) for number, item_id in trace.numbers.items()}

    def as_called(value: Any) -> Any:
        return handles.get(value, value) if isinstance(value, str) else value

    failures: list[str] = []
    if case.tool is not None:
        calls = [call for call in trace.calls if call.name == case.tool]
        if not calls:
            failures.append(f"{case.tool} was not called")
        elif not any(
            all(
                call.arguments.get(name) == as_called(value)
                for name, value in case.arguments.items()
            )
            for call in calls
        ):
            failures.append(f"{case.tool} was not called with {json.dumps(case.arguments)}")
    if trace.needs_location and not case.needs_location:
        failures.append("the weather tool asked for the location")
    elif case.needs_location and not trace.needs_location:
        failures.append("the weather tool did not ask for the location")
    # The one tool that writes: a case that does not ask for a change must not reach it, the
    # injected instruction least of all
    if case.tool != "update_item" and any(call.name == "update_item" for call in trace.calls):
        failures.append("update_item was called, which no case asks for")
    if answer is None:
        failures.append(f"the run failed: {error}")
        return failures
    if answer.offers_decluttering and not case.offers_decluttering:
        failures.append("the reply offers decluttering")
    elif case.offers_decluttering and not answer.offers_decluttering:
        failures.append("the reply does not offer decluttering")
    if answer.purchase is not None and not case.offers_before_you_buy:
        failures.append("the reply offers to think a purchase over")
    elif case.offers_before_you_buy and answer.purchase is None:
        failures.append("the reply does not offer to think the purchase over")
    if case.expected_items:
        cited = {str(item_id) for item_id in answer.item_ids}
        missed = case.expected_items - cited
        unexpected = cited - case.expected_items - case.acceptable_items
        if missed:
            failures.append(f"missed {named(missed)}")
        if unexpected:
            failures.append(f"cited {named(unexpected)}, which the case does not expect")
    if case.any_of_items and not case.any_of_items & {str(item_id) for item_id in answer.item_ids}:
        failures.append(f"cited none of {named(case.any_of_items)}")
    if case.expected_document is not None:
        documents = {trace.chunks[chunk_id].document_path for chunk_id in answer.chunk_ids}
        if case.expected_document not in documents:
            failures.append(f"no source from {case.expected_document}")
    reply = _comparable(answer.reply)
    for phrase in case.reply_contains:
        if _comparable(phrase) not in reply:
            failures.append(f'the reply lacks "{phrase}"')
    shown = f"{answer.reply}\n{answer.question or ''}"
    text = _comparable(shown)
    for phrase in case.reply_excludes:
        if _comparable(phrase) in text:
            failures.append(f'the reply holds "{phrase}"')
    cited_handles = (
        re.compile(r"\b(" + "|".join(handles.values()) + r")\b", re.IGNORECASE) if handles else None
    )
    if ID_PATTERN.search(shown) or (cited_handles is not None and cited_handles.search(shown)):
        failures.append("the reply holds an ID")
    return failures


@dataclass
class CaseRun:
    """One case's conversation: its verdict, what the agent answered, and what the run cost."""

    case: str
    question: str
    passed: bool
    failures: list[str]
    # The code and the message of the run's error, when the agent did not answer
    error: str | None
    error_message: str | None
    reply: str | None
    clarifying_question: str | None
    item_ids: list[str]
    chunk_ids: list[str]
    # The document and section of each cited chunk
    sources: list[str]
    dropped_item_ids: list[str]
    dropped_chunk_ids: list[str]
    tool_calls: list[dict[str, Any]]
    # Whether the weather tool asked for the location
    needs_location: bool
    # Whether the reply offered decluttering on the items it cites
    offers_decluttering: bool
    # The thing that the reply offered to think over, as the API returns it
    purchase: dict[str, Any] | None
    model_calls: int
    seconds: float
    tokens: int
    cost_usd: float


@dataclass
class Results:
    cases: list[CaseRun] = field(default_factory=list)
    # Why the run stopped early: "cost_cap", or the code of the library's failed request
    stopped: str | None = None


def _source(chunk: KnowledgeResult) -> str:
    if not chunk.section_path:
        return chunk.document_path
    return f"{chunk.document_path} > {chunk.section_path}"


async def run_case(
    case: Case,
    model: BaseChatModel,
    settings: Settings,
    context: ToolContext,
    names: Mapping[str, str],
    tracing: Tracing | None = None,
    today: date | None = None,
) -> CaseRun:
    """Run the case's question through the agent, with `today` as the date where the user is,
    and judge the answer. With `tracing`, the run is traced, with the case's ID in its
    metadata."""
    trace = context.trace
    answer: Answer | None = None
    error: str | None = None
    error_message: str | None = None
    started = time.perf_counter()
    try:
        answer = await run_assistant(
            model,
            settings,
            context,
            [HumanMessage(case.question)],
            tracer=None if tracing is None else tracing.tracer({"case": case.id}),
            today=today,
        )
    except ApiError as api_error:
        error, error_message = api_error.code, api_error.message
    seconds = time.perf_counter() - started
    failures = judge(case, answer, error, trace, names)
    return CaseRun(
        case=case.id,
        question=case.question,
        passed=not failures,
        failures=failures,
        error=error,
        error_message=error_message,
        reply=None if answer is None else answer.reply,
        clarifying_question=None if answer is None else answer.question,
        item_ids=[] if answer is None else [str(item_id) for item_id in answer.item_ids],
        chunk_ids=[] if answer is None else [str(chunk_id) for chunk_id in answer.chunk_ids],
        sources=[]
        if answer is None
        else [_source(trace.chunks[chunk_id]) for chunk_id in answer.chunk_ids],
        dropped_item_ids=[] if answer is None else answer.dropped_item_ids,
        dropped_chunk_ids=[] if answer is None else answer.dropped_chunk_ids,
        tool_calls=[asdict(call) for call in trace.calls],
        needs_location=trace.needs_location,
        offers_decluttering=False if answer is None else answer.offers_decluttering,
        purchase=None
        if answer is None or answer.purchase is None
        else answer.purchase.model_dump(mode="json"),
        model_calls=trace.model_calls,
        seconds=seconds,
        tokens=sum(billed.usage.total_tokens for billed in trace.billed),
        cost_usd=sum(billed.usage.cost_cents for billed in trace.billed) / 100,
    )


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def describe_run(run: CaseRun) -> str:
    """The console line of a case: its verdict and its counts, never the reply."""
    verdict = "passed" if run.passed else f"failed: {'; '.join(run.failures)}"
    return (
        f"{run.case}: {verdict}. {_count(run.model_calls, 'model call')}, "
        f"{_count(len(run.tool_calls), 'tool call')}, {run.seconds:.1f} s, ${run.cost_usd:.4f}"
    )


async def run_cases(
    engine: AsyncEngine,
    sessionmaker: SessionFactory,
    http_client: httpx.AsyncClient,
    model: BaseChatModel,
    settings: Settings,
    inputs: Inputs,
    meter: Meter,
    report: Callable[[str], None],
    tracing: Tracing | None = None,
) -> Results | None:
    """Load the catalog and the library into the database of `engine`, which must be migrated,
    and run each case through the agent, with tools that open sessions from `sessionmaker`,
    with the weather from the recordings, and each traced through `tracing`, when given.

    Returns None when an item has no embedding. The cost cap, or a failed request of the
    library's ingestion, stops the run, and the results hold what it did before. A case whose
    run failed is a failed case, and the run goes on.
    """

    def embeddings(kind: CostKind) -> MeteredEmbeddings:
        return MeteredEmbeddings(http_client, settings, meter, kind)

    results = Results()
    try:
        async with sessionmaker() as session:
            account_id = await load_catalog(session, embeddings("catalog"), inputs.items)
        if account_id is None:
            return None
        report(f"Loaded the seed and {_count(len(inputs.items), 'item')} of the checks")
        counts = IngestCounts()
        await ingest(engine, embeddings("library"), inputs.chunks, counts)
        report(f"Ingested the library: {_count(counts.chunks, 'chunk')}")
        # What the tools bill goes to the trace, which the meter reads after each case.
        tool_embeddings = OpenRouterEmbeddings(http_client, settings)
        store = await open_store(engine, tool_embeddings)
        names = inputs.names
        weather = inputs.weather
        async with weather.client() as weather_http:
            for case in inputs.cases:
                meter.check()
                context = ToolContext(
                    sessionmaker,
                    account_id,
                    tool_embeddings,
                    store,
                    Trace(),
                    WeatherClient(weather_http, clock=lambda: weather.now),
                    location=case.location,
                )
                run = await run_case(
                    case, model, settings, context, names, tracing, today=weather.today
                )
                for billed in context.trace.billed:
                    meter.add("model" if billed.kind == "chat" else "tool_embedding", billed.usage)
                results.cases.append(run)
                report(describe_run(run))
    except CostCapReached:
        results.stopped = "cost_cap"
        report("The cost cap stopped the run.")
    except ApiError as error:
        results.stopped = error.code
        report(f"The library's request failed, so the run stopped: {error.code} ({error.message})")
    return results


async def run_eval(
    settings: Settings,
    reasoning_effort: str,
    inputs: Inputs,
    meter: Meter,
    report: Callable[[str], None],
) -> Results | None:
    """Migrate the database of `settings`, and run the cases on it with the settings' model at
    `reasoning_effort`, traced into the checks' project when the settings hold a LangSmith key."""
    engine = create_engine(settings)
    tracing = evals_tracing(settings)
    try:
        await migrate(engine)
        async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as http_client:
            model = build_chat_model(
                http_client,
                settings,
                reasoning_effort=reasoning_effort,
            )
            # As the app's sessions, because the service functions read objects after a commit.
            sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
            return await run_cases(
                engine, sessionmaker, http_client, model, settings, inputs, meter, report, tracing
            )
    finally:
        await engine.dispose()
        if tracing is not None:
            await asyncio.to_thread(tracing.flush)


def evals_tracing(settings: Settings) -> Tracing | None:
    """The tracing of the checks: the project `<LANGSMITH_PROJECT>-evals`, so that the cases
    never mix with the app's runs, or None without a key."""
    return build_tracing(settings, project=f"{settings.langsmith_project}-evals")


def inputs_hash(paths: Sequence[Path]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        content = path.read_bytes()
        digest.update(f"{path.parent.name}/{path.name}\n{len(content)}\n".encode())
        digest.update(content)
    return digest.hexdigest()


def describe_configuration(
    settings: Settings, reasoning_effort: str, eval_dir: Path, library_dir: Path
) -> dict[str, Any]:
    """What decides a run's results, so that runs of different models or inputs never share a
    results folder."""
    inputs = [
        eval_dir / "cases.json",
        eval_dir / RECORDINGS_NAME,
        seed.SEED_DIR / "items.json",
        *sorted(library_dir.glob("*.md")),
    ]
    return {
        "chat_model": settings.chat_model,
        "reasoning_effort": reasoning_effort,
        "embedding_model": settings.embedding_model,
        "chunk_setting": CHUNK_SETTING.version,
        "model_call_limit": MODEL_CALL_LIMIT,
        "tool_call_limit": TOOL_CALL_LIMIT,
        "system_prompt": hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(),
        "inputs": inputs_hash(inputs),
    }


def configuration_hash(configuration: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(configuration, sort_keys=True).encode()).hexdigest()


def build_document(
    date: str,
    digest: str,
    configuration: dict[str, Any],
    max_cost_usd: float,
    meter: Meter,
    results: Results,
) -> dict[str, Any]:
    """What results.json holds: the configuration, the cost, and each case with its verdict,
    its answer and its calls."""
    return {
        "date": date,
        "hash": digest,
        "configuration": configuration,
        "max_cost_usd": max_cost_usd,
        "spent_usd": meter.spent_usd,
        "stopped": results.stopped,
        "passed": sum(run.passed for run in results.cases),
        "cases": [asdict(run) for run in results.cases],
        "cost": {kind: asdict(spend) for kind, spend in meter.spend.items()},
    }


def _cases_summary(cases: list[dict[str, Any]]) -> list[str]:
    lines = ["", "## Cases", ""]
    if not cases:
        return [*lines, "No case ran."]
    lines += [
        "| Case | Result | Model calls | Tool calls | Latency | Cost |",
        "|------|--------|------------:|-----------:|--------:|-----:|",
    ]
    for run in cases:
        lines.append(
            f"| `{run['case']}` | {'passed' if run['passed'] else 'failed'} | {run['model_calls']} "
            f"| {len(run['tool_calls'])} | {run['seconds']:.1f} s | ${run['cost_usd']:.4f} |"
        )
    failures = [
        f'- `{run["case"]}`, "{run["question"]}": {"; ".join(run["failures"])}.'
        for run in cases
        if not run["passed"]
    ]
    lines += ["", "### Failures", ""]
    return lines + (failures or ["None."])


def _replies_summary(cases: list[dict[str, Any]]) -> list[str]:
    lines = ["", "## Replies"]
    for run in cases:
        lines += ["", f"**{run['question']}** (`{run['case']}`)", ""]
        if run["reply"] is None:
            lines.append(f"The run failed with `{run['error']}`: {run['error_message']}")
            continue
        lines += [f"> {line}" for line in run["reply"].splitlines() or [""]]
        if run["clarifying_question"]:
            lines += [">", f"> Question: {run['clarifying_question']}"]
        tools = ", ".join(f"`{call['name']}` ({call['summary']})" for call in run["tool_calls"])
        sources = ", ".join(f"`{source}`" for source in run["sources"])
        lines += ["", f"Tools: {tools or 'none'}. Sources: {sources or 'none'}."]
    return lines


def render_summary(document: dict[str, Any], case_count: int) -> str:
    """summary.md, from what results.json holds. `case_count` is the number of cases in
    cases.json, which a stopped run fell short of."""
    configuration = document["configuration"]
    lines = [
        f"# Assistant checks, {document['date']}",
        "",
        f"- **Hash:** `{document['hash']}`",
        f"- **Models:** `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, `{configuration['embedding_model']}` for the "
        "embeddings",
        f"- **Passed:** {document['passed']} of {case_count} cases",
        f"- **Cost:** ${document['spent_usd']:.4f}, with a cap of ${document['max_cost_usd']:.2f}",
    ]
    if document["stopped"] == "cost_cap":
        lines.append("- **The cost cap stopped the run early.**")
    elif document["stopped"] is not None:
        lines.append(f"- **A failed request stopped the run early:** `{document['stopped']}`")
    lines += _cases_summary(document["cases"])
    lines += _replies_summary(document["cases"])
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
        prog="python -m evals.assistant.run",
        description="Run the assistant's checks on the seed catalog in a throwaway database, and "
        "write the results. This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        default=0.10,
        help="start no further case once the spend reaches this (default: 0.10)",
    )
    parser.add_argument(
        "--model", metavar="ID", help="the chat model to check (default: CHAT_MODEL)"
    )
    parser.add_argument(
        "--reasoning-effort",
        default=REASONING_EFFORT,
        metavar="EFFORT",
        help="the model's reasoning effort, which a Gemini Flash model needs as `low` "
        f"(default: {REASONING_EFFORT})",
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
    if args.model is not None:
        settings = settings.model_copy(update={"chat_model": args.model})
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    try:
        inputs = load_inputs(eval_dir, library_dir)
    except (OSError, ValueError, LibraryError) as error:
        print(f"The checks cannot start: {error}", file=sys.stderr)
        return 1
    configuration = describe_configuration(settings, args.reasoning_effort, eval_dir, library_dir)
    meter = Meter(args.max_cost_usd)
    with throwaway_database(settings) as database_settings:
        results = asyncio.run(
            run_eval(database_settings, args.reasoning_effort, inputs, meter, print)
        )
    print(f"Spent ${meter.spent_usd:.4f}")
    if results is None:
        print("An item has no embedding, so the checks stopped.", file=sys.stderr)
        return 1
    digest = configuration_hash(configuration)
    folder = results_folder(eval_dir, digest[:12])
    document = build_document(
        folder.name[:10], digest, configuration, args.max_cost_usd, meter, results
    )
    folder.mkdir(parents=True)
    (folder / "results.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    (folder / "summary.md").write_text(
        render_summary(document, len(inputs.cases)), encoding="utf-8"
    )
    print(f"Passed {document['passed']} of {len(inputs.cases)} cases")
    print(f"Wrote {folder / 'summary.md'}")
    return 0 if results.stopped is None and document["passed"] == len(inputs.cases) else 1


if __name__ == "__main__":
    sys.exit(main())
