"""A decluttering session on one proposed group of a discovery run, as a chat in the terminal: the
app's session agent leads under the session rules of app/decluttering/prompts.py, the author answers
as the owner from seed/profile.json, and the transcript is recorded with each turn's fields.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/, after
the discovery:

    uv run python -m evals.decluttering.chat GROUP [--results FOLDER] [--today DATE] [--model ID]
        [--reasoning-effort E] [--max-turns N]

GROUP is the number of a proposed group in the discovery's summary.md, and the results folder is
the newest unless `--results` names one. Each turn prints the reply, the candidates by name with
their substitutes, the question, the notes the agent saved and the trials it started. The
answer goes on the next line; `/end` or the end of the input ends the session. The run writes
session-<group>.json and session-<group>.md, the transcript with the record of the session to fill
in, to the results folder, and rewrites its summary.md.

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
from app.decluttering.schemas import DeclutteringGroup, DeclutteringTurn, Purpose
from app.decluttering.tools import StartedTrial
from app.errors import ApiError
from app.llm.chat import build_chat_model
from evals.decluttering.collection import Collection, load_collection
from evals.decluttering.discover import EVAL_DIR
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


def describe_turn(
    turn: DeclutteringTurn, dropped_ids: list[str], names: Mapping[uuid.UUID, str]
) -> list[str]:
    """The lines of a turn as the terminal and the transcript show it."""
    lines = [turn.reply]
    if turn.candidates:
        lines += ["", "Candidates:"]
    for number, candidate in enumerate(turn.candidates, 1):
        substitutes = ", ".join(_name(item_id, names) for item_id in candidate.substitute_ids)
        lines.append(f"{number}. {_name(candidate.item_id, names)}: {candidate.why}")
        lines.append(
            f"   Substitutes: {substitutes or 'none'}. Purchase: {candidate.purchase or 'none'}."
        )
        lines.append(f"   Losses: {candidate.losses}")
        lines.append(f"   Benefit: {candidate.benefit}")
        if candidate.missing_information:
            lines.append(f"   Missing: {candidate.missing_information}")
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
    if dropped_ids:
        lines.append(f"Dropped IDs: {', '.join(dropped_ids)}")
    return lines


RECORD = """\
## Record

To fill in after the session, in the owner's role, as the brief lists:

- **Meaningful group:** was the suggested group meaningful to the person?
- **Plausible candidate and substitute:** were the top candidate and its substitute plausible? Why not, when rejected?
- **Questions that changed the decision:** which questions materially changed the order or the decision?
- **Effort:** how much effort did the catalog and the answers take?
- **Outcome:** a trial, the item needed again, or parted with, as the reviewer judges it in the owner's role.
- **Capabilities and comfort:** did the outcome preserve what the person cared about?
- **Rejected candidates:** each with its reason.
"""


def render_session(document: dict[str, Any], names: Mapping[uuid.UUID, str]) -> str:
    """session-<group>.md: the transcript and the record to fill in."""
    configuration = document["configuration"]
    lines = [
        f"# Session on group {document['group']}, {document['title']}",
        "",
        f"Run {document['run']}. Model `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, today {document['today']}. "
        f"{len(document['turns'])} turns, ${document['cost_usd']:.4f}, ended: {document['ended']}.",
        "",
        f"Items: {', '.join(_name(uuid.UUID(item_id), names) for item_id in document['item_ids'])}.",
        "",
        "## Transcript",
    ]
    for turn in document["turns"]:
        lines += ["", f"**You:** {turn['person']}", "", "**Agent:**", ""]
        lines += describe_turn(
            DeclutteringTurn.model_validate(turn["turn"]), turn["dropped_ids"], names
        )
    if document["error"] is not None:
        lines += [
            "",
            f"The turn failed: `{document['error']['code']}`, {document['error']['message']}",
        ]
    lines += ["", RECORD.rstrip("\n")]
    return "\n".join(lines) + "\n"


def _group_of(discovery: dict[str, Any], number: int) -> DeclutteringGroup:
    group = discovery["groups"][number - 1]
    return DeclutteringGroup(
        title=group["title"],
        purposes=[Purpose.model_validate(purpose) for purpose in group["purposes"]],
        why=group["why"],
        item_ids=[uuid.UUID(item_id) for item_id in group["item_ids"]],
    )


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
    group: DeclutteringGroup,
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
            result = await run_turn(
                model, settings, group, writer.catalog(), today, history, writer, trace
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
                "turn": result.turn.model_dump(mode="json", by_alias=False),
                "seconds": seconds,
                "model_calls": trace.model_calls,
                "tokens": sum(billed.usage.total_tokens for billed in trace.billed),
                "cost_usd": cost,
                "dropped_ids": result.dropped_ids,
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
        history.append(turn_message(result.turn, writer.catalog().handles))
        report(f"--- Turn {len(turns)}, {seconds:.1f} s, ${cost:.4f}")
        report("\n".join(describe_turn(result.turn, result.dropped_ids, names)))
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
        description="Run a session on one proposed group of the discovery's results, as a chat. This "
        "spends OpenRouter credits.",
    )
    parser.add_argument("group", type=int, help="the number of the proposed group in summary.md")
    parser.add_argument(
        "--results", type=Path, metavar="FOLDER", help="the results folder (default: the newest)"
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        metavar="DATE",
        help="the date the prompt reads, YYYY-MM-DD (default: the discovery's)",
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
    if args.group < 1:
        parser.error("GROUP counts from 1")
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
    if folder is None or not (folder / "discovery.json").is_file():
        print(
            "No discovery results. `uv run python -m evals.decluttering.discover` runs the discovery.",
            file=sys.stderr,
        )
        return 1
    discovery = json.loads((folder / "discovery.json").read_text(encoding="utf-8"))
    if args.group > len(discovery["groups"]):
        print(f"The discovery proposed {len(discovery['groups'])} groups.", file=sys.stderr)
        return 1
    try:
        collection = load_collection()
    except (OSError, ValueError, ValidationError) as error:
        print(f"The session cannot start: {error}", file=sys.stderr)
        return 1
    group = _group_of(discovery, args.group)
    today = args.today or date.fromisoformat(discovery["today"])
    stem, run = session_file_name(folder, args.group)
    names = collection.names
    document: dict[str, Any] = {
        "group": args.group,
        "run": run,
        "title": group.title,
        "item_ids": [str(item_id) for item_id in group.item_ids],
        "today": today.isoformat(),
        "hash": discovery["hash"],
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

    print(f"Group {args.group}: {group.title}")
    print(f"Items: {', '.join(_name(item_id, names) for item_id in group.item_ids)}")
    print(f"Today is {today.isoformat()}. /end ends the session.")

    async def run() -> None:
        async with httpx.AsyncClient() as http_client:
            model = build_chat_model(
                http_client,
                settings,
                timeout_seconds=MODEL_CALL_TIMEOUT_SECONDS,
                reasoning_effort=args.reasoning_effort,
            )
            await run_session(
                model, settings, collection, group, today, ask, args.max_turns, print, save
            )

    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        save(document["turns"], "interrupted", None)
        print()
    summary = write_summary(folder, names)
    print(
        f"{len(document['turns'])} turns, ${document['cost_usd']:.4f}. Wrote {folder / stem}.md and {summary}"
    )
    return 0 if document["error"] is None else 1


if __name__ == "__main__":
    sys.exit(main())
