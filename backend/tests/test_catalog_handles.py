"""An item's handle: the number with its check letter, which a copying error breaks."""

import uuid

import pytest

from app.catalog.handles import CHECK_LETTERS, handle, numbers_in, parse_handle


def test_a_handle_is_the_number_and_its_letter() -> None:
    assert [handle(number) for number in (1, 2, 7, 23, 42, 100, 1234)] == [
        "1C",
        "2D",
        "7K",
        "23K",
        "42P",
        "100F",
        "1234C",
    ]
    assert len(CHECK_LETTERS) == 19
    assert len(set(CHECK_LETTERS)) == 19
    assert not set("AEIOUL") & set(CHECK_LETTERS)


def test_a_handle_parses_back_whatever_the_case_or_the_spaces() -> None:
    for number in (1, 9, 10, 23, 999, 123456789):
        assert parse_handle(handle(number)) == number
    assert parse_handle("23k") == 23
    assert parse_handle(" 23K\n") == 23


@pytest.mark.parametrize(
    "text",
    [
        "",
        "23",
        "K",
        "K23",
        "023K",
        "0C",
        "23KK",
        "23 K",
        "23K.",
        "the duffel",
        str(uuid.UUID(int=23)),
        # Ten digits, beyond a handle
        "1000000000B",
    ],
)
def test_a_text_that_is_no_handle_does_not_parse(text: str) -> None:
    assert parse_handle(text) is None


def test_a_changed_digit_or_a_swap_of_two_adjacent_digits_breaks_the_handle() -> None:
    """Every single-digit error and every adjacent transposition of a number up to 3,000
    gives a text that does not parse, because the letter no longer fits."""
    for number in range(1, 3001):
        digits = str(number)
        letter = handle(number)[-1]
        for position, digit in enumerate(digits):
            for other in "0123456789":
                if other != digit:
                    changed = digits[:position] + other + digits[position + 1 :]
                    assert parse_handle(changed + letter) is None, changed
        for position in range(len(digits) - 1):
            if digits[position] != digits[position + 1]:
                swapped = (
                    digits[:position]
                    + digits[position + 1]
                    + digits[position]
                    + digits[position + 2 :]
                )
                assert parse_handle(swapped + letter) is None, swapped


def test_a_wrong_letter_breaks_the_handle() -> None:
    for letter in CHECK_LETTERS:
        if letter != "K":
            assert parse_handle(f"23{letter}") is None


def test_a_text_gives_the_numbers_of_the_handles_it_holds_as_words() -> None:
    text = (
        "The person asked about their Rain jacket (23K) and Kettle (7K), then 23K again. "
        "Not 7k, 23B, K23, 123K4 or a 3D printer."
    )
    assert numbers_in(text) == {23, 7}
    assert numbers_in("") == set()
