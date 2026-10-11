"""A review session on one proposed group of a discovery run, as a chat in the terminal: the
model leads under the session rules of app/review/prompts.py, the author answers as the owner
from seed/profile.json, and the transcript is recorded with each turn's structured fields.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/, after
the discovery:

    uv run python -m evals.review.chat GROUP [--results FOLDER] [--today DATE] [--model ID]
        [--reasoning-effort E] [--max-turns N]

GROUP is the number of a proposed group in the discovery's summary.md, and the results folder is
the newest unless `--results` names one. Each turn prints the reply, the candidates by name with
their substitutes, the question, the notes the agent would save and the trial it would start.
The answer goes on the next line; `/end` or the end of the input ends the session. The run
writes review-<group>.json and review-<group>.md, the transcript with the record of the review
to fill in, to the results folder, and rewrites its summary.md.

The agent has no tools here: a turn says what it would save and what trial it would start, in
fields of its answer, and the script prints them. The sessions of the app give it the tools.
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from openrouter.errors import OpenRouterError
from pydantic import BaseModel, Field, ValidationError

from app.assistant.agent import UsageMiddleware
from app.assistant.tools import Trace
from app.config import Settings
from app.errors import ApiError
from app.llm.chat import build_chat_model
from app.llm.openrouter import upstream_error_message
from app.review.prompts import REVIEW_REASONING_EFFORT, build_session_prompt
from app.review.rendering import CatalogItem
from app.review.schemas import Purpose, ReviewGroup
from evals.review.collection import Collection, load_collection
from evals.review.discover import EVAL_DIR
from evals.review.results import latest_results, review_file_name, write_summary

# A turn is one model call, and the limit leaves room for the retries of the structured output.
MODEL_CALL_LIMIT = 3
# Each phase of a model call, and the whole turn. A turn reads the whole catalog and ranks with
# reasoning, so both are longer than the assistant's.
MODEL_CALL_TIMEOUT_SECONDS = 60
TURN_TIMEOUT_SECONDS = 120
# What the person says to open the session: the agent's first turn is the ranking.
OPENING = "Start the review"


class Candidate(BaseModel):
    """One item of the group as a candidate for parting. The field descriptions are part of
    what the model reads."""

    item_id: str = Field(description="The ID of the item")
    why: str = Field(description="Why it may be excess, for the person")
    substitute_ids: list[str] = Field(
        default_factory=list, description="The IDs of the items the person owns that cover its role"
    )
    purchase: str | None = Field(
        default=None, description="What a substitute would need bought, or null"
    )
    losses: str = Field(description="What living without it would cost the person")
    benefit: str = Field(description="What parting with it would give: space, money, upkeep")
    missing_information: str | None = Field(
        default=None, description="What you would need to know to be sure, or null"
    )


class NoteToSave(BaseModel):
    text: str = Field(description="A fact the person stated, in their words")
    item_id: str | None = Field(
        default=None, description="The item it is about, or null for the person"
    )


class TrialToStart(BaseModel):
    item_id: str = Field(description="The item to live without")
    days: int = Field(description="How long, in days")
    substitutes: str = Field(description="The items that cover its role meanwhile, by name")


class ScriptTurn(BaseModel):
    """A turn of the session. The model gives it by calling a tool of this shape."""

    reply: str = Field(description="The answer, in plain text, with no IDs in it")
    candidates: list[Candidate] = Field(
        default_factory=list, description="The candidates, the least meaningful loss first"
    )
    question: str | None = Field(
        default=None, description="One question, when its answer can change the order, or null"
    )
    notes_to_save: list[NoteToSave] = Field(
        default_factory=list, description="The facts the person stated this turn, to save as notes"
    )
    trial: TrialToStart | None = Field(
        default=None, description="The trial to start, once the person agreed, or null"
    )


@dataclass
class Grounded:
    """A turn after the grounding check: candidates and trials on the group's items, substitutes
    and notes on the catalog's."""

    turn: ScriptTurn
    dropped_ids: list[str]


def ground(
    turn: ScriptTurn, group_ids: Sequence[uuid.UUID], names: Mapping[uuid.UUID, str]
) -> Grounded:
    """Drop a candidate or a trial whose item is not in the group, a substitute that the catalog
    lacks or that is the candidate itself, and a note on an item the catalog lacks."""
    group = {str(item_id) for item_id in group_ids}
    catalog = {str(item_id) for item_id in names}
    dropped: list[str] = []

    def known(item_id: str, among: set[str]) -> bool:
        if item_id in among:
            return True
        dropped.append(item_id[:36])
        return False

    candidates = []
    for candidate in turn.candidates:
        if not known(candidate.item_id, group):
            continue
        substitutes = [
            item_id
            for item_id in candidate.substitute_ids
            if item_id != candidate.item_id and known(item_id, catalog)
        ]
        candidates.append(candidate.model_copy(update={"substitute_ids": substitutes}))
    notes = [
        note for note in turn.notes_to_save if note.item_id is None or known(note.item_id, catalog)
    ]
    trial = turn.trial if turn.trial is not None and known(turn.trial.item_id, group) else None
    grounded = turn.model_copy(
        update={"candidates": candidates, "notes_to_save": notes, "trial": trial}
    )
    return Grounded(grounded, dropped)


async def run_turn(
    model: BaseChatModel, settings: Settings, prompt: str, history: list[BaseMessage], trace: Trace
) -> ScriptTurn:
    """One turn of the agent on the conversation, whose last message is the person's. The
    middleware notes what the model calls billed in `trace`.

    Raises ApiError as the assistant's run does: `provider_timeout`, `provider_error`, and
    `invalid_model_output` when the model answered without the turn tool.
    """
    agent = create_agent(
        model,
        tools=[],
        system_prompt=prompt,
        middleware=[
            ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="end"),
            UsageMiddleware(trace, settings.chat_model),
        ],
        response_format=ToolStrategy(ScriptTurn),
    )
    try:
        async with asyncio.timeout(TURN_TIMEOUT_SECONDS):
            state = await agent.ainvoke({"messages": history})
    except TimeoutError:
        raise ApiError(
            "provider_timeout", f"The agent did not answer within {TURN_TIMEOUT_SECONDS} seconds."
        ) from None
    except httpx.TimeoutException:
        raise ApiError("provider_timeout", "OpenRouter did not answer in time.") from None
    except OpenRouterError as error:
        raise ApiError(
            "provider_error", upstream_error_message(error.raw_response, settings)
        ) from error
    except httpx.HTTPError as error:
        raise ApiError(
            "provider_error", f"OpenRouter request failed: {type(error).__name__}"
        ) from error
    turn = state.get("structured_response")
    if turn is None:
        raise ApiError("invalid_model_output", "The model answered without the turn tool.")
    return turn


def _name(item_id: str, names: Mapping[uuid.UUID, str]) -> str:
    return names.get(uuid.UUID(item_id), item_id)


def describe_turn(grounded: Grounded, names: Mapping[uuid.UUID, str]) -> list[str]:
    """The lines of a turn as the terminal and the transcript show it."""
    turn = grounded.turn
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
    for note in turn.notes_to_save:
        about = "you" if note.item_id is None else _name(note.item_id, names)
        lines.append(f'Would save: "{note.text}" (about {about})')
    if turn.trial is not None:
        lines.append(
            f"Would start a trial: {_name(turn.trial.item_id, names)}, {turn.trial.days} days; "
            f"substitutes: {turn.trial.substitutes or 'none named'}"
        )
    if grounded.dropped_ids:
        lines.append(f"Dropped IDs: {', '.join(grounded.dropped_ids)}")
    return lines


RECORD = """\
## Record

To fill in after the review, in the owner's role, as the brief lists:

- **Meaningful group:** was the suggested group meaningful to the person?
- **Plausible candidate and substitute:** were the top candidate and its substitute plausible? Why not, when rejected?
- **Questions that changed the decision:** which questions materially changed the order or the decision?
- **Effort:** how much effort did the catalog and the answers take?
- **Outcome:** a trial, the item needed again, or parted with, as the reviewer judges it in the owner's role.
- **Capabilities and comfort:** did the outcome preserve what the person cared about?
- **Rejected candidates:** each with its reason.
"""


def render_review(document: dict[str, Any], names: Mapping[uuid.UUID, str]) -> str:
    """review-<group>.md: the transcript and the record to fill in."""
    configuration = document["configuration"]
    lines = [
        f"# Review of group {document['group']}, {document['title']}",
        "",
        f"Run {document['run']}. Model `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`, today {document['today']}. "
        f"{len(document['turns'])} turns, ${document['cost_usd']:.4f}, ended: {document['ended']}.",
        "",
        f"Items: {', '.join(_name(item_id, names) for item_id in document['item_ids'])}.",
        "",
        "## Transcript",
    ]
    for turn in document["turns"]:
        grounded = Grounded(ScriptTurn.model_validate(turn["turn"]), turn["dropped_ids"])
        lines += ["", f"**You:** {turn['person']}", "", "**Agent:**", ""]
        lines += describe_turn(grounded, names)
    if document["error"] is not None:
        lines += [
            "",
            f"The turn failed: `{document['error']['code']}`, {document['error']['message']}",
        ]
    lines += ["", RECORD.rstrip("\n")]
    return "\n".join(lines) + "\n"


def _group_of(discovery: dict[str, Any], number: int) -> ReviewGroup:
    group = discovery["groups"][number - 1]
    return ReviewGroup(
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
    group: ReviewGroup,
    today: date,
    ask: Callable[[str], str | None],
    max_turns: int | None,
    report: Callable[[str], None],
    save: Callable[[list[dict[str, Any]], str, dict[str, str] | None], None],
) -> None:
    """The chat: a turn on each of the person's lines, from the opening, reported and saved
    after each turn, until `/end`, the end of the input, `max_turns`, or a failed turn."""
    items: list[CatalogItem] = collection.items
    prompt = build_session_prompt(group, items, collection.profile_notes, [], today)
    names = collection.names
    history: list[BaseMessage] = []
    turns: list[dict[str, Any]] = []
    person: str | None = OPENING
    while person is not None:
        history.append(HumanMessage(person))
        trace = Trace()
        started = time.perf_counter()
        try:
            turn = await run_turn(model, settings, prompt, history, trace)
        except ApiError as error:
            report(f"The turn failed: {error.code} ({error.message})")
            save(turns, "error", {"code": error.code, "message": error.message})
            return
        seconds = time.perf_counter() - started
        grounded = ground(turn, group.item_ids, names)
        cost = sum(billed.usage.cost_cents for billed in trace.billed) / 100
        turns.append(
            {
                "person": person,
                "turn": grounded.turn.model_dump(),
                "seconds": seconds,
                "tokens": sum(billed.usage.total_tokens for billed in trace.billed),
                "cost_usd": cost,
                "dropped_ids": grounded.dropped_ids,
            }
        )
        history.append(AIMessage(json.dumps(grounded.turn.model_dump())))
        report(f"--- Turn {len(turns)}, {seconds:.1f} s, ${cost:.4f}")
        report("\n".join(describe_turn(grounded, names)))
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
        prog="python -m evals.review.chat",
        description="Review one proposed group of the discovery's results in a chat. This "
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
        default=REVIEW_REASONING_EFFORT,
        metavar="EFFORT",
        help=f"the model's reasoning effort (default: {REVIEW_REASONING_EFFORT})",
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
            "No discovery results. `uv run python -m evals.review.discover` runs the discovery.",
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
        print(f"The review cannot start: {error}", file=sys.stderr)
        return 1
    group = _group_of(discovery, args.group)
    today = args.today or date.fromisoformat(discovery["today"])
    stem, run = review_file_name(folder, args.group)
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
        (folder / f"{stem}.md").write_text(render_review(document, names), encoding="utf-8")

    print(f"Group {args.group}: {group.title}")
    print(f"Items: {', '.join(_name(item_id, names) for item_id in document['item_ids'])}")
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
