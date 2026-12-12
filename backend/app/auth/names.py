"""An account's name: its bounds, and the name as the instance compares it (ADR-0034)."""

import unicodedata

MIN_NAME_LENGTH = 3
MAX_NAME_LENGTH = 40


def name_key(name: str) -> str:
    """The name as the instance compares it, whatever its case: `Ana` and `ana` are one name."""
    return unicodedata.normalize("NFKC", name).casefold()
