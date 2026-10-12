"""The decluttering checks, offline: the collection and the answer key, the comparison, the
results folder, the discovery command against a mocked OpenRouter, and the chat command with
the scripted model and scripted answers."""

import json
import re
import shutil
import uuid
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app import seed
from app.catalog.handles import handle
from app.config import Settings
from app.decluttering.agent import MODEL_CALL_TIMEOUT_SECONDS, OPENING
from app.decluttering.schemas import DeclutteringGroup, Purpose
from evals.assistant.run import configuration_hash
from evals.decluttering import chat, discover
from evals.decluttering.collection import (
    AnswerKey,
    Planted,
    compare,
    load_answer_key,
    load_collection,
)
from evals.decluttering.results import latest_results, session_file_name
from tests.assistant import scripted, tool_calls
from tests.helpers import CHAT_MODEL, OPENROUTER_URL, completion

SEED = "5eed0000-0000-4000-8000-0000000000"


def seed_id(number: int) -> uuid.UUID:
    return uuid.UUID(f"{SEED}{number:02d}")


SUITCASE, DUFFEL, BACKPACK = seed_id(7), seed_id(57), seed_id(58)
ELECTRIC_KETTLE, STOVETOP_KETTLE = seed_id(43), seed_id(60)
SWIM_TOWEL, POOL_TOWEL = seed_id(62), seed_id(63)
PARKA = seed_id(66)
# The handles of the bags, from their positions in the seed, which their IDs count
SUITCASE_HANDLE, DUFFEL_HANDLE, BACKPACK_HANDLE = handle(7), handle(57), handle(58)

OUTPUT = {
    "groups": [
        {
            "title": "Bags for short trips",
            "purposes": [{"text": "weekend trips", "inferred": False}],
            "why": "All three pack for a few nights away.",
            "item_indexes": [7, 57, 58],
        },
        {
            "title": "Towels",
            "purposes": [{"text": "drying after a swim", "inferred": True}],
            "why": "Two towels for the pool.",
            "item_indexes": [62, 63],
        },
        {
            "title": "Kettles",
            "purposes": [{"text": "boiling water", "inferred": False}],
            "why": "Two ways to boil water.",
            "item_indexes": [43, 60, 99],
        },
        {"title": "One item", "purposes": [], "why": "Alone.", "item_indexes": [5]},
    ]
}
FIRST_TURN = {
    "reply": "The duffel is the first candidate.",
    "candidates": [
        {
            "item_id": DUFFEL_HANDLE,
            "why": "The backpack covers it.",
            "substitute_ids": [BACKPACK_HANDLE, SUITCASE_HANDLE, "bogus", DUFFEL_HANDLE],
            "purchase": None,
            "losses": "A flat bag.",
            "benefit": "Shelf space.",
            "missing_information": None,
        },
        {
            "item_id": handle(99),
            "why": "Not in the group.",
            "substitute_ids": [],
            "losses": "-",
            "benefit": "-",
        },
    ],
    "question": "Do you ever take two bags?",
}
# The second turn writes with the tools first, then gives the turn.
WRITES = (
    ("save_note", {"text": "I never take two bags."}),
    ("start_trial", {"item_id": DUFFEL_HANDLE, "days": 30, "substitute_ids": [BACKPACK_HANDLE]}),
)
SECOND_TURN = {"reply": "Then a trial of thirty days.", "candidates": [], "question": None}
THIRD_TURN = {"reply": "Good luck.", "candidates": [], "question": None}
ANSWER = "No, never two bags. Let's try without the duffel."


def group(*numbers: int) -> DeclutteringGroup:
    return DeclutteringGroup(
        title="Group",
        purposes=[Purpose(text="a purpose", inferred=False)],
        why="Why.",
        item_ids=[seed_id(number) for number in numbers],
    )


def planted(entry_id: str, *numbers: int) -> Planted:
    return Planted(entry_id, entry_id.title(), tuple(seed_id(number) for number in numbers))


KEY = AnswerKey(
    [planted("bags", 7, 57, 58), planted("kettles", 43, 60)],
    [planted("towels", 62, 63), planted("parka", 66)],
)


# The collection and the answer key


def test_the_collection_is_the_seed_as_decluttering_reads_it() -> None:
    collection = load_collection()

    assert len(collection.items) == len(seed.read_seed_items())
    suitcase = next(item for item in collection.items if item.id == SUITCASE)
    assert (suitcase.category, suitcase.stored_in, suitcase.is_container) == (
        "bags",
        seed_id(1),
        True,
    )
    assert suitcase.notes[0].text.startswith("A cabin-sized suitcase")
    assert collection.names[DUFFEL] == "Gray weekender duffel"
    assert any(note.related_item_id == SUITCASE for note in collection.profile_notes)


def test_the_answer_key_holds_the_planted_groups_and_the_traps() -> None:
    key = load_answer_key(discover.EVAL_DIR / "answer_key.json", set(load_collection().names))

    assert [entry.id for entry in key.groups] == [
        "weekend-bags",
        "cool-weather-jackets",
        "kettles",
        "headphones",
    ]
    assert [entry.id for entry in key.traps] == ["pool-towels", "office-charger", "winter-parka"]
    assert key.groups[0].item_ids == (SUITCASE, DUFFEL, BACKPACK)
    assert key.traps[2].item_ids == (PARKA,)


def write_key(path: Path, groups: list[dict[str, Any]], traps: list[dict[str, Any]]) -> Path:
    path.write_text(json.dumps({"groups": groups, "traps": traps}), encoding="utf-8")
    return path


def entry(entry_id: str, *numbers: int) -> dict[str, Any]:
    return {"id": entry_id, "title": entry_id, "item_ids": [str(seed_id(n)) for n in numbers]}


@pytest.mark.parametrize(
    ("groups", "traps", "message"),
    [
        ([entry("bags", 7, 57)], [entry("bags", 66)], "the ID bags is repeated."),
        (
            [entry("bags", 7, 99)],
            [],
            f"bags names {seed_id(99)}, which the seed lacks.",
        ),
        ([entry("bags", 7, 57)], [entry("parka", 57)], f"{DUFFEL} is in two entries."),
        ([entry("bags", 7)], [], "the group bags has fewer than two items."),
    ],
    ids=["repeated-id", "unknown-item", "item-in-two-entries", "one-item-group"],
)
def test_a_broken_answer_key_is_rejected(
    tmp_path: Path, groups: list[dict[str, Any]], traps: list[dict[str, Any]], message: str
) -> None:
    path = write_key(tmp_path / "answer_key.json", groups, traps)

    with pytest.raises(ValueError, match=re.escape(f"answer_key.json: {message}")):
        load_answer_key(path, {seed_id(n) for n in range(1, 67)})


def test_a_trap_may_be_one_item(tmp_path: Path) -> None:
    path = write_key(tmp_path / "answer_key.json", [entry("bags", 7, 57)], [entry("parka", 66)])

    key = load_answer_key(path, {seed_id(n) for n in range(1, 67)})

    assert key.traps[0].item_ids == (PARKA,)


# The comparison


def test_compare_finds_groups_in_full_or_in_part_and_the_traps_inside() -> None:
    comparison = compare([group(7, 57), group(62, 43, 60), group(66, 1)], KEY)

    assert [(match.found, match.proposed_index) for match in comparison.groups] == [
        ("partial", 1),
        ("full", 2),
    ]
    assert [match.proposed_indexes for match in comparison.traps] == [[2], [3]]
    assert comparison.found == 2


def test_compare_takes_the_group_with_the_most_of_the_planted_items() -> None:
    comparison = compare([group(7, 1), group(57, 58), group(7, 57, 58)], KEY)

    assert (comparison.groups[0].found, comparison.groups[0].proposed_index) == ("full", 3)


def test_compare_without_proposals_finds_nothing() -> None:
    comparison = compare([], KEY)

    assert [(match.found, match.proposed_index) for match in comparison.groups] == [
        ("none", None),
        ("none", None),
    ]
    assert [match.proposed_indexes for match in comparison.traps] == [[], []]
    assert comparison.found == 0


# The results folder


def test_the_latest_results_are_the_newest_folder_with_a_discovery(tmp_path: Path) -> None:
    for name, with_discovery in [
        ("2026-10-01-aaa", True),
        ("2026-10-02-bbb", True),
        ("2026-10-03-ccc", False),
    ]:
        (tmp_path / "results" / name).mkdir(parents=True)
        if with_discovery:
            (tmp_path / "results" / name / "discovery.json").write_text("{}")

    assert latest_results(tmp_path) == tmp_path / "results" / "2026-10-02-bbb"
    assert latest_results(tmp_path / "elsewhere") is None


def test_the_session_files_count_the_runs_on_a_group(tmp_path: Path) -> None:
    assert session_file_name(tmp_path, 1) == ("session-1", 1)
    (tmp_path / "session-1.json").write_text("{}")
    assert session_file_name(tmp_path, 1) == ("session-1-2", 2)
    (tmp_path / "session-1-2.json").write_text("{}")
    assert session_file_name(tmp_path, 1) == ("session-1-3", 3)
    assert session_file_name(tmp_path, 2) == ("session-2", 1)


# The discovery command


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """A results folder of its own, with the real answer key."""
    shutil.copy(discover.EVAL_DIR / "answer_key.json", tmp_path / "answer_key.json")
    return tmp_path


@pytest.fixture
def openrouter() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as mock:
        yield mock


def run_discovery(
    openrouter: respx.MockRouter,
    settings: Settings,
    eval_dir: Path,
    *argv: str,
    body: dict[str, Any] | None = None,
    status: int = 200,
) -> tuple[int, respx.Route]:
    route = openrouter.post(OPENROUTER_URL).mock(
        return_value=httpx.Response(status, json=body or completion(OUTPUT))
    )
    code = discover.main(["--today", "2026-07-15", *argv], settings=settings, eval_dir=eval_dir)
    return code, route


def test_the_discovery_writes_its_results_and_the_summary(
    openrouter: respx.MockRouter,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, route = run_discovery(openrouter, make_settings(), eval_dir)

    assert code == 0
    body = json.loads(route.calls[0].request.content)
    assert (body["model"], body["reasoning"]) == (CHAT_MODEL, {"effort": "low"})
    assert body["messages"][1]["content"].startswith("Today is 2026-07-15.\n")
    [folder] = (eval_dir / "results").iterdir()
    configuration = discover.describe_configuration(
        make_settings(), "low", eval_dir, date(2026, 7, 15)
    )
    assert folder.name == f"{date.today().isoformat()}-{configuration_hash(configuration)[:12]}"
    document = json.loads((folder / "discovery.json").read_text())
    assert document["configuration"] == configuration
    assert document["today"] == "2026-07-15"
    assert (document["tokens"], document["cost_usd"]) == (2270, pytest.approx(0.000321))
    assert [group["item_names"] for group in document["groups"]] == [
        ["Navy hard-shell suitcase", "Gray weekender duffel", "Olive roll-top backpack"],
        ["Gray microfiber swim towel", "Navy cotton pool towel"],
        ["Electric kettle", "Enamel stovetop kettle"],
    ]
    assert document["groups"][0]["item_ids"] == [str(SUITCASE), str(DUFFEL), str(BACKPACK)]
    assert document["dropped_groups"] == 1
    assert document["comparison"]["groups"] == [
        {
            "planted": "weekend-bags",
            "title": "Three bags for the same weekend trips",
            "found": "full",
            "proposed_index": 1,
        },
        {
            "planted": "cool-weather-jackets",
            "title": "Two jackets for the same cool spring and autumn days",
            "found": "none",
            "proposed_index": None,
        },
        {
            "planted": "kettles",
            "title": "An electric kettle and a stovetop kettle",
            "found": "full",
            "proposed_index": 3,
        },
        {
            "planted": "headphones",
            "title": "Two pairs of headphones for the commute and calls",
            "found": "none",
            "proposed_index": None,
        },
    ]
    assert document["comparison"]["traps"][0] == {
        "trap": "pool-towels",
        "title": "Two pool towels, used on the same day",
        "proposed_indexes": [2],
    }
    discovery_md = (folder / "discovery.md").read_text()
    assert (
        "## 1. Bags for short trips\n\nPlanted group: Three bags for the same weekend trips (weekend-bags, full).\n\n- Purpose: weekend trips\n\nAll three pack for a few nights away.\n\nItems:\n\n- Navy hard-shell suitcase (`"
        in discovery_md
    )
    assert (
        "## 2. Towels\n\nTrap inside: Two pool towels, used on the same day (pool-towels).\n\n- Purpose (inferred): drying after a swim\n"
        in discovery_md
    )
    summary = (folder / "summary.md").read_text()
    assert summary.startswith("# Decluttering checks, ")
    assert (
        "| 1 | Bags for short trips | Navy hard-shell suitcase, Gray weekender duffel, Olive roll-top backpack | weekend-bags, full |  |\n"
        in summary
    )
    assert (
        "| 2 | Towels | Gray microfiber swim towel, Navy cotton pool towel |  | pool-towels |\n"
        in summary
    )
    assert (
        "Planted groups found: 2 of 4, 2 in full and 0 in part. Missed: cool-weather-jackets, headphones. Traps inside a proposed group: pool-towels (group 2). Groups of the answer dropped by the mapping: 1."
        in summary
    )
    assert "No session has run." in summary
    assert "- At least three of the four planted groups are proposed: no (2 of 4).\n" in summary
    assert "- At least one session reached a trial with a named substitute: no.\n" in summary
    assert "- Fewer than two planted groups are found, which means stop: no.\n" in summary
    assert "The traps inside proposed groups: pool-towels in group 2." in summary
    assert "| Discovery | 1 | 2270 | $0.0003 |\n" in summary
    out = capsys.readouterr().out.splitlines()
    assert re.fullmatch(r"3 groups, 1 dropped, \d+\.\d s, \$0\.0003", out[0])
    assert out[1] == (
        "Found 2 of 4 planted groups: weekend-bags (full, group 1), kettles (full, group 3). "
        "Missed: cool-weather-jackets, headphones. Traps inside a proposed group: pool-towels (group 2)."
    )
    assert out[2] == f"Wrote {folder / 'summary.md'}"


def test_the_configuration_changes_with_the_model_the_effort_and_the_date(
    make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    base = discover.describe_configuration(make_settings(), "low", eval_dir, date(2026, 7, 15))

    assert base["chat_model"] == CHAT_MODEL
    assert base["today"] == "2026-07-15"
    assert (
        discover.describe_configuration(make_settings(), "low", eval_dir, date(2026, 1, 15)) != base
    )
    assert (
        discover.describe_configuration(make_settings(), "high", eval_dir, date(2026, 7, 15))
        != base
    )
    assert (
        discover.describe_configuration(
            make_settings(chat_model="acme/judge-1"), "low", eval_dir, date(2026, 7, 15)
        )
        != base
    )


def test_the_discovery_takes_another_model(
    openrouter: respx.MockRouter, make_settings: Callable[..., Settings], eval_dir: Path
) -> None:
    code, route = run_discovery(
        openrouter,
        make_settings(),
        eval_dir,
        "--model",
        "acme/judge-1",
        "--reasoning-effort",
        "high",
    )

    assert code == 0
    body = json.loads(route.calls[0].request.content)
    assert (body["model"], body["reasoning"]) == ("acme/judge-1", {"effort": "high"})
    [folder] = (eval_dir / "results").iterdir()
    configuration = json.loads((folder / "discovery.json").read_text())["configuration"]
    assert (configuration["chat_model"], configuration["reasoning_effort"]) == (
        "acme/judge-1",
        "high",
    )


def test_the_discovery_needs_a_key(
    make_settings: Callable[..., Settings], eval_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = discover.main([], settings=make_settings(openrouter_api_key=None), eval_dir=eval_dir)

    assert code == 1
    assert capsys.readouterr().err == "OPENROUTER_API_KEY is not set in backend/.env.\n"
    assert not (eval_dir / "results").exists()


def test_the_discovery_needs_a_valid_answer_key(
    make_settings: Callable[..., Settings], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_key(tmp_path / "answer_key.json", [entry("bags", 7)], [])

    code = discover.main([], settings=make_settings(), eval_dir=tmp_path)

    assert code == 1
    assert capsys.readouterr().err == (
        "The discovery cannot start: answer_key.json: the group bags has fewer than two items.\n"
    )


def test_a_failed_discovery_writes_nothing(
    openrouter: respx.MockRouter,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, _ = run_discovery(openrouter, make_settings(), eval_dir, body=completion("not json"))

    assert code == 1
    assert capsys.readouterr().err == (
        "The discovery failed: invalid_model_output (The model output is not valid JSON.). "
        "Spent $0.0003\n"
    )
    assert not (eval_dir / "results").exists()


# The chat command


@pytest.fixture
def results(
    openrouter: respx.MockRouter, make_settings: Callable[..., Settings], eval_dir: Path
) -> Path:
    """The results folder of a discovery run on OUTPUT."""
    code, _ = run_discovery(openrouter, make_settings(), eval_dir)
    assert code == 0
    [folder] = (eval_dir / "results").iterdir()
    return folder


def scripted_answers(*answers: str) -> Callable[[str], str | None]:
    """The person's lines, then the end of the input."""
    lines = iter(answers)

    def ask(prompt: str) -> str | None:
        assert prompt == "> "
        return next(lines, None)

    return ask


def install_model(
    monkeypatch: pytest.MonkeyPatch, *turns: AIMessage | Exception
) -> tuple[Any, list[dict[str, Any]]]:
    """A scripted model in place of the chat model, and the keyword arguments it was built with."""
    model = scripted(*turns)
    built: list[dict[str, Any]] = []

    def build(http_client: object, settings: Settings, **kwargs: Any) -> Any:
        built.append(kwargs)
        return model

    monkeypatch.setattr(chat, "build_chat_model", build)
    return model, built


def test_a_session_records_its_turns_and_rewrites_the_summary(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    model, built = install_model(
        monkeypatch,
        tool_calls(("Turn", FIRST_TURN)),
        tool_calls(*WRITES),
        tool_calls(("Turn", SECOND_TURN)),
        tool_calls(("Turn", THIRD_TURN)),
    )

    code = chat.main(
        ["1"],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers("", "  ", ANSWER, "Thanks", "/end"),
    )

    assert code == 0
    assert built == [{"timeout_seconds": MODEL_CALL_TIMEOUT_SECONDS, "reasoning_effort": "low"}]
    # The first turn opens on the person's opening line, the later ones replay it as JSON.
    first, second, third, fourth = model.calls
    assert isinstance(first[0], SystemMessage)
    assert "# The group\n\n**Bags for short trips**\n\n- Purpose: weekend trips\n" in first[0].text
    assert (
        f"- ID {DUFFEL_HANDLE}: Gray weekender duffel (bags; gray, brown; in the Bedroom wardrobe; used a few times a year; bought for $65, upkeep $0 a year)\n"
        in first[0].text
    )
    assert "# Active trials\n\nNone.\n\nToday is 2026-07-15.\n" in first[0].text
    assert (type(first[1]), first[1].text) == (HumanMessage, OPENING)
    assert second[0].text == first[0].text
    assert [type(message) for message in second] == [
        SystemMessage,
        HumanMessage,
        AIMessage,
        HumanMessage,
    ]
    assert second[1].text == OPENING
    replayed = json.loads(second[2].text)
    assert replayed["reply"] == FIRST_TURN["reply"]
    assert [candidate["item_id"] for candidate in replayed["candidates"]] == [DUFFEL_HANDLE]
    assert second[3].text == ANSWER
    # The tools answer the model, then the next turn's prompt shows what they wrote.
    assert [type(message) for message in third[4:]] == [AIMessage, ToolMessage, ToolMessage]
    assert json.loads(third[5].text) == {
        "saved": {"text": "I never take two bags.", "about": "the person", "relatedItem": None}
    }
    assert json.loads(third[6].text) == {
        "started": {
            "item": "Gray weekender duffel",
            "endsOn": "2026-08-14",
            "substitutes": "Olive roll-top backpack",
        }
    }
    assert (
        f"\n- I never take two bags.\n\n# Active trials\n\n- ID {DUFFEL_HANDLE}, Gray weekender duffel, "
        "until 2026-08-14; substitutes: Olive roll-top backpack\n\nToday is 2026-07-15.\n"
        in fourth[0].text
    )
    assert [type(message) for message in fourth[1:]] == [
        HumanMessage,
        AIMessage,
        HumanMessage,
        AIMessage,
        HumanMessage,
    ]
    assert [note["text"] for note in json.loads(fourth[4].text)["saved_notes"]] == [
        "I never take two bags."
    ]
    assert fourth[5].text == "Thanks"
    document = json.loads((results / "session-1.json").read_text())
    assert (document["group"], document["run"], document["title"]) == (1, 1, "Bags for short trips")
    assert document["item_ids"] == [str(SUITCASE), str(DUFFEL), str(BACKPACK)]
    assert (document["today"], document["ended"], document["error"]) == ("2026-07-15", "end", None)
    assert document["configuration"] == {"chat_model": CHAT_MODEL, "reasoning_effort": "low"}
    assert [turn["person"] for turn in document["turns"]] == [OPENING, ANSWER, "Thanks"]
    turn = document["turns"][0]["turn"]
    assert turn["candidates"] == [
        {
            **FIRST_TURN["candidates"][0],
            "item_id": str(DUFFEL),
            "substitute_ids": [str(BACKPACK), str(SUITCASE)],
        }
    ]
    assert (turn["saved_notes"], turn["trials"]) == ([], [])
    # The candidate itself is no substitute, and the check records it like the unknown IDs.
    assert document["turns"][0]["dropped_ids"] == ["bogus", DUFFEL_HANDLE, handle(99)]
    second_turn = document["turns"][1]
    assert second_turn["turn"]["saved_notes"] == [
        {"text": "I never take two bags.", "item_id": None, "related_item_id": None}
    ]
    [trial] = second_turn["turn"]["trials"]
    assert uuid.UUID(trial["id"])
    assert {key: value for key, value in trial.items() if key != "id"} == {
        "item_id": str(DUFFEL),
        "ends_on": "2026-08-14",
        "substitutes": "Olive roll-top backpack",
    }
    assert second_turn["tool_calls"] == [
        {"name": name, "arguments": arguments, "status": "ok", "summary": summary}
        for (name, arguments), summary in zip(WRITES, ["1 note", "1 trial"], strict=True)
    ]
    assert [turn["model_calls"] for turn in document["turns"]] == [1, 2, 1]
    assert (document["tokens"], document["cost_usd"]) == (480, pytest.approx(0.0004))
    transcript = (results / "session-1.md").read_text()
    assert transcript.startswith(
        "# Session on group 1, Bags for short trips\n\nRun 1. Model `openai/gpt-5.6-luna` at reasoning effort `low`, today 2026-07-15. 3 turns, $0.0004, ended: end.\n\nItems: Navy hard-shell suitcase, Gray weekender duffel, Olive roll-top backpack.\n\n## Transcript\n\n**You:** Start the review\n\n**Agent:**\n\nThe duffel is the first candidate.\n\nCandidates:\n1. Gray weekender duffel: The backpack covers it.\n   Substitutes: Olive roll-top backpack, Navy hard-shell suitcase. Purchase: none.\n   Losses: A flat bag.\n   Benefit: Shelf space.\n\nQuestion: Do you ever take two bags?\nDropped IDs: bogus, "
    )
    assert (
        f'\n\n**You:** {ANSWER}\n\n**Agent:**\n\nThen a trial of thirty days.\nSaved: "I never take two bags." (about you)\nStarted a trial: Gray weekender duffel, until 2026-08-14; substitutes: Olive roll-top backpack\n\n**You:** Thanks\n\n**Agent:**\n\nGood luck.\n\n## Record\n'
        in transcript
    )
    assert transcript.endswith("- **Rejected candidates:** each with its reason.\n")
    summary = (results / "summary.md").read_text()
    assert "| 1 | 1 | 3 | end | Gray weekender duffel, 30 days | 1 | $0.0004 |\n" in summary
    assert (
        "- At least one session reached a trial with a named substitute: yes (group 1).\n"
        in summary
    )
    assert "| Session turns | 4 | 480 | $0.0004 |\n" in summary
    out = capsys.readouterr().out
    assert out.startswith(
        "Group 1: Bags for short trips\nItems: Navy hard-shell suitcase, Gray weekender duffel, Olive roll-top backpack\nToday is 2026-07-15. /end ends the session.\n--- Turn 1, "
    )
    assert "\nQuestion: Do you ever take two bags?\n" in out
    assert out.endswith(
        f"3 turns, $0.0004. Wrote {results / 'session-1'}.md and {results / 'summary.md'}\n"
    )


def test_another_session_on_the_same_group_is_another_run(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
) -> None:
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))
    assert (
        chat.main(
            ["1", "--max-turns", "1"],
            settings=make_settings(),
            eval_dir=eval_dir,
            ask=scripted_answers(),
        )
        == 0
    )
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))

    code = chat.main(
        ["1", "--max-turns", "1", "--today", "2026-01-15"],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers(),
    )

    assert code == 0
    document = json.loads((results / "session-1-2.json").read_text())
    assert (document["run"], document["ended"], document["today"]) == (2, "max_turns", "2026-01-15")
    summary = (results / "summary.md").read_text()
    assert (
        "| 1 | 1 | 1 | max_turns |  | 0 | $0.0001 |\n| 1 | 2 | 1 | max_turns |  | 0 | $0.0001 |\n"
        in summary
    )
    assert "- At least one session reached a trial with a named substitute: no.\n" in summary


def test_the_session_runs_in_the_named_folder(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
) -> None:
    install_model(monkeypatch, tool_calls(("Turn", FIRST_TURN)))
    elsewhere = eval_dir / "elsewhere"
    shutil.copytree(results, elsewhere)

    code = chat.main(
        ["2", "--results", str(elsewhere), "--max-turns", "1"],
        settings=make_settings(),
        eval_dir=eval_dir,
        ask=scripted_answers(),
    )

    assert code == 0
    assert (elsewhere / "session-2.json").is_file()
    assert not (results / "session-2.json").exists()


@pytest.mark.parametrize(
    ("turn", "code", "message"),
    [
        (httpx.ReadTimeout("slow"), "provider_timeout", "OpenRouter did not answer in time."),
        (
            AIMessage("Here is my ranking."),
            "invalid_model_output",
            "The model answered without the turn tool.",
        ),
    ],
    ids=["timeout", "no-tool"],
)
def test_a_failed_turn_ends_the_session_and_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
    turn: AIMessage | Exception,
    code: str,
    message: str,
) -> None:
    install_model(monkeypatch, turn)

    exit_code = chat.main(
        ["1"], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers(ANSWER)
    )

    assert exit_code == 1
    document = json.loads((results / "session-1.json").read_text())
    assert (document["turns"], document["ended"]) == ([], "error")
    assert document["error"] == {"code": code, "message": message}
    assert f"\nThe turn failed: `{code}`, {message}\n" in (results / "session-1.md").read_text()
    assert f"The turn failed: {code} ({message})\n" in capsys.readouterr().out


def test_the_session_needs_a_discovery_and_a_group_it_proposed(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_model(monkeypatch)

    assert (
        chat.main(["1"], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers()) == 1
    )
    assert capsys.readouterr().err == (
        "No discovery results. `uv run python -m evals.decluttering.discover` runs the discovery.\n"
    )
    assert (
        chat.main(
            ["1"],
            settings=make_settings(openrouter_api_key=None),
            eval_dir=eval_dir,
            ask=scripted_answers(),
        )
        == 1
    )
    assert capsys.readouterr().err == "OPENROUTER_API_KEY is not set in backend/.env.\n"


def test_the_session_needs_a_group_the_discovery_proposed(
    monkeypatch: pytest.MonkeyPatch,
    make_settings: Callable[..., Settings],
    eval_dir: Path,
    results: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    install_model(monkeypatch)

    assert (
        chat.main(["4"], settings=make_settings(), eval_dir=eval_dir, ask=scripted_answers()) == 1
    )
    assert capsys.readouterr().err == "The discovery proposed 3 groups.\n"
