"""The privacy eval: the privacy check on the eval photos, each with the outcome it must get, and
what each check cost.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.privacy.run --max-cost-usd 0.25

The photos are the synthetic scenes in images/, which `python -m evals.privacy.images` draws,
and the two photos of the recognition eval, which show only belongings; cases.json says what
each must get. Each photo is first resized as the browser resizes it, to 1024 pixels on its
longer side as a JPEG at 80, so that a check costs what it costs in the app. The model is
PRIVACY_MODEL, or `--model`. The run prints each check, and writes every call with the totals to
results/<date>-<model>.json: the decisions that matched, the cost per check and the latency.
"""

import argparse
import asyncio
import datetime
import hashlib
import io
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx
from PIL import Image

from app.config import Settings
from app.errors import ApiError
from app.privacy.prompt import OUTPUT_SCHEMA, PRIVACY_PROMPT
from app.privacy.service import check_privacy

EVAL_DIR = Path(__file__).resolve().parent
# What the browser does before an upload (frontend/src/utils/imageUtils.ts)
MAX_IMAGE_SIZE = 1024
JPEG_QUALITY = 80


@dataclass(frozen=True)
class Case:
    photo: str
    expected: str
    categories: list[str]


@dataclass(frozen=True)
class Check:
    photo: str
    round: int
    expected: str
    decision: str
    categories: list[str]
    error: str | None
    matched: bool
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_seconds: float


def load_cases(eval_dir: Path) -> list[Case]:
    cases = json.loads((eval_dir / "cases.json").read_text(encoding="utf-8"))
    return [Case(photo, case["expected"], case["categories"]) for photo, case in cases.items()]


def as_uploaded(path: Path) -> bytes:
    """The photo as the browser uploads it."""
    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((MAX_IMAGE_SIZE, MAX_IMAGE_SIZE))
        data = io.BytesIO()
        image.save(data, "JPEG", quality=JPEG_QUALITY)
    return data.getvalue()


def prompt_hash() -> str:
    """SHA-256 of the prompt and the output schema, so that two runs are never compared unawares
    of a change between them."""
    return hashlib.sha256((PRIVACY_PROMPT + json.dumps(OUTPUT_SCHEMA)).encode()).hexdigest()


async def check(
    client: httpx.AsyncClient,
    settings: Settings,
    model: str,
    case: Case,
    image: bytes,
    round_number: int,
) -> Check:
    started = time.perf_counter()
    usage, error, categories = None, None, []
    try:
        usage = await check_privacy(client, settings, image, "image/jpeg", {}, model=model)
    except ApiError as caught:
        usage, categories = caught.usage, list(caught.categories or [])
        error = None if caught.code == "personal_data" else caught.code
    latency = time.perf_counter() - started
    decision = (
        "accept" if error is None and not categories else "reject" if error is None else "error"
    )
    matched = decision == case.expected and set(case.categories) <= set(categories)
    return Check(
        photo=case.photo,
        round=round_number,
        expected=case.expected,
        decision=decision,
        categories=categories,
        error=error,
        matched=matched,
        prompt_tokens=usage.prompt_tokens if usage else 0,
        completion_tokens=usage.completion_tokens if usage else 0,
        cost_usd=usage.cost_cents / 100 if usage else 0.0,
        latency_seconds=round(latency, 3),
    )


async def run_eval(
    settings: Settings,
    model: str,
    cases: list[Case],
    runs: int,
    max_cost_usd: float,
    eval_dir: Path = EVAL_DIR,
) -> tuple[list[Check], bool]:
    """Check every photo once a round, one call at a time, until the spend reaches the cap."""
    images = {case.photo: as_uploaded(eval_dir / case.photo) for case in cases}
    checks: list[Check] = []
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        for round_number in range(1, runs + 1):
            for case in cases:
                if sum(item.cost_usd for item in checks) >= max_cost_usd:
                    return checks, True
                result = await check(
                    client, settings, model, case, images[case.photo], round_number
                )
                checks.append(result)
                found = ", ".join(result.categories) or "none"
                print(
                    f"{'ok  ' if result.matched else 'MISS'} {case.photo}: {result.decision}"
                    f"{f' ({result.error})' if result.error else ''}, found {found}; "
                    f"expected {case.expected} {', '.join(case.categories)}; "
                    f"{result.latency_seconds:.1f} s, ${result.cost_usd:.5f}"
                )
    return checks, False


def summary(checks: list[Check]) -> dict[str, object]:
    billed = [item for item in checks if item.cost_usd > 0]
    latencies = sorted(item.latency_seconds for item in checks)
    return {
        "checks": len(checks),
        "matched": sum(item.matched for item in checks),
        "false_rejections": sum(
            item.expected == "accept" and item.decision != "accept" for item in checks
        ),
        "missed_rejections": sum(
            item.expected == "reject" and item.decision == "accept" for item in checks
        ),
        "errors": sum(item.decision == "error" for item in checks),
        "spent_usd": round(sum(item.cost_usd for item in checks), 6),
        "mean_cost_usd_per_check": (
            round(sum(item.cost_usd for item in billed) / len(billed), 6) if billed else None
        ),
        "mean_prompt_tokens": (
            round(sum(item.prompt_tokens for item in billed) / len(billed)) if billed else None
        ),
        "median_latency_seconds": latencies[len(latencies) // 2] if latencies else None,
        "max_latency_seconds": latencies[-1] if latencies else None,
    }


def results_path(eval_dir: Path, model: str) -> Path:
    """A new file, because results are never overwritten."""
    name = f"{datetime.date.today().isoformat()}-{model.replace('/', '-').replace(':', '-')}"
    path, number = eval_dir / "results" / f"{name}.json", 1
    while path.exists():
        number += 1
        path = eval_dir / "results" / f"{name}-{number}.json"
    return path


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.privacy.run",
        description="Run the privacy check on the eval photos and write what it decided and "
        "what it cost. This spends OpenRouter credits.",
    )
    parser.add_argument("--model", help="the model to check with (default PRIVACY_MODEL)")
    parser.add_argument("--runs", type=int, default=1, help="rounds over the photos (default 1)")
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
    model = args.model or settings.privacy_model
    cases = load_cases(eval_dir)
    checks, stopped = asyncio.run(
        run_eval(settings, model, cases, args.runs, args.max_cost_usd, eval_dir)
    )
    totals = summary(checks)
    document = {
        "model": model,
        "prompt_hash": prompt_hash(),
        "runs": args.runs,
        "max_cost_usd": args.max_cost_usd,
        "stopped_at_cost_cap": stopped,
        **totals,
        "calls": [asdict(item) for item in checks],
    }
    path = results_path(eval_dir, model)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(
        f"{totals['matched']} of {totals['checks']} matched; "
        f"{totals['false_rejections']} false rejections, {totals['missed_rejections']} missed, "
        f"{totals['errors']} errors; ${totals['spent_usd']:.5f} spent, "
        f"${totals['mean_cost_usd_per_check'] or 0:.5f} per check; "
        f"median {totals['median_latency_seconds']} s. Written to {path.relative_to(eval_dir)}"
        + (", stopped at the cost cap" if stopped else "")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
