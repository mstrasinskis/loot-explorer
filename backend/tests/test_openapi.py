from app.openapi_export import OPENAPI_FILE, render_openapi


def test_committed_openapi_matches_the_app() -> None:
    assert OPENAPI_FILE.read_text(encoding="utf-8") == render_openapi(), (
        "openapi.json is stale. Run `uv run python -m app.openapi_export` and commit the file."
    )
