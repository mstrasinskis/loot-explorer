"""The embedding text of an item."""

import hashlib
from typing import Any

import pytest

from app.catalog.schemas import ItemInput
from app.search.template import render, text_hash
from tests.items import ITEM


def rendered(**fields: Any) -> str:
    return render(ItemInput.model_validate(ITEM | fields))


def test_an_item_gets_one_line_per_field_with_the_category_label() -> None:
    assert rendered() == (
        "Name: Canvas tote bag\n"
        "Category: Bags & Luggage\n"
        "Description: Natural canvas shopping tote with long handles\n"
        "Tags: tote, canvas, shopping\n"
        "Color: beige\n"
        "Material: canvas"
    )


def test_a_long_description_follows_the_description() -> None:
    lines = rendered(longDescription="Sewn from heavy cotton.").splitlines()

    assert lines[2:4] == [
        "Description: Natural canvas shopping tote with long handles",
        "Details: Sewn from heavy cotton.",
    ]


@pytest.mark.parametrize(
    ("field", "value", "label"),
    [
        ("description", "", "Description"),
        ("longDescription", " \n", "Details"),
        ("tags", [], "Tags"),
        ("tags", ["", " "], "Tags"),
        ("color", "", "Color"),
        ("material", "  ", "Material"),
    ],
)
def test_an_empty_field_has_no_line(field: str, value: object, label: str) -> None:
    assert f"{label}:" not in rendered(**{field: value})


def test_each_field_stays_on_its_line() -> None:
    text = rendered(name="  Canvas\ntote  bag ", tags=["tote\nbag", " canvas "])

    assert text.splitlines()[0] == "Name: Canvas tote bag"
    assert "Tags: tote bag, canvas" in text.splitlines()


def test_the_hash_is_the_sha256_of_the_text() -> None:
    assert text_hash("Name: Canvas tote bag") == hashlib.sha256(b"Name: Canvas tote bag").digest()
