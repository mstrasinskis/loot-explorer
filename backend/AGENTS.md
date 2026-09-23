# AGENTS.md — backend

Rules for the FastAPI app in `backend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `backend/`.

```bash
uv sync                  # install dependencies into .venv
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
uv run pytest            # all tests, offline
uv run pytest tests/test_config.py -k cors   # one file or test
uv run ruff check        # lint
uv run ruff format       # format; add --check to verify only
```

## Stack

- Python 3.13, managed with uv. `uv.lock` is committed.
- FastAPI on Starlette, served by uvicorn
- pydantic-settings for configuration
- httpx for outbound HTTP
- **Tests:** pytest, with respx mocking httpx
- **Lint and format:** Ruff, configured in `pyproject.toml`

## Code map

- `app/main.py`: `create_app()`, the application factory, with CORS and the routes. uvicorn calls it through `--factory`. There is no module-level app, so imports have no side effects.
- `app/config.py`: `Settings`, read from the environment and `backend/.env`.
- `app/recognition/`: photo recognition, ported from the TypeScript code in `frontend/`.
  - `constants.py`: the enums and limits
  - `prompt.py` and `output_schema.py`: the prompt and the JSON schema that the model gets
  - `validation.py`: `parse_recognition_response()`, which checks and normalizes the model output
  - `js_compat.py`: JavaScript's whitespace, string lengths, numbers and `JSON.parse()`, which parity needs
  - `model_catalog.py`: the known models, and whether each accepts `temperature`. `RECOGNITION_MODEL` must be one of them.
- `tests/conftest.py`: the fixtures, including `make_settings` and `client`.
- `tests/golden.py`: `load_golden()`, which reads a golden fixture.
- `tests/fixtures/golden/`: the outputs of the old TypeScript recognition code, which the parity tests compare against. Its README describes the formats. Never edit these files by hand, except for the `backend` annotations that the README describes.

## Rules

- **Configuration:** read settings only through `Settings`. Never read `os.environ` directly.
- **Local only:** bind the server to `127.0.0.1`. The API has no access control yet, so anyone who reaches it can spend the OpenRouter credits.
- **Tests:**
  - Build the app with `create_app()` and settings from the `make_settings` fixture. Never construct `Settings` without `_env_file`, because that reads the real `backend/.env`.
  - Tests never reach the network. Mock every outbound request with respx, and use the dummy key from `conftest.py`.
- **Recognition parity:** the port keeps the TypeScript behavior, quirks included, and `tests/test_recognition_parity.py` pins it.
  - Never fix a quirk in passing. A deliberate change is its own commit, and it lists the golden cases it changes in the test, because the fixtures are never edited.
  - On model output, use the `js_compat.py` helpers instead of `str.strip()`, `len()`, `\s` or `json.loads()`.
- **From Stage 3a:** tests run against a real Postgres container, never SQLite.
- **From Stage 4:** search and the assistant use LangChain, with `ChatOpenRouter` as the chat model ([ADR-0005](../docs/adr/0005-langchain-without-langgraph.md)).
  - Never import `langgraph`. LangChain's agents run on it internally, and that is fine. Graphs, interrupts and checkpointers are out of scope.
  - Recognition stays a direct `httpx` call.
  - LangSmith tracing stays off.
- **Naming:** snake_case for modules, functions and variables, PascalCase for classes, SCREAMING_SNAKE_CASE for module-level constants.
