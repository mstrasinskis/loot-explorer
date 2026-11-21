"""The replaceable eval, offline: its answer key, the count of a set of pairs against it, and the
run over saved vectors that were made to hold chosen pairs of items alike."""

import re
import shutil
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
import pytest
import respx

from app.config import Settings
from app.models import EMBEDDING_DIMENSION
from evals.replaceable import run as eval_run
from evals.vectors import run as vectors_run


def seed(number: int) -> uuid.UUID:
    return uuid.UUID(f"5eed0000-0000-4000-8000-{number:012d}")


DUFFEL, BACKPACK, SUITCASE = seed(57), seed(58), seed(7)
SWEATER, PARKA = seed(12), seed(66)
SWIM_TOWEL, POOL_TOWEL = seed(62), seed(63)


@pytest.fixture
def eval_dir(tmp_path: Path) -> Path:
    """A copy of the eval's answer key, whose results go to the test's folder."""
    folder = tmp_path / "replaceable"
    folder.mkdir()
    shutil.copy(eval_run.EVAL_DIR / "cases.json", folder / "cases.json")
    return folder


def save_vectors(path: Path, alike: Sequence[tuple[uuid.UUID, uuid.UUID]]) -> Path:
    """Random vectors for the texts of the vectors eval, saved as it saves them, with the first
    function of the second item of each pair the first function of the first, so that the search
    finds these pairs and no other."""
    cases = vectors_run.load_cases(vectors_run.EVAL_DIR)
    texts = cases.texts()
    rng = np.random.default_rng(7)
    vectors = {group: rng.normal(size=(len(texts[group]), EMBEDDING_DIMENSION)) for group in texts}
    first_function, row = {}, 0
    for item_id, item in cases.items:
        first_function[item_id] = row
        row += len(item.functions)
    for first, second in alike:
        vectors["functions"][first_function[second]] = vectors["functions"][first_function[first]]
    vectors_run.save_vectors(path, "test/model", 0.0, cases, vectors)
    return path


def table_row(report: str, start: str) -> list[str]:
    """The cells of the row that starts with `start`."""
    row = next(line for line in report.splitlines() if line.startswith(start))
    return [cell.strip() for cell in row.strip("|").split("|")]


def test_the_key_names_seed_items_and_labels_every_planted_pair() -> None:
    key = eval_run.load_key(eval_run.EVAL_DIR)
    cases = vectors_run.load_cases(vectors_run.EVAL_DIR)
    seed_items = {item_id for item_id, _ in cases.items}
    pairs = [*key.replaceable, *key.apart]

    assert key.replaceable and key.apart and key.alone
    assert all(first != second for first, second in pairs)
    assert {item_id for pair in pairs for item_id in pair} | set(key.alone) <= seed_items
    # No pair twice, or under both labels
    assert len(key.labelled) == len(pairs)
    assert not {item_id for pair in pairs for item_id in pair} & set(key.alone)
    # Every pair that the vectors eval has the search find has a label here.
    assert {frozenset(pair) for pair in cases.planted} <= key.labelled


def test_a_score_counts_the_pairs_of_the_key() -> None:
    key = eval_run.Key(
        replaceable=[(DUFFEL, BACKPACK), (seed(60), seed(43))],
        apart=[(SWIM_TOWEL, POOL_TOWEL), (DUFFEL, SUITCASE)],
        alone=[PARKA],
    )
    pairs = {
        # The order of a pair's items does not matter.
        frozenset((BACKPACK, DUFFEL)),
        frozenset((SWIM_TOWEL, POOL_TOWEL)),
        frozenset((PARKA, SWEATER)),
        frozenset((SWEATER, BACKPACK)),
    }

    found = eval_run.score(key, pairs)

    assert (found.pairs, found.items) == (4, 6)
    assert found.found == [(DUFFEL, BACKPACK)]
    assert found.missed == [(seed(60), seed(43))]
    assert found.together == [(SWIM_TOWEL, POOL_TOWEL)]
    assert found.not_alone == [PARKA]
    # The sweater with the backpack is the one pair that the key says nothing of.
    assert found.other == 1
    assert eval_run.score(key, set()).missed == key.replaceable


def test_the_eval_counts_the_candidates_and_the_shortlist(
    eval_dir: Path, tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    key = eval_run.load_key(eval_dir)
    alike = [*key.replaceable, (SWIM_TOWEL, POOL_TOWEL), (PARKA, SWEATER)]
    saved = save_vectors(tmp_path / "vectors.npz", alike)

    # respx fails any request that it does not mock.
    with respx.mock:
        code = eval_run.main(["--from", str(saved)], settings=make_settings(), eval_dir=eval_dir)

    assert code == 0
    [report_path] = (eval_dir / "results").glob("*.md")
    assert report_path.name.endswith("-test-model.md")
    report = report_path.read_text()
    assert "from `vectors.npz` of the vectors eval" in report
    # The pairs made alike are the candidates at every threshold, the one of the settings in bold.
    counts = ["6", "12 of 66", "4 of 4", "1 of 3", "1 of 1", "0"]
    assert table_row(report, "| 0.7 |")[1:] == counts
    assert table_row(report, "| **0.75** |")[1:] == counts
    assert table_row(report, "| 0.9 |")[1:] == counts
    assert table_row(report, "| replaceable | Gray weekender duffel, Olive roll-top backpack")[
        2:
    ] == ["packs for a few nights ~ carries clothes for a weekend", "1.00", "yes"]
    assert table_row(report, "| apart | Gray microfiber swim towel")[3:] == ["1.00", "yes"]
    assert table_row(report, "| apart | USB-C laptop charger")[4] == "no"
    assert table_row(report, "| alone | Black down parka, Green cable-knit sweater")[3:] == [
        "1.00",
        "yes",
    ]
    # The shortlist takes one item of five of the six pairs, each with its one replacement.
    assert "of the 12 items with a replacement" in report
    counted = re.search(
        r"replaceable pairs (\d) of 4, pairs kept apart (\d) of 3, "
        r"items that nothing replaces (\d) of 1, and (\d+) other pairs",
        report,
    )
    assert counted is not None
    *of_the_key, other = map(int, counted.groups())
    assert sum(of_the_key) == 5 and other == 0
    for name in ("Gray weekender duffel", "Olive field jacket", "Enamel stovetop kettle"):
        place, on_the_list, replacement = table_row(report, f"| {name} |")[1:]
        assert 1 <= int(place) <= 12 and on_the_list in ("yes", "no") and replacement == "yes"


def test_a_report_is_never_overwritten_and_follows_the_threshold_of_the_settings(
    eval_dir: Path, tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    saved = save_vectors(tmp_path / "vectors.npz", [(DUFFEL, BACKPACK)])

    eval_run.main(["--from", str(saved)], settings=make_settings(), eval_dir=eval_dir)
    settings = make_settings(function_match_threshold=0.77)
    code = eval_run.main(["--from", str(saved)], settings=settings, eval_dir=eval_dir)

    assert code == 0
    [again] = (eval_dir / "results").glob("*-2.md")
    report = again.read_text()
    assert table_row(report, "| **0.77** |")[1:4] == ["1", "2 of 66", "1 of 4"]
    assert table_row(report, "| 0.8 |")[1] == "1"
    # The answer key's other items that it lets go have no replacement, and so no place.
    assert table_row(report, "| Olive field jacket |")[1:] == ["none", "no", "no"]


def test_saved_vectors_of_other_texts_and_a_missing_file_are_refused(
    eval_dir: Path,
    tmp_path: Path,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    saved = save_vectors(tmp_path / "vectors.npz", [])
    with np.load(saved) as data:
        arrays = dict(data)
    arrays["functions_texts"] = np.array(["boils eggs", *arrays["functions_texts"].tolist()[1:]])
    other = tmp_path / "other.npz"
    np.savez_compressed(other, **arrays)

    assert eval_run.main(["--from", str(other)], settings=make_settings(), eval_dir=eval_dir) == 1
    assert "holds other functions" in capsys.readouterr().err
    missing = tmp_path / "missing.npz"
    assert eval_run.main(["--from", str(missing)], settings=make_settings(), eval_dir=eval_dir) == 1
    assert "missing.npz" in capsys.readouterr().err
    assert not (eval_dir / "results").exists()
    with pytest.raises(SystemExit):
        eval_run.main([], settings=make_settings(), eval_dir=eval_dir)
