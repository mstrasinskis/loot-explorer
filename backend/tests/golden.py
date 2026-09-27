"""Access to the golden fixtures: the outputs of the TypeScript implementation, and the
backend's own snapshots."""

import json
from pathlib import Path
from typing import Any

GOLDEN_DIR = Path(__file__).parent / "fixtures" / "golden"


def load_golden(name: str) -> Any:
    return json.loads((GOLDEN_DIR / name).read_text(encoding="utf-8"))


def save_golden(name: str, value: Any) -> None:
    """Rewrite a JSON snapshot, for `pytest --update-golden`: pure ASCII, two-space indent and a
    trailing newline."""
    (GOLDEN_DIR / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
