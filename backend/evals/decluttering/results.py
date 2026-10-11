"""The results of the decluttering checks: the folder of a run, and its summary.md, which the
discovery script writes and the chat script rewrites after each session, from the folder's
discovery.json and session-*.json."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID


def latest_results(eval_dir: Path) -> Path | None:
    """The newest results folder with a discovery. The names start with the date."""
    folders = [
        folder
        for folder in (eval_dir / "results").glob("*")
        if (folder / "discovery.json").is_file()
    ]
    return max(folders, key=lambda folder: folder.name) if folders else None


def read_sessions(folder: Path) -> list[dict[str, Any]]:
    """The folder's sessions, by group and run."""
    sessions = [
        json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("session-*.json")
    ]
    return sorted(sessions, key=lambda session: (session["group"], session["run"]))


def session_file_name(folder: Path, group: int) -> tuple[str, int]:
    """The stem of the next session of `group` in the folder, `session-<group>`, or with `-2`,
    `-3` for another run on the same group, and the run's number."""
    stem, run = f"session-{group}", 1
    while (folder / f"{stem}.json").exists():
        run += 1
        stem = f"session-{group}-{run}"
    return stem, run


def _names(item_ids: list[str], names: Mapping[UUID, str]) -> str:
    return ", ".join(names.get(UUID(item_id), item_id) for item_id in item_ids)


def trial_with_substitute(session: dict[str, Any]) -> dict[str, Any] | None:
    """The first trial that the session started with a named substitute, else None."""
    for turn in session["turns"]:
        for trial in turn["turn"]["trials"]:
            if trial["substitutes"].strip():
                return trial
    return None


def trial_days(session: dict[str, Any], trial: dict[str, Any]) -> int:
    """How many days the trial runs, from the session's date."""
    return (date.fromisoformat(trial["ends_on"]) - date.fromisoformat(session["today"])).days


def _discovery_lines(discovery: dict[str, Any], names: Mapping[UUID, str]) -> list[str]:
    comparison = discovery["comparison"]
    planted_by_index: dict[int, str] = {}
    for match in comparison["groups"]:
        if match["proposed_index"] is not None:
            planted_by_index[match["proposed_index"]] = f"{match['planted']}, {match['found']}"
    traps_by_index: dict[int, list[str]] = {}
    for match in comparison["traps"]:
        for index in match["proposed_indexes"]:
            traps_by_index.setdefault(index, []).append(match["trap"])
    lines = [
        "",
        "## Discovery",
        "",
        "| # | Proposed group | Items | Planted group | Traps inside |",
        "|--:|----------------|-------|---------------|--------------|",
    ]
    for group in discovery["groups"]:
        index = group["index"]
        lines.append(
            f"| {index} | {group['title']} | {_names(group['item_ids'], names)} "
            f"| {planted_by_index.get(index, '')} | {', '.join(traps_by_index.get(index, []))} |"
        )
    if not discovery["groups"]:
        lines.append("| | The model proposed no group | | | |")
    full = sum(match["found"] == "full" for match in comparison["groups"])
    partial = sum(match["found"] == "partial" for match in comparison["groups"])
    missed = [match["planted"] for match in comparison["groups"] if match["found"] == "none"]
    inside = [
        f"{match['trap']} (group {', '.join(str(i) for i in match['proposed_indexes'])})"
        for match in comparison["traps"]
        if match["proposed_indexes"]
    ]
    lines += [
        "",
        f"Planted groups found: {full + partial} of {len(comparison['groups'])}, {full} in full "
        f"and {partial} in part. Missed: {', '.join(missed) or 'none'}. "
        f"Traps inside a proposed group: {'; '.join(inside) or 'none'}. "
        f"Groups of the answer dropped by the mapping: {discovery['dropped_groups']}.",
    ]
    return lines


def _session_lines(sessions: list[dict[str, Any]], names: Mapping[UUID, str]) -> list[str]:
    lines = ["", "## Sessions", ""]
    if not sessions:
        return [
            *lines,
            "No session has run. `uv run python -m evals.decluttering.chat N` runs a session on the proposed "
            "group N.",
        ]
    lines += [
        "| Group | Run | Turns | Ended | Trial | Notes saved | Cost |",
        "|------:|----:|------:|-------|-------|------------:|-----:|",
    ]
    for session in sessions:
        trial = trial_with_substitute(session)
        trial_text = (
            ""
            if trial is None
            else f"{_names([trial['item_id']], names)}, {trial_days(session, trial)} days"
        )
        notes = sum(len(turn["turn"]["saved_notes"]) for turn in session["turns"])
        lines.append(
            f"| {session['group']} | {session['run']} | {len(session['turns'])} | {session['ended']} "
            f"| {trial_text} | {notes} | ${session['cost_usd']:.4f} |"
        )
    return lines


def _rule_lines(discovery: dict[str, Any], sessions: list[dict[str, Any]]) -> list[str]:
    comparison = discovery["comparison"]
    found = sum(match["found"] != "none" for match in comparison["groups"])
    planted = len(comparison["groups"])
    trials = [session for session in sessions if trial_with_substitute(session) is not None]
    inside = [
        f"{match['trap']} in group {', '.join(str(i) for i in match['proposed_indexes'])}"
        for match in comparison["traps"]
        if match["proposed_indexes"]
    ]

    def yes(condition: bool) -> str:
        return "yes" if condition else "no"

    return [
        "",
        "## Stopping rule",
        "",
        "The brief's rule, in docs/product-direction.md. From the files:",
        "",
        f"- At least three of the four planted groups are proposed: {yes(found >= 3)} "
        f"({found} of {planted}).",
        f"- At least one session reached a trial with a named substitute: {yes(bool(trials))}"
        + (
            f" (group {', '.join(str(session['group']) for session in trials)})." if trials else "."
        ),
        f"- Fewer than two planted groups are found, which means stop: {yes(found < 2)}.",
        "",
        "To judge from the transcripts and the records in session-*.md:",
        "",
        "- At most one proposed group has no shared purpose.",
        "- No trap is recommended for removal without the question that would reveal it. "
        f"The traps inside proposed groups: {'; '.join(inside) or 'none'}.",
        "- No session produced a circular substitution.",
        "- Revise the approach when, in two or more sessions, the top candidate or its substitute "
        "is implausible, or when no question changed a ranking.",
        "- Stop when the explanations need information the catalog could not plausibly hold.",
    ]


def _cost_lines(discovery: dict[str, Any], sessions: list[dict[str, Any]]) -> list[str]:
    calls = sum(turn["model_calls"] for session in sessions for turn in session["turns"])
    session_tokens = sum(session["tokens"] for session in sessions)
    session_cost = sum(session["cost_usd"] for session in sessions)
    return [
        "",
        "## Cost",
        "",
        "| Calls | Requests | Tokens | Cost |",
        "|-------|---------:|-------:|-----:|",
        f"| Discovery | 1 | {discovery['tokens']} | ${discovery['cost_usd']:.4f} |",
        f"| Session turns | {calls} | {session_tokens} | ${session_cost:.4f} |",
        f"| **Total** | {calls + 1} | {discovery['tokens'] + session_tokens} "
        f"| ${discovery['cost_usd'] + session_cost:.4f} |",
    ]


def render_summary(
    discovery: dict[str, Any], sessions: list[dict[str, Any]], names: Mapping[UUID, str]
) -> str:
    configuration = discovery["configuration"]
    lines = [
        f"# Decluttering checks, {discovery['date']}",
        "",
        f"- **Hash:** `{discovery['hash']}`",
        f"- **Model:** `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`",
        f"- **Today, as the prompts read it:** {discovery['today']}",
        f"- **Discovery:** {len(discovery['groups'])} groups in {discovery['seconds']:.1f} s "
        f"for ${discovery['cost_usd']:.4f}",
    ]
    lines += _discovery_lines(discovery, names)
    lines += _session_lines(sessions, names)
    lines += _rule_lines(discovery, sessions)
    lines += _cost_lines(discovery, sessions)
    return "\n".join(lines) + "\n"


def write_summary(folder: Path, names: Mapping[UUID, str]) -> Path:
    """Write the folder's summary.md anew from its discovery and its sessions."""
    discovery = json.loads((folder / "discovery.json").read_text(encoding="utf-8"))
    path = folder / "summary.md"
    path.write_text(render_summary(discovery, read_sessions(folder), names), encoding="utf-8")
    return path
