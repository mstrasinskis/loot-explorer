"""The replaceable eval, offline: its answer key, the count of a set of pairs against it, the run
over saved vectors that were made to hold chosen pairs of items alike, and its judged stage with
the judge on OpenRouter's mocked route."""

import json
import shutil
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx
import numpy as np
import pytest
import respx

from app.config import Settings
from app.decluttering import search
from app.models import EMBEDDING_DIMENSION
from evals.replaceable import run as eval_run
from evals.vectors import run as vectors_run
from tests.helpers import OPENROUTER_URL, chat_completion
from tests.replaceable import goes, judge_with, names_of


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


def part(report: str, heading: str) -> str:
    """The report's section under `heading`, up to the next one."""
    return report.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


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


def test_the_eval_counts_the_candidates_without_a_request(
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
    assert "- **Requests:** none. No model judged a pair." in report
    assert "## Verdicts" not in report and "## Groups" not in report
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


def test_the_judged_stage_compares_the_verdicts_and_the_groups_with_the_key(
    eval_dir: Path,
    tmp_path: Path,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    key = eval_run.load_key(eval_dir)
    alike = [*key.replaceable, (SWIM_TOWEL, POOL_TOWEL), (PARKA, SWEATER), (seed(1), seed(2))]
    saved = save_vectors(tmp_path / "vectors.npz", alike)
    cases = vectors_run.load_cases(vectors_run.EVAL_DIR)
    names = {item_id: item.name for item_id, item in cases.items}
    # The judge lets go of three of the four items that the key lets go, of the wrong one of the
    # fourth pair, of the parka that nothing replaces, and of an item that the key has no word of.
    decide = goes(
        "Gray weekender duffel",
        "Olive field jacket",
        "Enamel stovetop kettle",
        "Wireless earbuds",
        "Black down parka",
        names[seed(1)],
    )

    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(side_effect=judge_with(decide))
        code = eval_run.main(
            ["--from", str(saved), "--judge", "--max-cost-usd", "1"],
            settings=make_settings(),
            eval_dir=eval_dir,
        )

    assert code == 0
    # The seven candidates fit one call, which reads the person's notes of the seed.
    [call] = route.calls
    assert len(names_of(call.request)) == 7
    body = json.loads(call.request.content)
    assert body["model"] == "openai/gpt-5.6-luna"
    assert "About the person" in body["messages"][1]["content"]
    [report_path] = (eval_dir / "results").glob("*.md")
    assert report_path.name.endswith("-test-model-judged-by-openai-gpt-5.6-luna.md")
    report = report_path.read_text()
    assert "- **Judge:** openai/gpt-5.6-luna, version 2 of the prompt" in report
    assert "- **Requests:** 1 to the judge, $0.0003 spent" in report
    assert "The judge read 7 of the 7 candidates at 0.75, in 1 call of up to 20 pairs" in report
    assert "0 of them failed" in report and "In 6 of the judged pairs an item could go." in report
    assert "- **Spent:** $0.0003, $0.00005 a judged pair" in report
    verdicts = part(report, "Verdicts")
    assert table_row(verdicts, "| replaceable | Gray weekender duffel, Olive roll-top backpack")[
        2:
    ] == ["Gray weekender duffel could go", "yes"]
    assert table_row(verdicts, "| replaceable | Noise-cancelling headphones, Wireless earbuds")[
        2:
    ] == ["Wireless earbuds could go", "no"]
    assert table_row(verdicts, "| apart | Gray microfiber swim towel")[2:] == [
        "neither could go",
        "yes",
    ]
    assert table_row(verdicts, "| apart | USB-C laptop charger")[2:] == ["no candidate", "yes"]
    assert table_row(verdicts, "| alone | Black down parka, Green cable-knit sweater")[2:] == [
        "Black down parka could go",
        "no",
    ]
    right = (
        "Right: 3 of the 4 replaceable pairs, 3 of the 3 pairs kept apart, and 0 of the 1 item "
        "that nothing replaces."
    )
    assert right in report
    assert right in capsys.readouterr().out
    # The judge's words of a pair, in the key's order, whichever of the two the pair holds first
    assert table_row(verdicts, "| Olive field jacket, Beige trench coat | Heating water")[2:] == [
        "Only the olive field jacket",
        "Only the beige trench coat",
    ]
    assert not [line for line in verdicts.splitlines() if line.startswith("| USB-C laptop")]
    # Every pair with an item that could go is a group of its own, the towels are none, and the
    # one pair outside the key is listed for the author.
    assert "The 6 groups that the code forms" in report
    groups = part(report, "Groups")
    [kettles] = [line for line in groups.splitlines() if "Electric kettle" in line]
    assert kettles.startswith("| Heating water | ")
    assert "**Enamel stovetop kettle**" in kettles and "**Electric kettle**" not in kettles
    assert "swim towel" not in groups
    assert "4 of the 4 replaceable pairs of the answer key stand in one group." in report
    assert "The 1 judged pairs in which an item could go" in report
    assert table_row(groups, f"| {names[seed(1)]}, {names[seed(2)]} |")[1:] == [
        names[seed(1)],
        "Heating water",
        "1.00",
    ]


def test_the_judged_stage_takes_another_model_and_counts_a_failed_call(
    eval_dir: Path, tmp_path: Path, make_settings: Callable[..., Settings]
) -> None:
    key = eval_run.load_key(eval_dir)
    saved = save_vectors(tmp_path / "vectors.npz", [*key.replaceable, (SWIM_TOWEL, POOL_TOWEL)])

    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(
            return_value=httpx.Response(200, json=chat_completion("no JSON"))
        )
        code = eval_run.main(
            ["--from", str(saved), "--judge", "--max-cost-usd", "1", "--model", "other/model"],
            settings=make_settings(),
            eval_dir=eval_dir,
        )

    assert code == 0
    assert json.loads(route.calls.last.request.content)["model"] == "other/model"
    [report_path] = (eval_dir / "results").glob("*.md")
    assert report_path.name.endswith("-test-model-judged-by-other-model.md")
    report = report_path.read_text()
    # A model without a tuning of its own judges under the default chat model's prompt, at its
    # own effort.
    assert (
        "- **Judge:** other/model, version 2 of the prompt of openai/gpt-5.6-luna, reasoning "
        "effort the model's own"
    ) in report
    # The failed call was billed, and its pairs wait.
    assert "The judge read 0 of the 5 candidates at 0.75, in 1 call" in report
    assert "1 of them failed" in report
    assert "- **Spent:** $0.0003\n" in report
    assert "- **Failed calls:** invalid_model_output" in report
    verdicts = part(report, "Verdicts")
    assert table_row(verdicts, "| replaceable | Enamel stovetop kettle")[2:] == ["not judged", "no"]
    assert table_row(verdicts, "| apart | Gray microfiber swim towel")[2:] == ["not judged", "no"]
    assert table_row(verdicts, "| alone | Black down parka")[2:] == ["never the one to go", "yes"]
    assert (
        "Right: 0 of the 4 replaceable pairs, 2 of the 3 pairs kept apart, and 1 of the 1 item "
        "that nothing replaces. 5 of the answer key's pairs are candidates that the judge gave "
        "no verdict of."
    ) in report
    assert "The 0 groups that the code forms" in report


def test_the_judged_stage_starts_no_round_once_the_spend_reached_the_cap(
    eval_dir: Path,
    tmp_path: Path,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = eval_run.load_key(eval_dir)
    saved = save_vectors(tmp_path / "vectors.npz", [*key.replaceable, (SWIM_TOWEL, POOL_TOWEL)])
    # Two pairs a call and one call a round: the five candidates are three rounds.
    monkeypatch.setattr(search, "PAIRS_PER_CALL", 2)
    monkeypatch.setattr(eval_run, "CONCURRENT_CALLS", 1)

    with respx.mock:
        route = respx.post(OPENROUTER_URL).mock(side_effect=judge_with(goes()))
        # A call bills $0.000321, so the second round's reaches the cap.
        code = eval_run.main(
            ["--from", str(saved), "--judge", "--max-cost-usd", "0.0005"],
            settings=make_settings(),
            eval_dir=eval_dir,
        )

    assert code == 0
    assert route.call_count == 2
    [report_path] = (eval_dir / "results").glob("*.md")
    report = report_path.read_text()
    assert "The judge read 4 of the 5 candidates at 0.75, in 2 calls" in report
    assert "The run stopped at the cost cap." in report
    assert "- **Requests:** 2 to the judge, $0.0006 spent" in report


def test_the_judged_stage_needs_a_cost_cap_and_a_key(
    eval_dir: Path,
    tmp_path: Path,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    saved = save_vectors(tmp_path / "vectors.npz", [(DUFFEL, BACKPACK)])

    with respx.mock:
        for arguments in (
            ["--judge"],
            ["--judge", "--max-cost-usd", "0"],
            ["--max-cost-usd", "1"],
            ["--model", "other/model"],
        ):
            with pytest.raises(SystemExit):
                eval_run.main(
                    ["--from", str(saved), *arguments], settings=make_settings(), eval_dir=eval_dir
                )
        capsys.readouterr()
        code = eval_run.main(
            ["--from", str(saved), "--judge", "--max-cost-usd", "1"],
            settings=make_settings(openrouter_api_key=""),
            eval_dir=eval_dir,
        )

    assert code == 1
    assert "OPENROUTER_API_KEY is not set" in capsys.readouterr().err
    assert not (eval_dir / "results").exists()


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
