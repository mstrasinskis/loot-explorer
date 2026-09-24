"""The description judge of the Stage 2 eval, offline, with the Decisions API mocked.

The judge itself never runs here, because it spends credits.
"""

import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.config import Settings
from evals.recognition import judge
from tests.conftest import TEST_API_KEY

GOOD_MODEL = "google/gemini-3.5-flash-lite"
BAD_MODEL = "openai/gpt-5-mini"
SERVED_MODEL = "typesafe/jev-1.13-20260917"
TOTE_GOLDEN = "A beige canvas tote bag with two long straps."
MUG_GOLDEN = "A white mug."
USAGE = {"input_tokens": 500, "output_tokens": 6, "cost": 0.000021}


def model_item(label: str | None, description: str) -> dict[str, Any]:
    return {
        "expected_label": label,
        "name": "Item",
        "description": description,
        "long_description": f"{description} It is handy every day.",
        "category": "other",
        "box_2d": [0, 0, 100, 100],
    }


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    (tmp_path / "cases").mkdir()
    case = {
        "items": [
            {
                "label": "Tote bag",
                "box_2d": [0, 0, 100, 100],
                "category": "bags",
                "description": TOTE_GOLDEN,
            },
            {
                "label": "Mug",
                "box_2d": [700, 700, 800, 800],
                "category": "kitchen",
                "description": MUG_GOLDEN,
            },
        ]
    }
    (tmp_path / "cases" / "photo.json").write_text(json.dumps(case))
    return tmp_path


@pytest.fixture
def results(eval_dir: Path) -> Path:
    """A results folder: two runs of a model that found items, and a failed run of another."""
    folder = eval_dir / "results" / "2026-09-24-0123456789ab"
    folder.mkdir(parents=True)
    runs = [
        {
            "model": GOOD_MODEL,
            "photo": "photo",
            "round": 1,
            "error": None,
            "items": [model_item("Tote bag", "A canvas tote."), model_item(None, "A lamp.")],
        },
        {
            "model": GOOD_MODEL,
            "photo": "photo",
            "round": 2,
            "error": None,
            "items": [model_item("Mug", "A black mug."), model_item("Tote bag", "A beige tote.")],
        },
        {
            "model": BAD_MODEL,
            "photo": "photo",
            "round": 1,
            "error": "invalid_model_output",
            "items": [],
        },
    ]
    metrics = {"photos": {"photo": 2}, "models": {GOOD_MODEL: {}, BAD_MODEL: {}}, "runs": runs}
    (folder / "metrics.json").write_text(json.dumps(metrics))
    return folder


def decision(grounding: float, coverage: float, specificity: float) -> dict[str, Any]:
    """A Decisions API answer to the three questions."""
    return {
        "id": "decision-1",
        "model": SERVED_MODEL,
        "provider": "TypeSafe",
        "answers": {
            "q_0": {
                "type": "score",
                "score": grounding,
                "confidence": 0.9,
                "probabilities": {"0": 0.0, "1": 0.0, "2": 0.05, "3": 0.95},
            },
            "q_1": {
                "type": "score",
                "score": coverage,
                "confidence": 0.7,
                "probabilities": {"0": 0.1, "1": 0.4, "2": 0.4, "3": 0.1},
            },
            "q_2": {"type": "noul", "noul": specificity},
        },
        "usage": USAGE,
    }


def state_of(request: httpx.Request) -> dict[str, str]:
    return json.loads(request.content)["state"]["test_case"]


def answer_by_golden(request: httpx.Request) -> httpx.Response:
    """The mug's descriptions get the worst answers, the tote bag's good ones."""
    if state_of(request)["expected_output"] == MUG_GOLDEN:
        return httpx.Response(200, json=decision(0, 0, 0.2))
    return httpx.Response(200, json=decision(3, 1.5, 0.9))


def run_judge(eval_dir: Path, settings: Settings, *args: str) -> int:
    return judge.main(list(args), settings=settings, eval_dir=eval_dir)


def test_judge_scores_each_matched_item_and_writes_the_results(
    eval_dir: Path,
    results: Path,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    with respx.mock:
        route = respx.post(judge.DECISIONS_URL).mock(side_effect=answer_by_golden)
        code = run_judge(eval_dir, make_settings(), str(results))

    assert code == 0
    # The unmatched lamp has no golden, and the failed run has no items.
    assert sorted(state_of(call.request)["actual_output"] for call in route.calls) == [
        "Description: A beige tote.\nLong description: A beige tote. It is handy every day.",
        "Description: A black mug.\nLong description: A black mug. It is handy every day.",
        "Description: A canvas tote.\nLong description: A canvas tote. It is handy every day.",
    ]
    request = route.calls[0].request
    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "typesafe/jev-1.13"
    assert set(body["state"]["test_case"]) == {"actual_output", "expected_output"}
    grounding, coverage, specificity = body["questions"].values()
    assert (grounding["type"], len(grounding["criteria"])) == ("score", 4)
    assert coverage["criteria"] == ["None", "A few", "Most", "All"]
    assert (specificity["type"], set(specificity["criteria"])) == ("noul", {"true", "false"})

    document = json.loads((results / "descriptions.json").read_text())
    assert document["served_models"] == [SERVED_MODEL]
    assert document["cost_usd"] == pytest.approx(3 * USAGE["cost"])
    assert (document["input_tokens"], document["output_tokens"]) == (1500, 18)
    tote = next(item for item in document["items"] if item["round"] == 1)
    # A score's value is its level over the top level, and the item score weighs grounding twice.
    assert tote == {
        "model": GOOD_MODEL,
        "photo": "photo",
        "round": 1,
        "expected_label": "Tote bag",
        "score": pytest.approx((2 * 1 + 0.5 + 0.9) / 4),
        "grounding": 1,
        "coverage": 0.5,
        "specificity": 0.9,
        # The least decisive answer: the coverage score's
        "confidence": 0.7,
        "error": None,
    }
    good, bad = document["models"][GOOD_MODEL], document["models"][BAD_MODEL]
    assert good["description_score"] == pytest.approx((0.85 + 0.85 + 0.2 / 4) / 3)
    assert (good["judged_items"], good["failed_items"]) == (3, 0)
    assert bad == {
        "description_score": None,
        "grounding": None,
        "coverage": None,
        "specificity": None,
        "judged_items": 0,
        "failed_items": 0,
    }
    summary = (results / "descriptions.md").read_text()
    assert f"| `{GOOD_MODEL}` | 0.58 | 0.67 | 0.33 | 0.67 | 3 | 0 |" in summary
    assert f"| `{BAD_MODEL}` | n/a | n/a | n/a | n/a | 0 | 0 |" in summary
    # The console shows each item's score, never the descriptions.
    assert "canvas tote" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("answer", "error", "billed_calls"),
    [
        (
            httpx.Response(429, json={"error": {"code": 429, "message": "Slow down"}}),
            "HTTP 429",
            2,
        ),
        (httpx.ConnectError("refused"), "Could not reach OpenRouter (ConnectError)", 2),
        (httpx.Response(200, text="not json"), "unexpected response", 2),
        # OpenRouter bills a call even when an answer is missing.
        (
            httpx.Response(200, json=decision(3, 3, 1) | {"answers": {}}),
            "Jev returned no Score answer for q_0",
            3,
        ),
    ],
    ids=["http_error", "unreachable", "not_json", "missing_answer"],
)
def test_a_failed_item_is_recorded_and_the_others_go_on(
    eval_dir: Path,
    results: Path,
    make_settings: Callable[..., Settings],
    answer: httpx.Response | Exception,
    error: str,
    billed_calls: int,
) -> None:
    def fail_the_mug(request: httpx.Request) -> httpx.Response:
        if state_of(request)["expected_output"] != MUG_GOLDEN:
            return httpx.Response(200, json=decision(3, 3, 1))
        if isinstance(answer, Exception):
            raise answer
        return answer

    with respx.mock:
        respx.post(judge.DECISIONS_URL).mock(side_effect=fail_the_mug)
        code = run_judge(eval_dir, make_settings(), str(results))

    assert code == 0
    document = json.loads((results / "descriptions.json").read_text())
    mug = next(item for item in document["items"] if item["expected_label"] == "Mug")
    assert mug["score"] is None
    assert error in mug["error"]
    good = document["models"][GOOD_MODEL]
    assert (good["description_score"], good["judged_items"], good["failed_items"]) == (1, 2, 1)
    assert document["cost_usd"] == pytest.approx(billed_calls * USAGE["cost"])


@pytest.mark.parametrize("existing", judge.OUTPUT_FILES)
def test_judge_never_overwrites_results(
    eval_dir: Path, results: Path, make_settings: Callable[..., Settings], existing: str
) -> None:
    (results / existing).write_text("")

    # respx fails any call, because no route is mocked.
    with respx.mock:
        code = run_judge(eval_dir, make_settings(), str(results))

    assert code == 1
    assert [path.read_text() for path in results.glob("descriptions.*")] == [""]


def test_judge_needs_the_key(
    eval_dir: Path, results: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        code = run_judge(eval_dir, make_settings(openrouter_api_key=None), str(results))

    assert code == 1
    assert not list(results.glob("descriptions.*"))


def test_judge_needs_a_results_folder(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        code = run_judge(eval_dir, make_settings(), str(eval_dir / "results" / "missing"))

    assert code == 1


def test_judge_rejects_a_label_that_the_cases_no_longer_have(
    eval_dir: Path, results: Path, make_settings: Callable[..., Settings]
) -> None:
    case_path = eval_dir / "cases" / "photo.json"
    case = json.loads(case_path.read_text())
    case["items"][1]["label"] = "Cup"
    case_path.write_text(json.dumps(case))

    with respx.mock:
        code = run_judge(eval_dir, make_settings(), str(results))

    assert code == 1
    assert not list(results.glob("descriptions.*"))


def test_judge_hash_changes_with_the_golden() -> None:
    assert judge.judge_hash({"photo": {"Mug": MUG_GOLDEN}}) != judge.judge_hash(
        {"photo": {"Mug": "A black mug."}}
    )


def test_the_judge_turns_off_the_dotenv_loading_and_telemetry_of_deepeval() -> None:
    from deepeval.telemetry.client import telemetry_opt_out

    assert os.environ["DEEPEVAL_DISABLE_DOTENV"] == "1"
    assert telemetry_opt_out()
