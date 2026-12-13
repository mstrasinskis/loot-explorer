"""parse_recognition_response(): what it repairs, what makes an item bad, and the responses it
rejects. tests/test_recognize.py covers the clipping and the dropping through the API."""

import math
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.catalog.fields import (
    MAX_FUNCTION_LENGTH,
    MAX_FUNCTIONS_PER_ITEM,
    MAX_NOTE_LENGTH,
    MAX_NOTES_PER_ITEM,
    MAX_QUANTITY,
)
from app.catalog.schemas import Functions, Notes
from app.recognition.schemas import DetectedItem
from app.recognition.validation import (
    InvalidModelOutputError,
    SafetyBlock,
    parse_recognition_response,
)
from tests.helpers import ITEM_OUTPUT, model_output


def parse_item(**changes: Any) -> DetectedItem:
    """The one item of a response of ITEM_OUTPUT with `changes`."""
    output = parse_recognition_response(model_output(ITEM_OUTPUT | changes))
    [item] = output.items
    return item


def rejected(value: object) -> str:
    """The message that the response `value` is rejected with."""
    with pytest.raises(InvalidModelOutputError) as error:
        parse_recognition_response(value)
    return str(error.value)


def test_a_valid_item_comes_back_as_it_was_with_floats() -> None:
    output = parse_recognition_response(model_output(ITEM_OUTPUT))

    assert output.safety_block is None
    assert output.dropped_items == 0
    [item] = output.items
    assert item.model_dump(mode="json", by_alias=True) == {
        "box_2d": [120.0, 80.0, 640.0, 410.0],
        "name": "Canvas tote bag",
        "quantity": 2,
        "notes": [
            "A beige canvas tote bag.",
            "Has two long handles.",
            "Used for carrying groceries.",
        ],
        "functions": ["carries groceries", "holds a laptop"],
        "category": "bags",
        "colors": ["beige"],
        "purchasePrice": 25.0,
    }


def test_text_is_trimmed_and_its_whitespace_collapsed() -> None:
    item = parse_item(
        name=" Canvas\n\ttote   bag ",
        notes=["　Beige.　", "Two\n\nhandles."],
        functions=[" carries\n groceries "],
    )

    assert (item.name, item.notes, item.functions) == (
        "Canvas tote bag",
        ["Beige.", "Two handles."],
        ["carries groceries"],
    )


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"name": " \n "}, "name is required."),
        ({"name": 5}, "name must be a string."),
        ({"notes": "A tote."}, "notes must be an array."),
        ({"notes": ["A tote.", None]}, "note must be a string."),
        ({"functions": "carries groceries"}, "functions must be an array."),
        ({"functions": [5]}, "function must be a string."),
        ({"colors": "beige"}, "colors must be an array."),
    ],
    ids=[
        "blank-name",
        "name-number",
        "notes-string",
        "note-null",
        "functions-string",
        "function-number",
        "colors-string",
    ],
)
def test_a_missing_text_makes_the_item_bad(changes: dict[str, Any], message: str) -> None:
    assert rejected(model_output(ITEM_OUTPUT | changes)) == message


def test_blank_and_repeated_notes_are_left_out_and_the_rest_are_capped() -> None:
    more = [f"Note {number}." for number in range(MAX_NOTES_PER_ITEM)]

    item = parse_item(notes=["A tote. ", "", " ", " A tote.", *more])

    assert item.notes[:2] == ["A tote.", "Note 0."]
    assert len(item.notes) == MAX_NOTES_PER_ITEM


def test_an_item_without_a_usable_note_keeps_an_empty_list() -> None:
    assert parse_item(notes=["", "  "]).notes == []


def test_blank_and_repeated_functions_are_left_out_and_the_rest_are_capped() -> None:
    more = [f"function {number}" for number in range(MAX_FUNCTIONS_PER_ITEM)]

    item = parse_item(functions=["boils water ", "", " ", " boils water", *more])

    assert item.functions[:2] == ["boils water", "function 0"]
    assert len(item.functions) == MAX_FUNCTIONS_PER_ITEM


@pytest.mark.parametrize("functions", [[], None, "missing"], ids=["empty", "null", "missing"])
def test_an_item_may_have_no_functions(functions: object) -> None:
    output = ITEM_OUTPUT | {"functions": functions}
    if functions == "missing":
        del output["functions"]

    [item] = parse_recognition_response(model_output(output)).items

    assert item.functions == []


def test_the_functions_fit_the_item_api_as_they_are() -> None:
    # The item API refuses a blank, a repeated and an overlong function.
    item = parse_item(functions=["boils " * 30, " boils  boils " * 15, "", "whistles"])

    functions = [{"text": function, "source": "recognition"} for function in item.functions]
    assert len(TypeAdapter(Functions).validate_python(functions)) == 2
    assert len(functions[0]["text"]) == MAX_FUNCTION_LENGTH


def test_the_notes_fit_the_item_api_as_they_are() -> None:
    # The item API refuses a blank, a repeated and an overlong note.
    item = parse_item(notes=["Long. " * 100, " Long.  Long. " * 50, "", "A tote."])

    notes: list[dict[str, Any]] = [
        {"text": note, "source": "recognition", "relatedItemId": None} for note in item.notes
    ]
    assert len(TypeAdapter(Notes).validate_python(notes)) == 2
    assert len(notes[0]["text"]) == MAX_NOTE_LENGTH


def test_unknown_enum_values_become_the_defaults() -> None:
    item = parse_item(category="vehicles", colors=["chartreuse", 5])

    assert (item.category, item.colors) == ("other", ["multicolor"])


def test_colors_keep_the_known_ones_in_their_order_once_and_at_most_three() -> None:
    item = parse_item(colors=["black", "chartreuse", "black", "white", "red", "blue"])

    assert item.colors == ["black", "white", "red"]


def test_no_colors_become_the_default() -> None:
    assert parse_item(colors=[]).colors == ["multicolor"]


@pytest.mark.parametrize(
    ("quantity", "kept"),
    [
        (6, 6),
        (2.6, 3),
        (2.4, 2),
        (0, 1),
        (-4, 1),
        (MAX_QUANTITY + 1, MAX_QUANTITY),
        (math.inf, 1),
        (math.nan, 1),
        ("3", 1),
        (True, 1),
        (None, 1),
    ],
)
def test_the_quantity_is_kept_a_whole_number_within_the_item_apis_bounds(
    quantity: object, kept: int
) -> None:
    assert parse_item(quantity=quantity).quantity == kept


def test_an_item_without_a_quantity_counts_one() -> None:
    without = {key: value for key, value in ITEM_OUTPUT.items() if key != "quantity"}

    [item] = parse_recognition_response(model_output(without)).items

    assert item.quantity == 1


def test_a_negative_price_becomes_zero() -> None:
    assert parse_item(purchasePrice=-5.5).purchase_price == 0.0


@pytest.mark.parametrize(
    "price",
    ["cheap", True, math.nan, math.inf, None],
    ids=["string", "bool", "nan", "infinity", "null"],
)
def test_a_price_that_is_not_a_finite_number_makes_the_item_bad(price: object) -> None:
    response = model_output(ITEM_OUTPUT | {"purchasePrice": price})

    assert rejected(response) == "purchasePrice must be a finite number."


def test_reversed_box_corners_are_put_in_order() -> None:
    assert parse_item(box_2d=[640, 410, 120, 80]).box_2d == (120.0, 80.0, 640.0, 410.0)


@pytest.mark.parametrize(
    ("box", "message"),
    [
        ([120, 80, 640], "box_2d must be an array of four numbers."),
        ("120, 80, 640, 410", "box_2d must be an array of four numbers."),
        ([120, "80", 640, 410], "box_2d must contain finite numbers."),
        ([120, 80, 1001, 410], "box_2d must stay within the 0-1000 range."),
        ([120, 80, 120, 410], "box_2d coordinates must describe a positive area."),
    ],
    ids=["three-numbers", "string", "string-entry", "beyond-the-scale", "no-height"],
)
def test_a_box_that_is_not_an_area_within_the_image_makes_the_item_bad(
    box: object, message: str
) -> None:
    assert rejected(model_output(ITEM_OUTPUT | {"box_2d": box})) == message


def test_a_bad_item_is_dropped_and_counted() -> None:
    output = parse_recognition_response(
        model_output(ITEM_OUTPUT | {"name": " "}, ITEM_OUTPUT, "not an item")
    )

    assert [item.name for item in output.items] == ["Canvas tote bag"]
    assert output.dropped_items == 2


def test_when_every_item_is_bad_the_first_error_is_raised() -> None:
    response = model_output(ITEM_OUTPUT | {"name": ""}, "not an item")

    assert rejected(response) == "name is required."


def test_no_items_is_a_normal_result() -> None:
    output = parse_recognition_response({"items": []})

    assert (output.items, output.safety_block, output.dropped_items) == ([], None, 0)


@pytest.mark.parametrize(
    ("block", "expected"),
    [
        (None, None),
        (
            {"reason": "sensitive_content", "message": "Use a photo of belongings."},
            SafetyBlock("sensitive_content", "Use a photo of belongings."),
        ),
        ({"reason": "low_confidence"}, SafetyBlock("low_confidence", None)),
        ({"reason": "low_confidence", "message": 5}, SafetyBlock("low_confidence", None)),
    ],
    ids=["null", "with-message", "without-message", "message-not-text"],
)
def test_the_safety_block_is_read_with_its_optional_message(
    block: object, expected: SafetyBlock | None
) -> None:
    output = parse_recognition_response(model_output(ITEM_OUTPUT, safety_block=block))

    assert output.safety_block == expected
    assert len(output.items) == 1


@pytest.mark.parametrize(
    ("response", "message"),
    [
        ([ITEM_OUTPUT], "Recognition response must be an object."),
        ({}, "Recognition response must contain an items array."),
        ({"items": ITEM_OUTPUT}, "Recognition response must contain an items array."),
        ({"items": [], "safetyBlock": "sensitive"}, "safetyBlock must be an object."),
        ({"items": [], "safetyBlock": {"reason": "nudity"}}, "safetyBlock reason is invalid."),
    ],
    ids=["list", "no-items", "items-object", "block-string", "unknown-reason"],
)
def test_a_response_of_the_wrong_shape_is_rejected(response: object, message: str) -> None:
    assert rejected(response) == message
