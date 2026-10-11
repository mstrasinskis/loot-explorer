"""The results of the synthetic reviews: the folder of a run, and its summary.md, which the
discovery script writes and the chat script rewrites after each review, from the folder's
discovery.json and review-*.json."""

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


def read_reviews(folder: Path) -> list[dict[str, Any]]:
    """The folder's reviews, by group and run."""
    reviews = [
        json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("review-*.json")
    ]
    return sorted(reviews, key=lambda review: (review["group"], review["run"]))


def review_file_name(folder: Path, group: int) -> tuple[str, int]:
    """The stem of the next review of `group` in the folder, `review-<group>`, or with `-2`,
    `-3` for another run on the same group, and the run's number."""
    stem, run = f"review-{group}", 1
    while (folder / f"{stem}.json").exists():
        run += 1
        stem = f"review-{group}-{run}"
    return stem, run


def _names(item_ids: list[str], names: Mapping[UUID, str]) -> str:
    return ", ".join(names.get(UUID(item_id), item_id) for item_id in item_ids)


def trial_with_substitute(review: dict[str, Any]) -> dict[str, Any] | None:
    """The first trial that the review started with a named substitute, else None."""
    for turn in review["turns"]:
        for trial in turn["turn"]["trials"]:
            if trial["substitutes"].strip():
                return trial
    return None


def trial_days(review: dict[str, Any], trial: dict[str, Any]) -> int:
    """How many days the trial runs, from the review's date."""
    return (date.fromisoformat(trial["ends_on"]) - date.fromisoformat(review["today"])).days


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


def _review_lines(reviews: list[dict[str, Any]], names: Mapping[UUID, str]) -> list[str]:
    lines = ["", "## Reviews", ""]
    if not reviews:
        return [
            *lines,
            "No review has run. `uv run python -m evals.decluttering.chat N` reviews the proposed "
            "group N.",
        ]
    lines += [
        "| Group | Run | Turns | Ended | Trial | Notes saved | Cost |",
        "|------:|----:|------:|-------|-------|------------:|-----:|",
    ]
    for review in reviews:
        trial = trial_with_substitute(review)
        trial_text = (
            ""
            if trial is None
            else f"{_names([trial['item_id']], names)}, {trial_days(review, trial)} days"
        )
        notes = sum(len(turn["turn"]["saved_notes"]) for turn in review["turns"])
        lines.append(
            f"| {review['group']} | {review['run']} | {len(review['turns'])} | {review['ended']} "
            f"| {trial_text} | {notes} | ${review['cost_usd']:.4f} |"
        )
    return lines


def _rule_lines(discovery: dict[str, Any], reviews: list[dict[str, Any]]) -> list[str]:
    comparison = discovery["comparison"]
    found = sum(match["found"] != "none" for match in comparison["groups"])
    planted = len(comparison["groups"])
    trials = [review for review in reviews if trial_with_substitute(review) is not None]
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
        f"- At least one review reached a trial with a named substitute: {yes(bool(trials))}"
        + (f" (group {', '.join(str(review['group']) for review in trials)})." if trials else "."),
        f"- Fewer than two planted groups are found, which means stop: {yes(found < 2)}.",
        "",
        "To judge from the transcripts and the records in review-*.md:",
        "",
        "- At most one proposed group has no shared purpose.",
        "- No trap is recommended for removal without the question that would reveal it. "
        f"The traps inside proposed groups: {'; '.join(inside) or 'none'}.",
        "- No session produced a circular substitution.",
        "- Revise the approach when, in two or more reviews, the top candidate or its substitute "
        "is implausible, or when no question changed a ranking.",
        "- Stop when the explanations need information the catalog could not plausibly hold.",
    ]


def _cost_lines(discovery: dict[str, Any], reviews: list[dict[str, Any]]) -> list[str]:
    calls = sum(turn["model_calls"] for review in reviews for turn in review["turns"])
    review_tokens = sum(review["tokens"] for review in reviews)
    review_cost = sum(review["cost_usd"] for review in reviews)
    return [
        "",
        "## Cost",
        "",
        "| Calls | Requests | Tokens | Cost |",
        "|-------|---------:|-------:|-----:|",
        f"| Discovery | 1 | {discovery['tokens']} | ${discovery['cost_usd']:.4f} |",
        f"| Review turns | {calls} | {review_tokens} | ${review_cost:.4f} |",
        f"| **Total** | {calls + 1} | {discovery['tokens'] + review_tokens} "
        f"| ${discovery['cost_usd'] + review_cost:.4f} |",
    ]


def render_summary(
    discovery: dict[str, Any], reviews: list[dict[str, Any]], names: Mapping[UUID, str]
) -> str:
    configuration = discovery["configuration"]
    lines = [
        f"# Synthetic reviews, {discovery['date']}",
        "",
        f"- **Hash:** `{discovery['hash']}`",
        f"- **Model:** `{configuration['chat_model']}` at reasoning effort "
        f"`{configuration['reasoning_effort']}`",
        f"- **Today, as the prompts read it:** {discovery['today']}",
        f"- **Discovery:** {len(discovery['groups'])} groups in {discovery['seconds']:.1f} s "
        f"for ${discovery['cost_usd']:.4f}",
    ]
    lines += _discovery_lines(discovery, names)
    lines += _review_lines(reviews, names)
    lines += _rule_lines(discovery, reviews)
    lines += _cost_lines(discovery, reviews)
    return "\n".join(lines) + "\n"


def write_summary(folder: Path, names: Mapping[UUID, str]) -> Path:
    """Write the folder's summary.md anew from its discovery and its reviews."""
    discovery = json.loads((folder / "discovery.json").read_text(encoding="utf-8"))
    path = folder / "summary.md"
    path.write_text(render_summary(discovery, read_reviews(folder), names), encoding="utf-8")
    return path
