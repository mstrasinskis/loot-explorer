"""The ported normalizers against the outputs of the TypeScript ones."""

import copy
from collections.abc import Callable
from typing import Any

import pytest

from app.catalog import normalization
from tests.golden import load_golden

GOLDEN = load_golden("normalization_cases.json")
CASES = GOLDEN["cases"]

FUNCTIONS: dict[str, Callable[..., object]] = {
    "normalizeItemCategory": normalization.normalize_item_category,
    "normalizeItemOrientation": normalization.normalize_item_orientation,
    "normalizePurchaseDateInput": normalization.normalize_purchase_date_input,
    "normalizeItemIsPresent": normalization.normalize_item_is_present,
    "normalizeItemPurchasePrice": normalization.normalize_item_purchase_price,
    "normalizeAnnualUpkeep": normalization.normalize_annual_upkeep,
    "normalizeAnnualUsageFrequency": normalization.normalize_annual_usage_frequency,
    "normalizeUsageFrequencyInput": normalization.normalize_usage_frequency_input,
    "normalizeStoredIn": normalization.normalize_stored_in,
    "normalizeIsContainer": normalization.normalize_is_container,
    "normalizeItemVolumeEstimate": normalization.normalize_item_volume_estimate,
    "createDetectedSnapshot": normalization.create_detected_snapshot,
    "normalizeItem": lambda item: normalization.normalize_item(item, GOLDEN["now"]),
}


def json_types(value: object) -> object:
    """The value with each leaf replaced by its JSON type.

    Python's True == 1, so comparing values alone would miss a boolean returned for a number.
    """
    if isinstance(value, dict):
        return {key: json_types(entry) for key, entry in value.items()}
    if isinstance(value, list):
        return [json_types(entry) for entry in value]
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if value is None:
        return "null"
    raise TypeError(f"{value!r} is not a JSON value.")


def first_item_input() -> dict[str, Any]:
    case = next(case for case in CASES if case["function"] == "normalizeItem")
    return copy.deepcopy(case["args"][0])


@pytest.mark.parametrize(
    "case", CASES, ids=[f"{case['function']}: {case['name']}" for case in CASES]
)
def test_normalization_matches_typescript(case: dict[str, Any]) -> None:
    args = copy.deepcopy(case["args"])

    result = FUNCTIONS[case["function"]](*args)

    assert result == case["expected"]
    assert json_types(result) == json_types(case["expected"])
    assert args == case["args"], "The function changed its input."


def test_every_function_has_cases() -> None:
    assert {case["function"] for case in CASES} == FUNCTIONS.keys()


def test_detected_and_its_tags_are_copies() -> None:
    item = first_item_input()

    normalized = normalization.normalize_item(item, GOLDEN["now"])
    snapshot = normalization.create_detected_snapshot(item)

    assert normalized["detected"] is not item["detected"]
    assert normalized["detected"]["tags"] is not item["detected"]["tags"]
    assert snapshot["tags"] is not item["tags"]


def test_defaults_are_new_objects_each_time() -> None:
    estimate = normalization.normalize_item_volume_estimate(None)
    estimate["dimensionsCm"]["width"] = 40
    usage = normalization.normalize_usage_frequency_input(None)
    usage["mode"] = "stable"

    assert normalization.normalize_item_volume_estimate(None)["dimensionsCm"]["width"] == 0
    assert normalization.normalize_usage_frequency_input(None) == {"mode": "never"}
