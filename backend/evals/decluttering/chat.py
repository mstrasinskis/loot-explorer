"""A decluttering session on one item of a recommendation run's shortlist, as a chat in the
terminal: the app's session agent leads under the session rules of app/decluttering/prompts.py,
the author answers as the owner from seed/profile.json, and the transcript is recorded with each
turn's fields.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/, after
the recommendation:

    uv run python -m evals.decluttering.chat [INDEX] [--results FOLDER] [--today DATE]
        [--model ID] [--reasoning-effort E] [--max-turns N]

INDEX is the number of an item in the shortlist of the recommendation's summary.md, the target
by default, and the results folder is the newest unless `--results` names one. The session is
on the item as the run saw it, with its replacements and its assessment. Each turn prints the
reply, the question, the notes the agent saved and the trials it started. The answer goes on
the next line; `/end` or the end of the input ends the session. The run writes
session-<index>.json and session-<index>.md, the transcript with the record of the session to
fill in, to the results folder, and rewrites its summary.md.

The agent's tools write the collection in memory, not the database: a note or a trial shows in
the next turn's prompt, as it would in the app, and is gone with the run.
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import ValidationError

from app.assistant.tools import Trace
from app.catalog.fields import MAX_NOTES_PER_ITEM, MAX_NOTES_PER_PERSON
from app.catalog.notes import NotesFull
from app.catalog.schemas import NoteInput
from app.config import Settings
from app.decluttering.agent import (
    MODEL_CALL_TIMEOUT_SECONDS,
    OPENING,
    Catalog,
    run_turn,
    turn_message,
)
from app.decluttering.prompts import DECLUTTERING_REASONING_EFFORT
from app.decluttering.rendering import ActiveTrial, CatalogItem, CatalogNote
from app.decluttering.schemas import DeclutteringTurn, Target
from app.decluttering.tools import StartedTrial
from app.errors import ApiError
from app.llm.chat import build_chat_model
from evals.decluttering.collection import Collection, load_collection
from evals.decluttering.recommend import EVAL_DIR
from evals.decluttering.results import latest_results, session_file_name, write_summary


@dataclass
class RecordingWriter:
    """Where the script's agent writes: the collection in memory. A note joins its item's notes
    or the person's, a trial the active trials, and the next turn's prompt shows them."""

    items: dict[uuid.UUID, CatalogItem]
    profile_notes: list[CatalogNote]
    today: date
    trials: list[ActiveTrial] = field(default_factory=list)

    def catalog(self) -> Catalog:
        return Catalog(list(self.items.values()), self.profile_notes, self.trials)

    async def save_note(self, item_id: uuid.UUID | None, note: NoteInput) -> None:
        saved = CatalogNote(note.text, note.related_item_id)
        if item_id is None:
            if saved in self.profile_notes:
                return
            if len(self.profile_notes) >= MAX_NOTES_PER_PERSON:
                raise NotesFull
            self.profile_notes.append(saved)
            return
        item = self.items[item_id]
        if saved in item.notes:
            return
        if len(item.notes) >= MAX_NOTES_PER_ITEM:
            raise NotesFull
        self.items[item_id] = replace(item, notes=(*item.notes, saved))

    async def start_trial(self, item_id: uuid.UUID, days: int, substitutes: str) -> StartedTrial:
        ends_on = self.today + timedelta(days=days)
        self.trials.append(ActiveTrial(item_id, ends_on, substitutes))
        return StartedTrial(uuid.uuid4(), item_id, ends_on, substitutes)


def _name(item_id: uuid.UUID, names: Mapping[uuid.UUID, str]) -> str:
    return names.get(item_id, str(item_id))


def describe_turn(turn: DeclutteringTurn, names: Mapping[uuid.UUID, str]) -> list[str]:
    """The lines of a turn as the terminal and the transcript show it."""
    lines = [turn.reply]
    if turn.question:
        lines += ["", f"Question: {turn.question}"]
    for note in turn.saved_notes:
        about = "you" if note.item_id is None else _name(note.item_id, names)
        link = (
            "" if note.related_item_id is None else f"; links {_name(note.related_item_id, names)}"
        )
        lines.append(f'Saved: "{note.text}" (about {about}{link})')
    for trial in turn.trials:
        lines.append(
            f"Started a trial: {_name(trial.item_id, names)}, until {trial.ends_on.isoformat()}; "
            f"substitutes: {trial.substitutes or 'none named'}"
        )
    return lines


RECORD = """\
## Record

To fill in after the session, in the owner's role, as the brief lists:

- **Plausible target and replacements:** were the target and its replacements plausible? Why not, when rejected?
- **Questions that changed the decision:** which questions materially changed the decision?
- **Effort:** how much effort did the catalog and the answers take?
- **Outcome:** a trial, the item kept, or parted with, as the reviewer judges it in the owner's role.
- **Capabilities and comfort:** did the outcome preserve what the person cared about?
- **Rejected:** the reason, when the target was rejected.
"""


def render_session(document: dict[str, Any], names: Mapping[uuid.UUID, str]) -> str:
    """session-<index>.md: the transcript and the record to fill in."""
    configuration = document["configuration"]
    replacements = [_name(uuid.UUID(item_id), names) for item_id in document["replacement_ids"]]
    lines = [
        f"# Session on item {document['item']}, {document['name']}",
        "",
        f"Run {document['run']}. Model `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, today {document['today']}. "
        f"{len(document['turns'])} turns, ${document['cost_usd']:.4f}, ended: {document['ended']}.",
        "",
        f"Replacements: {', '.join(replacements) or 'none'}.",
        "",
        "## Transcript",
    ]
    for turn in document["turns"]:
        lines += ["", f"**You:** {turn['person']}", "", "**Agent:**", ""]
        lines += describe_turn(DeclutteringTurn.model_validate(turn["turn"]), names)
    if document["error"] is not None:
        lines += [
            "",
            f"The turn failed: `{document['error']['code']}`, {document['error']['message']}",
        ]
    lines += ["", RECORD.rstrip("\n")]
    return "\n".join(lines) + "\n"


def ask_terminal(prompt: str) -> str | None:
    """The person's next line, or None at the end of the input."""
    try:
        return input(prompt)
    except EOFError:
        print()
        return None


async def run_session(
    model: BaseChatModel,
    settings: Settings,
    collection: Collection,
    target: Target,
    today: date,
    ask: Callable[[str], str | None],
    max_turns: int | None,
    report: Callable[[str], None],
    save: Callable[[list[dict[str, Any]], str, dict[str, str] | None], None],
) -> None:
    """The chat: a turn on each of the person's lines, from the opening, reported and saved
    after each turn, until `/end`, the end of the input, `max_turns`, or a failed turn."""
    writer = RecordingWriter(
        {item.id: item for item in collection.items}, list(collection.profile_notes), today
    )
    names = collection.names
    history: list[BaseMessage] = []
    turns: list[dict[str, Any]] = []
    person: str | None = OPENING
    while person is not None:
        history.append(HumanMessage(person))
        trace = Trace()
        started = time.perf_counter()
        try:
            turn = await run_turn(
                model, settings, target, writer.catalog(), today, history, writer, trace
            )
        except ApiError as error:
            report(f"The turn failed: {error.code} ({error.message})")
            save(turns, "error", {"code": error.code, "message": error.message})
            return
        seconds = time.perf_counter() - started
        cost = sum(billed.usage.cost_cents for billed in trace.billed) / 100
        turns.append(
            {
                "person": person,
                "turn": turn.model_dump(mode="json", by_alias=False),
                "seconds": seconds,
                "model_calls": trace.model_calls,
                "tokens": sum(billed.usage.total_tokens for billed in trace.billed),
                "cost_usd": cost,
                "tool_calls": [
                    {
                        "name": call.name,
                        "arguments": call.arguments,
                        "status": call.status,
                        "summary": call.summary,
                    }
                    for call in trace.calls
                ],
            }
        )
        history.append(turn_message(turn, writer.catalog().handles))
        report(f"--- Turn {len(turns)}, {seconds:.1f} s, ${cost:.4f}")
        report("\n".join(describe_turn(turn, names)))
        save(turns, "open", None)
        if max_turns is not None and len(turns) >= max_turns:
            save(turns, "max_turns", None)
            return
        person = ask("> ")
        while person is not None and not person.strip():
            person = ask("> ")
        if person is not None and person.strip() == "/end":
            person = None
    save(turns, "end", None)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.decluttering.chat",
        description="Run a session on one item of the recommendation's shortlist, as a chat. "
        "This spends OpenRouter credits.",
    )
    parser.add_argument(
        "index",
        type=int,
        nargs="?",
        help="the number of the item in the shortlist of summary.md (default: the target)",
    )
    parser.add_argument(
        "--results", type=Path, metavar="FOLDER", help="the results folder (default: the newest)"
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        metavar="DATE",
        help="the date the prompt reads, YYYY-MM-DD (default: the recommendation's)",
    )
    parser.add_argument("--model", metavar="ID", help="the chat model (default: CHAT_MODEL)")
    parser.add_argument(
        "--reasoning-effort",
        default=DECLUTTERING_REASONING_EFFORT,
        metavar="EFFORT",
        help=f"the model's reasoning effort (default: {DECLUTTERING_REASONING_EFFORT})",
    )
    parser.add_argument(
        "--max-turns", type=int, metavar="N", help="end the session after N turns of the agent"
    )
    args = parser.parse_args(argv)
    if args.index is not None and args.index < 1:
        parser.error("INDEX counts from 1")
    if args.max_turns is not None and args.max_turns < 1:
        parser.error("--max-turns must be at least 1")
    return args


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
    ask: Callable[[str], str | None] = ask_terminal,
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if args.model is not None:
        settings = settings.model_copy(update={"chat_model": args.model})
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    folder = args.results or latest_results(eval_dir)
    if folder is None or not (folder / "recommendation.json").is_file():
        print(
            "No recommendation results. `uv run python -m evals.decluttering.recommend` runs "
            "the recommendation.",
            file=sys.stderr,
        )
        return 1
    recommendation = json.loads((folder / "recommendation.json").read_text(encoding="utf-8"))
    shortlist = recommendation["shortlist"]
    index = recommendation["target_index"] if args.index is None else args.index
    if index is None:
        print("The run chose no target. INDEX picks an item of the shortlist.", file=sys.stderr)
        return 1
    if index > len(shortlist):
        print(f"The shortlist has {len(shortlist)} items.", file=sys.stderr)
        return 1
    entry = shortlist[index - 1]
    if entry["target"] is None:
        print(f"The assessment did not assess item {index}, {entry['name']}.", file=sys.stderr)
        return 1
    target = Target.model_validate(entry["target"])
    try:
        collection = load_collection()
    except (OSError, ValueError, ValidationError) as error:
        print(f"The session cannot start: {error}", file=sys.stderr)
        return 1
    today = args.today or date.fromisoformat(recommendation["today"])
    stem, run = session_file_name(folder, index)
    names = collection.names
    document: dict[str, Any] = {
        "item": index,
        "run": run,
        "item_id": str(target.item_id),
        "name": entry["name"],
        "replacement_ids": [str(replacement.item_id) for replacement in target.replacements],
        "today": today.isoformat(),
        "hash": recommendation["hash"],
        "configuration": {
            "chat_model": settings.chat_model,
            "reasoning_effort": args.reasoning_effort,
        },
        "turns": [],
        "ended": "open",
        "error": None,
        "tokens": 0,
        "cost_usd": 0.0,
    }

    def save(turns: list[dict[str, Any]], ended: str, error: dict[str, str] | None) -> None:
        document.update(
            turns=turns,
            ended=ended,
            error=error,
            tokens=sum(turn["tokens"] for turn in turns),
            cost_usd=sum(turn["cost_usd"] for turn in turns),
        )
        (folder / f"{stem}.json").write_text(
            json.dumps(document, indent=2) + "\n", encoding="utf-8"
        )
        (folder / f"{stem}.md").write_text(render_session(document, names), encoding="utf-8")

    replacements = ", ".join(
        _name(replacement.item_id, names) for replacement in target.replacements
    )
    print(f"Item {index}: {entry['name']}")
    print(f"Replacements: {replacements or 'none'}")
    print(
        f"The assessment is {target.assessment.verdict}. Today is {today.isoformat()}. "
        "/end ends the session."
    )

    async def run() -> None:
        async with httpx.AsyncClient() as http_client:
            model = build_chat_model(
                http_client,
                settings,
                timeout_seconds=MODEL_CALL_TIMEOUT_SECONDS,
                reasoning_effort=args.reasoning_effort,
            )
            await run_session(
                model, settings, collection, target, today, ask, args.max_turns, print, save
            )

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        save(document["turns"], "interrupted", None)
        print()
    summary = write_summary(folder, names)
    print(
        f"{len(document['turns'])} turns, ${document['cost_usd']:.4f}. "
        f"Wrote {folder / stem}.md and {summary}"
    )
    return 0 if document["error"] is None else 1


if __name__ == "__main__":
    sys.exit(main())
