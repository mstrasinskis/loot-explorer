"""Write the API contract to backend/openapi.json.

Run `uv run python -m app.openapi_export` after changing the API, and commit the file. The
frontend generates its API types from it, and a test fails while it is stale.
"""

import json

from app.config import BACKEND_DIR, Settings
from app.main import create_app

OPENAPI_FILE = BACKEND_DIR / "openapi.json"


def render_openapi() -> str:
    # The contract does not depend on settings, so the export never reads backend/.env.
    app = create_app(Settings(_env_file=None))
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    OPENAPI_FILE.write_text(render_openapi(), encoding="utf-8")
    print(f"Wrote {OPENAPI_FILE}")
