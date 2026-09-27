"""parse_recognition_response(): what it repairs, what makes an item bad, and the responses it
rejects. tests/test_recognize.py covers the clipping and the dropping through the API."""

import math
from typing import Any

import pytest

from app.recognition.constants import MAX_TAGS
from app.recognition.schemas import DetectedItem
from app.recognition.validation import (
    InvalidModelOutputError,
    SafetyBlock,
    parse_recognition_response,
)
from tests.helpers import ITEM_OUTPUT, model_output

VOLUME = ITEM_OUTPUT["volume_estimate"]
DIMENSIONS = VOLUME["dimensions_cm"]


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
        "description": "A beige canvas tote bag.",
        "category": "bags",
        "size": "M",
        "tags": ["tote", "shopping"],
        "color": "beige",
        "material": "canvas",
        "weight": 0.3,
        "purchasePrice": 25.0,
        "volumeEstimate": {
            "dimensionsCm": {"width": 40.0, "height": 42.0, "depth": 10.0},
            "compressibility": "high",
            "confidence": 0.7,
        },
    }


def test_text_is_trimmed_and_its_whitespace_collapsed() -> None:
    item = parse_item(name=" Canvas\n\ttote   bag ", description="　Beige.　")

    assert (item.name, item.description) == ("Canvas tote bag", "Beige.")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"name": " \n "}, "name is required."),
        ({"name": 5}, "name must be a string."),
        ({"description": None}, "description must be a string."),
        ({"tags": "tote"}, "tags must be an array."),
        ({"tags": ["tote", 5]}, "tag must be a string."),
    ],
    ids=["blank-name", "name-number", "description-null", "tags-string", "tag-number"],
)
def test_a_missing_text_makes_the_item_bad(changes: dict[str, Any], message: str) -> None:
    assert rejected(model_output(ITEM_OUTPUT | changes)) == message


def test_tags_are_lowercased_deduplicated_and_capped() -> None:
    tags = ["Tote", " tote ", "", "Shopping", *(f"tag {number}" for number in range(MAX_TAGS))]

    item = parse_item(tags=tags)

    assert item.tags[:2] == ["tote", "shopping"]
    assert len(item.tags) == MAX_TAGS


def test_unknown_enum_values_become_the_defaults() -> None:
    item = parse_item(
        category="vehicles",
        size="huge",
        color="chartreuse",
        material=5,
        volume_estimate=VOLUME | {"compressibility": "soft"},
    )

    assert (item.category, item.size, item.color, item.material) == (
        "other",
        "M",
        "multicolor",
        "mixed",
    )
    assert item.volume_estimate.compressibility == "none"


def test_negative_numbers_become_zero_and_the_confidence_stays_within_one() -> None:
    item = parse_item(
        weight=-1,
        purchasePrice=-5.5,
        volume_estimate=VOLUME | {"dimensions_cm": DIMENSIONS | {"height": -3}, "confidence": 1.5},
    )

    assert (item.weight, item.purchase_price) == (0.0, 0.0)
    assert item.volume_estimate.dimensions_cm.height == 0.0
    assert item.volume_estimate.confidence == 1.0
    assert parse_item(volume_estimate=VOLUME | {"confidence": -0.2}).volume_estimate.confidence == 0


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"weight": "heavy"}, "weight must be a finite number."),
        ({"weight": True}, "weight must be a finite number."),
        ({"weight": math.nan}, "weight must be a finite number."),
        ({"purchasePrice": math.inf}, "purchasePrice must be a finite number."),
        (
            {"volume_estimate": VOLUME | {"confidence": None}},
            "volume_estimate.confidence must be a finite number.",
        ),
        (
            {"volume_estimate": VOLUME | {"dimensions_cm": DIMENSIONS | {"width": "wide"}}},
            "volume_estimate.dimensions_cm contains invalid values.",
        ),
        (
            {"volume_estimate": VOLUME | {"dimensions_cm": None}},
            "volume_estimate.dimensions_cm must be an object.",
        ),
        ({"volume_estimate": []}, "volume_estimate must be an object."),
    ],
    ids=[
        "string",
        "bool",
        "nan",
        "infinity",
        "confidence-null",
        "dimension-string",
        "dimensions-null",
        "volume-list",
    ],
)
def test_a_number_that_is_not_finite_makes_the_item_bad(
    changes: dict[str, Any], message: str
) -> None:
    assert rejected(model_output(ITEM_OUTPUT | changes)) == message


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
