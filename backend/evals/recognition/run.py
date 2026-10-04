"""The recognition eval: a candidate model against the configured one, on the eval photos.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.recognition.run <model> --max-cost-usd 1

The candidate is any model ID that OpenRouter serves. The baseline is RECOGNITION_MODEL, and it
runs again every time, because a model can change behind its ID. Each round sends every photo to
both models once, two rounds by default. The results folder gets metrics.json with every answer,
summary.md with the figures and the flag counts, and report.html, which shows every item as each
model cropped it, with its description and metadata, for the check by eye that decides.

Each call gets the app's timeout, OPENROUTER_TIMEOUT_SECONDS. Set it for the command to give slow
models longer.
"""

import argparse
import asyncio
import datetime
import hashlib
import json
import math
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.errors import ApiError
from app.recognition.output_schema import OUTPUT_SCHEMA
from app.recognition.prompt import build_recognition_prompt
from app.recognition.service import recognize_image
from evals.recognition.compare import (
    FIGURE_HEADERS,
    Call,
    PhotoComparison,
    compare,
    figure_cells,
    figures,
    to_record,
)
from evals.recognition.report import render_run

EVAL_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Photo:
    name: str
    data: bytes


def load_photos(eval_dir: Path) -> list[Photo]:
    """Read each photo in images/."""
    return [
        Photo(path.stem, path.read_bytes()) for path in sorted((eval_dir / "images").glob("*.jpg"))
    ]


def prompt_hash() -> str:
    """SHA-256 of the prompt and the output schema. The results record it, so that two runs are
    never compared unawares of a prompt change between them."""
    text = build_recognition_prompt() + json.dumps(OUTPUT_SCHEMA)
    return hashlib.sha256(text.encode()).hexdigest()


def results_folder(eval_dir: Path, suffix: str) -> Path:
    """A new folder, results/<date>-<suffix>, because results are never overwritten.

    Another run with the same suffix on the same day gets a folder ending in -2, then -3.
    """
    name = f"{datetime.date.today().isoformat()}-{suffix}"
    folder, number = eval_dir / "results" / name, 1
    while folder.exists():
        number += 1
        folder = eval_dir / "results" / f"{name}-{number}"
    return folder


def model_slug(model: str) -> str:
    """The model ID as a folder name: `acme/vision-1:free` becomes `acme-vision-1-free`."""
    return model.replace("/", "-").replace(":", "-")


class UnknownModelError(Exception):
    """OpenRouter's model list lacks a model."""


async def temperature_support(settings: Settings, models: Sequence[str]) -> dict[str, bool]:
    """Ask OpenRouter's model list which of the models accept `temperature`.

    The catalog knows only the configured model. Raises UnknownModelError for a model that the
    list lacks, before the eval spends anything.
    """
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        response = await client.get(f"{settings.openrouter_base_url.rstrip('/')}/models")
    response.raise_for_status()
    listed = {
        entry["id"]: "temperature" in entry.get("supported_parameters", [])
        for entry in response.json()["data"]
    }
    unknown = [model for model in models if model not in listed]
    if unknown:
        raise UnknownModelError(f"OpenRouter lists no model {', '.join(map(repr, unknown))}.")
    return {model: listed[model] for model in models}


async def call_model(
    client: httpx.AsyncClient,
    settings: Settings,
    model: str,
    use_temperature: bool,
    photo: Photo,
    round_number: int,
) -> Call:
    log: dict[str, object] = {}
    error: ApiError | None = None
    usage = None
    items: list[dict[str, Any]] = []
    started = time.perf_counter()
    try:
        response = await recognize_image(
            client, settings, model, photo.data, "image/jpeg", log, use_temperature=use_temperature
        )
    except ApiError as caught:
        error, usage = caught, caught.usage
    else:
        usage = response.usage
        # Whole, as the API returns them, for the report and a later look
        items = [item.model_dump(mode="json", by_alias=True) for item in response.items]
    latency = time.perf_counter() - started
    dropped = log.get("dropped_items", 0)
    return Call(
        side=model,
        photo=photo.name,
        round=round_number,
        error=error.code if error else None,
        error_message=error.message if error else None,
        items=items,
        dropped_items=dropped if isinstance(dropped, int) else 0,
        latency_seconds=round(latency, 3),
        # A call without usage counts as free, though OpenRouter still bills a timeout.
        cost_usd=usage.cost_cents / 100 if usage else 0.0,
    )


async def run_eval(
    settings: Settings,
    models: Sequence[str],
    use_temperature: dict[str, bool],
    photos: Sequence[Photo],
    runs: int,
    max_cost_usd: float,
    report: Callable[[str], None],
) -> tuple[list[Call], bool]:
    """Call the models one at a time until every round is done or the spend reaches the cap.

    Each round sends every photo to every model once, so a stopped eval leaves both models with
    about the same number of calls. Returns the calls and whether the cap stopped them.
    """
    done: list[Call] = []
    spent = 0.0
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        for round_number in range(1, runs + 1):
            for photo in photos:
                for model in models:
                    if spent >= max_cost_usd:
                        return done, True
                    call = await call_model(
                        client, settings, model, use_temperature[model], photo, round_number
                    )
                    spent += call.cost_usd
                    done.append(call)
                    # Never the model output.
                    outcome = (
                        f"{call.error} ({call.error_message})"
                        if call.error
                        else f"{len(call.items)} items"
                    )
                    report(
                        f"[{round_number}/{runs}] {photo.name} {model}: {outcome}, "
                        f"{call.latency_seconds:.1f} s, ${call.cost_usd:.4f}"
                    )
    return done, False


def render_summary(document: dict[str, Any], comparisons: list[PhotoComparison]) -> str:
    models = list(document["models"])
    lines = [
        f"# Recognition eval, {document['date']}",
        "",
        f"- **Baseline:** `{document['baseline']}`, the configured model",
        f"- **Candidate:** `{document['candidate']}`",
        f"- **Prompt hash:** `{document['prompt_hash']}`",
        f"- **Photos:** {', '.join(f'`{name}`' for name in document['photos'])}",
        f"- **Rounds:** {document['runs_per_photo']} per photo and model, "
        f"{document['calls_made']} of {document['planned_calls']} calls made",
        f"- **Timeout:** {document['timeout_seconds']:g} s per call",
        f"- **Cost:** ${document['spent_usd']:.4f}, with a cap of ${document['max_cost_usd']:.2f}",
    ]
    if document["stopped_at_cost_cap"]:
        lines.append("- **The cost cap stopped the eval early.**")
    lines += [
        "",
        "The decision is made by eye on `report.html`, which shows every item as each model "
        "cropped it. The flags point to the rows worth a look.",
        "",
        f"| Model | {' | '.join(FIGURE_HEADERS)} |",
        f"|-------|{'|'.join('---' for _ in FIGURE_HEADERS)}|",
    ]
    for model, values in document["models"].items():
        lines.append(f"| `{model}` | {' | '.join(figure_cells(values))} |")
    lines += [
        "",
        "| Photo | Rows | Flagged | Boxes differ | Category differs | Missed | Unstable "
        "| Short description |",
        "|-------|-----:|--------:|-------------:|-----------------:|--------|----------"
        "|-------------------|",
    ]
    for comparison in comparisons:
        per_model = [
            " / ".join(str(comparison.count(flag, model)) for model in models)
            for flag in ("missed", "unstable", "short description")
        ]
        lines.append(
            f"| `{comparison.photo}` | {len(comparison.rows)} | {comparison.flagged} "
            f"| {comparison.count('boxes differ')} | {comparison.count('category differs')} "
            f"| {' | '.join(per_model)} |"
        )
    if len(models) > 1:
        lines += ["", f"The counts per model are {' / '.join(f'`{model}`' for model in models)}."]
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.recognition.run",
        description="Compare a candidate model with RECOGNITION_MODEL on the eval photos, and "
        "write the results with an HTML report. This spends OpenRouter credits.",
    )
    parser.add_argument("candidate", help="the model ID to compare, as OpenRouter names it")
    parser.add_argument(
        "--runs", type=int, default=2, help="rounds, each a call per photo and model (default 2)"
    )
    parser.add_argument(
        "--max-cost-usd",
        type=float,
        required=True,
        help="make no further call once the spend reaches this",
    )
    args = parser.parse_args(argv)
    if args.runs < 1 or not (math.isfinite(args.max_cost_usd) and args.max_cost_usd > 0):
        parser.error("--runs and --max-cost-usd must be positive")
    return args


def main(
    argv: list[str] | None = None, *, settings: Settings | None = None, eval_dir: Path = EVAL_DIR
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    baseline = settings.recognition_model
    models = [baseline] if args.candidate == baseline else [baseline, args.candidate]
    try:
        use_temperature = asyncio.run(temperature_support(settings, models))
    except UnknownModelError as error:
        print(error, file=sys.stderr)
        return 1
    photos = load_photos(eval_dir)
    calls, stopped = asyncio.run(
        run_eval(settings, models, use_temperature, photos, args.runs, args.max_cost_usd, print)
    )
    folder = results_folder(eval_dir, model_slug(args.candidate))
    document = {
        "date": folder.name[:10],
        "prompt_hash": prompt_hash(),
        "baseline": baseline,
        "candidate": args.candidate,
        "photos": [photo.name for photo in photos],
        "runs_per_photo": args.runs,
        "timeout_seconds": settings.openrouter_timeout_seconds,
        "calls_made": len(calls),
        "planned_calls": args.runs * len(photos) * len(models),
        "max_cost_usd": args.max_cost_usd,
        "spent_usd": sum(call.cost_usd for call in calls),
        "stopped_at_cost_cap": stopped,
        "models": {
            model: figures([call for call in calls if call.side == model]) for model in models
        },
        "calls": [to_record(call) for call in calls],
    }
    folder.mkdir(parents=True)
    (folder / "metrics.json").write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    (folder / "summary.md").write_text(render_summary(document, compare(calls)), encoding="utf-8")
    photos_by_name = {photo.name: photo.data for photo in photos}
    (folder / "report.html").write_text(render_run(document, photos_by_name), encoding="utf-8")
    print(f"Wrote {folder / 'report.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
