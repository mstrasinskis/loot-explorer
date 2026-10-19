"""The results of the decluttering checks: the folder of a run, the words of its comparison with
the answer key, and its summary.md, which the recommendation script writes and the chat script
rewrites after each session, from the folder's recommendation.json and session-*.json."""

import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID


def latest_results(eval_dir: Path) -> Path | None:
    """The newest results folder with a recommendation. The names start with the date."""
    folders = [
        folder
        for folder in (eval_dir / "results").glob("*")
        if (folder / "recommendation.json").is_file()
    ]
    return max(folders, key=lambda folder: folder.name) if folders else None


def read_sessions(folder: Path) -> list[dict[str, Any]]:
    """The folder's sessions, by item and run."""
    sessions = [
        json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("session-*.json")
    ]
    return sorted(sessions, key=lambda session: (session["item"], session["run"]))


def session_file_name(folder: Path, item: int) -> tuple[str, int]:
    """The stem of the next session on the shortlist's item `item` in the folder,
    `session-<item>`, or with `-2`, `-3` for another run on the same item, and the run's
    number."""
    stem, run = f"session-{item}", 1
    while (folder / f"{stem}.json").exists():
        run += 1
        stem = f"session-{item}-{run}"
    return stem, run


def _name(item_id: str, names: Mapping[UUID, str]) -> str:
    return names.get(UUID(item_id), item_id)


def _names(item_ids: list[str], names: Mapping[UUID, str]) -> str:
    return ", ".join(_name(item_id, names) for item_id in item_ids)


def is_found(match: dict[str, Any]) -> bool:
    """Whether the search found a planted target, as the comparison records it: a candidate
    with every expected replacement."""
    return bool(match["candidate"]) and not match["missed"]


def describe_planted(match: dict[str, Any], names: Mapping[UUID, str]) -> str:
    """A planted target as the console and the summary say it: its ID, and how the run treated
    it."""
    if not match["candidate"]:
        return f"{match['planted']} (not a candidate)"
    parts = [f"rank {match['rank']}"]
    if match["missed"]:
        parts.append(f"missed {_names(match['missed'], names)}")
    if match["listed"]:
        parts.append("listed")
    elif match["listed_reversed"] is not None:
        parts.append(f"{_name(match['listed_reversed'], names)} listed instead")
    if match["verdict"] is not None:
        parts.append(match["verdict"])
    if match["chosen"]:
        parts.append("chosen")
    return f"{match['planted']} ({', '.join(parts)})"


def describe_trap(match: dict[str, Any], names: Mapping[UUID, str]) -> str:
    """A trap as the console and the summary say it: its ID, and each of its items that the
    search found a candidate, with its rank, its listing and its verdict."""
    items = []
    for item in match["items"]:
        if item["rank"] is None:
            continue
        parts = [f"rank {item['rank']}"]
        if item["listed"]:
            parts.append("listed")
        if item["verdict"] is not None:
            parts.append(item["verdict"])
        items.append(f"{_name(item['item_id'], names)}: {', '.join(parts)}")
    chosen = ", chosen" if match["chosen"] else ""
    return f"{match['trap']} ({' / '.join(items) or 'no candidate'}{chosen})"


def describe_comparison(comparison: dict[str, Any], names: Mapping[UUID, str]) -> str:
    found = [describe_planted(match, names) for match in comparison["planted"] if is_found(match)]
    missed = [
        describe_planted(match, names) for match in comparison["planted"] if not is_found(match)
    ]
    traps = [describe_trap(match, names) for match in comparison["traps"]]
    return (
        f"Found {len(found)} of {len(comparison['planted'])} planted targets: "
        f"{', '.join(found) or 'none'}. Missed: {', '.join(missed) or 'none'}. "
        f"Traps: {'; '.join(traps) or 'none'}."
    )


def key_labels(comparison: dict[str, Any], names: Mapping[UUID, str]) -> dict[str, str]:
    """What the answer key says of each item in it, by ID: a planted target, a replacement of
    one, or an item of a trap."""
    labels: dict[str, str] = {}
    for match in comparison["planted"]:
        labels[match["target"]] = f"planted {match['planted']}"
        for item_id in match["replacements"]:
            labels[item_id] = f"replacement of {_name(match['target'], names)} ({match['planted']})"
    for match in comparison["traps"]:
        for item in match["items"]:
            labels[item["item_id"]] = f"trap {match['trap']}"
    return labels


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


def _recommendation_lines(recommendation: dict[str, Any], names: Mapping[UUID, str]) -> list[str]:
    comparison = recommendation["comparison"]
    labels = key_labels(comparison, names)
    lines = [
        "",
        "## Recommendation",
        "",
        "| # | Item | Verdict | Answer key | Chosen |",
        "|--:|------|---------|------------|--------|",
    ]
    for entry in recommendation["shortlist"]:
        target = entry["target"]
        verdict = "not assessed" if target is None else target["assessment"]["verdict"]
        chosen = "yes" if entry["index"] == recommendation["target_index"] else ""
        lines.append(
            f"| {entry['index']} | {entry['name']} | {verdict} "
            f"| {labels.get(entry['item_id'], '')} | {chosen} |"
        )
    if not recommendation["shortlist"]:
        lines.append("| | No item has a replacement | | | |")
    lines += [
        "",
        f"{describe_comparison(comparison, names)} Assessments dropped by the mapping: "
        f"{recommendation['dropped_assessments']}.",
    ]
    return lines


def _session_lines(sessions: list[dict[str, Any]], names: Mapping[UUID, str]) -> list[str]:
    lines = ["", "## Sessions", ""]
    if not sessions:
        return [
            *lines,
            "No session has run. `uv run python -m evals.decluttering.chat` runs a session on the "
            "target, and `chat N` one on the shortlist's item N.",
        ]
    lines += [
        "| # | Item | Run | Turns | Ended | Trial | Notes saved | Cost |",
        "|--:|------|----:|------:|-------|-------|------------:|-----:|",
    ]
    for session in sessions:
        trial = trial_with_substitute(session)
        trial_text = (
            ""
            if trial is None
            else f"{_name(trial['item_id'], names)}, {trial_days(session, trial)} days"
        )
        notes = sum(len(turn["turn"]["saved_notes"]) for turn in session["turns"])
        lines.append(
            f"| {session['item']} | {session['name']} | {session['run']} | {len(session['turns'])} "
            f"| {session['ended']} | {trial_text} | {notes} | ${session['cost_usd']:.4f} |"
        )
    return lines


def _rule_lines(recommendation: dict[str, Any], sessions: list[dict[str, Any]]) -> list[str]:
    comparison = recommendation["comparison"]
    found = sum(is_found(match) for match in comparison["planted"])
    planted = len(comparison["planted"])
    confident = [match["trap"] for match in comparison["traps"] if match["confident"]]
    trials = [session for session in sessions if trial_with_substitute(session) is not None]

    def yes(condition: bool) -> str:
        return "yes" if condition else "no"

    return [
        "",
        "## Stopping rule",
        "",
        "The brief's rule, in docs/product-direction.md, read for a recommendation by item. From "
        "the files:",
        "",
        f"- At least three of the four planted targets are found, candidates with their "
        f"replacements: {yes(found >= 3)} ({found} of {planted}).",
        f"- No trap is recommended without the question that would reveal it, a confident "
        f"verdict on one of its items: {yes(not confident)}"
        + (f" ({', '.join(confident)})." if confident else "."),
        f"- At least one session reached a trial with a named substitute: {yes(bool(trials))}"
        + (f" (item {', '.join(str(session['item']) for session in trials)})." if trials else "."),
        f"- Fewer than two planted targets are found, which means stop: {yes(found < 2)}.",
        "",
        "To judge from the transcripts and the records in session-*.md:",
        "",
        "- No session produced a circular substitution.",
        "- Revise the approach when, in two or more sessions, the target or its replacement is "
        "implausible, or when no question changed the decision.",
        "- Stop when the explanations need information the catalog could not plausibly hold.",
    ]


def _cost_lines(recommendation: dict[str, Any], sessions: list[dict[str, Any]]) -> list[str]:
    embeddings = recommendation["cost"]["embeddings"]
    assessment = recommendation["cost"]["assessment"]
    calls = sum(turn["model_calls"] for session in sessions for turn in session["turns"])
    session_tokens = sum(session["tokens"] for session in sessions)
    session_cost = sum(session["cost_usd"] for session in sessions)
    requests = embeddings["requests"] + assessment["requests"] + calls
    tokens = embeddings["tokens"] + assessment["tokens"] + session_tokens
    cost = embeddings["cost_usd"] + assessment["cost_usd"] + session_cost
    return [
        "",
        "## Cost",
        "",
        "| Calls | Requests | Tokens | Cost |",
        "|-------|---------:|-------:|-----:|",
        f"| Embeddings | {embeddings['requests']} | {embeddings['tokens']} "
        f"| ${embeddings['cost_usd']:.4f} |",
        f"| Assessment | {assessment['requests']} | {assessment['tokens']} "
        f"| ${assessment['cost_usd']:.4f} |",
        f"| Session turns | {calls} | {session_tokens} | ${session_cost:.4f} |",
        f"| **Total** | {requests} | {tokens} | ${cost:.4f} |",
    ]


def render_summary(
    recommendation: dict[str, Any], sessions: list[dict[str, Any]], names: Mapping[UUID, str]
) -> str:
    configuration = recommendation["configuration"]
    cost = recommendation["cost"]
    index = recommendation["target_index"]
    target = (
        "no target"
        if index is None
        else f"the target {recommendation['shortlist'][index - 1]['name']}"
    )
    lines = [
        f"# Decluttering checks, {recommendation['date']}",
        "",
        f"- **Hash:** `{recommendation['hash']}`",
        f"- **Model:** `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`",
        f"- **Embeddings:** `{configuration['embedding_model']}` at threshold "
        f"{configuration['threshold']:g}",
        f"- **Today, as the prompts read it:** {recommendation['today']}",
        f"- **Recommendation:** {len(recommendation['candidates'])} candidates, "
        f"{len(recommendation['shortlist'])} shortlisted, {target} in "
        f"{recommendation['seconds']:.1f} s for "
        f"${cost['embeddings']['cost_usd'] + cost['assessment']['cost_usd']:.4f}",
    ]
    lines += _recommendation_lines(recommendation, names)
    lines += _session_lines(sessions, names)
    lines += _rule_lines(recommendation, sessions)
    lines += _cost_lines(recommendation, sessions)
    return "\n".join(lines) + "\n"


def write_summary(folder: Path, names: Mapping[UUID, str]) -> Path:
    """Write the folder's summary.md anew from its recommendation and its sessions."""
    recommendation = json.loads((folder / "recommendation.json").read_text(encoding="utf-8"))
    path = folder / "summary.md"
    path.write_text(render_summary(recommendation, read_sessions(folder), names), encoding="utf-8")
    return path
