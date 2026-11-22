"""An item's handle: the ID that the models read and write for an item, in place of its UUID
(docs/adr/0019-item-handles.md).

An item's number is small and never reused within its account (`Item.number`), and the handle
is the number followed by a check letter, such as `23K`. A model that copies a handle wrongly,
one digit changed or two adjacent digits swapped, writes a handle whose letter no longer fits,
which `parse_handle()` refuses, where a UUID with a wrong digit still parsed and only the
grounding check could catch it.
"""

import re

# Nineteen letters, a prime count, so that a change of one digit, or a swap of two adjacent
# digits, always changes the letter. No vowels, so that no handle reads as a word, and no L,
# which looks like a 1.
CHECK_LETTERS = "BCDFGHJKMNPQRSTVWXZ"
# A number of up to nine digits, without leading zeros, and its letter
_HANDLE = re.compile(r"([1-9][0-9]{0,8})([A-Z])", re.IGNORECASE)


def handle(number: int) -> str:
    """The handle of an item's number: the digits and their check letter, such as `23K`."""
    digits = str(number)
    return digits + _check_letter(digits)


def parse_handle(text: str) -> int | None:
    """The number of a handle, or None when the text is no handle, or when its letter does not
    fit its digits. The letter's case does not matter."""
    match = _HANDLE.fullmatch(text.strip())
    if match is None:
        return None
    digits, letter = match.groups()
    if letter.upper() != _check_letter(digits):
        return None
    return int(digits)


def numbers_in(text: str) -> set[int]:
    """The numbers of the handles that a text holds as words of their own, each with its capital
    letter fitting its digits, such as the 23K of `Rain jacket (23K)`."""
    return {
        number
        for match in _HANDLE_WORD.finditer(text)
        if (number := parse_handle(match.group())) is not None
    }


_HANDLE_WORD = re.compile(r"\b[1-9][0-9]{0,8}[A-Z]\b")


def _check_letter(digits: str) -> str:
    # Each digit weighs its position from the right, from 1, so that a swap of two adjacent
    # digits changes the sum by their difference, which is never a multiple of 19.
    total = sum(weight * int(digit) for weight, digit in enumerate(reversed(digits), 1))
    return CHECK_LETTERS[total % len(CHECK_LETTERS)]
