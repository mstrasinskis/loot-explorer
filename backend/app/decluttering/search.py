"""The search for replaceable things (docs/adr/0036-decluttering-in-the-chat.md): the vectors of
the functions propose pairs of items, the judge says of every pair whether either item could go,
and the code forms the groups. The verdicts are kept, so a search judges only the pairs that are
new, a bounded number of them, and says how many wait for the next one. The judge's calls run in
rounds, and a round's verdicts are stored once its calls have ended, so that no transaction is
open while a model call runs (ADR-0033)."""

import asyncio
import json
import logging
import math
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings
from app.crypto import Key
from app.db import SessionFactory
from app.decluttering.catalog import read_catalog
from app.decluttering.groups import Group, form_groups
from app.decluttering.judgment import PAIRS_PER_CALL, Catalog, Verdict, input_hash, judge
from app.decluttering.rendering import CatalogItem
from app.decluttering.verdicts import PairKey, StoredVerdict, read_verdicts, store_verdicts
from app.errors import ApiError, ErrorCode
from app.schemas import Usage
from app.search.replacements import Pair, find_pairs
from app.search.vectors import AccountVectors, read_function_embeddings

logger = logging.getLogger(__name__)

# The judge's calls of one round, which run at once
CONCURRENT_CALLS = 6
# The new pairs that one search judges, the nearest first: twelve calls, two rounds. The rest
# wait for the next search, so that the first search over a large catalog has a bound.
MAX_PAIRS_PER_SEARCH = 240
# The whole judging of one search. What it judged by then is kept and shown.
SEARCH_TIMEOUT_SECONDS = 180
# The groups that a search returns, the nearest first, with the count of the rest
MAX_GROUPS = 12
# What a round takes, for the estimate that the chat shows. A guess, until a run measures it
# (docs/backlog.md).
SECONDS_PER_ROUND = 45


@dataclass(frozen=True)
class Progress:
    """Where a search stands: the pairs it set out to compare, those it has compared, and about
    how many seconds it still takes."""

    pairs_total: int
    pairs_compared: int
    seconds_left: int


@dataclass(frozen=True)
class Found:
    """What a search found: the groups, MAX_GROUPS at most, with the number of the groups beyond
    them, and the items of the catalog by their IDs, for the groups' names. `pairs_judged` are
    the pairs that this search judged, `pairs_known` those whose verdict was stored,
    `pairs_waiting` those still without one, beyond the search's bound or in a call that failed
    or ran out of time, and `failed_calls` the judge's calls that failed."""

    groups: list[Group]
    more_groups: int
    items: Mapping[uuid.UUID, CatalogItem]
    pairs_judged: int
    pairs_known: int
    pairs_waiting: int
    failed_calls: int


def candidate_pairs(
    vectors: AccountVectors,
    items: Sequence[CatalogItem],
    threshold: float,
    scope: Collection[uuid.UUID] | None = None,
) -> list[Pair]:
    """The pairs that a search judges, the nearest first: every two items with functions that
    reach `threshold`, with `scope` those that hold an item of it. An item in question is left
    out, because the person has put the question already, and so is a pair of two loved items,
    of which neither would be offered."""
    marks = {item.id: item.mark for item in items}
    in_question = {item_id for item_id, mark in marks.items() if mark == "in_question"}
    pairs = find_pairs(vectors, threshold=threshold, items=scope, excluded=in_question)
    return [
        pair
        for pair in pairs
        if pair.first in marks
        and pair.second in marks
        and not marks[pair.first] == marks[pair.second] == "loved"
    ]


def batches_of(pairs: Sequence[Pair], catalog: Catalog) -> list[list[Pair]]:
    """The pairs in the judge's calls, PAIRS_PER_CALL each, in the order of their items'
    numbers, so that a call reads the pairs of an item together and lists fewer items."""

    def numbers(pair: Pair) -> tuple[int, int]:
        first, second = catalog.items[pair.first].number, catalog.items[pair.second].number
        return min(first, second), max(first, second)

    ordered = sorted(pairs, key=numbers)
    return [
        ordered[start : start + PAIRS_PER_CALL] for start in range(0, len(ordered), PAIRS_PER_CALL)
    ]


def _ignore_progress(progress: Progress) -> None:
    pass


def _ignore_billed(usage: Usage, error_code: ErrorCode | None) -> None:
    pass


async def find_replaceable(
    sessionmaker: SessionFactory,
    key: Key,
    account_id: uuid.UUID,
    client: httpx.AsyncClient,
    settings: Settings,
    embedding_model: str,
    *,
    scope: Collection[uuid.UUID] | None = None,
    on_progress: Callable[[Progress], None] = _ignore_progress,
    on_billed: Callable[[Usage, ErrorCode | None], None] = _ignore_billed,
) -> Found:
    """Search the account's catalog, or with `scope` the pairs that hold an item of it, for the
    items that could replace each other.

    The stored verdicts answer the pairs they still fit. The judge gets the rest, the nearest
    MAX_PAIRS_PER_SEARCH of them, in calls of PAIRS_PER_CALL, in rounds of CONCURRENT_CALLS,
    within SEARCH_TIMEOUT_SECONDS. A round's verdicts are stored as it ends, in a transaction of
    their own, also when the search is cut short or cancelled, which then loses only the calls
    still running. A round whose every call failed ends the judging: the next would fail too.
    `on_progress` gets the search's state as the judging starts and after each call, and
    `on_billed` what each call billed, with the error code of a failed one.

    Raises ApiError, the first call's, when the judge's calls failed and none judged a pair.
    """
    async with sessionmaker() as session:
        items, person = await read_catalog(session, key, account_id)
        vectors = await read_function_embeddings(session, key, account_id, embedding_model)
        stored = await read_verdicts(session, key, account_id)
    catalog = Catalog.of(items, person)
    pairs = candidate_pairs(vectors, items, settings.function_match_threshold, scope)
    hashes = {
        (pair.first, pair.second): input_hash(pair, catalog, settings.chat_model) for pair in pairs
    }
    verdicts: dict[PairKey, Verdict] = {}
    new: list[Pair] = []
    for pair in pairs:
        known = stored.get((pair.first, pair.second))
        if known is not None and known.input_hash == hashes[pair.first, pair.second]:
            verdicts[pair.first, pair.second] = known.verdict
        else:
            new.append(pair)
    known_count = len(verdicts)
    to_judge = new[:MAX_PAIRS_PER_SEARCH]
    batches = batches_of(to_judge, catalog)

    loop = asyncio.get_running_loop()
    started = loop.time()
    failures: list[ApiError] = []
    calls_ended = 0

    def report() -> None:
        rounds = math.ceil((len(batches) - calls_ended) / CONCURRENT_CALLS)
        time_left = max(0.0, started + SEARCH_TIMEOUT_SECONDS - loop.time())
        seconds_left = min(rounds * SECONDS_PER_ROUND, math.ceil(time_left))
        on_progress(Progress(len(to_judge), len(verdicts) - known_count, seconds_left))

    async def judge_batch(batch: list[Pair], fresh: dict[PairKey, Verdict]) -> None:
        nonlocal calls_ended
        try:
            judged = await judge(client, settings, batch, catalog)
        except ApiError as error:
            if error.usage is not None:
                on_billed(error.usage, error.code)
            failures.append(error)
        else:
            if judged.usage is not None:
                on_billed(judged.usage, None)
            fresh.update(judged.verdicts)
            verdicts.update(judged.verdicts)
        calls_ended += 1
        report()

    async def judge_round(calls: list[list[Pair]]) -> None:
        fresh: dict[PairKey, Verdict] = {}
        try:
            async with asyncio.TaskGroup() as tasks:
                for batch in calls:
                    tasks.create_task(judge_batch(batch, fresh))
        finally:
            # Also for a round that the time limit or a cancellation ended: its calls that
            # returned were billed, and their verdicts are kept.
            await _store(sessionmaker, key, account_id, fresh, hashes)

    if batches:
        report()
        try:
            async with asyncio.timeout(SEARCH_TIMEOUT_SECONDS):
                for start in range(0, len(batches), CONCURRENT_CALLS):
                    calls = batches[start : start + CONCURRENT_CALLS]
                    failed_before = len(failures)
                    await judge_round(calls)
                    if len(failures) - failed_before == len(calls):
                        break
        except TimeoutError:
            # The calls still running were cancelled, and their pairs wait for the next search.
            pass
        except ExceptionGroup as errors:
            raise errors.exceptions[0] from None
    judged_count = len(verdicts) - known_count
    if failures and not judged_count:
        raise failures[0]
    loved = {item.id for item in items if item.mark == "loved"}
    groups = form_groups(
        (
            (pair, verdicts[pair.first, pair.second])
            for pair in pairs
            if (pair.first, pair.second) in verdicts
        ),
        loved,
    )
    return Found(
        groups=groups[:MAX_GROUPS],
        more_groups=max(0, len(groups) - MAX_GROUPS),
        items=catalog.items,
        pairs_judged=judged_count,
        pairs_known=known_count,
        pairs_waiting=len(new) - judged_count,
        failed_calls=len(failures),
    )


async def _store(
    sessionmaker: SessionFactory,
    key: Key,
    account_id: uuid.UUID,
    verdicts: Mapping[PairKey, Verdict],
    hashes: Mapping[PairKey, str],
) -> None:
    """Keep a round's verdicts for the later searches. A write that fails loses only that: the
    search still uses the verdicts, and the next one judges the pairs again."""
    if not verdicts:
        return
    kept = {pair: StoredVerdict(verdict, hashes[pair]) for pair, verdict in verdicts.items()}
    try:
        async with sessionmaker() as session:
            await store_verdicts(session, key, account_id, kept, datetime.now(UTC))
            await session.commit()
    except SQLAlchemyError as error:
        fields = {"error": type(error).__name__, "pair_count": len(kept)}
        logger.warning("pair verdicts not stored %s", json.dumps(fields))
