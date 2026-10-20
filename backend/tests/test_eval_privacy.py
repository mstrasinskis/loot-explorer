"""The privacy eval, offline: its photos and cases, the resizing, and the run loop against a mocked
OpenRouter. The eval itself never runs here, because it spends credits."""

import io
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from PIL import Image

from app.config import Settings
from app.privacy.schemas import PRIVACY_CATEGORIES
from evals.privacy import run as eval_run
from evals.privacy.images import DRAWINGS, IMAGES_DIR
from tests.helpers import OPENROUTER_URL, PRIVACY_USAGE, privacy_answer


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """A copy of the eval's cases and photos, whose results go to the test's folder."""
    folder = tmp_path / "privacy"
    shutil.copytree(eval_run.EVAL_DIR / "images", folder / "images")
    shutil.copytree(
        eval_run.EVAL_DIR.parent / "recognition" / "images", tmp_path / "recognition" / "images"
    )
    shutil.copy(eval_run.EVAL_DIR / "cases.json", folder / "cases.json")
    return folder


def answer_with(answer: Callable[[httpx.Request], dict[str, Any]]) -> respx.Route:
    return respx.post(OPENROUTER_URL).mock(
        side_effect=lambda request: httpx.Response(200, json=answer(request))
    )


def read_results(eval_dir: Path) -> dict[str, Any]:
    [path] = (eval_dir / "results").iterdir()
    return json.loads(path.read_text())


def test_every_case_has_its_photo_and_known_categories() -> None:
    cases = eval_run.load_cases(eval_run.EVAL_DIR)
    assert {case.expected for case in cases} == {"accept", "reject"}
    for case in cases:
        assert (eval_run.EVAL_DIR / case.photo).is_file()
        assert set(case.categories) <= set(PRIVACY_CATEGORIES)
        assert bool(case.categories) == (case.expected == "reject")


def test_the_synthetic_photos_are_what_the_drawings_draw() -> None:
    for name, draw in DRAWINGS.items():
        with Image.open(IMAGES_DIR / f"{name}.png") as stored:
            assert stored.convert("RGB").tobytes() == draw().tobytes(), name


def test_a_photo_is_uploaded_as_the_browser_uploads_it() -> None:
    data = eval_run.as_uploaded(eval_run.EVAL_DIR / "images" / "parcel-label.png")

    with Image.open(io.BytesIO(data)) as image:
        assert image.format == "JPEG"
        assert max(image.size) <= eval_run.MAX_IMAGE_SIZE


def test_the_eval_scores_each_check_and_writes_the_totals(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    # The mocked model accepts every photo, so only the ones that must pass match.
    with respx.mock:
        route = answer_with(lambda request: privacy_answer())
        code = eval_run.main(["--max-cost-usd", "1"], settings=make_settings(), eval_dir=eval_dir)

    cases = eval_run.load_cases(eval_dir)
    accepted = sum(case.expected == "accept" for case in cases)
    assert code == 0
    assert route.call_count == len(cases)
    results = read_results(eval_dir)
    assert results["model"] == "google/gemini-3.5-flash-lite"
    assert (results["checks"], results["matched"]) == (len(cases), accepted)
    assert (results["false_rejections"], results["missed_rejections"]) == (0, len(cases) - accepted)
    assert results["mean_cost_usd_per_check"] == pytest.approx(PRIVACY_USAGE["cost"])
    assert results["spent_usd"] == pytest.approx(PRIVACY_USAGE["cost"] * len(cases))
    assert "MISS images/parcel-label.png: accept" in capsys.readouterr().out


def test_a_rejection_matches_when_it_names_the_expected_categories(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        answer_with(lambda request: privacy_answer("name", "address", "identifying_code"))
        eval_run.main(["--max-cost-usd", "1"], settings=make_settings(), eval_dir=eval_dir)

    calls = {call["photo"]: call for call in read_results(eval_dir)["calls"]}
    assert calls["images/parcel-label.png"]["matched"] is True
    # A contact was expected, and the answer named none.
    assert calls["images/sticky-note.png"]["matched"] is False
    assert calls["images/product-box.png"]["decision"] == "reject"


def test_the_eval_stops_once_the_spend_reaches_the_cap(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        route = answer_with(lambda request: privacy_answer())
        cap = str(1.5 * PRIVACY_USAGE["cost"])
        eval_run.main(["--max-cost-usd", cap], settings=make_settings(), eval_dir=eval_dir)

    assert route.call_count == 2
    assert read_results(eval_dir)["stopped_at_cost_cap"] is True


def test_the_eval_needs_the_key(eval_dir: Path, make_settings: Callable[..., Settings]) -> None:
    code = eval_run.main(
        ["--max-cost-usd", "1"], settings=make_settings(openrouter_api_key=None), eval_dir=eval_dir
    )

    assert code == 1
    assert not (eval_dir / "results").exists()
