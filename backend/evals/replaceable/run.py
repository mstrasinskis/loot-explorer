"""The replaceable eval: the things that the app holds to replace each other, on the seed, against
the answer key of seed/README.md, which cases.json holds as pairs. It has two stages.

The first makes no request. It reads the vectors that the vectors eval saved, the seed's items and
functions as EMBEDDING_MODEL embeds them, keeps them as the app stores them, 1024 8-bit integers,
and runs the app's own `find_pairs()` over them. Run it in backend/:

    uv run python -m evals.replaceable.run --from evals/vectors/results/<date>-<model>.npz

It counts the answer key's pairs among the candidates, every pair of items that the search for
replaceable things would have the judge read, at the threshold of the settings and at others
around it. A pair that is no candidate reaches no judgment, so the pairs found here are the most
that the judge can find, and their number is what it has to read.

The second stage is the judge, and it spends OpenRouter credits, so only the author runs it:

    uv run python -m evals.replaceable.run --from <the same file> --judge --max-cost-usd 1

It sends the candidates at the threshold of the settings to the judge of the search,
`app/decluttering/judgment.py`, in the search's calls and rounds, with the seed's notes about the
person, and compares the verdicts and the groups that the code forms from them with the answer
key. It also says what the calls billed and how long each round took, which the search's numbers
rest on (docs/backlog.md).

The report goes to results/<date>-<model>.md, never over an earlier one.
"""

import argparse
import asyncio
import datetime
import json
import math
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from app.config import Settings
from app.decluttering.groups import form_groups
from app.decluttering.judgment import (
    JUDGE_TUNINGS,
    PAIRS_PER_CALL,
    Catalog,
    Verdict,
    judge,
)
from app.decluttering.rendering import CatalogItem, CatalogNote
from app.decluttering.search import CONCURRENT_CALLS, batches_of
from app.errors import ApiError
from app.llm.tuning import tuned_for, tuning_model
from app.models import EMBEDDING_DIMENSION
from app.search import replacements
from app.search.replacements import find_pairs
from app.search.vectors import AccountVectors
from app.seed import read_seed_profile
from evals.vectors.run import (
    Cases,
    Format,
    load_cases,
    load_vectors,
    results_path,
    stored_account,
)

EVAL_DIR = Path(__file__).resolve().parent
# The vectors eval's cases, which say what the saved vectors were made from
VECTORS_DIR = EVAL_DIR.parent / "vectors"
# The format that the app keeps, `quantize()` of app/search/vectors.py
STORED = Format(EMBEDDING_DIMENSION, "int8")
THRESHOLDS = (0.7, 0.75, 0.8, 0.85, 0.9)

Pair = frozenset[uuid.UUID]


@dataclass(frozen=True)
class Key:
    """The answer key, as pairs of seed items."""

    # The pairs that replace each other: the item that the answer key lets go, then the one that
    # replaces it
    replaceable: list[tuple[uuid.UUID, uuid.UUID]]
    # The pairs that look alike and do not replace each other
    apart: list[tuple[uuid.UUID, uuid.UUID]]
    # The items that nothing replaces
    alone: list[uuid.UUID]

    @property
    def labelled(self) -> set[Pair]:
        return {frozenset(pair) for pair in (*self.replaceable, *self.apart)}


def load_key(eval_dir: Path) -> Key:
    cases = json.loads((eval_dir / "cases.json").read_text(encoding="utf-8"))
    return Key(
        replaceable=[
            (uuid.UUID(case["item"]), uuid.UUID(case["replacement"]))
            for case in cases["replaceable"]
        ],
        apart=[
            (uuid.UUID(case["items"][0]), uuid.UUID(case["items"][1])) for case in cases["apart"]
        ],
        alone=[uuid.UUID(case["item"]) for case in cases["alone"]],
    )


@dataclass(frozen=True)
class Score:
    """A set of pairs against the answer key."""

    pairs: int
    # The items in at least one pair
    items: int
    # The replaceable pairs among the pairs, and the rest of them
    found: list[tuple[uuid.UUID, uuid.UUID]]
    missed: list[tuple[uuid.UUID, uuid.UUID]]
    # The pairs kept apart that are among the pairs
    together: list[tuple[uuid.UUID, uuid.UUID]]
    # The items that nothing replaces that are in a pair
    not_alone: list[uuid.UUID]
    # The pairs that the answer key says nothing of
    other: int


def score(key: Key, pairs: set[Pair]) -> Score:
    in_a_pair = {item_id for pair in pairs for item_id in pair}
    not_alone = [item_id for item_id in key.alone if item_id in in_a_pair]
    of_the_key = key.labelled | {pair for pair in pairs if pair & set(not_alone)}
    return Score(
        pairs=len(pairs),
        items=len(in_a_pair),
        found=[pair for pair in key.replaceable if frozenset(pair) in pairs],
        missed=[pair for pair in key.replaceable if frozenset(pair) not in pairs],
        together=[pair for pair in key.apart if frozenset(pair) in pairs],
        not_alone=not_alone,
        other=len(pairs - of_the_key),
    )


def candidate_pairs(account: AccountVectors, threshold: float) -> set[Pair]:
    """The pairs of items that the search has the judge read."""
    return {
        frozenset((pair.first, pair.second)) for pair in find_pairs(account, threshold=threshold)
    }


def nearest_functions(
    account: AccountVectors, first: uuid.UUID, second: uuid.UUID
) -> tuple[float, str, str]:
    """The two functions, one of each item, that lie nearest to each other, with their cosine
    similarity."""
    rows = list(account.function_rows[first].values())
    others = list(account.function_rows[second].values())
    similarities = account.functions[rows] @ account.functions[others].T
    row, other = divmod(int(similarities.argmax()), len(others))
    return (
        float(similarities[row, other]),
        account.function_texts[rows[row]],
        account.function_texts[others[other]],
    )


def seed_catalog(cases: Cases) -> Catalog:
    """The seed as the judge reads a catalog: the items numbered in the seed's order, with their
    notes and their functions, and the seed's notes about the person."""
    items = [
        CatalogItem(
            id=item_id,
            number=number,
            name=item.name,
            category=item.category,
            colors=tuple(item.colors),
            stored_in=uuid.UUID(item.stored_in) if item.stored_in else None,
            is_container=item.is_container,
            days_between_uses=item.days_between_uses,
            purchase_price=item.purchase_price,
            annual_upkeep=item.annual_upkeep,
            notes=tuple(CatalogNote(note.text, note.related_item_id) for note in item.notes),
            functions=tuple(function.text for function in item.functions),
        )
        for number, (item_id, item) in enumerate(cases.items, start=1)
    ]
    person = [CatalogNote(note.text, note.related_item_id) for note in read_seed_profile().notes]
    return Catalog.of(items, person)


def _counts(key: Key, found: Score) -> str:
    return (
        f"{len(found.found)} of {len(key.replaceable)} "
        f"| {len(found.together)} of {len(key.apart)} "
        f"| {len(found.not_alone)} of {len(key.alone)}"
    )


def _candidates_section(
    key: Key, cases: Cases, account: AccountVectors, threshold: float
) -> list[str]:
    names = {item_id: item.name for item_id, item in cases.items}
    lines = [
        "## Candidates",
        "",
        "Every pair of items that `find_pairs()` proposes, by the threshold over the similarity "
        "of two of their functions. A pair that is no candidate reaches no judgment. The row in "
        "bold is the threshold of the settings.",
        "",
        "| Threshold | Pairs | Items in a pair | Replaceable found | Apart, a candidate "
        "| Alone, in a pair | Other pairs |",
        "|---|---|---|---|---|---|---|",
    ]
    for value in sorted({*THRESHOLDS, threshold}):
        found = score(key, candidate_pairs(account, value))
        mark = "**" if value == threshold else ""
        lines.append(
            f"| {mark}{value}{mark} | {found.pairs} | {found.items} of {len(cases.items)} "
            f"| {_counts(key, found)} | {found.other} |"
        )
    pairs = candidate_pairs(account, threshold)
    lines += [
        "",
        f"The pairs of the answer key, with the two functions that lie nearest, and whether the "
        f"pair is a candidate at {threshold}:",
        "",
        "| Answer key | Pair | Nearest functions | Similarity | Candidate |",
        "|---|---|---|---|---|",
    ]
    for label, labelled in (("replaceable", key.replaceable), ("apart", key.apart)):
        for first, second in labelled:
            similarity, function, other = nearest_functions(account, first, second)
            candidate = "yes" if frozenset((first, second)) in pairs else "no"
            lines.append(
                f"| {label} | {names[first]}, {names[second]} | {function} ~ {other} "
                f"| {similarity:.2f} | {candidate} |"
            )
    for item_id in key.alone:
        partners = [next(iter(pair - {item_id})) for pair in pairs if item_id in pair]
        nearest = {partner: nearest_functions(account, item_id, partner) for partner in partners}
        for partner in sorted(partners, key=lambda partner: (-nearest[partner][0], names[partner])):
            similarity, function, other = nearest[partner]
            lines.append(
                f"| alone | {names[item_id]}, {names[partner]} | {function} ~ {other} "
                f"| {similarity:.2f} | yes |"
            )
        if not partners:
            lines.append(f"| alone | {names[item_id]} | | | no |")
    return lines


@dataclass(frozen=True)
class Call:
    """One call of the judge."""

    round: int
    pairs: int
    judged: int
    # The verdicts that named no pair of the call, or one twice
    dropped: int
    seconds: float
    cost_usd: float
    error: str | None


@dataclass
class Judging:
    """What the judge said of the candidates."""

    model: str
    # The candidates, the nearest first, as the search would judge them
    pairs: list[replacements.Pair]
    verdicts: dict[tuple[uuid.UUID, uuid.UUID], Verdict] = field(default_factory=dict)
    calls: list[Call] = field(default_factory=list)
    round_seconds: list[float] = field(default_factory=list)
    stopped_at_cost_cap: bool = False

    @property
    def spent_usd(self) -> float:
        return sum(call.cost_usd for call in self.calls)

    def waits(self, first: uuid.UUID, second: uuid.UUID) -> bool:
        """Whether the two are a candidate that the judge gave no verdict of."""
        first, second = sorted((first, second))
        is_candidate = any((pair.first, pair.second) == (first, second) for pair in self.pairs)
        return is_candidate and (first, second) not in self.verdicts

    def goes(self, item_id: uuid.UUID, other: uuid.UUID) -> bool | None:
        """Whether the verdict of the two says that `item_id` could go, or None without one."""
        first, second = sorted((item_id, other))
        verdict = self.verdicts.get((first, second))
        if verdict is None:
            return None
        return verdict.first_can_go if item_id == first else verdict.second_can_go

    def words(self, item_id: uuid.UUID, other: uuid.UUID) -> tuple[str, str, str] | None:
        """What the verdict of the two says in words: the job that they share, what only
        `item_id` does and what only `other` does, or None without one."""
        first, second = sorted((item_id, other))
        verdict = self.verdicts.get((first, second))
        if verdict is None:
            return None
        if item_id == first:
            return verdict.job, verdict.first_only, verdict.second_only
        return verdict.job, verdict.second_only, verdict.first_only


async def run_judge(
    settings: Settings,
    model: str,
    pairs: list[replacements.Pair],
    catalog: Catalog,
    max_cost_usd: float,
) -> Judging:
    """Send the pairs to the judge as a search does, PAIRS_PER_CALL a call and CONCURRENT_CALLS
    calls a round, until the spend reaches the cap: no round starts after it."""
    judging = Judging(model, pairs)
    batches = batches_of(pairs, catalog)

    async def one_call(
        client: httpx.AsyncClient, number: int, batch: list[replacements.Pair]
    ) -> None:
        started = time.perf_counter()
        judged, dropped, cost_cents, error = 0, 0, 0.0, None
        try:
            answer = await judge(client, settings, batch, catalog, model=model)
        except ApiError as failure:
            error = failure.code
            cost_cents = failure.usage.cost_cents if failure.usage else 0.0
        else:
            judging.verdicts.update(answer.verdicts)
            judged, dropped = len(answer.verdicts), answer.dropped
            cost_cents = answer.usage.cost_cents if answer.usage else 0.0
        seconds = time.perf_counter() - started
        judging.calls.append(
            Call(number, len(batch), judged, dropped, round(seconds, 1), cost_cents / 100, error)
        )

    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        for number, start in enumerate(range(0, len(batches), CONCURRENT_CALLS), start=1):
            if judging.spent_usd >= max_cost_usd:
                judging.stopped_at_cost_cap = True
                break
            started = time.perf_counter()
            calls = batches[start : start + CONCURRENT_CALLS]
            await asyncio.gather(*(one_call(client, number, batch) for batch in calls))
            seconds = time.perf_counter() - started
            judging.round_seconds.append(round(seconds, 1))
            judged = sum(call.judged for call in judging.calls if call.round == number)
            print(
                f"round {number}: {len(calls)} calls, {judged} pairs judged, {seconds:.0f} s, "
                f"${judging.spent_usd:.4f} spent so far"
            )
    return judging


@dataclass(frozen=True)
class Verdicts:
    """The verdicts against the answer key: of each kind, the cases that came out as the key has
    them, and the key's pairs that are candidates without a verdict."""

    replaceable_right: int
    apart_right: int
    alone_right: int
    waiting: int


def compare(key: Key, judging: Judging) -> Verdicts:
    """Count the verdicts against the key: a replaceable pair is right when the item that the key
    lets go could go, a pair kept apart when neither item could, which a pair that is no
    candidate meets too, and an item that nothing replaces when no verdict lets it go."""
    return Verdicts(
        replaceable_right=sum(
            1 for item_id, other in key.replaceable if judging.goes(item_id, other)
        ),
        apart_right=sum(
            1
            for first, second in key.apart
            if not judging.waits(first, second)
            and not judging.goes(first, second)
            and not judging.goes(second, first)
        ),
        alone_right=sum(1 for item_id in key.alone if not _lets_go(judging, item_id)),
        waiting=sum(1 for pair in (*key.replaceable, *key.apart) if judging.waits(*pair)),
    )


def _lets_go(judging: Judging, item_id: uuid.UUID) -> list[uuid.UUID]:
    """The items for which a verdict lets `item_id` go."""
    partners = []
    for pair in judging.pairs:
        if item_id in (pair.first, pair.second):
            other = pair.second if item_id == pair.first else pair.first
            if judging.goes(item_id, other):
                partners.append(other)
    return partners


def _verdict_words(
    judging: Judging, names: dict[uuid.UUID, str], pair: tuple[uuid.UUID, uuid.UUID]
) -> str:
    first, second = pair
    if judging.waits(first, second):
        return "not judged"
    goes = judging.goes(first, second), judging.goes(second, first)
    if goes[0] is None:
        return "no candidate"
    if goes == (True, True):
        return "either could go"
    if goes == (False, False):
        return "neither could go"
    return f"{names[first] if goes[0] else names[second]} could go"


def _cell(text: str) -> str:
    """A text of the judge's as a table's cell."""
    return text.replace("|", "\\|") or "nothing"


def _verdicts_section(key: Key, cases: Cases, judging: Judging, threshold: float) -> list[str]:
    names = {item_id: item.name for item_id, item in cases.items}
    calls = judging.calls
    failed = [call for call in calls if call.error is not None]
    judged = len(judging.verdicts)
    seconds = sorted(call.seconds for call in calls)
    links = [
        pair
        for pair in judging.pairs
        if judging.goes(pair.first, pair.second) or judging.goes(pair.second, pair.first)
    ]
    lines = [
        "## Verdicts",
        "",
        f"The judge read {judged} of the {len(judging.pairs)} candidates at {threshold}, in "
        f"{len(calls)} {'call' if len(calls) == 1 else 'calls'} of up to {PAIRS_PER_CALL} pairs, "
        f"{len(failed)} of them failed, in rounds of up to {CONCURRENT_CALLS} calls. In "
        f"{len(links)} of the judged pairs an item could go."
        + (" The run stopped at the cost cap." if judging.stopped_at_cost_cap else ""),
        "",
        f"- **Spent:** ${judging.spent_usd:.4f}"
        + (f", ${judging.spent_usd / judged:.5f} a judged pair" if judged else ""),
        "- **Rounds:** " + (", ".join(f"{value:g} s" for value in judging.round_seconds) or "none"),
        "- **Calls:** "
        + (
            f"median {seconds[len(seconds) // 2]:g} s, longest {seconds[-1]:g} s"
            if seconds
            else "none"
        ),
    ]
    if failed:
        errors = sorted({call.error for call in failed if call.error})
        lines.append(f"- **Failed calls:** {', '.join(errors)}")
    dropped = sum(call.dropped for call in calls)
    if dropped:
        lines.append(f"- **Verdicts that named no pair of their call, or one twice:** {dropped}")
    lines += [
        "",
        "The answer key against the verdicts. A replaceable pair is right when the item that "
        "the key lets go, the first of the pair, could go; a pair kept apart when neither item "
        "could, which a pair that is no candidate meets too; and an item that nothing replaces "
        "when no verdict lets it go.",
        "",
        "| Answer key | Pair | Verdict | Right |",
        "|---|---|---|---|",
    ]
    for item_id, other in key.replaceable:
        right = "yes" if judging.goes(item_id, other) else "no"
        lines.append(
            f"| replaceable | {names[item_id]}, {names[other]} "
            f"| {_verdict_words(judging, names, (item_id, other))} | {right} |"
        )
    for first, second in key.apart:
        words = _verdict_words(judging, names, (first, second))
        right = "yes" if words in ("no candidate", "neither could go") else "no"
        lines.append(f"| apart | {names[first]}, {names[second]} | {words} | {right} |")
    for item_id in key.alone:
        partners = _lets_go(judging, item_id)
        for partner in partners:
            lines.append(
                f"| alone | {names[item_id]}, {names[partner]} | {names[item_id]} could go | no |"
            )
        if not partners:
            lines.append(f"| alone | {names[item_id]} | never the one to go | yes |")
    lines += ["", _right(key, compare(key, judging))]
    written = [
        (pair, words)
        for pair in (*key.replaceable, *key.apart)
        if (words := judging.words(*pair)) is not None
    ]
    if written:
        lines += [
            "",
            "What the judge wrote of the key's pairs, which says why a verdict came out as it "
            "did: the job that the two share, and what only each of them does.",
            "",
            "| Pair | Job | Only the first | Only the second |",
            "|---|---|---|---|",
        ]
        for (first, second), words in written:
            cells = " | ".join(_cell(text) for text in words)
            lines.append(f"| {names[first]}, {names[second]} | {cells} |")
    return lines


def _right(key: Key, found: Verdicts) -> str:
    """The count of the verdicts against the key, in a sentence."""
    return (
        f"Right: {found.replaceable_right} of the {len(key.replaceable)} replaceable pairs, "
        f"{found.apart_right} of the {len(key.apart)} pairs kept apart, and {found.alone_right} "
        f"of the {len(key.alone)} {'item' if len(key.alone) == 1 else 'items'} that nothing "
        "replaces."
        + (
            f" {found.waiting} of the answer key's pairs are candidates that the judge gave no "
            "verdict of."
            if found.waiting
            else ""
        )
    )


def _groups_section(key: Key, cases: Cases, judging: Judging) -> list[str]:
    names = {item_id: item.name for item_id, item in cases.items}
    judged = [
        (pair, judging.verdicts[pair.first, pair.second])
        for pair in judging.pairs
        if (pair.first, pair.second) in judging.verdicts
    ]
    groups = form_groups(judged)
    lines = [
        "## Groups",
        "",
        f"The {len(groups)} {'group' if len(groups) == 1 else 'groups'} that the code forms from "
        "the verdicts, the nearest first, as a search over the whole seed with no item marked "
        "would hold them. An item in bold could go.",
        "",
        "| Job | Items |",
        "|---|---|",
    ]
    for group in groups:
        items = ", ".join(
            f"**{names[item.item_id]}**" if item.can_go else names[item.item_id]
            for item in group.items
        )
        lines.append(f"| {group.job} | {items} |")
    together = {item.item_id: number for number, group in enumerate(groups) for item in group.items}
    in_one = sum(
        1
        for first, second in key.replaceable
        if first in together and together[first] == together.get(second)
    )
    # The pairs of the key's table above: the labelled ones, and those of an item that nothing
    # replaces
    labelled, alone = key.labelled, set(key.alone)
    other = [
        (pair, verdict)
        for pair, verdict in judged
        if (verdict.first_can_go or verdict.second_can_go)
        and frozenset((pair.first, pair.second)) not in labelled
        and not {pair.first, pair.second} & alone
    ]
    lines += [
        "",
        f"{in_one} of the {len(key.replaceable)} replaceable pairs of the answer key stand in one "
        "group.",
        "",
        f"The {len(other)} judged pairs in which an item could go and of which the answer key "
        "says nothing, for the author to read: the key labels only what the seed plants.",
        "",
        "| Pair | Could go | Job | Similarity |",
        "|---|---|---|---|",
    ]
    for pair, verdict in other:
        going = [
            names[item_id]
            for item_id, goes in (
                (pair.first, verdict.first_can_go),
                (pair.second, verdict.second_can_go),
            )
            if goes
        ]
        lines.append(
            f"| {names[pair.first]}, {names[pair.second]} | {' and '.join(going)} "
            f"| {verdict.job} | {pair.similarity:.2f} |"
        )
    return lines


def render_report(
    key: Key,
    cases: Cases,
    account: AccountVectors,
    model: str,
    threshold: float,
    source: str,
    judging: Judging | None = None,
) -> str:
    functions = sum(len(item.functions) for _, item in cases.items)
    lines = [
        f"# Replaceable eval, {datetime.date.today().isoformat()}",
        "",
        f"- **Vectors:** {model}, from `{source}` of the vectors eval, as the app stores them, "
        f"{STORED.dimensions} 8-bit integers",
        f"- **Catalog:** the {len(cases.items)} seed items with {functions} functions",
        f"- **Answer key:** {len(key.replaceable)} pairs that replace each other, "
        f"{len(key.apart)} pairs that look alike and are kept apart, and {len(key.alone)} "
        f"{'item' if len(key.alone) == 1 else 'items'} that nothing replaces, from the answer "
        "key of `seed/README.md`",
        f"- **Threshold of the settings:** {threshold}",
    ]
    if judging is None:
        lines.append("- **Requests:** none. No model judged a pair.")
    else:
        # A model without a tuning of its own judges under the default chat model's prompt,
        # at the model's own effort.
        tuned = tuning_model(JUDGE_TUNINGS, judging.model)
        tuning = tuned_for(JUDGE_TUNINGS, judging.model)
        prompt = "the prompt" if tuned == judging.model else f"the prompt of {tuned}"
        effort = tuning.reasoning_effort or "the model's own"
        lines += [
            f"- **Judge:** {judging.model}, version {tuning.version} of {prompt}, reasoning "
            f"effort {effort}, with the seed's notes about the person",
            f"- **Requests:** {len(judging.calls)} to the judge, ${judging.spent_usd:.4f} spent",
        ]
    lines += ["", *_candidates_section(key, cases, account, threshold)]
    if judging is not None:
        lines += ["", *_verdicts_section(key, cases, judging, threshold)]
        lines += ["", *_groups_section(key, cases, judging)]
    return "\n".join(lines) + "\n"


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.replaceable.run",
        description="Count the answer key's pairs among the pairs that the search for "
        "replaceable things proposes on the seed, which makes no request, and with --judge have "
        "the judge read them, which spends OpenRouter credits.",
    )
    parser.add_argument(
        "--from",
        dest="saved",
        type=Path,
        required=True,
        help="the vectors of a run of the vectors eval, its .npz file",
    )
    parser.add_argument(
        "--judge",
        action="store_true",
        help="send the candidates to the judge and compare its verdicts with the answer key",
    )
    parser.add_argument("--model", help="the model that judges (default CHAT_MODEL)")
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        help="with --judge: start no further round once the spend reaches this",
    )
    args = parser.parse_args(argv)
    if args.judge:
        if args.max_cost_usd is None:
            parser.error("--judge needs --max-cost-usd")
        if not (math.isfinite(args.max_cost_usd) and args.max_cost_usd > 0):
            parser.error("--max-cost-usd must be positive")
    elif args.model is not None or args.max_cost_usd is not None:
        parser.error("--model and --max-cost-usd go with --judge")
    return args


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if args.judge and not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    key = load_key(eval_dir)
    cases = load_cases(VECTORS_DIR)
    try:
        model, _, vectors = load_vectors(args.saved, cases)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    threshold = settings.function_match_threshold
    account = stored_account(cases, vectors, STORED)
    judging, name = None, model
    if args.judge:
        judge_model = args.model or settings.chat_model
        pairs = find_pairs(account, threshold=threshold)
        judging = asyncio.run(
            run_judge(settings, judge_model, pairs, seed_catalog(cases), args.max_cost_usd)
        )
        name = f"{model}-judged-by-{judge_model}"
    path = results_path(eval_dir, name)
    report = render_report(key, cases, account, model, threshold, args.saved.name, judging)
    path.parent.mkdir(exist_ok=True)
    path.write_text(report, encoding="utf-8")
    if judging is not None:
        print(
            _right(key, compare(key, judging))
            + f" ${judging.spent_usd:.4f} spent"
            + (", stopped at the cost cap." if judging.stopped_at_cost_cap else ".")
        )
    print(f"Written to {path.relative_to(eval_dir)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
