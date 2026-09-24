"""The Stage 2 recognition eval, offline: the scoring, the ground truth and the run loop.

The eval itself never runs here, because it spends credits.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from app.config import Settings
from app.uploads import detect_image_type
from evals.recognition import run as eval_run
from evals.recognition.scoring import ExpectedItem, Run, iou, load_case, match, score, summarize
from tests.helpers import ITEM_OUTPUT, JPEG_BYTES, OPENROUTER_URL, USAGE, completion, model_output

GOOD_MODEL = "google/gemini-3.5-flash-lite"
BAD_MODEL = "openai/gpt-5-mini"


def test_iou_of_identical_touching_and_overlapping_boxes() -> None:
    assert iou([0, 0, 100, 100], [0, 0, 100, 100]) == 1
    assert iou([0, 0, 100, 100], [0, 100, 100, 200]) == 0
    assert iou([0, 0, 100, 100], [0, 50, 100, 150]) == pytest.approx(1 / 3)


def test_matching_is_one_to_one_and_highest_iou_first() -> None:
    expected = [[0, 0, 100, 100], [0, 100, 100, 200]]
    # The second box fits the first item better, so the first box matches nothing.
    assert match(expected, [[0, 20, 100, 120], [0, 0, 100, 100]]) == [(0, 1)]
    # A box that merges both items matches one of them.
    assert match(expected, [[0, 0, 100, 200]]) == [(0, 0)]


def test_matching_needs_an_iou_of_at_least_one_half() -> None:
    assert match([[0, 0, 100, 100]], [[0, 0, 100, 50]]) == [(0, 0)]
    assert match([[0, 0, 100, 100]], [[0, 0, 100, 49]]) == []


def test_score_gives_each_match_its_label_and_iou_and_counts_accepted_categories() -> None:
    expected = [
        ExpectedItem("Sneakers", (0, 0, 100, 100), frozenset({"footwear"}), "White sneakers."),
        ExpectedItem(
            "Leggings", (0, 200, 100, 300), frozenset({"clothing", "sports"}), "Leggings."
        ),
        ExpectedItem("Mug", (0, 400, 100, 500), frozenset({"kitchen"}), "A white mug."),
    ]
    items = [
        {"name": "Shoes", "category": "sports", "box_2d": [0, 0, 100, 100]},
        {"name": "Leggings", "category": "sports", "box_2d": [0, 200, 100, 350]},
        {"name": "Plant", "category": "home", "box_2d": [500, 500, 600, 600]},
    ]

    labels, overlaps, category_correct = score(expected, items)

    assert labels == ["Sneakers", "Leggings", None]
    assert overlaps == [1, pytest.approx(2 / 3), None]
    assert category_correct == 1


def make_run(**fields: Any) -> Run:
    values: dict[str, Any] = {
        "model": GOOD_MODEL,
        "photo": "photo",
        "round": 1,
        "error": None,
        "error_message": None,
        "items": [],
        "dropped_items": 0,
        "latency_seconds": 1.0,
        "cost_usd": 0.0,
        "expected": 4,
        "matched": 0,
        "category_correct": 0,
    }
    return Run(**(values | fields))


def test_metrics_count_failed_runs_as_finding_nothing() -> None:
    item = {"name": "Mug", "category": "kitchen", "box_2d": [0, 0, 10, 10]}
    runs = [
        make_run(
            items=[item | {"iou": 0.9}, item | {"iou": 0.6}, item | {"iou": None}],
            matched=2,
            category_correct=1,
            dropped_items=1,
            latency_seconds=10,
            cost_usd=0.02,
        ),
        make_run(error="invalid_model_output", latency_seconds=30, cost_usd=0.03),
        make_run(error="provider_timeout", latency_seconds=60),
    ]

    metrics = summarize(runs)[GOOD_MODEL]

    # Each of the 12 expected items scores the IoU of its match, and a missed one scores 0. The
    # extra item costs nothing.
    assert metrics["box_score"] == pytest.approx(1.5 / 12)
    assert metrics["recall"] == 2 / 12
    assert metrics["precision"] == 2 / 3
    assert metrics["f1"] == pytest.approx(4 / 15)
    assert metrics["category_accuracy"] == 1 / 2
    # The timeout has no model answer, so the rate counts only the first two runs.
    assert metrics["schema_valid_rate"] == 1 / 2
    assert metrics["failed_runs"] == {"invalid_model_output": 1, "provider_timeout": 1}
    assert metrics["dropped_items"] == 1
    assert (metrics["latency_median_seconds"], metrics["latency_max_seconds"]) == (30, 60)
    assert metrics["cost_mean_usd"] == pytest.approx(0.05 / 3)
    assert metrics["cost_total_usd"] == pytest.approx(0.05)


def test_metrics_of_a_model_that_never_answered() -> None:
    metrics = summarize([make_run(error="provider_error")])[GOOD_MODEL]

    assert metrics["box_score"] == 0
    assert metrics["f1"] == 0
    assert metrics["precision"] is None
    assert metrics["category_accuracy"] is None
    assert metrics["schema_valid_rate"] is None


def test_every_eval_photo_is_a_jpeg_with_ground_truth() -> None:
    images = {path.stem for path in (eval_run.EVAL_DIR / "images").glob("*.jpg")}
    cases = {path.stem for path in (eval_run.EVAL_DIR / "cases").glob("*.json")}
    assert images
    assert images == cases
    # load_case() checks every box, category, description and label.
    for photo in eval_run.load_photos(eval_run.EVAL_DIR):
        assert detect_image_type(photo.data) == "image/jpeg"
        assert photo.expected


SHOES = {
    "label": "Shoes",
    "box_2d": [0, 0, 100, 100],
    "category": "footwear",
    "description": "White shoes.",
}


@pytest.mark.parametrize(
    ("items", "problem"),
    [
        ([SHOES | {"box_2d": [500, 0, 400, 100]}], "box_2d"),
        ([SHOES | {"box_2d": [0, 0, 100, 1001]}], "box_2d"),
        ([SHOES | {"category": "footware"}], "category"),
        ([SHOES | {"category": []}], "category"),
        ([SHOES | {"description": " "}], "description"),
        ([SHOES, SHOES | {"box_2d": [200, 0, 300, 100]}], "repeated"),
    ],
    ids=[
        "inverted_box",
        "box_outside",
        "unknown_category",
        "no_category",
        "no_description",
        "repeated_label",
    ],
)
def test_ground_truth_with_a_bad_item_is_rejected(
    tmp_path: Path, items: list[dict[str, Any]], problem: str
) -> None:
    path = tmp_path / "case.json"
    path.write_text(json.dumps({"items": items}))

    with pytest.raises(ValueError, match=problem):
        load_case(path)


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """An eval set of one photo with two items. The first is where ITEM_OUTPUT has its box."""
    (tmp_path / "images").mkdir()
    (tmp_path / "cases").mkdir()
    (tmp_path / "images" / "photo.jpg").write_bytes(JPEG_BYTES)
    case = {
        "items": [
            {
                "label": "Tote bag",
                "box_2d": ITEM_OUTPUT["box_2d"],
                "category": "bags",
                "description": "A beige canvas tote bag with two long straps.",
            },
            {
                "label": "Mug",
                "box_2d": [700, 700, 800, 800],
                "category": "kitchen",
                "description": "A white mug.",
            },
        ]
    }
    (tmp_path / "cases" / "photo.json").write_text(json.dumps(case))
    return tmp_path


def run_main(eval_dir: Path, settings: Settings, *args: str) -> int:
    return eval_run.main(list(args), settings=settings, eval_dir=eval_dir)


def read_results(eval_dir: Path) -> tuple[Path, dict[str, Any]]:
    (folder,) = (eval_dir / "results").iterdir()
    return folder, json.loads((folder / "metrics.json").read_text())


def answer_by_model(request: httpx.Request) -> httpx.Response:
    model = json.loads(request.content)["model"]
    content = model_output(ITEM_OUTPUT) if model == GOOD_MODEL else "not json"
    return httpx.Response(200, json=completion(content))


def test_eval_calls_every_model_in_rounds_and_writes_the_results(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(side_effect=answer_by_model)
        code = run_main(
            eval_dir,
            make_settings(openrouter_timeout_seconds=90),
            "--models",
            f"{GOOD_MODEL},{BAD_MODEL}",
            "--runs",
            "2",
            "--max-cost-usd",
            "1",
        )

    assert code == 0
    calls = [json.loads(call.request.content)["model"] for call in route.calls]
    assert calls == [GOOD_MODEL, BAD_MODEL, GOOD_MODEL, BAD_MODEL]
    folder, results = read_results(eval_dir)
    assert folder.name.endswith(f"-{eval_run.prompt_hash()[:12]}")
    assert [(run["model"], run["round"]) for run in results["runs"]] == [
        (GOOD_MODEL, 1),
        (BAD_MODEL, 1),
        (GOOD_MODEL, 2),
        (BAD_MODEL, 2),
    ]
    # The results keep the text for the description judge and a review by eye, next to the label
    # of the expected item and the IoU of their boxes.
    assert results["runs"][0]["items"] == [
        {
            "expected_label": "Tote bag",
            "iou": 1,
            "name": ITEM_OUTPUT["name"],
            "description": ITEM_OUTPUT["description"],
            "long_description": ITEM_OUTPUT["longDescription"],
            "category": ITEM_OUTPUT["category"],
            "box_2d": ITEM_OUTPUT["box_2d"],
        }
    ]
    good, bad = results["models"][GOOD_MODEL], results["models"][BAD_MODEL]
    assert good["box_score"] == 0.5
    assert (good["recall"], good["precision"], good["category_accuracy"]) == (0.5, 1, 1)
    assert good["cost_total_usd"] == pytest.approx(2 * USAGE["cost"])
    assert bad["failed_runs"] == {"invalid_model_output": 2}
    assert bad["schema_valid_rate"] == 0
    assert results["stopped_at_cost_cap"] is False
    assert results["timeout_seconds"] == 90
    summary = (folder / "summary.md").read_text()
    assert "- **Timeout:** 90 s per call" in summary
    assert f"| `{GOOD_MODEL}` | 0.50 | 67% | 50% | 100% |" in summary
    assert f"| `{BAD_MODEL}` | 0.00 | 0% | 0% | n/a |" in summary
    # The console shows each outcome, never the model output.
    assert ITEM_OUTPUT["name"] not in capsys.readouterr().out


def test_eval_stops_once_the_spend_reaches_the_cap(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))
        )
        # The second call passes the cap, and the third is never made.
        cap = str(1.5 * USAGE["cost"])
        code = run_main(
            eval_dir, make_settings(), "--models", GOOD_MODEL, "--runs", "5", "--max-cost-usd", cap
        )

    assert code == 0
    assert route.call_count == 2
    _, results = read_results(eval_dir)
    assert results["stopped_at_cost_cap"] is True
    assert (results["calls"], results["planned_calls"]) == (2, 5)


def test_eval_never_overwrites_results(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    # Two earlier runs of the same prompt on the same day.
    first = eval_run.results_folder(eval_dir, eval_run.prompt_hash())
    second = first.with_name(f"{first.name}-2")
    first.mkdir(parents=True)
    second.mkdir()

    with respx.mock:
        respx.post(OPENROUTER_URL).mock(side_effect=answer_by_model)
        code = run_main(eval_dir, make_settings(), "--models", GOOD_MODEL, "--max-cost-usd", "1")

    assert code == 0
    assert list(first.iterdir()) == list(second.iterdir()) == []
    assert (first.with_name(f"{first.name}-3") / "metrics.json").is_file()


def test_eval_needs_the_key(eval_dir: Path, make_settings: Callable[..., Settings]) -> None:
    with respx.mock:
        code = run_main(
            eval_dir,
            make_settings(openrouter_api_key=None),
            "--models",
            GOOD_MODEL,
            "--max-cost-usd",
            "1",
        )

    assert code == 1
    assert not (eval_dir / "results").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["--models", "acme/vision-1", "--max-cost-usd", "1"],
        ["--models", f"{GOOD_MODEL},", "--max-cost-usd", "1"],
        ["--models", GOOD_MODEL, "--runs", "0", "--max-cost-usd", "1"],
        ["--models", GOOD_MODEL, "--max-cost-usd", "0"],
        ["--models", GOOD_MODEL],
    ],
    ids=["unknown_model", "empty_model", "no_runs", "no_budget", "no_cap"],
)
def test_eval_rejects_bad_arguments(
    eval_dir: Path, make_settings: Callable[..., Settings], args: list[str]
) -> None:
    with respx.mock, pytest.raises(SystemExit) as exit_info:
        run_main(eval_dir, make_settings(), *args)

    assert exit_info.value.code == 2
    assert not (eval_dir / "results").exists()
