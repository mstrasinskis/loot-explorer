"""The recognition eval: sends each eval photo to each model and writes the results.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.recognition.run --models <id,id,...> --runs 3 --max-cost-usd 2

Each call gets the app's timeout, OPENROUTER_TIMEOUT_SECONDS. Set it for the command to give slow
models longer.
"""

import argparse
import asyncio
import datetime
import hashlib
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.errors import ApiError
from app.recognition.model_catalog import RECOGNITION_MODELS
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.service import recognize_image
from app.schemas import Usage
from evals.recognition.scoring import Run, score, summarize
from evals.search.ground_truth import LABELS_DIR, ExpectedItem, load_case

EVAL_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Photo:
    name: str
    data: bytes
    expected: list[ExpectedItem]


def load_photos(eval_dir: Path, labels_dir: Path = LABELS_DIR) -> list[Photo]:
    """Read each photo in images/ with its ground truth from `labels_dir`."""
    return [
        Photo(path.stem, path.read_bytes(), load_case(labels_dir / f"{path.stem}.json"))
        for path in sorted((eval_dir / "images").glob("*.jpg"))
    ]


def prompt_hash() -> str:
    """SHA-256 of the prompt and the output schema, so results of different prompts never mix."""
    text = build_recognition_prompt() + json.dumps(OUTPUT_SCHEMA)
    return hashlib.sha256(text.encode()).hexdigest()


def results_folder(eval_dir: Path, digest: str) -> Path:
    """A new folder, because results are never overwritten.

    Another run of the same prompt on the same day gets a folder ending in -2, then -3.
    """
    name = f"{datetime.date.today().isoformat()}-{digest[:12]}"
    folder, number = eval_dir / "results" / name, 1
    while folder.exists():
        number += 1
        folder = eval_dir / "results" / f"{name}-{number}"
    return folder


async def call_model(
    client: httpx.AsyncClient, settings: Settings, model: str, photo: Photo, round_number: int
) -> Run:
    log: dict[str, object] = {}
    error: ApiError | None = None
    usage: Usage | None = None
    items: list[dict[str, Any]] = []
    started = time.perf_counter()
    try:
        response = await recognize_image(client, settings, model, photo.data, "image/jpeg", log)
    except ApiError as caught:
        error, usage = caught, caught.usage
    else:
        usage = response.usage
        items = [
            {
                "name": item.name,
                "description": item.description,
                "category": item.category,
                "box_2d": list(item.box_2d),
            }
            for item in response.items
        ]
    latency = time.perf_counter() - started
    labels, overlaps, category_correct = score(photo.expected, items)
    # The match goes first, so metrics.json shows which item it is before the model's text.
    items = [
        {"expected_label": label, "iou": None if overlap is None else round(overlap, 3)} | item
        for label, overlap, item in zip(labels, overlaps, items, strict=True)
    ]
    dropped = log.get("dropped_items", 0)
    return Run(
        model=model,
        photo=photo.name,
        round=round_number,
        error=error.code if error else None,
        error_message=error.message if error else None,
        items=items,
        dropped_items=dropped if isinstance(dropped, int) else 0,
        latency_seconds=round(latency, 3),
        # A call without usage counts as free, though OpenRouter still bills a timeout.
        cost_usd=usage.cost_cents / 100 if usage else 0.0,
        expected=len(photo.expected),
        matched=sum(label is not None for label in labels),
        category_correct=category_correct,
    )


async def run_eval(
    settings: Settings,
    models: list[str],
    photos: list[Photo],
    runs: int,
    max_cost_usd: float,
    report: Callable[[str], None],
) -> tuple[list[Run], bool]:
    """Call the models one at a time until every run is done or the spend reaches the cap.

    Each round sends every photo to every model once, so a stopped eval leaves every model with
    about the same number of runs. Returns the runs and whether the cap stopped them.
    """
    done: list[Run] = []
    spent = 0.0
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        for round_number in range(1, runs + 1):
            for photo in photos:
                for model in models:
                    if spent >= max_cost_usd:
                        return done, True
                    run = await call_model(client, settings, model, photo, round_number)
                    spent += run.cost_usd
                    done.append(run)
                    # Never the model output.
                    outcome = (
                        f"{run.error} ({run.error_message})"
                        if run.error
                        else f"{len(run.items)} items"
                    )
                    report(
                        f"[{round_number}/{runs}] {photo.name} {model}: {outcome}, "
                        f"{run.latency_seconds:.1f} s, ${run.cost_usd:.4f}"
                    )
    return done, False


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0%}"


def _score(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def render_summary(meta: dict[str, Any], metrics: dict[str, dict[str, Any]]) -> str:
    photos = ", ".join(f"`{name}` ({count} items)" for name, count in meta["photos"].items())
    lines = [
        f"# Recognition eval, {meta['date']}",
        "",
        f"- **Prompt hash:** `{meta['prompt_hash']}`",
        f"- **Photos:** {photos}",
        f"- **Runs:** {meta['runs_per_photo']} per photo and model, {meta['calls']} of "
        f"{meta['planned_calls']} calls made",
        f"- **Timeout:** {meta['timeout_seconds']:g} s per call",
        f"- **Cost:** ${meta['spent_usd']:.4f}, with a cap of ${meta['max_cost_usd']:.2f}",
    ]
    if meta["stopped_at_cost_cap"]:
        lines.append("- **The cost cap stopped the eval early.**")
    lines += [
        "",
        "| Model | Box score | F1 | Recall | Precision | Category accuracy | Schema-valid "
        "| Failed runs | Dropped items | Latency median / max | Cost mean / total |",
        "|-------|----------:|---:|-------:|----------:|------------------:|-------------:"
        "|-------------|--------------:|---------------------:|------------------:|",
    ]
    for model, m in metrics.items():
        failed = ", ".join(f"{code}: {count}" for code, count in m["failed_runs"].items())
        lines.append(
            f"| `{model}` | {_score(m['box_score'])} | {_percent(m['f1'])} "
            f"| {_percent(m['recall'])} | {_percent(m['precision'])} "
            f"| {_percent(m['category_accuracy'])} | {_percent(m['schema_valid_rate'])} "
            f"| {failed or 'none'} | {m['dropped_items']} "
            f"| {m['latency_median_seconds']:.1f} / {m['latency_max_seconds']:.1f} s "
            f"| ${m['cost_mean_usd']:.4f} / ${m['cost_total_usd']:.4f} |"
        )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.recognition.run",
        description="Send each eval photo to each model and write the results. "
        "This spends OpenRouter credits.",
    )
    parser.add_argument(
        "--models", required=True, help="comma-separated model IDs from model_catalog.py"
    )
    parser.add_argument("--runs", type=int, default=3, help="runs per photo and model")
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        required=True,
        help="make no further calls once the spend reaches this",
    )
    args = parser.parse_args(argv)
    args.models = list(dict.fromkeys(model.strip() for model in args.models.split(",")))
    unknown = [model for model in args.models if model not in RECOGNITION_MODELS]
    if unknown:
        parser.error(f"not in model_catalog.py: {', '.join(map(repr, unknown))}")
    if args.runs < 1 or args.max_cost_usd <= 0:
        parser.error("--runs and --max-cost-usd must be positive")
    return args


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
    labels_dir: Path = LABELS_DIR,
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    digest = prompt_hash()
    photos = load_photos(eval_dir, labels_dir)
    runs, stopped = asyncio.run(
        run_eval(settings, args.models, photos, args.runs, args.max_cost_usd, print)
    )
    metrics = summarize(runs)
    folder = results_folder(eval_dir, digest)
    meta = {
        "date": folder.name[:10],
        "prompt_hash": digest,
        "photos": {photo.name: len(photo.expected) for photo in photos},
        "runs_per_photo": args.runs,
        "timeout_seconds": settings.openrouter_timeout_seconds,
        "calls": len(runs),
        "planned_calls": args.runs * len(photos) * len(args.models),
        "max_cost_usd": args.max_cost_usd,
        "spent_usd": sum(run.cost_usd for run in runs),
        "stopped_at_cost_cap": stopped,
    }
    folder.mkdir(parents=True)
    document = {**meta, "models": metrics, "runs": [asdict(run) for run in runs]}
    (folder / "metrics.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    (folder / "summary.md").write_text(render_summary(meta, metrics), encoding="utf-8")
    print(f"Wrote {folder / 'summary.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
