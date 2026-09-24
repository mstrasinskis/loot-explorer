"""The seed catalog in seed/: its IDs, values, references and photos."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.catalog.normalization import create_detected_snapshot, normalize_item
from app.recognition.constants import (
    CATEGORIES,
    COLORS,
    COMPRESSIBILITY_VALUES,
    MATERIALS,
    ORIENTATIONS,
    SIZES,
)
from app.uploads import detect_image_type

SEED_DIR = Path(__file__).parent.parent / "seed"
ITEMS: list[dict[str, Any]] = json.loads((SEED_DIR / "items.json").read_text(encoding="utf-8"))
ITEMS_BY_ID = {item["id"]: item for item in ITEMS}
NOW_MS = 1790208000000  # 2026-09-24T00:00:00Z


def test_ids_run_in_order_from_the_first() -> None:
    # The evals name their expected items by these IDs, so an existing ID never changes.
    expected = [f"5eed0000-0000-4000-8000-{number:012d}" for number in range(1, len(ITEMS) + 1)]
    assert [item["id"] for item in ITEMS] == expected


@pytest.mark.parametrize("item", ITEMS, ids=[item["name"] for item in ITEMS])
def test_normalization_keeps_the_item(item: dict[str, Any]) -> None:
    """The server normalizes every write, so a seed item must already be in normal form."""
    stored = {**item, "creationTime": NOW_MS, "lastEditedTime": NOW_MS}
    stored["detected"] = create_detected_snapshot(stored)
    assert normalize_item(stored, NOW_MS) == stored


@pytest.mark.parametrize("item", ITEMS, ids=[item["name"] for item in ITEMS])
def test_values_are_ones_recognition_returns(item: dict[str, Any]) -> None:
    assert item["category"] in CATEGORIES
    assert item["size"] in SIZES
    assert item["color"] in COLORS
    assert item["material"] in MATERIALS
    assert item["orientation"] in ORIENTATIONS
    assert item["volumeEstimate"]["compressibility"] in COMPRESSIBILITY_VALUES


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
    assert any(item["isPresent"] for item in ITEMS)
    assert any(item["purchaseDateInput"] == "unknown" for item in ITEMS)
    modes = {item["usageFrequencyInput"]["mode"] for item in ITEMS}
    assert modes == {"never", "stable", "seasonal"}


def test_each_photo_is_a_jpeg_of_a_seed_item() -> None:
    photos = [path for path in (SEED_DIR / "photos").iterdir() if not path.name.startswith(".")]
    assert photos
    for path in photos:
        assert path.suffix == ".jpg"
        assert path.stem in ITEMS_BY_ID
        assert detect_image_type(path.read_bytes()) == "image/jpeg"
