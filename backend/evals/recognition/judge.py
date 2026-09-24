"""The description judge: Jev scores the descriptions in a results folder against the golden ones.

It calls OpenRouter's Decisions API and spends credits, so only the author starts it. Run it in
backend/:

    uv run python -m evals.recognition.judge evals/recognition/results/<folder>
"""

import argparse
import asyncio
import datetime
import hashlib
import json
import os
import statistics
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.recognition.service import APP_TITLE
from evals.recognition.scoring import load_case

# deepeval reads these on import. Without them it copies backend/.env, key included, into the
# environment, creates .deepeval/ and sends telemetry to PostHog.
os.environ["DEEPEVAL_DISABLE_DOTENV"] = "1"
os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "1"

from deepeval.errors import DeepEvalError
from deepeval.metrics.jev_eval import JevEval, Noul, Score
from deepeval.models import DeepEvalBaseSystemOneModel
from deepeval.models.system_one.schema import (
    NoulAnswer,
    NoulQuestion,
    ScoreAnswer,
    ScoreQuestion,
    SystemOneAnswers,
    SystemOneQuestion,
)
from deepeval.models.utils import EvaluationCost
from deepeval.test_case import LLMTestCase, SingleTurnParams

EVAL_DIR = Path(__file__).resolve().parent
DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
# Pinned, so that the scores can be reproduced
JUDGE_MODEL = "typesafe/jev-1.13"
CONCURRENCY = 8
OUTPUT_FILES = ("descriptions.json", "descriptions.md")

# The state holds the model's two descriptions as actual_output and the golden one as
# expected_output. Jev sees no photo, so the golden stands in for it.
QUESTIONS = [
    Score(
        "Consider only what actual_output says about how the item looks: its colors, materials, "
        "pattern, shape, parts, text and condition. Ignore what it says about uses, occasions or "
        "care. expected_output describes everything that the photo shows of the item, and a "
        "paraphrase or a close synonym counts as support. How well does expected_output support "
        "those visual details?",
        levels=[
            "Fabricated: a detail contradicts expected_output, or most details are absent from it",
            "Partly supported: several details are absent from expected_output",
            "Mostly supported: all but one minor detail appear in expected_output",
            "Fully supported: every visual detail appears in expected_output",
        ],
        weight=2,
    ),
    Score(
        "How many of the visual features in expected_output does actual_output mention? A "
        "paraphrase or a close synonym counts.",
        levels=["None", "A few", "Most", "All"],
    ),
    Noul(
        "The long description in actual_output names concrete features of this particular item.",
        true="It names features of the item, such as its colors, pattern, shape or parts.",
        false="It is mostly phrases that would fit any item of its kind.",
    ),
]
QUESTION_NAMES = ("grounding", "coverage", "specificity")


class JudgeError(Exception):
    """A failed call to the Decisions API. The message holds no secret."""


class OpenRouterJev(DeepEvalBaseSystemOneModel):
    """Jev on OpenRouter's Decisions API, for deepeval's JevEval.

    deepeval's own TypeSafeModel calls TypeSafe's API with a separate key. This adapter sends the
    same questions through httpx with the OpenRouter key, and totals the usage of its calls.
    """

    def __init__(self, client: httpx.AsyncClient, api_key: str) -> None:
        self.client = client
        self.api_key = api_key
        # The versions behind the pinned ID, such as typesafe/jev-1.13-20260917
        self.served_models: set[str] = set()
        self.cost_usd = 0.0
        self.input_tokens = 0
        self.output_tokens = 0
        super().__init__(JUDGE_MODEL)

    def load_model(self) -> None:
        return None

    def get_model_name(self) -> str:
        return JUDGE_MODEL

    def decide(
        self, state: Any, questions: dict[str, SystemOneQuestion]
    ) -> tuple[SystemOneAnswers, EvaluationCost]:
        raise NotImplementedError("The judge calls a_decide() only.")

    async def a_decide(
        self, state: Any, questions: dict[str, SystemOneQuestion]
    ) -> tuple[SystemOneAnswers, EvaluationCost]:
        body = {
            "model": JUDGE_MODEL,
            "state": state,
            "questions": {key: _wire_question(question) for key, question in questions.items()},
        }
        try:
            response = await self.client.post(
                DECISIONS_URL,
                json=body,
                headers={
                    "accept": "application/json",
                    "authorization": f"Bearer {self.api_key}",
                    "x-openrouter-title": APP_TITLE,
                },
            )
        except httpx.HTTPError as error:
            raise JudgeError(f"Could not reach OpenRouter ({type(error).__name__}).") from error
        if response.status_code != 200:
            raise JudgeError(f"OpenRouter returned HTTP {response.status_code}.")
        try:
            payload = response.json()
            answers, cost = _read_answers(payload)
            served_model = payload["model"]
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise JudgeError("OpenRouter returned an unexpected response.") from error
        self.served_models.add(served_model)
        self.cost_usd += cost
        self.input_tokens += cost.input_tokens
        self.output_tokens += cost.output_tokens
        return answers, cost


def _wire_question(question: SystemOneQuestion) -> dict[str, Any]:
    """A question as the Decisions API takes it, the way TypeSafeModel sends it."""
    if isinstance(question, ScoreQuestion):
        return {
            "type": "score",
            "instructions": question.instructions,
            "criteria": list(question.levels),
        }
    if isinstance(question, NoulQuestion):
        wire = {"type": "noul", "instructions": question.instructions}
        if question.true is not None or question.false is not None:
            wire["criteria"] = {"true": question.true, "false": question.false}
        return wire
    raise TypeError(f"The judge sends no {type(question).__name__}.")


def _read_answers(payload: Any) -> tuple[SystemOneAnswers, EvaluationCost]:
    answers = SystemOneAnswers()
    for key, answer in payload["answers"].items():
        if answer["type"] == "noul":
            answers.nouls[key] = NoulAnswer(probability=answer["noul"])
        elif answer["type"] == "score":
            answers.scores[key] = ScoreAnswer(
                score=answer["score"],
                probabilities={int(level): p for level, p in answer["probabilities"].items()},
                confidence=answer["confidence"],
            )
    usage = payload["usage"]
    cost = EvaluationCost(
        float(usage["cost"]), int(usage["input_tokens"]), int(usage["output_tokens"])
    )
    return answers, cost


@dataclass(frozen=True)
class Pending:
    """A matched item of one run, with the golden description of its match."""

    model: str
    photo: str
    round: int
    label: str
    description: str
    long_description: str
    golden: str


def load_goldens(eval_dir: Path, photos: Iterable[str]) -> dict[str, dict[str, str]]:
    """The golden description of each label, per photo."""
    return {
        photo: {
            item.label: item.description for item in load_case(eval_dir / "cases" / f"{photo}.json")
        }
        for photo in photos
    }


def pending_items(results: dict[str, Any], goldens: dict[str, dict[str, str]]) -> list[Pending]:
    """The matched items in `metrics.json`. Raises ValueError on a label the cases no longer have."""
    pending = []
    for run in results["runs"]:
        for item in run["items"]:
            label = item["expected_label"]
            if label is None:
                continue
            golden = goldens[run["photo"]].get(label)
            if golden is None:
                raise ValueError(f"{run['photo']}: the cases have no item labeled {label}.")
            pending.append(
                Pending(
                    model=run["model"],
                    photo=run["photo"],
                    round=run["round"],
                    label=label,
                    description=item["description"],
                    long_description=item["long_description"],
                    golden=golden,
                )
            )
    return pending


def judge_hash(goldens: dict[str, dict[str, str]]) -> str:
    """SHA-256 of the questions and the golden descriptions, so scores of different ones never mix."""
    text = json.dumps(
        {"questions": [question.model_dump() for question in QUESTIONS], "goldens": goldens},
        sort_keys=True,
    )
    return hashlib.sha256(text.encode()).hexdigest()


async def judge_item(jev: OpenRouterJev, item: Pending) -> dict[str, Any]:
    record: dict[str, Any] = {
        "model": item.model,
        "photo": item.photo,
        "round": item.round,
        "expected_label": item.label,
    }
    # A metric keeps the state of its last measurement, so each item gets its own.
    metric = JevEval(
        name="Description",
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.EXPECTED_OUTPUT],
        questions=QUESTIONS,
        system_one_model=jev,
        include_reason=False,
    )
    test_case = LLMTestCase(
        # Required, but not sent: the questions read only the two outputs.
        input=item.label,
        actual_output=f"Description: {item.description}\nLong description: {item.long_description}",
        expected_output=item.golden,
    )
    try:
        await metric.a_measure(test_case, _show_indicator=False)
    except (JudgeError, DeepEvalError) as error:
        return (
            record | dict.fromkeys(["score", *QUESTION_NAMES, "confidence"]) | {"error": str(error)}
        )
    values = [outcome["value"] for outcome in metric.score_breakdown]
    return record | {
        "score": metric.score,
        **dict(zip(QUESTION_NAMES, values, strict=True)),
        "confidence": metric.confidence,
        "error": None,
    }


async def judge_all(
    api_key: str, timeout: float, pending: list[Pending], report: Callable[[str], None]
) -> tuple[list[dict[str, Any]], OpenRouterJev]:
    """Judge the items, eight at a time. Returns a record per item and the adapter with its usage."""
    semaphore = asyncio.Semaphore(CONCURRENCY)
    done = 0

    async def judge_one(jev: OpenRouterJev, item: Pending) -> dict[str, Any]:
        nonlocal done
        async with semaphore:
            record = await judge_item(jev, item)
        done += 1
        # Never the descriptions.
        outcome = f"failed ({record['error']})" if record["error"] else f"{record['score']:.2f}"
        report(
            f"[{done}/{len(pending)}] {item.photo} {item.model} round {item.round}, "
            f"{item.label}: {outcome}"
        )
        return record

    async with httpx.AsyncClient(timeout=timeout) as client:
        jev = OpenRouterJev(client, api_key)
        records = await asyncio.gather(*(judge_one(jev, item) for item in pending))
    return records, jev


def _mean(values: Iterable[float]) -> float | None:
    values = list(values)
    return statistics.fmean(values) if values else None


def summarize_judged(
    models: Iterable[str], records: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """The description score of each model, with the mean of each question."""
    summary = {}
    for model in models:
        mine = [record for record in records if record["model"] == model]
        judged = [record for record in mine if record["error"] is None]
        summary[model] = {
            "description_score": _mean(record["score"] for record in judged),
            **{name: _mean(record[name] for record in judged) for name in QUESTION_NAMES},
            "judged_items": len(judged),
            "failed_items": len(mine) - len(judged),
        }
    return summary


def _score(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def render_summary(meta: dict[str, Any], models: dict[str, dict[str, Any]]) -> str:
    served = ", ".join(f"`{model}`" for model in meta["served_models"]) or "none"
    lines = [
        f"# Description judge, {meta['date']}",
        "",
        f"- **Results:** `{meta['results']}`",
        f"- **Judge:** `{meta['judge_model']}`, served as {served}",
        f"- **Judge hash:** `{meta['judge_hash']}`",
        f"- **Cost:** ${meta['cost_usd']:.4f} for {meta['item_count']} items and "
        f"{meta['input_tokens']:,} input tokens",
        "",
        "| Model | Description score | Grounding | Coverage | Specificity | Judged items "
        "| Failed items |",
        "|-------|------------------:|----------:|---------:|------------:|-------------:"
        "|-------------:|",
    ]
    for model, m in models.items():
        lines.append(
            f"| `{model}` | {_score(m['description_score'])} | {_score(m['grounding'])} "
            f"| {_score(m['coverage'])} | {_score(m['specificity'])} | {m['judged_items']} "
            f"| {m['failed_items']} |"
        )
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evals.recognition.judge",
        description="Score the descriptions in a results folder of the recognition eval against "
        "the golden descriptions. This spends OpenRouter credits.",
    )
    parser.add_argument(
        "folder", type=Path, help="a results folder, such as evals/recognition/results/<folder>"
    )
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None, *, settings: Settings | None = None, eval_dir: Path = EVAL_DIR
) -> int:
    args = parse_args(argv)
    settings = settings or Settings()
    api_key = settings.openrouter_api_key.get_secret_value() if settings.openrouter_api_key else ""
    if not api_key:
        print("OPENROUTER_API_KEY is not set in backend/.env.", file=sys.stderr)
        return 1
    folder: Path = args.folder
    if not (folder / "metrics.json").is_file():
        print(f"{folder} holds no metrics.json.", file=sys.stderr)
        return 1
    if any((folder / name).exists() for name in OUTPUT_FILES):
        print(
            f"{folder} already holds judge results, which are never overwritten.", file=sys.stderr
        )
        return 1

    results = json.loads((folder / "metrics.json").read_text(encoding="utf-8"))
    try:
        goldens = load_goldens(eval_dir, results["photos"])
        pending = pending_items(results, goldens)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1

    records, jev = asyncio.run(
        judge_all(api_key, settings.openrouter_timeout_seconds, pending, print)
    )
    models = summarize_judged(results["models"], records)
    meta = {
        "date": datetime.date.today().isoformat(),
        "results": folder.name,
        "judge_model": JUDGE_MODEL,
        "served_models": sorted(jev.served_models),
        "judge_hash": judge_hash(goldens),
        "item_count": len(records),
        "cost_usd": jev.cost_usd,
        "input_tokens": jev.input_tokens,
        "output_tokens": jev.output_tokens,
    }
    document = {**meta, "models": models, "items": records}
    (folder / "descriptions.json").write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8"
    )
    (folder / "descriptions.md").write_text(render_summary(meta, models), encoding="utf-8")
    failed = sum(record["error"] is not None for record in records)
    print(f"Judged {len(records) - failed} items, {failed} failed, for ${jev.cost_usd:.4f}.")
    print(f"Wrote {folder / 'descriptions.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
