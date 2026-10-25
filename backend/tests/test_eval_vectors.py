"""The vectors eval, offline: its cases, the formats, the equivalent threshold, and the run against
a mocked OpenRouter whose vectors make the stored format find every label. The eval itself never
runs here, because it spends credits."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import httpx
import numpy as np
import pytest
import respx

from app.catalog.fields import CATEGORIES, COLORS
from app.config import Settings
from app.models import EMBEDDING_DIMENSION
from evals.vectors import run as eval_run
from tests.helpers import EMBEDDING_USAGE, EMBEDDINGS_URL, embeddings_body


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """A copy of the eval's cases, whose results go to the test's folder."""
    folder = tmp_path / "vectors"
    folder.mkdir()
    shutil.copy(eval_run.EVAL_DIR / "cases.json", folder / "cases.json")
    return folder


def labelled_vectors() -> dict[str, np.ndarray]:
    """A vector for every text of the cases: a random one for each item and function, a query's
    and a recognition's the vector of the item they name, and the first function of each planted
    replacement the first function of its target."""
    cases = eval_run.load_cases(eval_run.EVAL_DIR)
    texts = cases.texts()
    rng = np.random.default_rng(7)
    items = {item_id: rng.normal(size=EMBEDDING_DIMENSION) for item_id, _ in cases.items}
    by_text = {
        text: items[item_id] for (item_id, _), text in zip(cases.items, texts["items"], strict=True)
    }
    for text in texts["functions"]:
        by_text[text] = rng.normal(size=EMBEDDING_DIMENSION)
    for query, text in zip(cases.queries, texts["queries"], strict=True):
        by_text[text] = items[min(query.expected)]
    for recognition, text in zip(cases.recognitions, texts["recognitions"], strict=True):
        known = recognition.item is not None
        by_text[text] = items[recognition.item] if known else rng.normal(size=EMBEDDING_DIMENSION)
    functions = {item_id: [f.text for f in item.functions] for item_id, item in cases.items}
    for target, replacement in cases.planted:
        by_text[functions[replacement][0]] = by_text[functions[target][0]]
    return by_text


def mock_embeddings(by_text: dict[str, np.ndarray]) -> respx.Route:
    def answer(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        return httpx.Response(
            200, json=embeddings_body(*(by_text[text].tolist() for text in texts))
        )

    return respx.post(EMBEDDINGS_URL).mock(side_effect=answer)


def report_row(report: str, section: str, fmt: eval_run.Format) -> list[str]:
    """The cells of a format's row in a section's table."""
    table = report.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0]
    row = next(line for line in table.splitlines() if line.startswith(f"| {fmt.name} |"))
    return [cell.strip() for cell in row.strip("|").split("|")]


def test_the_cases_name_seed_items_and_known_values() -> None:
    cases = eval_run.load_cases(eval_run.EVAL_DIR)
    seed = {item_id for item_id, _ in cases.items}

    assert len({query.id for query in cases.queries}) == len(cases.queries)
    for query in cases.queries:
        assert query.expected and query.expected <= seed and query.acceptable <= seed
        assert not query.expected & query.acceptable
    assert len({found.label for found in cases.recognitions}) == len(cases.recognitions)
    for found in cases.recognitions:
        assert found.item is None or found.item in seed
        assert found.category in CATEGORIES and set(found.colors) <= set(COLORS) and found.notes
    assert {item for pair in cases.planted for item in pair} <= seed


def test_a_format_keeps_the_first_dimensions_at_its_precision() -> None:
    vector = np.random.default_rng(1).normal(size=EMBEDDING_DIMENSION)

    def cosine(a: np.ndarray, b: np.ndarray) -> float:
        return float(a @ b / np.linalg.norm(a) / np.linalg.norm(b))

    small = eval_run.Format(256, "int8").store(vector)
    assert small.dtype == np.float32 and small.shape == (256,)
    assert np.all(small == np.round(small)) and np.abs(small).max() == 127
    assert cosine(small, vector[:256]) > 0.999
    half = eval_run.Format(512, "float16").store(vector)
    assert cosine(half, vector[:512]) > 0.99999
    assert eval_run.STORED.store(vector).tolist() == vector.astype(np.float32).tolist()
    # A query is only cut.
    assert (
        eval_run.Format(256, "int8").cut(vector).tolist()
        == vector[:256].astype(np.float32).tolist()
    )
    assert not eval_run.Format(256, "int8").store(np.zeros(EMBEDDING_DIMENSION)).any()


def test_the_equivalent_threshold_keeps_the_stored_decisions() -> None:
    stored = np.array([0.9, 0.86, 0.84, 0.5])

    # The same similarities keep the threshold.
    assert eval_run.equivalent_threshold(stored, stored, 0.85) == (0.85, 0)
    # Lower similarities in the same order move it down to the last pair in.
    lower = np.array([0.8, 0.79, 0.7, 0.4])
    assert eval_run.equivalent_threshold(stored, lower, 0.85) == (0.79, 0)
    # Higher ones move it up to just above the first pair left out.
    higher = np.array([0.97, 0.95, 0.9, 0.6])
    threshold, off = eval_run.equivalent_threshold(stored, higher, 0.85)
    assert 0.9 < threshold < 0.9 + 1e-9 and off == 0
    # An order that no threshold keeps leaves a pair off.
    swapped = np.array([0.8, 0.6, 0.7, 0.4])
    assert eval_run.equivalent_threshold(stored, swapped, 0.85)[1] == 1


def test_the_eval_embeds_the_cases_and_reports_every_format(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        route = mock_embeddings(labelled_vectors())
        code = eval_run.main(["--max-cost-usd", "1"], settings=make_settings(), eval_dir=eval_dir)

    cases = eval_run.load_cases(eval_dir)
    texts = cases.texts()
    assert code == 0
    sent = [json.loads(call.request.content) for call in route.calls]
    # A request per group, and two for the functions, which are more than a request takes
    assert [(len(body["input"]), body["input_type"]) for body in sent] == [
        (len(texts["items"]), "document"),
        (100, "document"),
        (len(texts["functions"]) - 100, "document"),
        (len(texts["queries"]), "query"),
        (len(texts["recognitions"]), "document"),
    ]
    [report_path] = (eval_dir / "results").glob("*.md")
    assert report_path.with_suffix(".npz").is_file()
    report = report_path.read_text()
    for fmt in eval_run.FORMATS:
        assert f"| {fmt.name} |" in report
    queries, recognitions = len(cases.queries), len(cases.recognitions)
    # The stored format finds what the vectors were made to find.
    stored = eval_run.STORED
    catalog = report_row(report, "Catalog search", stored)
    assert catalog[1:4] == [f"{queries} of {queries}", "100%", f"{queries} of {queries}"]
    assert catalog[5] == "1.000"
    duplicates = report_row(report, "Duplicate check", stored)
    assert duplicates[1:4] == ["100%", "100%", f"{recognitions} of {recognitions}"]
    assert duplicates[5] == "0"
    planted = len(cases.planted)
    assert report_row(report, "Replacements", stored)[3] == f"{planted} of {planted}"
    # The small formats keep what lies far from every threshold.
    assert report_row(report, "Replacements", eval_run.Format(256, "int8"))[3] == (
        f"{planted} of {planted}"
    )
    spent = len(sent) * EMBEDDING_USAGE["cost"]
    assert f"${spent:.5f}" in capsys.readouterr().out


def test_saved_vectors_are_measured_again_without_a_request(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    with respx.mock:
        mock_embeddings(labelled_vectors())
        eval_run.main(["--max-cost-usd", "1"], settings=make_settings(), eval_dir=eval_dir)
    [saved] = (eval_dir / "results").glob("*.npz")

    # respx fails any request that it does not mock.
    with respx.mock:
        code = eval_run.main(["--from", str(saved)], settings=make_settings(), eval_dir=eval_dir)

    assert code == 0
    [again] = (eval_dir / "results").glob("*-2.md")
    first = saved.with_suffix(".md")
    assert f"measured again from `{saved.name}`" in again.read_text()
    assert first.read_text().split("## ", 1)[1] == again.read_text().split("## ", 1)[1]


def test_saved_vectors_of_other_texts_are_refused(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        mock_embeddings(labelled_vectors())
        eval_run.main(["--max-cost-usd", "1"], settings=make_settings(), eval_dir=eval_dir)
    [saved] = (eval_dir / "results").glob("*.npz")
    cases = json.loads((eval_dir / "cases.json").read_text())
    cases["queries"][0]["query"] = "Where is my e-reader?"
    (eval_dir / "cases.json").write_text(json.dumps(cases))

    code = eval_run.main(["--from", str(saved)], settings=make_settings(), eval_dir=eval_dir)

    assert code == 1
    assert "holds other queries" in capsys.readouterr().err
    assert len(list((eval_dir / "results").glob("*.md"))) == 1


def test_the_cost_cap_stops_the_eval_before_a_report(
    eval_dir: Path, make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    with respx.mock:
        route = mock_embeddings(labelled_vectors())
        code = eval_run.main(
            ["--max-cost-usd", "0.0000001"], settings=make_settings(), eval_dir=eval_dir
        )

    assert code == 1
    assert route.call_count == 1
    assert "cost cap" in capsys.readouterr().err
    assert not (eval_dir / "results").exists()


def test_the_eval_needs_a_key_or_saved_vectors(
    eval_dir: Path, make_settings: Callable[..., Settings]
) -> None:
    settings = make_settings(openrouter_api_key="")

    assert eval_run.main(["--max-cost-usd", "1"], settings=settings, eval_dir=eval_dir) == 1
    with pytest.raises(SystemExit):
        eval_run.main([], settings=settings, eval_dir=eval_dir)
