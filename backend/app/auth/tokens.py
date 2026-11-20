"""The secrets of the sign-ins, in the format of the former account tokens: making them, hashing
them, and keeping them out of the logs (ADR-0034)."""

import hashlib
import logging
import re
import secrets

# The prefix lets log filters and secret scanners find a secret in any text.
_TOKEN = re.compile(r"loot_[0-9a-f]{32}")
REDACTED_TOKEN = "loot_<redacted>"


def new_token() -> str:
    """`loot_` and 128 random bits in hex."""
    return "loot_" + secrets.token_hex(16)


def is_well_formed(value: str) -> bool:
    return _TOKEN.fullmatch(value) is not None


def hash_token(token: str) -> bytes:
    # A fast hash is enough, because the secret is random, unlike a password.
    return hashlib.sha256(token.encode()).digest()


def redact_tokens(text: str) -> str:
    return _TOKEN.sub(REDACTED_TOKEN, text)


class RedactTokens(logging.Filter):
    """Replaces the sign-ins' secrets in log records.

    The first defense is that secrets never reach a URL or a log message. This filter is the
    second.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            # Argument by argument, because some formatters read the arguments, such as
            # uvicorn's access log.
            record.args = tuple(
                redact_tokens(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        message = record.getMessage()
        if _TOKEN.search(message):
            # The format string, or an argument that is not a string, holds a secret.
            record.msg, record.args = redact_tokens(message), ()
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_tokens(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_tokens(record.stack_info)
        return True


# One instance, so that adding it to a handler again changes nothing.
REDACT_TOKENS = RedactTokens()
