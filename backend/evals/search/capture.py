"""The capture round: production recognition on the recognition eval's photos, saved for the
duplicate eval.

It calls OpenRouter and spends credits, so only the author starts it. Run it in backend/:

    uv run python -m evals.search.capture

Each photo gets one call with RECOGNITION_MODEL. Each captured item gets the golden label whose
box it overlaps, matched one to one, highest IoU first, at IoU >= 0.5, and captures/<photo>.json
keeps the items with their labels. A failed call writes nothing for its photo.
"""

import argparse
import asyncio
import json
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.config import Settings
from app.errors import ApiError
from app.recognition.service import recognize_image
from evals.recognition import run as recognition_eval
from evals.recognition.compare import iou, match
from evals.search.ground_truth import LABELS_DIR, load_labels

EVAL_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class CapturedItem:
    """A recognized item with the fields that its embedding reads."""

    # The golden label that the item's box matches, with the IoU of the two boxes, or None
    label: str | None
    iou: float | None
    box_2d: tuple[float, ...]
    name: str
    description: str
    category: str
    tags: tuple[str, ...]
    color: str
    material: str

    @property
    def colors(self) -> tuple[str, ...]:
        # Recognition names one color, and the embedding template reads a list.
        return (self.color,)


@dataclass(frozen=True)
class Capture:
    """The items that one recognition call found on a photo."""

    model: str
    # That of the recognition eval, from the prompt and the output schema
    prompt_hash: str
    items: list[CapturedItem]


def load_captures(captures_dir: Path) -> dict[str, Capture]:
    """Read each capture in `captures_dir`, by photo name."""
    captures: dict[str, Capture] = {}
    for path in sorted(captures_dir.glob("*.json")):
        document = json.loads(path.read_text(encoding="utf-8"))
        items = [
            CapturedItem(
                label=item["label"],
                iou=item["iou"],
                box_2d=tuple(item["box_2d"]),
                name=item["name"],
                description=item["description"],
                category=item["category"],
                tags=tuple(item["tags"]),
                color=item["color"],
                material=item["material"],
            )
            for item in document["items"]
        ]
        captures[path.stem] = Capture(document["model"], document["prompt_hash"], items)
    return captures


async def capture_photos(
    settings: Settings,
    photos: Sequence[recognition_eval.Photo],
    labels_dir: Path,
    captures_dir: Path,
    report: Callable[[str], None],
) -> int:
    """Recognize each photo once, write its capture, and return the number of failed calls.

    The report shows counts, latency and cost, never the model output.
    """
    captures_dir.mkdir(parents=True, exist_ok=True)
    digest = recognition_eval.prompt_hash()
    failed = 0
    spent = 0.0
    async with httpx.AsyncClient(timeout=settings.openrouter_timeout_seconds) as client:
        for photo in photos:
            golden = load_labels(labels_dir / f"{photo.name}.json")
            log: dict[str, object] = {}
            started = time.perf_counter()
            try:
                response = await recognize_image(
                    client, settings, settings.recognition_model, photo.data, "image/jpeg", log
                )
            except ApiError as error:
                latency = time.perf_counter() - started
                cost = error.usage.cost_cents / 100 if error.usage else 0.0
                spent += cost
                failed += 1
                report(
                    f"{photo.name}: {error.code} ({error.message}), nothing written, "
                    f"{latency:.1f} s, ${cost:.4f}"
                )
                continue
            latency = time.perf_counter() - started
            cost = response.usage.cost_cents / 100 if response.usage else 0.0
            spent += cost
            boxes = [item.box_2d for item in response.items]
            pairs = match([item.box for item in golden], boxes)
            # By item index: its label and the IoU of the two boxes
            found = {j: (golden[i].label, round(iou(golden[i].box, boxes[j]), 3)) for i, j in pairs}
            document = {
                "model": settings.recognition_model,
                "prompt_hash": digest,
                "items": [
                    {
                        "label": found.get(index, (None, None))[0],
                        "iou": found.get(index, (None, None))[1],
                        "box_2d": list(item.box_2d),
                        "name": item.name,
                        "description": item.description,
                        "category": item.category,
                        "tags": item.tags,
                        "color": item.color,
                        "material": item.material,
                    }
                    for index, item in enumerate(response.items)
                ],
            }
            path = captures_dir / f"{photo.name}.json"
            path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
            report(
                f"{photo.name}: {len(response.items)} items, {len(pairs)} of "
                f"{len(golden)} golden labels matched, {latency:.1f} s, ${cost:.4f}"
            )
    report(f"Spent ${spent:.4f}")
    return failed


def main(
    argv: list[str] | None = None,
    *,
    settings: Settings | None = None,
    eval_dir: Path = EVAL_DIR,
    recognition_dir: Path = recognition_eval.EVAL_DIR,
    labels_dir: Path = LABELS_DIR,
) -> int:
    argparse.ArgumentParser(
        prog="python -m evals.search.capture",
        description="Recognize the recognition eval's photos with RECOGNITION_MODEL, and save the "
        "items for the duplicate eval in captures/. This spends OpenRouter credits.",
    ).parse_args(argv)
    settings = settings or Settings()
    if not settings.openrouter_api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    photos = recognition_eval.load_photos(recognition_dir)
    failed = asyncio.run(capture_photos(settings, photos, labels_dir, eval_dir / "captures", print))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
