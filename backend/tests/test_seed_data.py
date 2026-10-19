"""The seed catalog in seed/: its IDs, values, references and photos, the notes about the
person, and the answer key of the decluttering checks."""

import json
import re
from pathlib import Path
from typing import Any

import pytest

from app.catalog.fields import CATEGORIES, COLORS
from app.catalog.schemas import ItemInput
from app.functions.prompt import MAX_FUNCTIONS
from app.profile.schemas import ProfileInput
from app.uploads import detect_image_type

SEED_DIR = Path(__file__).parent.parent / "seed"
ITEMS: list[dict[str, Any]] = json.loads((SEED_DIR / "items.json").read_text(encoding="utf-8"))
ITEMS_BY_ID = {item["id"]: item for item in ITEMS}
PROFILE: dict[str, Any] = json.loads((SEED_DIR / "profile.json").read_text(encoding="utf-8"))
ANSWER_KEY: dict[str, Any] = json.loads(
    (SEED_DIR.parent / "evals" / "decluttering" / "answer_key.json").read_text(encoding="utf-8")
)
README = (SEED_DIR / "README.md").read_text(encoding="utf-8")


def test_ids_run_in_order_from_the_first() -> None:
    # The evals name their expected items by these IDs, so an existing ID never changes.
    expected = [f"5eed0000-0000-4000-8000-{number:012d}" for number in range(1, len(ITEMS) + 1)]
    assert [item["id"] for item in ITEMS] == expected


@pytest.mark.parametrize("item", ITEMS, ids=[item["name"] for item in ITEMS])
def test_each_item_is_a_valid_input(item: dict[str, Any]) -> None:
    """The seed loads through the item API's validation, as a client's item would."""
    ItemInput.model_validate({key: value for key, value in item.items() if key != "id"})


@pytest.mark.parametrize("item", ITEMS, ids=[item["name"] for item in ITEMS])
def test_values_are_ones_recognition_returns(item: dict[str, Any]) -> None:
    assert item["category"] in CATEGORIES
    assert set(item["colors"]) <= set(COLORS)
    assert 1 <= len(item["notes"]) <= 6
    assert all(note["source"] == "recognition" for note in item["notes"])
    assert 1 <= len(item["functions"]) <= MAX_FUNCTIONS
    assert all(function["source"] == "recognition" for function in item["functions"])
    texts = [function["text"] for function in item["functions"]]
    assert len(set(texts)) == len(texts)
    for text in texts:
        words = text.split()
        assert 2 <= len(words) <= 5, text
        assert words[0].islower() and words[0].endswith("s"), f"{text}: a verb in the third person"


def test_stored_in_points_to_containers_without_cycles() -> None:
    for item in ITEMS:
        seen = {item["id"]}
        container_id = item["storedIn"]
        while container_id:
            assert container_id not in seen, f"{item['name']}: storedIn cycle"
            container = ITEMS_BY_ID[container_id]
            assert container["isContainer"], f"{item['name']}: {container['name']} is no container"
            seen.add(container_id)
            container_id = container["storedIn"]


def test_the_set_covers_what_later_stages_need() -> None:
    assert {item["category"] for item in ITEMS} == set(CATEGORIES)
    assert any(item["storedIn"] for item in ITEMS)
    assert any(item["purchaseDate"] == -1 for item in ITEMS)
    assert any(item["daysBetweenUses"] == 0 for item in ITEMS)


def test_each_photo_is_a_jpeg_of_a_seed_item() -> None:
    photos = [path for path in (SEED_DIR / "photos").iterdir() if not path.name.startswith(".")]
    assert photos
    for path in photos:
        assert path.suffix == ".jpg"
        assert path.stem in ITEMS_BY_ID
        assert detect_image_type(path.read_bytes()) == "image/jpeg"


def test_the_notes_about_the_person_are_a_valid_input_in_the_persons_words() -> None:
    """The seed loads them through the profile API's validation."""
    profile = ProfileInput.model_validate(PROFILE)

    assert profile.notes
    assert all(note.source == "user" for note in profile.notes)
    for note in profile.notes:
        assert note.text.startswith("I ") or " I " in note.text or note.text.startswith("In ")
        if note.related_item_id is not None:
            assert str(note.related_item_id) in ITEMS_BY_ID
            assert "this" in note.text, f"{note.text}: a link note names its item"


def entry_items(entry: dict[str, Any]) -> list[str]:
    """The items of an entry of the answer key: a planted target with its replacements, or a
    trap's items."""
    if "target" in entry:
        return [entry["target"], *entry["replacements"]]
    return list(entry["item_ids"])


def test_the_answer_key_names_seed_items_once_each() -> None:
    entries = ANSWER_KEY["planted"] + ANSWER_KEY["traps"]
    item_ids = [item_id for entry in entries for item_id in entry_items(entry)]

    assert (len(ANSWER_KEY["planted"]), len(ANSWER_KEY["traps"])) == (4, 3)
    assert len({entry["id"] for entry in entries}) == len(entries)
    assert set(item_ids) <= set(ITEMS_BY_ID)
    assert len(set(item_ids)) == len(item_ids)
    assert all(entry["replacements"] for entry in ANSWER_KEY["planted"])
    assert all(trap["item_ids"] for trap in ANSWER_KEY["traps"])


@pytest.mark.parametrize(
    "entry",
    ANSWER_KEY["planted"] + ANSWER_KEY["traps"],
    ids=[entry["id"] for entry in ANSWER_KEY["planted"] + ANSWER_KEY["traps"]],
)
def test_the_readme_holds_the_answer_key(entry: dict[str, Any]) -> None:
    """The README's answer key, written before the first model run, is the standard that the
    key file follows: each entry is a row of its table, with its items by their last two digits,
    a planted target's replacements included."""
    section = README.split("\n## The answer key\n", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith(f"| {entry['title']} |")]

    assert len(rows) == 1, f"{entry['id']}: one row in the README"
    for item_id in entry_items(entry):
        assert re.search(rf"\b{item_id[-2:]}\b", rows[0]), (
            f"{entry['id']}: {item_id[-2:]} in the row"
        )
