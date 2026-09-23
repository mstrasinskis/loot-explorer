"""JavaScript behavior that the golden cases do not pin down on their own."""

import math

import pytest

from app.recognition.js_compat import (
    JsonParseError,
    collapse_js_whitespace,
    js_number,
    js_trim,
    parse_json,
    utf16_length,
)

BOM = chr(0xFEFF)
NEXT_LINE = chr(0x85)
MONGOLIAN_VOWEL_SEPARATOR = chr(0x180E)
FILE_SEPARATOR = chr(0x1C)
IDEOGRAPHIC_SPACE = chr(0x3000)
EMOJI = chr(0x1F45F)


def test_trim_strips_what_javascript_strips() -> None:
    assert js_trim(f"{BOM} \t\n name {IDEOGRAPHIC_SPACE}") == "name"


@pytest.mark.parametrize("char", [NEXT_LINE, MONGOLIAN_VOWEL_SEPARATOR, FILE_SEPARATOR])
def test_trim_keeps_characters_that_are_not_javascript_whitespace(char: str) -> None:
    assert js_trim(f"{char}name{char}") == f"{char}name{char}"


def test_collapse_turns_each_whitespace_run_into_one_space() -> None:
    text = f"a \t\n b{BOM}{BOM}c{NEXT_LINE}d"

    assert collapse_js_whitespace(text) == f"a b c{NEXT_LINE}d"


def test_utf16_length_counts_astral_characters_twice() -> None:
    assert utf16_length(f"shoe {EMOJI}") == 7


@pytest.mark.parametrize("value", [True, False, None, "1", [1]])
def test_js_number_rejects_what_javascript_does_not_treat_as_a_number(value: object) -> None:
    assert js_number(value) is None


def test_js_number_gives_doubles() -> None:
    assert js_number(3) == 3.0
    assert isinstance(js_number(3), float)
    assert js_number(10**400) == math.inf
    assert js_number(-(10**400)) == -math.inf


@pytest.mark.parametrize("text", ["NaN", "Infinity", "-Infinity", '{"weight": NaN}'])
def test_parse_json_rejects_the_constants_javascript_rejects(text: str) -> None:
    with pytest.raises(JsonParseError):
        parse_json(text)


def test_parse_json_treats_deep_nesting_as_a_parse_failure() -> None:
    with pytest.raises(JsonParseError):
        parse_json("[" * 100_000 + "]" * 100_000)


def test_parse_json_reads_integers_beyond_the_double_range_as_infinity() -> None:
    assert parse_json("9" * 5000) == math.inf
    assert parse_json("-" + "9" * 5000) == -math.inf


def test_parse_json_keeps_ordinary_integers_exact() -> None:
    assert parse_json('{"tokens": 1234}') == {"tokens": 1234}
