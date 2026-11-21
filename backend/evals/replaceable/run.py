"""The replaceable eval: the pairs of items that the app holds to replace each other, on the seed,
against the answer key of seed/README.md, which cases.json holds as pairs.

It makes no request. It reads the vectors that the vectors eval saved, the seed's items and
functions as EMBEDDING_MODEL embeds them, keeps them as the app stores them, 1024 8-bit integers,
and runs the app's own functions over them. Run it in backend/:

    uv run python -m evals.replaceable.run --from evals/vectors/results/<date>-<model>.npz

It measures two things, each by the same count of the answer key's pairs:

- The candidates: every pair of items that `find_replacements()` finds for either of the two, at
  the threshold of the settings and at others around it. A pair that is no candidate reaches no
  judgment, so the pairs found here are the most that anything after the search can find, and
  their number is what it would have to judge.
- The shortlist: the items that a decluttering run over the whole catalog sends to the assessment,
  by `read_candidates()` and `shortlist()`, each with its replacements, and the place of the
  items that the answer key lets go.

No model judges anything here, so the eval says what a judgment gets to see, never whether it
would be right. The report goes to results/<date>-<model>.md, never over an earlier one.
"""

import argparse
import datetime
import json
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.config import Settings
from app.decluttering.rendering import CatalogItem
from app.decluttering.shortlist import Candidate, ranked, read_candidates, shortlist
from app.models import EMBEDDING_DIMENSION
from app.search.replacements import find_replacements
from app.search.vectors import AccountVectors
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


def candidate_pairs(cases: Cases, account: AccountVectors, threshold: float) -> set[Pair]:
    """The pairs of an item with each replacement that the search finds for it."""
    pairs: set[Pair] = set()
    for item_id, item in cases.items:
        found = find_replacements(
            account, item_id, [function.text for function in item.functions], threshold=threshold
        )
        pairs |= {frozenset((item_id, replacement.item_id)) for replacement in found.items}
    return pairs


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


def catalog_items(cases: Cases) -> list[CatalogItem]:
    """The seed as decluttering reads a catalog, numbered in the seed's order, without the notes,
    which the shortlist does not read."""
    return [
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
            notes=(),
            functions=tuple(function.text for function in item.functions),
        )
        for number, (item_id, item) in enumerate(cases.items, start=1)
    ]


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
        "Every pair of items that `find_replacements()` finds for either of the two, by the "
        "threshold over the similarity of two of their functions. A pair that is no candidate "
        "reaches no judgment. The row in bold is the threshold of the settings.",
        "",
        "| Threshold | Pairs | Items in a pair | Replaceable found | Apart, a candidate "
        "| Alone, in a pair | Other pairs |",
        "|---|---|---|---|---|---|---|",
    ]
    for value in sorted({*THRESHOLDS, threshold}):
        found = score(key, candidate_pairs(cases, account, value))
        mark = "**" if value == threshold else ""
        lines.append(
            f"| {mark}{value}{mark} | {found.pairs} | {found.items} of {len(cases.items)} "
            f"| {_counts(key, found)} | {found.other} |"
        )
    pairs = candidate_pairs(cases, account, threshold)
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


def _shortlist_section(
    key: Key, cases: Cases, account: AccountVectors, threshold: float
) -> list[str]:
    names = {item_id: item.name for item_id, item in cases.items}
    candidates = read_candidates(
        account, catalog_items(cases), threshold=threshold, in_trials=(), settled=()
    )
    order = ranked(candidates)
    listed = shortlist(candidates)
    covered = sum(1 for candidate in candidates if candidate.coverage == 1)

    def replacements(candidate: Candidate) -> str:
        return ", ".join(names[found.item_id] for found in candidate.replacements.items)

    lines = [
        "## Shortlist",
        "",
        f"What a decluttering run over the whole catalog sends to the assessment at {threshold}: "
        f"of the {len(candidates)} items with a replacement, {covered} with every function "
        f"covered, the first {len(listed)} by `shortlist()`, of which no two could replace each "
        "other. The assessment sees no other item, and the session opens on one of these.",
        "",
        "| Place | Item | Functions covered | Replacements |",
        "|---|---|---|---|",
    ]
    places = {candidate.item.id: place for place, candidate in enumerate(order, start=1)}
    for candidate in listed:
        lines.append(
            f"| {places[candidate.item.id]} | {candidate.item.name} "
            f"| {candidate.coverage:.0%} | {replacements(candidate)} |"
        )
    found = score(
        key,
        {
            frozenset((candidate.item.id, replacement))
            for candidate in listed
            for replacement in candidate.replacement_ids
        },
    )
    lines += [
        "",
        "The pairs of these items with their replacements, against the answer key: "
        f"replaceable pairs {len(found.found)} of {len(key.replaceable)}, "
        f"pairs kept apart {len(found.together)} of {len(key.apart)}, "
        f"items that nothing replaces {len(found.not_alone)} of {len(key.alone)}, "
        f"and {found.other} other pairs.",
        "",
        "The items that the answer key lets go:",
        "",
        f"| Item | Place among the {len(candidates)} | On the shortlist | Replacement found |",
        "|---|---|---|---|",
    ]
    on_the_list = {candidate.item.id for candidate in listed}
    by_id = {candidate.item.id: candidate for candidate in candidates}
    for item_id, replacement in key.replaceable:
        candidate = by_id.get(item_id)
        lines.append(
            f"| {names[item_id]} | {places.get(item_id, 'none')} "
            f"| {'yes' if item_id in on_the_list else 'no'} "
            f"| {'yes' if candidate and replacement in candidate.replacement_ids else 'no'} |"
        )
    return lines


def render_report(
    key: Key,
    cases: Cases,
    vectors: dict[str, np.ndarray],
    model: str,
    threshold: float,
    source: str,
) -> str:
    account = stored_account(cases, vectors, STORED)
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
        "- **Requests:** none. No model judged a pair.",
        "",
        *_candidates_section(key, cases, account, threshold),
        "",
        *_shortlist_section(key, cases, account, threshold),
    ]
    return "\n".join(lines) + "\n"


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.replaceable.run",
        description="Count the answer key's pairs among the pairs that the search for "
        "replacements finds on the seed, and on the shortlist of a decluttering run. It makes no "
        "request.",
    )
    parser.add_argument(
        "--from",
        dest="saved",
        type=Path,
        required=True,
        help="the vectors of a run of the vectors eval, its .npz file",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    key = load_key(eval_dir)
    cases = load_cases(VECTORS_DIR)
    try:
        model, _, vectors = load_vectors(args.saved, cases)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    path = results_path(eval_dir, model)
    report = render_report(
        key, cases, vectors, model, settings.function_match_threshold, args.saved.name
    )
    path.parent.mkdir(exist_ok=True)
    path.write_text(report, encoding="utf-8")
    print(f"Written to {path.relative_to(eval_dir)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
