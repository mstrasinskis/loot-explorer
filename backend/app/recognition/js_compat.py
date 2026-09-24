"""JavaScript behavior that the ported TypeScript code keeps for parity.

The TypeScript implementation relied on JavaScript's whitespace, its UTF-16 string lengths, its
double-precision numbers, Math.round() and JSON.parse(). Python differs in each, so the port
uses these helpers instead of the Python built-ins.
"""

import json
import math
import re

# ECMAScript WhiteSpace and LineTerminator, which String.prototype.trim() strips and /\s/
# matches. Python's str.strip() and \s also match U+001C-U+001F and U+0085, and miss U+FEFF.
JS_WHITESPACE = "".join(
    map(
        chr,
        [
            *(0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680),
            *range(0x2000, 0x200B),
            *(0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF),
        ],
    )
)
_JS_WHITESPACE_RUN = re.compile(f"[{re.escape(JS_WHITESPACE)}]+")

# JavaScript reads every JSON number as a double. Python keeps integers exact and refuses to
# convert ones longer than 4300 digits, so digit strings longer than any finite double's
# integer part go through float(), which gives the same double or Infinity. Shorter integers
# stay int, such as token counts, and js_number() gives their double where it matters.
_MAX_EXACT_INTEGER_DIGITS = 308


class JsonParseError(ValueError):
    """The text is not JSON that JSON.parse() would accept."""


def js_trim(text: str) -> str:
    """String.prototype.trim()."""
    return text.strip(JS_WHITESPACE)


def collapse_js_whitespace(text: str) -> str:
    """text.replace(/\\s+/g, ' ')."""
    return _JS_WHITESPACE_RUN.sub(" ", text)


def utf16_length(text: str) -> int:
    """The length JavaScript reports. Code points above U+FFFF count as two."""
    return len(text) + sum(1 for char in text if ord(char) > 0xFFFF)


def js_number(value: object) -> float | None:
    """The double JavaScript holds for a JSON number, or None for any other value.

    Booleans are not numbers in JavaScript. An integer beyond the double range becomes
    Infinity there, while math.isfinite() raises OverflowError on it.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def js_round(value: float) -> float:
    """Math.round(). It rounds halves toward +Infinity, and Python's round() rounds them to even."""
    if not math.isfinite(value):
        return value
    rounded = float(math.floor(value))
    return rounded + 1 if value - rounded >= 0.5 else rounded


def _parse_int(literal: str) -> int | float:
    if len(literal.lstrip("-")) > _MAX_EXACT_INTEGER_DIGITS:
        return float(literal)
    return int(literal)


def _reject_constant(name: str) -> float:
    raise JsonParseError(f"{name} is not valid JSON.")


def parse_json(text: str) -> object:
    """JSON.parse().

    Python's json module also accepts NaN, Infinity and -Infinity, which JSON.parse() rejects.
    It raises RecursionError on nesting deeper than the recursion limit, which counts as a
    parse failure here.
    """
    try:
        return json.loads(text, parse_int=_parse_int, parse_constant=_reject_constant)
    except JsonParseError:
        raise
    except (ValueError, RecursionError) as error:
        raise JsonParseError(str(error)) from error
