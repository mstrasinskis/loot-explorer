"""The discovery over the synthetic collection: one call of the decluttering discovery prompt on the
seed's items and the notes about the person, compared with the answer key in answer_key.json.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.decluttering.discover [--today 2026-07-15] [--model ID] [--reasoning-effort E]

The run writes results/<date>-<hash>/: discovery.json, every proposed group with its purposes,
its why and its items, and the comparison with the answer key; discovery.md, the same for
reading; and summary.md, with the comparison and the stopping rule, which the chat script
rewrites after each session. The hash is that of the configuration: the model, the prompts and
the inputs. `--today` sets the date the prompts read, so that a season can be chosen: the answer
key holds a winter coat that no trial in summer can judge.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import time
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from app import seed
from app.config import Settings
from app.decluttering.discovery import MAX_GROUPS, Discovery, discover
from app.decluttering.prompts import (
    DECLUTTERING_REASONING_EFFORT,
    DISCOVERY_OUTPUT_SCHEMA,
    DISCOVERY_PROMPT,
    SESSION_RULES,
)
from app.errors import ApiError
from evals.assistant.run import configuration_hash, inputs_hash
from evals.decluttering.collection import (
    AnswerKey,
    Collection,
    Comparison,
    compare,
    load_answer_key,
    load_collection,
)
from evals.decluttering.results import write_summary
from evals.recognition.run import results_folder

EVAL_DIR = Path(__file__).resolve().parent


def describe_configuration(
    settings: Settings, reasoning_effort: str, eval_dir: Path, today: date
) -> dict[str, Any]:
    """What decides a run's results, so that runs of different models, prompts, inputs or
    dates never share a results folder. The session rules are part of it, because the chat
    script's sessions go into the same folder."""
    inputs = [
        seed.SEED_DIR / "items.json",
        seed.SEED_DIR / "profile.json",
        eval_dir / "answer_key.json",
    ]
    discovery_prompt = DISCOVERY_PROMPT + json.dumps(DISCOVERY_OUTPUT_SCHEMA, sort_keys=True)
    return {
        "chat_model": settings.chat_model,
        "reasoning_effort": reasoning_effort,
        "max_groups": MAX_GROUPS,
        "discovery_prompt": hashlib.sha256(discovery_prompt.encode()).hexdigest(),
        "session_rules": hashlib.sha256(SESSION_RULES.encode()).hexdigest(),
        "inputs": inputs_hash(inputs),
        "today": today.isoformat(),
    }


async def run_discovery(
    settings: Settings,
    collection: Collection,
    today: date,
    reasoning_effort: str,
    log: dict[str, object],
) -> Discovery:
    """One discovery call over the collection, with no trial running."""
    async with httpx.AsyncClient() as client:
        return await discover(
            client,
            settings,
            collection.items,
            collection.profile_notes,
            [],
            today,
            log,
            reasoning_effort=reasoning_effort,
        )


def build_document(
    date_text: str,
    digest: str,
    configuration: dict[str, Any],
    result: Discovery,
    comparison: Comparison,
    seconds: float,
    collection: Collection,
) -> dict[str, Any]:
    """What discovery.json holds: the configuration, the cost, each group with its items by ID
    and by name, and the comparison with the answer key."""
    names = collection.names
    return {
        "date": date_text,
        "hash": digest,
        "configuration": configuration,
        "today": configuration["today"],
        "seconds": seconds,
        "tokens": 0 if result.usage is None else result.usage.total_tokens,
        "cost_usd": 0.0 if result.usage is None else result.usage.cost_cents / 100,
        "groups": [
            {
                "index": index,
                "title": group.title,
                "purposes": [purpose.model_dump() for purpose in group.purposes],
                "why": group.why,
                "item_ids": [str(item_id) for item_id in group.item_ids],
                "item_names": [names.get(item_id, "?") for item_id in group.item_ids],
            }
            for index, group in enumerate(result.groups, 1)
        ],
        "dropped_groups": result.dropped_groups,
        "comparison": {
            "groups": [
                {
                    "planted": match.planted.id,
                    "title": match.planted.title,
                    "found": match.found,
                    "proposed_index": match.proposed_index,
                }
                for match in comparison.groups
            ],
            "traps": [
                {
                    "trap": match.trap.id,
                    "title": match.trap.title,
                    "proposed_indexes": match.proposed_indexes,
                }
                for match in comparison.traps
            ],
        },
    }


def render_discovery(document: dict[str, Any]) -> str:
    """discovery.md: every group in full, with what the answer key says of it."""
    configuration = document["configuration"]
    comparison = document["comparison"]
    planted = {
        match["proposed_index"]: f"{match['title']} ({match['planted']}, {match['found']})"
        for match in comparison["groups"]
        if match["proposed_index"] is not None
    }
    traps: dict[int, list[str]] = {}
    for match in comparison["traps"]:
        for index in match["proposed_indexes"]:
            traps.setdefault(index, []).append(f"{match['title']} ({match['trap']})")
    lines = [
        f"# Discovery, {document['date']}",
        "",
        f"Model `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, today {document['today']}. "
        f"{len(document['groups'])} groups, {document['dropped_groups']} dropped by the mapping, "
        f"{document['seconds']:.1f} s, ${document['cost_usd']:.4f}.",
    ]
    for group in document["groups"]:
        index = group["index"]
        lines += ["", f"## {index}. {group['title']}", ""]
        if index in planted:
            lines.append(f"Planted group: {planted[index]}.")
        for trap in traps.get(index, []):
            lines.append(f"Trap inside: {trap}.")
        if index in planted or index in traps:
            lines.append("")
        lines += [
            f"- Purpose{' (inferred)' if purpose['inferred'] else ''}: {purpose['text']}"
            for purpose in group["purposes"]
        ]
        lines += ["", group["why"], "", "Items:", ""]
        lines += [
            f"- {name} (`{item_id}`)"
            for name, item_id in zip(group["item_names"], group["item_ids"], strict=True)
        ]
    if not document["groups"]:
        lines += ["", "The model proposed no group."]
    return "\n".join(lines) + "\n"


def describe_comparison(comparison: Comparison) -> str:
    found = [
        f"{match.planted.id} ({match.found}, group {match.proposed_index})"
        for match in comparison.groups
        if match.found != "none"
    ]
    missed = [match.planted.id for match in comparison.groups if match.found == "none"]
    traps = [
        f"{match.trap.id} (group {', '.join(str(i) for i in match.proposed_indexes)})"
        for match in comparison.traps
        if match.proposed_indexes
    ]
    return (
        f"Found {comparison.found} of {len(comparison.groups)} planted groups: "
        f"{', '.join(found) or 'none'}. Missed: {', '.join(missed) or 'none'}. "
        f"Traps inside a proposed group: {', '.join(traps) or 'none'}."
    )


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.decluttering.discover",
        description="Run the decluttering discovery over the seed catalog and compare its groups "
        "with the answer key. This spends OpenRouter credits.",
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
    return parser.parse_args(argv)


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
    if args.model is not None:
        settings = settings.model_copy(update={"chat_model": args.model})
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    try:
        collection, key = load_inputs(eval_dir)
    except (OSError, ValueError, ValidationError) as error:
        print(f"The discovery cannot start: {error}", file=sys.stderr)
        return 1
    configuration = describe_configuration(settings, args.reasoning_effort, eval_dir, args.today)
    log: dict[str, object] = {}
    started = time.perf_counter()
    try:
        result = asyncio.run(
            run_discovery(settings, collection, args.today, args.reasoning_effort, log)
        )
    except ApiError as error:
        cost = 0.0 if error.usage is None else error.usage.cost_cents / 100
        print(
            f"The discovery failed: {error.code} ({error.message}). Spent ${cost:.4f}",
            file=sys.stderr,
        )
        return 1
    seconds = time.perf_counter() - started
    comparison = compare(result.groups, key)
    digest = configuration_hash(configuration)
    folder = results_folder(eval_dir, digest[:12])
    document = build_document(
        folder.name[:10], digest, configuration, result, comparison, seconds, collection
    )
    folder.mkdir(parents=True)
    (folder / "discovery.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    (folder / "discovery.md").write_text(render_discovery(document), encoding="utf-8")
    summary = write_summary(folder, collection.names)
    print(
        f"{len(result.groups)} groups, {result.dropped_groups} dropped, {seconds:.1f} s, "
        f"${document['cost_usd']:.4f}"
    )
    print(describe_comparison(comparison))
    print(f"Wrote {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
