"""The log's level and the form of its fields, LOG_LEVEL and LOG_FORMAT (docs/settings.md).

A log line names its event and gives its fields as a JSON object, such as
`request {"method": "GET", "status": 200}`. With LOG_FORMAT=plain, `PlainFields` writes the
fields as `key=value` pairs instead, `request method=GET status=200`, which read without a JSON
parser. Only the standard library, because the background blur's worker imports it too.
"""

import json
import logging
import re
from typing import Literal

LogLevel = Literal["debug", "info", "warning", "error"]
LogFormat = Literal["json", "plain"]

# A value written as it is: no space, quote, equals sign or backslash
_BARE = re.compile(r'[^\s"=\\]+')


def plain_fields(text: str) -> str:
    """`text` with a JSON object written as `key=value` pairs, or `text` itself when it is no
    JSON object. A string with a space, a quote, an equals sign or a backslash is quoted as a
    JSON string, and any other value is written as compact JSON, quoted only with a space."""
    if not text.startswith("{"):
        return text
    try:
        fields = json.loads(text)
    except ValueError:
        return text
    if not isinstance(fields, dict):
        return text
    return " ".join(f"{key}={_plain_value(value)}" for key, value in fields.items())


def _plain_value(value: object) -> str:
    if isinstance(value, str):
        return value if _BARE.fullmatch(value) else json.dumps(value)
    text = json.dumps(value, separators=(",", ":"))
    return json.dumps(text) if any(character.isspace() for character in text) else text


class PlainFields(logging.Filter):
    """Writes the fields of a record's arguments as `key=value` pairs, on a handler of LOG_FORMAT
    plain."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                plain_fields(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


PLAIN_FIELDS = PlainFields()


def set_format(handler: logging.Handler, log_format: LogFormat) -> None:
    """Give `handler` the fields of `log_format`, before its other filters, so that the
    redaction of the secrets reads the line as it is written."""
    handler.removeFilter(PLAIN_FIELDS)
    if log_format == "plain":
        handler.filters.insert(0, PLAIN_FIELDS)
