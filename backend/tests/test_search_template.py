"""The embedding text of an item."""

import hashlib
from typing import Any

import pytest

from app.catalog.schemas import ItemInput
from app.search.template import render, text_hash
from tests.items import ITEM


def rendered(notes: list[str] | None = None, **fields: Any) -> str:
    item = ItemInput.model_validate(ITEM | fields)
    return render(item, [note.text for note in item.notes] if notes is None else notes)


def test_an_item_gets_a_line_per_field_with_the_category_label_and_one_per_note() -> None:
    assert rendered() == (
        "Name: Canvas tote bag\n"
        "Category: Bags & Luggage\n"
        "Color: beige\n"
        "Note: Natural canvas shopping tote with long handles"
    )


@pytest.mark.parametrize("notes", [[], ["", " "]], ids=["none", "blank"])
def test_an_item_without_notes_has_no_note_line(notes: list[str]) -> None:
    assert rendered(notes) == "Name: Canvas tote bag\nCategory: Bags & Luggage\nColor: beige"


def test_the_colors_share_a_line_in_their_order() -> None:
    assert "Color: navy, white, gold" in rendered(colors=["navy", "white", "gold"]).splitlines()


def test_the_notes_get_a_line_each_in_their_order() -> None:
    lines = rendered(["Goes to the market", "Washed once"]).splitlines()

    assert lines[-2:] == ["Note: Goes to the market", "Note: Washed once"]


def test_each_field_and_note_stays_on_its_line() -> None:
    lines = rendered(["Long\nhandles", " canvas  tote "], name="  Canvas\ntote  bag ").splitlines()

    assert lines[0] == "Name: Canvas tote bag"
    assert lines[-2:] == ["Note: Long handles", "Note: canvas tote"]


def test_the_hash_is_the_sha256_of_the_text() -> None:
    assert text_hash("Name: Canvas tote bag") == hashlib.sha256(b"Name: Canvas tote bag").digest()
