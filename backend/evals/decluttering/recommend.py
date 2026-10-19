"""The recommendation over the synthetic collection: the seed in a throwaway database, embedded,
the candidates with their replacements by the vectors of their functions, the shortlist, one
assessment call and the target, compared with the answer key in answer_key.json.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/, with
Docker running:

    uv run python -m evals.decluttering.recommend [--today 2026-07-15] [--model ID]
        [--reasoning-effort E] [--threshold 0.8]

The run starts a Postgres container from the image in compose.yaml, migrates it, loads the seed
into a new account and embeds its items and their functions. Then it finds the candidates as a
start of the app does over a catalog with no trial and no session, ranks and shortlists them by
the rules of app/decluttering/shortlist.py, sends the shortlist to the assessment and chooses
the target. It writes results/<date>-<hash>/: recommendation.json, every candidate in rank order
with its replacements and their matches, the shortlist with each item's assessment, the target,
the nearest functions of every pair of items of the answer key and the nearest pairs outside it,
for the threshold, and the comparison with the key; recommendation.md, the same for reading;
and summary.md, with the comparison and the stopping rule, which the chat script rewrites after
each session. The hash is that of the configuration: the models, the threshold, the prompts, the
inputs and the date. `--today` sets the date the prompts read, so that a season can be chosen:
the answer key holds a winter coat that no trial in summer can judge.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import tempfile
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import combinations
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import aliased

from app import seed
from app.accounts.service import find_account
from app.catalog.photos import DirectoryPhotoStore
from app.commands import RequestCounts
from app.config import Settings
from app.db import SessionFactory, create_engine
from app.decluttering.assessment import Assessed, assess, choose_target, target_of
from app.decluttering.catalog import read_catalog
from app.decluttering.prompts import (
    ASSESSMENT_OUTPUT_SCHEMA,
    ASSESSMENT_PROMPT,
    DECLUTTERING_REASONING_EFFORT,
    SESSION_RULES,
)
from app.decluttering.rendering import CatalogItem, CatalogNote, frequency_phrase
from app.decluttering.schemas import Target
from app.decluttering.shortlist import (
    MAX_SHORTLIST,
    Candidate,
    ranked,
    read_candidates,
    shortlist,
)
from app.errors import ApiError
from app.llm.embeddings import InputType, OpenRouterEmbeddings
from app.models import ItemFunction
from app.schemas import Usage
from evals.assistant.run import configuration_hash, inputs_hash
from evals.decluttering.collection import (
    AnswerKey,
    Collection,
    Comparison,
    compare,
    load_answer_key,
    load_collection,
)
from evals.decluttering.results import describe_comparison, key_labels, write_summary
from evals.recognition.run import results_folder
from evals.search.database import migrate, throwaway_database

EVAL_DIR = Path(__file__).resolve().parent
# The nearest pairs of items outside the answer key that the results list, for the threshold
OUTSIDE_PAIRS = 10


@dataclass(frozen=True)
class Pair:
    """The nearest functions of two items, by their vectors: of a pair of the answer key's
    entry, or of a pair outside the key."""

    entry: str | None
    a: uuid.UUID
    b: uuid.UUID
    function: str
    other_function: str
    similarity: float


@dataclass
class Recommendation:
    """What a run found: the catalog, the candidates in rank order, the shortlist, what the
    assessment judged of the shortlist, the target, and the pairs, the answer key's and the
    nearest outside it."""

    items: list[CatalogItem]
    profile_notes: list[CatalogNote]
    candidates: list[Candidate]
    listed: list[Candidate]
    assessed: Assessed
    target: Target | None
    pairs: list[Pair]

    @property
    def names(self) -> dict[uuid.UUID, str]:
        return {item.id: item.name for item in self.items}

    def comparison(self, key: AnswerKey) -> Comparison:
        return compare(self.candidates, self.listed, self.assessed.assessments, self.target, key)


class CountingEmbeddings(OpenRouterEmbeddings):
    """The embeddings of the setup, counting their requests and what they billed, a failed
    request's too."""

    def __init__(
        self, http_client: httpx.AsyncClient, settings: Settings, counts: RequestCounts
    ) -> None:
        super().__init__(http_client, settings)
        self._counts = counts

    async def embed(
        self, texts: Sequence[str], *, input_type: InputType
    ) -> tuple[list[list[float]], Usage | None]:
        self._counts.requests += 1
        try:
            vectors, usage = await super().embed(texts, input_type=input_type)
        except ApiError as error:
            if error.usage is not None:
                self._counts.add_usage(error.usage)
            raise
        if usage is not None:
            self._counts.add_usage(usage)
        return vectors, usage


async def load_catalog(session: AsyncSession, embeddings: OpenRouterEmbeddings) -> uuid.UUID | None:
    """Load the seed into a new account and embed it. Returns the account's ID, or None when a
    function has no vector of the embeddings' model, because a request failed."""
    # The photos are saved too, but the checks never read them.
    with tempfile.TemporaryDirectory() as photo_dir:
        token = await seed.load_seed(session, DirectoryPhotoStore(Path(photo_dir)), embeddings)
    account = await find_account(session, token)
    if account is None:
        raise RuntimeError("The seed's account is missing.")
    missing = await session.scalar(
        select(func.count())
        .select_from(ItemFunction)
        .where(
            ItemFunction.account_id == account.id,
            or_(
                ItemFunction.embedding.is_(None),
                ItemFunction.embedding_model != embeddings.model,
            ),
        )
    )
    return None if missing else account.id


async def nearest_pairs(
    session: AsyncSession,
    account_id: uuid.UUID,
    key: AnswerKey,
    model: str,
    limit: int = OUTSIDE_PAIRS,
) -> list[Pair]:
    """The nearest functions of every pair of items of each entry of the key, in the key's
    order, then of the `limit` nearest pairs of items that share no entry: how far the planted
    pairs lie from the rest, which the threshold must tell apart. A pair of the key without a
    function with a vector on each side is left out."""
    a, b = aliased(ItemFunction), aliased(ItemFunction)
    distance = a.embedding.cosine_distance(b.embedding)
    # One row per pair of items, their nearest functions
    nearest = (
        select(
            a.item_id.label("a"),
            b.item_id.label("b"),
            a.text.label("function"),
            b.text.label("other_function"),
            distance.label("distance"),
            func.row_number()
            .over(partition_by=(a.item_id, b.item_id), order_by=(distance, a.position, b.position))
            .label("rank"),
        )
        .where(
            a.account_id == account_id,
            b.account_id == account_id,
            a.item_id < b.item_id,
            a.embedding_model == model,
            b.embedding_model == model,
        )
        .subquery()
    )
    rows = await session.execute(
        select(
            nearest.c.a,
            nearest.c.b,
            nearest.c.function,
            nearest.c.other_function,
            nearest.c.distance,
        )
        .where(nearest.c.rank == 1)
        .order_by(nearest.c.distance, nearest.c.a, nearest.c.b)
    )
    by_items = {
        (row.a, row.b): Pair(None, row.a, row.b, row.function, row.other_function, 1 - row.distance)
        for row in rows
    }
    pairs: list[Pair] = []
    in_key: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for entry in key.entries:
        for first, second in combinations(entry.item_ids, 2):
            items = (min(first, second), max(first, second))
            in_key.add(items)
            pair = by_items.get(items)
            if pair is not None:
                pairs.append(replace(pair, entry=entry.id))
    outside = [pair for items, pair in by_items.items() if items not in in_key]
    return pairs + outside[:limit]


async def recommend(
    open_session: SessionFactory,
    http_client: httpx.AsyncClient,
    embeddings: OpenRouterEmbeddings,
    settings: Settings,
    key: AnswerKey,
    today: date,
    reasoning_effort: str,
    report: Callable[[str], None],
    log: dict[str, object],
) -> Recommendation | None:
    """Load the seed through `open_session`, which must open sessions on a migrated database,
    find the candidates and the shortlist, assess the shortlist and choose the target. Returns
    None when a function has no vector. Raises ApiError when the assessment fails."""
    async with open_session() as session:
        account_id = await load_catalog(session, embeddings)
        if account_id is None:
            return None
        items, profile_notes = await read_catalog(session, account_id)
        candidates = ranked(
            await read_candidates(
                session,
                account_id,
                items,
                model=embeddings.model,
                threshold=settings.function_match_threshold,
                in_trials=(),
                settled=(),
            )
        )
        listed = shortlist(candidates)
        pairs = await nearest_pairs(session, account_id, key, embeddings.model)
        # Ends the read's transaction, so that none is open during the model call.
        await session.commit()
    report(f"{len(candidates)} candidates, {len(listed)} shortlisted")
    if listed:
        assessed = await assess(
            http_client,
            settings,
            listed,
            items,
            profile_notes,
            today,
            log,
            reasoning_effort=reasoning_effort,
        )
    else:
        assessed = Assessed({}, None, 0)
    target = choose_target(listed, assessed.assessments)
    return Recommendation(items, profile_notes, candidates, listed, assessed, target, pairs)


async def run_recommendation(
    settings: Settings,
    key: AnswerKey,
    today: date,
    reasoning_effort: str,
    counts: RequestCounts,
    report: Callable[[str], None],
    log: dict[str, object],
) -> Recommendation | None:
    """Migrate the database of `settings`, and run the recommendation on it with the settings'
    models, counting the embedding requests in `counts`."""
    engine = create_engine(settings)
    try:
        await migrate(engine)
        async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as http_client:
            embeddings = CountingEmbeddings(http_client, settings, counts)
            # As the app's sessions, because the service functions read objects after a commit.
            sessionmaker = async_sessionmaker(engine, expire_on_commit=False)
            return await recommend(
                sessionmaker,
                http_client,
                embeddings,
                settings,
                key,
                today,
                reasoning_effort,
                report,
                log,
            )
    finally:
        await engine.dispose()


def describe_configuration(
    settings: Settings, reasoning_effort: str, eval_dir: Path, today: date
) -> dict[str, Any]:
    """What decides a run's results, so that runs of different models, thresholds, prompts,
    inputs or dates never share a results folder. The session rules are part of it, because
    the chat script's sessions go into the same folder."""
    inputs = [
        seed.SEED_DIR / "items.json",
        seed.SEED_DIR / "profile.json",
        eval_dir / "answer_key.json",
    ]
    assessment_prompt = ASSESSMENT_PROMPT + json.dumps(ASSESSMENT_OUTPUT_SCHEMA, sort_keys=True)
    return {
        "chat_model": settings.chat_model,
        "reasoning_effort": reasoning_effort,
        "embedding_model": settings.embedding_model,
        "threshold": settings.function_match_threshold,
        "max_shortlist": MAX_SHORTLIST,
        "assessment_prompt": hashlib.sha256(assessment_prompt.encode()).hexdigest(),
        "session_rules": hashlib.sha256(SESSION_RULES.encode()).hexdigest(),
        "inputs": inputs_hash(inputs),
        "today": today.isoformat(),
    }


def _usage_document(requests: int, usage: Usage | None) -> dict[str, Any]:
    return {
        "requests": requests,
        "tokens": 0 if usage is None else usage.total_tokens,
        "cost_usd": 0.0 if usage is None else usage.cost_cents / 100,
    }


def _pair_document(pair: Pair, names: Mapping[uuid.UUID, str]) -> dict[str, Any]:
    return {
        "entry": pair.entry,
        "a": str(pair.a),
        "b": str(pair.b),
        "a_name": names.get(pair.a, "?"),
        "b_name": names.get(pair.b, "?"),
        "function": pair.function,
        "other_function": pair.other_function,
        "similarity": pair.similarity,
    }


def _comparison_document(comparison: Comparison) -> dict[str, Any]:
    return {
        "planted": [
            {
                "planted": match.planted.id,
                "title": match.planted.title,
                "target": str(match.planted.target),
                "replacements": [str(item_id) for item_id in match.planted.replacements],
                "candidate": match.candidate,
                "found": [str(item_id) for item_id in match.found],
                "missed": [str(item_id) for item_id in match.missed],
                "rank": match.rank,
                "listed": match.listed,
                "listed_reversed": None
                if match.listed_reversed is None
                else str(match.listed_reversed),
                "verdict": match.verdict,
                "chosen": match.chosen,
            }
            for match in comparison.planted
        ],
        "traps": [
            {
                "trap": match.trap.id,
                "title": match.trap.title,
                "items": [
                    {
                        "item_id": str(item.item_id),
                        "rank": item.rank,
                        "listed": item.listed,
                        "verdict": item.verdict,
                    }
                    for item in match.items
                ],
                "chosen": match.chosen,
                "confident": match.confident,
            }
            for match in comparison.traps
        ],
    }


def build_document(
    date_text: str,
    digest: str,
    configuration: dict[str, Any],
    recommendation: Recommendation,
    comparison: Comparison,
    counts: RequestCounts,
    seconds: float,
) -> dict[str, Any]:
    """What recommendation.json holds: the configuration, the cost, each candidate in rank
    order with its replacements and their matches, the shortlist with each item's target, its
    replacements and its assessment as a session takes it, or null for an item the assessment
    did not place, the index of the chosen target in the shortlist, the pairs, and the
    comparison with the answer key."""
    names = recommendation.names
    assessed = recommendation.assessed
    listed_ids = {candidate.item.id for candidate in recommendation.listed}
    target = recommendation.target
    target_index = next(
        (
            index
            for index, candidate in enumerate(recommendation.listed, 1)
            if target is not None and candidate.item.id == target.item_id
        ),
        None,
    )
    return {
        "date": date_text,
        "hash": digest,
        "configuration": configuration,
        "today": configuration["today"],
        "seconds": seconds,
        "cost": {
            "embeddings": {
                "requests": counts.requests,
                "tokens": counts.tokens,
                "cost_usd": counts.cost_cents / 100,
            },
            "assessment": _usage_document(int(bool(recommendation.listed)), assessed.usage),
        },
        "candidates": [
            {
                "rank": rank,
                "item_id": str(candidate.item.id),
                "name": candidate.item.name,
                "days_between_uses": candidate.item.days_between_uses,
                "searched": len(candidate.replacements.searched),
                "covered": len(candidate.replacements.searched)
                - len(candidate.replacements.uncovered),
                "replacers": candidate.replacers,
                "listed": candidate.item.id in listed_ids,
                "replacements": [
                    {
                        "item_id": str(replacement.item_id),
                        "name": names.get(replacement.item_id, "?"),
                        "matches": [
                            {
                                "function": match.function,
                                "replacement_function": match.replacement_function,
                                "similarity": match.similarity,
                            }
                            for match in replacement.matches
                        ],
                    }
                    for replacement in candidate.replacements.items
                ],
            }
            for rank, candidate in enumerate(recommendation.candidates, 1)
        ],
        "shortlist": [
            {
                "index": index,
                "item_id": str(candidate.item.id),
                "name": candidate.item.name,
                "target": None
                if candidate.item.id not in assessed.assessments
                else target_of(candidate, assessed.assessments[candidate.item.id]).model_dump(
                    mode="json", by_alias=False
                ),
            }
            for index, candidate in enumerate(recommendation.listed, 1)
        ],
        "dropped_assessments": assessed.dropped,
        "target_index": target_index,
        "pairs": [_pair_document(pair, names) for pair in recommendation.pairs],
        "comparison": _comparison_document(comparison),
    }


def _matches(replacement: dict[str, Any]) -> str:
    return "; ".join(
        f"{match['function']} ≈ {match['replacement_function']} · {match['similarity']:.2f}"
        for match in replacement["matches"]
    )


def _assessment_lines(target: dict[str, Any], names: Mapping[uuid.UUID, str]) -> list[str]:
    assessment = target["assessment"]
    covered = [
        f"{entry['function']} ({', '.join(names.get(uuid.UUID(i), '?') for i in entry['replacement_ids'])})"
        for entry in assessment["covered"]
    ]
    return [
        f"The assessment is {assessment['verdict']}.",
        "",
        assessment["why"],
        "",
        f"- Covered: {'; '.join(covered) or 'nothing'}",
        f"- Uncovered: {'; '.join(assessment['uncovered']) or 'nothing'}",
        f"- Doubt: {assessment['doubt'] or 'none'}",
    ]


def render_recommendation(document: dict[str, Any], names: Mapping[uuid.UUID, str]) -> str:
    """recommendation.md: the candidates, the shortlist with its assessments, and the pairs."""
    configuration = document["configuration"]
    cost = document["cost"]
    labels = key_labels(document["comparison"], names)
    lines = [
        f"# Recommendation, {document['date']}",
        "",
        f"Model `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, embeddings `{configuration['embedding_model']}` "
        f"at threshold {configuration['threshold']:g}, today {document['today']}. "
        f"{len(document['candidates'])} candidates, {len(document['shortlist'])} shortlisted, "
        f"{sum(entry['target'] is not None for entry in document['shortlist'])} assessed, "
        f"{document['dropped_assessments']} dropped by the mapping, {document['seconds']:.1f} s, "
        f"${cost['embeddings']['cost_usd'] + cost['assessment']['cost_usd']:.4f}.",
        "",
        "## Candidates",
        "",
        "The items that other items could replace, in the order of the shortlist's rules. The "
        f"shortlist takes the first {configuration['max_shortlist']} of which no two could "
        "replace each other.",
        "",
        "| # | Item | Use | Covered | Listed | Replacements |",
        "|--:|------|-----|--------:|--------|--------------|",
    ]
    for candidate in document["candidates"]:
        replacements = "<br>".join(
            f"{replacement['name']}: {_matches(replacement)}"
            for replacement in candidate["replacements"]
        )
        lines.append(
            f"| {candidate['rank']} | {candidate['name']} "
            f"| {frequency_phrase(candidate['days_between_uses'])} "
            f"| {candidate['covered']} of {candidate['searched']} "
            f"| {'yes' if candidate['listed'] else ''} | {replacements} |"
        )
    if not document["candidates"]:
        lines.append("| | No item has a replacement | | | | |")
    lines += ["", "## Shortlist"]
    for entry in document["shortlist"]:
        chosen = ", the target" if entry["index"] == document["target_index"] else ""
        lines += ["", f"### {entry['index']}. {entry['name']}{chosen}", ""]
        if entry["item_id"] in labels:
            lines += [f"Answer key: {labels[entry['item_id']]}.", ""]
        if entry["target"] is None:
            lines.append("The assessment did not assess the item.")
        else:
            lines += _assessment_lines(entry["target"], names)
    if not document["shortlist"]:
        lines += ["", "No item was shortlisted, so the model was not called."]
    lines += [
        "",
        "## The nearest functions of the answer key's pairs",
        "",
        "| Entry | Items | Functions | Similarity |",
        "|-------|-------|-----------|-----------:|",
    ]
    key_pairs = [pair for pair in document["pairs"] if pair["entry"] is not None]
    lines += [
        f"| {pair['entry']} | {pair['a_name']}, {pair['b_name']} "
        f"| {pair['function']} ≈ {pair['other_function']} | {pair['similarity']:.2f} |"
        for pair in key_pairs
    ]
    if not key_pairs:
        lines.append("| | No pair of the key has a function with a vector on each side | | |")
    lines += [
        "",
        "## The nearest pairs outside the answer key",
        "",
        "| Items | Functions | Similarity |",
        "|-------|-----------|-----------:|",
    ]
    outside = [pair for pair in document["pairs"] if pair["entry"] is None]
    lines += [
        f"| {pair['a_name']}, {pair['b_name']} | {pair['function']} ≈ {pair['other_function']} "
        f"| {pair['similarity']:.2f} |"
        for pair in outside
    ]
    if not outside:
        lines.append("| No pair outside the key | | |")
    return "\n".join(lines) + "\n"


def write_results(folder: Path, document: dict[str, Any], names: Mapping[uuid.UUID, str]) -> Path:
    """Write recommendation.json, recommendation.md and summary.md to a new `folder`, and
    return the summary's path."""
    folder.mkdir(parents=True)
    (folder / "recommendation.json").write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "recommendation.md").write_text(
        render_recommendation(document, names), encoding="utf-8"
    )
    return write_summary(folder, names)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.decluttering.recommend",
        description="Find the item to let go of among the seed catalog, as the app does, and "
        "compare the run with the answer key. This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=date.today(),
        metavar="DATE",
        help="the date the prompts read, YYYY-MM-DD (default: today)",
    )
    parser.add_argument("--model", metavar="ID", help="the chat model (default: CHAT_MODEL)")
    parser.add_argument(
        "--reasoning-effort",
        default=DECLUTTERING_REASONING_EFFORT,
        metavar="EFFORT",
        help=f"the model's reasoning effort (default: {DECLUTTERING_REASONING_EFFORT})",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        metavar="SIMILARITY",
        help="the cosine similarity from which a function matches, 0 to 1 "
        "(default: FUNCTION_MATCH_THRESHOLD)",
    )
    args = parser.parse_args(argv)
    if args.threshold is not None and not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")
    return args


def load_inputs(eval_dir: Path) -> tuple[Collection, AnswerKey]:
    """The collection and the answer key. Raises OSError, ValueError or ValidationError."""
    collection = load_collection()
    key = load_answer_key(eval_dir / "answer_key.json", set(collection.names))
    return collection, key


def main(
    argv: list[str] | None = None, *, settings: Settings | None = None, eval_dir: Path = EVAL_DIR
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    overrides: dict[str, Any] = {}
    if args.model is not None:
        overrides["chat_model"] = args.model
    if args.threshold is not None:
        overrides["function_match_threshold"] = args.threshold
    if overrides:
        settings = settings.model_copy(update=overrides)
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    try:
        collection, key = load_inputs(eval_dir)
    except (OSError, ValueError, ValidationError) as error:
        print(f"The recommendation cannot start: {error}", file=sys.stderr)
        return 1
    configuration = describe_configuration(settings, args.reasoning_effort, eval_dir, args.today)
    counts = RequestCounts()
    log: dict[str, object] = {}
    started = time.perf_counter()
    try:
        with throwaway_database(settings) as database_settings:
            recommendation = asyncio.run(
                run_recommendation(
                    database_settings, key, args.today, args.reasoning_effort, counts, print, log
                )
            )
    except ApiError as error:
        spent = counts.cost_cents / 100
        if error.usage is not None:
            spent += error.usage.cost_cents / 100
        print(
            f"The assessment failed: {error.code} ({error.message}). Spent ${spent:.4f}",
            file=sys.stderr,
        )
        return 1
    seconds = time.perf_counter() - started
    if recommendation is None:
        print(
            f"A function has no vector, so the checks stopped. Spent ${counts.cost_cents / 100:.4f}",
            file=sys.stderr,
        )
        return 1
    comparison = recommendation.comparison(key)
    digest = configuration_hash(configuration)
    folder = results_folder(eval_dir, digest[:12])
    document = build_document(
        folder.name[:10], digest, configuration, recommendation, comparison, counts, seconds
    )
    names = collection.names
    summary = write_results(folder, document, names)
    cost = document["cost"]
    target = document["target_index"]
    print(
        f"{len(document['candidates'])} candidates, {len(document['shortlist'])} shortlisted, "
        f"{document['dropped_assessments']} assessments dropped, {seconds:.1f} s, "
        f"${cost['embeddings']['cost_usd'] + cost['assessment']['cost_usd']:.4f}"
    )
    if target is None:
        print("No target: the assessment recommends nothing.")
    else:
        entry = document["shortlist"][target - 1]
        print(f"Target: {entry['name']} ({entry['target']['assessment']['verdict']})")
    print(describe_comparison(document["comparison"], names))
    print(f"Wrote {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
