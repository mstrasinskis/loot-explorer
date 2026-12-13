"""The recognition eval, offline: the rows and the figures, the report and the run loop.

The eval itself never runs here, because it spends credits.
"""

import io
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from PIL import Image

from app.config import Settings
from evals.recognition import report as eval_report
from evals.recognition import run as eval_run
from evals.recognition.compare import Call, compare, figures, iou, match, rows, to_record
from tests.helpers import (
    ITEM_OUTPUT,
    OPENROUTER_URL,
    RECOGNITION_MODEL,
    USAGE,
    completion,
    model_output,
)

BASELINE = RECOGNITION_MODEL
CANDIDATE = "acme/vision-1"
MODELS_URL = "https://openrouter.ai/api/v1/models"
# OpenRouter's model list: only the baseline accepts a temperature.
MODEL_LIST = {
    "data": [
        {"id": BASELINE, "supported_parameters": ["temperature", "response_format"]},
        {"id": CANDIDATE, "supported_parameters": ["response_format"]},
    ]
}

# Items as metrics.json stores them, with camelCase keys. The tote has ITEM_OUTPUT's box.
TOTE: dict[str, Any] = {
    "box_2d": [120, 80, 640, 410],
    "name": "Canvas tote bag",
    "notes": [
        "A beige canvas tote bag with two long straps.",
        "Has a small inner pocket.",
        "Used for shopping.",
    ],
    "category": "bags",
    "colors": ["beige"],
    "purchasePrice": 25,
}
MUG = TOTE | {
    "box_2d": [700, 700, 800, 800],
    "name": "Mug",
    "notes": ["A white ceramic mug.", "Its handle is chipped.", "For coffee or tea at a desk."],
    "category": "kitchen",
}
LAMP = TOTE | {
    "box_2d": [100, 600, 300, 800],
    "name": "Desk lamp",
    "notes": ["A black metal desk lamp.", "Has a bent arm and a round base.", "Lights a desk."],
    "category": "home",
}
# The candidate's tote: a looser box, another category and too few notes
LOOSE_TOTE = TOTE | {"box_2d": [90, 50, 670, 440], "category": "sports", "notes": ["A bag."]}
# The tote as a run from before the notes and the colors list recorded it
OLD_TOTE = {key: value for key, value in TOTE.items() if key not in ("colors", "notes")} | {
    "color": "beige",
    "description": "A beige canvas tote bag.",
    "tags": ["tote", "shopping"],
    "material": "canvas",
    "weight": 0.3,
    "dimensionsCm": {"width": 40, "height": 42, "depth": 10},
}


def tiny_jpeg() -> bytes:
    """A small photo that Pillow can crop."""
    buffer = io.BytesIO()
    Image.new("RGB", (120, 100), (230, 230, 230)).save(buffer, "JPEG")
    return buffer.getvalue()


def make_call(**fields: Any) -> Call:
    values: dict[str, Any] = {
        "side": BASELINE,
        "photo": "photo",
        "round": 1,
        "error": None,
        "error_message": None,
        "items": [],
        "dropped_items": 0,
        "latency_seconds": 1.0,
        "cost_usd": 0.0,
    }
    return Call(**(values | fields))


# Two rounds of each model on one photo. The baseline finds the tote twice, the second time with
# the box shifted a little, and the mug once. The candidate finds its tote and the lamp twice.
CALLS = [
    make_call(items=[TOTE, MUG]),
    make_call(round=2, items=[TOTE | {"box_2d": [125, 85, 640, 410]}]),
    make_call(side=CANDIDATE, items=[LOOSE_TOTE, LAMP]),
    make_call(side=CANDIDATE, round=2, items=[LOOSE_TOTE, LAMP]),
]


def test_iou_of_identical_touching_and_overlapping_boxes() -> None:
    assert iou([0, 0, 100, 100], [0, 0, 100, 100]) == 1
    assert iou([0, 0, 100, 100], [0, 100, 100, 200]) == 0
    assert iou([0, 0, 100, 100], [0, 50, 100, 150]) == pytest.approx(1 / 3)


def test_matching_is_one_to_one_and_highest_iou_first() -> None:
    reference = [[0, 0, 100, 100], [0, 100, 100, 200]]
    # The second box fits the first object better, so the first box matches nothing.
    assert match(reference, [[0, 20, 100, 120], [0, 0, 100, 100]]) == [(0, 1)]
    # A box that merges both objects matches one of them.
    assert match(reference, [[0, 0, 100, 200]]) == [(0, 0)]


def test_matching_needs_an_iou_of_at_least_one_half() -> None:
    assert match([[0, 0, 100, 100]], [[0, 0, 100, 50]]) == [(0, 0)]
    assert match([[0, 0, 100, 100]], [[0, 0, 100, 49]]) == []


def test_rows_group_the_boxes_of_every_call_and_flag_the_disagreements() -> None:
    lamp, tote, mug = rows(CALLS)

    # Top to bottom by the box that opened the row
    assert [row.anchor for row in (lamp, tote, mug)] == [
        (100, 600, 300, 800),
        (120, 80, 640, 410),
        (700, 700, 800, 800),
    ]
    # Only the candidate found the lamp, in both rounds alike.
    assert lamp.side_flags == {BASELINE: {"missed"}, CANDIDATE: set()}
    assert (lamp.flags, lamp.agreement) == (set(), None)
    # Both found the tote, but the candidate's boxes are looser, in another category, and its
    # notes are few. The baseline's shifted box still agrees with its first.
    assert tote.side_flags == {BASELINE: set(), CANDIDATE: {"few notes"}}
    assert tote.flags == {"boxes differ", "category differs"}
    assert tote.agreement == pytest.approx(0.749, abs=0.001)
    assert [(cell.side, cell.round) for cell in tote.cells if cell.item] == [
        (BASELINE, 1),
        (BASELINE, 2),
        (CANDIDATE, 1),
        (CANDIDATE, 2),
    ]
    # The baseline found the mug in one round of two.
    assert mug.side_flags == {BASELINE: {"unstable"}, CANDIDATE: {"missed"}}
    assert mug.flags == set()
    assert all(row.flagged for row in (lamp, tote, mug))


def test_a_row_where_every_call_agrees_has_no_flag() -> None:
    calls = [
        make_call(items=[TOTE]),
        make_call(round=2, items=[TOTE]),
        make_call(side=CANDIDATE, items=[TOTE]),
        make_call(side=CANDIDATE, round=2, items=[TOTE | {"box_2d": [122, 82, 640, 410]}]),
    ]

    [row] = rows(calls)

    assert not row.flagged
    assert row.agreement == pytest.approx(0.99, abs=0.01)


def test_a_failed_call_makes_no_row_unstable() -> None:
    calls = [
        make_call(items=[TOTE]),
        make_call(round=2, error="provider_timeout", error_message="Timed out."),
    ]

    [row] = rows(calls)

    assert row.side_flags == {BASELINE: set()}
    assert [(cell.round, cell.item is None, cell.error) for cell in row.cells] == [
        (1, False, None),
        (2, True, "provider_timeout"),
    ]


def test_the_comparison_of_a_photo_counts_its_flags() -> None:
    [comparison] = compare(CALLS)

    assert (comparison.photo, len(comparison.rows), comparison.flagged) == ("photo", 3, 3)
    assert (comparison.count("boxes differ"), comparison.count("category differs")) == (1, 1)
    sides = (BASELINE, CANDIDATE)
    assert [comparison.count("missed", side) for side in sides] == [1, 1]
    assert [comparison.count("unstable", side) for side in sides] == [1, 0]
    assert [comparison.count("few notes", side) for side in sides] == [0, 1]


def test_figures_count_failed_calls_as_finding_nothing() -> None:
    calls = [
        make_call(items=[TOTE, MUG, LAMP], dropped_items=1, latency_seconds=10, cost_usd=0.02),
        make_call(error="invalid_model_output", latency_seconds=30, cost_usd=0.03),
        make_call(error="provider_timeout", latency_seconds=60),
    ]

    values = figures(calls)

    assert (values["calls"], values["items_per_call"]) == (3, 1)
    # The timeout has no model answer, so the rate counts only the first two calls.
    assert values["schema_valid_rate"] == 1 / 2
    assert values["failed_calls"] == {"invalid_model_output": 1, "provider_timeout": 1}
    assert values["dropped_items"] == 1
    assert (values["latency_median_seconds"], values["latency_max_seconds"]) == (30, 60)
    assert values["cost_mean_usd"] == pytest.approx(0.05 / 3)
    assert values["cost_total_usd"] == pytest.approx(0.05)


def test_figures_of_a_model_that_never_answered() -> None:
    values = figures([make_call(error="provider_error")])

    assert (values["items_per_call"], values["schema_valid_rate"]) == (0, None)


def test_the_report_shows_every_round_of_every_model() -> None:
    calls = [make_call(items=[TOTE | {"name": 'Tote & "bag" <2>'}, MUG]), *CALLS[1:]]

    text = eval_report.render(
        "Test report", [("Prompt hash", "abc")], calls, {"photo": tiny_jpeg()}
    )

    assert "<title>Test report</title>" in text
    assert "<dt>Prompt hash</dt><dd>abc</dd>" in text
    assert text.count(f"<th>{BASELINE}</th>") == text.count(f"<th>{CANDIDATE}</th>") == 1
    # The photo once per model, with that model's boxes of both rounds, then a crop for each
    # item of each round
    assert text.count("<figure>") == 2
    assert text.count('class="box r1"') == 4
    assert text.count('class="box r2"') == 3
    assert text.count("data:image/jpeg;base64,") == 2 + 7
    assert text.count("Round 1") == text.count("Round 2") == 6
    assert text.count("not found") == 5
    assert text.count('<tr class="flagged">') == 3
    assert '<tr class="clean">' not in text
    assert '<span class="flag">boxes differ</span>' in text
    assert '<span class="flag">few notes</span>' in text
    assert "IoU 0.75" in text
    # Every text is escaped, and the notes and the metadata are there to check.
    assert "Tote &amp; &quot;bag&quot; &lt;2&gt;" in text
    assert "<2>" not in text
    assert "bags · beige" in text
    assert "<li>Has a small inner pocket.</li>" in text
    assert '<div class="meta">$25</div>' in text
    assert 'id="only-flagged"' in text


def test_the_report_shows_the_colors_on_one_line() -> None:
    assert "bags · beige, white" in eval_report._item_html(TOTE | {"colors": ["beige", "white"]})


def test_the_report_shows_a_quantity_above_one_before_the_price() -> None:
    assert '<div class="meta">6 of them · $25</div>' in eval_report._item_html(
        TOTE | {"quantity": 6}
    )
    assert '<div class="meta">$25</div>' in eval_report._item_html(TOTE | {"quantity": 1})


def test_the_report_shows_the_fields_of_a_run_from_before_the_notes() -> None:
    text = eval_report._item_html(OLD_TOTE)

    assert "bags · beige · canvas" in text
    assert "<li>A beige canvas tote bag.</li>" in text
    assert "tote, shopping" in text
    assert "0.3 kg · $25 · 40 x 42 x 10 cm" in text


def test_an_item_from_before_the_notes_is_not_short_of_them() -> None:
    [row] = rows([make_call(items=[OLD_TOTE])])

    assert row.side_flags == {BASELINE: set()}


def write_run(folder: Path, model: str, calls: list[Call]) -> None:
    """A results folder with a metrics.json of the calls of one model."""
    folder.mkdir(parents=True)
    document = {
        "date": folder.name[:10],
        "prompt_hash": "abc",
        "baseline": model,
        "candidate": model,
        "photos": ["photo"],
        "runs_per_photo": 1,
        "timeout_seconds": 60,
        "calls_made": len(calls),
        "planned_calls": len(calls),
        "max_cost_usd": 1,
        "spent_usd": 0,
        "stopped_at_cost_cap": False,
        "models": {model: figures(calls)},
        "calls": [to_record(call) for call in calls],
    }
    (folder / "metrics.json").write_text(json.dumps(document))


def test_the_report_command_renders_a_run_again_and_against_another(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "photo.jpg").write_bytes(tiny_jpeg())
    before = tmp_path / "results" / "2026-10-01-google-gemini-3.5-flash-lite"
    after = tmp_path / "results" / "2026-10-04-google-gemini-3.5-flash-lite"
    write_run(before, BASELINE, [make_call(items=[TOTE])])
    write_run(after, BASELINE, [make_call(items=[TOTE | {"box_2d": [90, 50, 670, 440]}])])

    assert eval_report.main([str(after)], eval_dir=tmp_path) == 0
    text = (after / "report.html").read_text()
    assert "<title>Recognition eval, 2026-10-04</title>" in text
    assert text.count("<figure>") == 1

    assert eval_report.main([str(after), "--against", str(before)], eval_dir=tmp_path) == 0
    text = (after / f"report-against-{before.name}.html").read_text()
    # The earlier run's model comes first, and the two boxes of the tote differ.
    assert text.index(f"{BASELINE} · {before.name}") < text.index(f"{BASELINE} · {after.name}")
    assert '<span class="flag">boxes differ</span>' in text
    assert capsys.readouterr().out.count("Wrote ") == 2


def test_the_report_command_needs_the_run_and_the_photos(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "results" / "2026-10-04-acme-vision-1"

    assert eval_report.main([str(folder)], eval_dir=tmp_path) == 1
    write_run(folder, BASELINE, [make_call(items=[TOTE])])
    assert eval_report.main([str(folder)], eval_dir=tmp_path) == 1

    assert capsys.readouterr().err.count("does not exist") == 2
    assert not (folder / "report.html").exists()


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """An eval set of one photo."""
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "photo.jpg").write_bytes(tiny_jpeg())
    return tmp_path


def run_main(eval_dir: Path, settings: Settings, *args: str) -> int:
    return eval_run.main(list(args), settings=settings, eval_dir=eval_dir)


def read_results(eval_dir: Path) -> tuple[Path, dict[str, Any]]:
    (folder,) = (eval_dir / "results").iterdir()
    return folder, json.loads((folder / "metrics.json").read_text())


def answer_by_model(request: httpx.Request) -> httpx.Response:
    model = json.loads(request.content)["model"]
    content = model_output(ITEM_OUTPUT) if model == BASELINE else "not json"
    return httpx.Response(200, json=completion(content))


def mock_openrouter(
    answer: Callable[[httpx.Request], httpx.Response] = answer_by_model,
) -> respx.Route:
    """Mock the model list and the completions, and return the completions route."""
    respx.get(MODELS_URL).mock(return_value=httpx.Response(200, json=MODEL_LIST))
    return respx.post(OPENROUTER_URL).mock(side_effect=answer)


def test_eval_sends_each_photo_to_both_models_in_rounds_and_writes_the_results(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        route = mock_openrouter()
        code = run_main(
            eval_dir,
            make_settings(openrouter_timeout_seconds=90),
            CANDIDATE,
            "--runs",
            "2",
            "--max-cost-usd",
            "1",
        )

    assert code == 0
    bodies = [json.loads(call.request.content) for call in route.calls]
    assert [body["model"] for body in bodies] == [BASELINE, CANDIDATE, BASELINE, CANDIDATE]
    # OpenRouter's model list says that only the baseline accepts a temperature.
    assert [("temperature" in body) for body in bodies] == [True, False, True, False]
    folder, results = read_results(eval_dir)
    assert folder.name.endswith("-acme-vision-1")
    assert (results["baseline"], results["candidate"]) == (BASELINE, CANDIDATE)
    assert [(call["model"], call["round"]) for call in results["calls"]] == [
        (BASELINE, 1),
        (CANDIDATE, 1),
        (BASELINE, 2),
        (CANDIDATE, 2),
    ]
    # Every answer is kept whole, as the API returns it, for the report and a later look.
    assert results["calls"][0]["items"] == [
        {
            "box_2d": ITEM_OUTPUT["box_2d"],
            "name": ITEM_OUTPUT["name"],
            "quantity": ITEM_OUTPUT["quantity"],
            "notes": ITEM_OUTPUT["notes"],
            "functions": ITEM_OUTPUT["functions"],
            "category": ITEM_OUTPUT["category"],
            "colors": ITEM_OUTPUT["colors"],
            "purchasePrice": ITEM_OUTPUT["purchasePrice"],
        }
    ]
    good, bad = results["models"][BASELINE], results["models"][CANDIDATE]
    assert good["items_per_call"] == 1
    assert good["cost_total_usd"] == pytest.approx(2 * USAGE["cost"])
    assert bad["failed_calls"] == {"invalid_model_output": 2}
    assert bad["schema_valid_rate"] == 0
    assert (results["calls_made"], results["planned_calls"]) == (4, 4)
    assert results["stopped_at_cost_cap"] is False
    assert results["timeout_seconds"] == 90
    summary = (folder / "summary.md").read_text()
    assert "- **Timeout:** 90 s per call" in summary
    assert f"| `{BASELINE}` | 2 | 1.0 | 100% | none | 0 |" in summary
    assert f"| `{CANDIDATE}` | 2 | 0.0 | 0% | invalid_model_output: 2 | 0 |" in summary
    # The photo's one row: the candidate missed it.
    assert "| `photo` | 1 | 1 | 0 | 0 | 0 / 1 | 0 / 0 | 0 / 0 |" in summary
    report = (folder / "report.html").read_text()
    assert BASELINE in report and CANDIDATE in report
    assert ITEM_OUTPUT["name"] in report
    # The console shows each outcome, never the model output.
    assert ITEM_OUTPUT["name"] not in capsys.readouterr().out


def test_eval_sends_the_candidate_alone_when_it_is_the_configured_model(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        route = mock_openrouter()
        code = run_main(eval_dir, make_settings(), BASELINE, "--max-cost-usd", "1")

    assert code == 0
    assert [json.loads(call.request.content)["model"] for call in route.calls] == [BASELINE] * 2
    folder, results = read_results(eval_dir)
    assert folder.name.endswith("-google-gemini-3.5-flash-lite")
    assert list(results["models"]) == [BASELINE]
    assert results["planned_calls"] == 2


def test_eval_refuses_a_model_that_openrouter_does_not_list(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        route = mock_openrouter()
        code = run_main(eval_dir, make_settings(), "acme/vision-2", "--max-cost-usd", "1")

    assert code == 1
    assert route.call_count == 0
    assert "acme/vision-2" in capsys.readouterr().err
    assert not (eval_dir / "results").exists()


def test_eval_stops_once_the_spend_reaches_the_cap(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        route = mock_openrouter(
            lambda request: httpx.Response(200, json=completion(model_output(ITEM_OUTPUT)))
        )
        # The second call passes the cap, and the third is never made.
        cap = str(1.5 * USAGE["cost"])
        code = run_main(eval_dir, make_settings(), CANDIDATE, "--runs", "5", "--max-cost-usd", cap)

    assert code == 0
    assert route.call_count == 2
    _, results = read_results(eval_dir)
    assert results["stopped_at_cost_cap"] is True
    assert (results["calls_made"], results["planned_calls"]) == (2, 10)


def test_eval_never_overwrites_results(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    # Two earlier runs of the same candidate on the same day.
    first = eval_run.results_folder(eval_dir, eval_run.model_slug(CANDIDATE))
    second = first.with_name(f"{first.name}-2")
    first.mkdir(parents=True)
    second.mkdir()

    with respx.mock:
        mock_openrouter()
        code = run_main(eval_dir, make_settings(), CANDIDATE, "--max-cost-usd", "1")

    assert code == 0
    assert list(first.iterdir()) == list(second.iterdir()) == []
    assert (first.with_name(f"{first.name}-3") / "metrics.json").is_file()


def test_eval_needs_the_key(eval_dir: Path, make_settings: Callable[..., Settings]) -> None:
    with respx.mock:
        code = run_main(
            eval_dir, make_settings(openrouter_api_key=None), CANDIDATE, "--max-cost-usd", "1"
        )

    assert code == 1
    assert not (eval_dir / "results").exists()


@pytest.mark.parametrize(
    "args",
    [
        [CANDIDATE, "--runs", "0", "--max-cost-usd", "1"],
        [CANDIDATE, "--max-cost-usd", "0"],
        [CANDIDATE, "--max-cost-usd", "nan"],
        [CANDIDATE, "--max-cost-usd", "inf"],
        [CANDIDATE],
        ["--max-cost-usd", "1"],
    ],
    ids=["no_runs", "no_budget", "nan_cap", "no_limit", "no_cap", "no_candidate"],
)
def test_eval_rejects_bad_arguments(
    eval_dir: Path, make_settings: Callable[..., Settings], args: list[str]
) -> None:
    with respx.mock, pytest.raises(SystemExit) as exit_info:
        run_main(eval_dir, make_settings(), *args)

    assert exit_info.value.code == 2
    assert not (eval_dir / "results").exists()
