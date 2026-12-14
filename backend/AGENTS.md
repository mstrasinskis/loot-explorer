# AGENTS.md — backend

Rules for the FastAPI app in `backend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `backend/`.

```bash
uv sync                  # install dependencies into .venv
uv run alembic upgrade head           # create the database in data/, or apply the new migrations
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --reload
uv run pytest            # all tests, offline
uv run pytest tests/test_config.py -k base_url   # one file or test
uv run ruff check        # lint
uv run ruff format       # format; add --check to verify only
uv run ty check          # type check app/, evals/, migrations/ and tests/
uv run python -m app.openapi_export   # rewrite openapi.json after an API change
uv run python -m app.seed             # a new account with the seed catalog, embedded, under the name it asks for, with a recovery code
uv run python -m app.search.backfill  # embed the items and functions without a current vector, of one account by its name or of every account; spends credits
uv run python -m app.auth.accounts    # list the accounts' names with the days they were made
uv run python -m app.auth.delete_account NAME   # delete an account with everything it holds, once its name is typed again
uv run python -m app.auth.recovery_code NAME    # print a one-time code that brings an account's person back in, for an hour
uv run python -m app.backup           # a copy of the data directory into its backup/, or the directory named, while the server runs
uv run python -m app.knowledge.ingest # make the knowledge base match knowledge/, the help in knowledge/help/ included; spends credits
uv run python -m app.background_blur.prepare   # the background blur's model files into models/, from IS-Net's weights, which it downloads
uv run alembic revision --autogenerate -m "Add the items table"   # after a model change
uv run python -m app.start            # the image's start: the migrations, the ingestion, the backfill, then the server on PORT of every interface; spends credits
```

## Stack

- Python 3.13, managed with uv. `uv.lock` is committed.
- FastAPI on Starlette, served by uvicorn; pydantic-settings for configuration; httpx for outbound HTTP; Pillow for decoding photos and making thumbnails.
- `webauthn` for the passkeys, verified in the process with no external service ([ADR-0043](../docs/adr/0043-accounts-with-passkeys-alone.md)), and `idna` for the host of `BASE_URL`. `cryptography`, which `webauthn` brings, is a development dependency of its own for the tests' authenticator, `evals/authenticator.py`.
- numpy for the vector searches: SQLite has no vector search, so the searches compare the stored vectors in the process.
- onnxruntime for the background blur's model, IS-Net, on the CPU in a worker process ([ADR-0044](../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). The `onnx` package, in the dependency group `models`, only writes the model's files, in development and in the image's build stage, and the image leaves it out.
- **Database:** SQLite with FTS5, through SQLAlchemy 2 async with aiosqlite, and Alembic for the migrations ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). Development and the tests run nothing in Docker.
- **LangChain** for the agents: `langchain-core`, `langchain-openrouter` and `langchain`, which brings `langgraph` as the agents' runtime.
  - The `openrouter` SDK under `langchain-openrouter` pins pydantic below 2.13, so pydantic stays on 2.12 until the SDK allows a newer one.
- **LangSmith** through `langsmith`, which the app declares because it imports it ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Its client sends from a thread of its own.
- **Tests:** pytest, with respx mocking httpx, over a database file of each test's own. anyio's plugin runs the async tests.
- **Lint and format:** Ruff, configured in `pyproject.toml`.
- **Type checking:** ty, Astral's, at its default rules, configured in `pyproject.toml`, where a warning fails it too. An ignore names ty's rule, `# ty: ignore[rule]`, and says why, only where a library's types are wrong, a test double stands in for a real class, or ty cannot follow the code; ty does not honour a `# type: ignore` that names mypy's codes.

## Code map

- `migrations/`: the Alembic migrations, the first of which creates the schema with the FTS5 table. `env.py` runs them in batch mode, in one transaction, with the foreign keys off and checked before the commit, and keeps the FTS5 tables out of the comparison with the models. `alembic.ini` runs Ruff on each new migration. `8e2b6d4f1a93`, which stores the content in the clear, refuses a database with an account, both ways: such catalogs move through an export and an import.
- `seed/`: the seed catalog, synthetic items with a few photos and the notes about the person. Its README holds the format, the rules and the answer key of decluttering. Never change an item's ID or the items' order: the smoke checks and the tests refer to the IDs and to the numbers that the order gives.
- `models/`: the background blur's model files, which `app.background_blur.prepare` writes and git ignores. Without them the blur's routes answer 503 `not_configured`, and the tests make files of their own.
- `knowledge/`: the library of advice on belongings, and in `help/` the help with the app, each document with a `title` and `tags` in its front matter. A change to the advice needs the author's review, because wrong care advice can damage belongings. The help follows the rule of the [root AGENTS.md](../AGENTS.md#working-rules).

Each part of `app/`, the evals and the tests have an `AGENTS.md` beside them with their code map:

- [app/AGENTS.md](app/AGENTS.md): the modules at the top of `app/`, the application factory, the image's start, the settings, the database and its models, the errors, the request limit, and the packages `profile/` and `usage/`
- [app/auth/AGENTS.md](app/auth/AGENTS.md): who a request is, the accounts, the passkeys, the sign-ins, the one-time codes and the dependencies that guard every route
- [app/catalog/AGENTS.md](app/catalog/AGENTS.md): the items, their content, notes, functions and photos, with the rules of the item's fields
- [app/recognition/AGENTS.md](app/recognition/AGENTS.md): the recognition of a photo, with the rule of its output
- [app/functions/AGENTS.md](app/functions/AGENTS.md): the functions of the items and their refresh
- [app/search/AGENTS.md](app/search/AGENTS.md): the items' vectors, the catalog search, the duplicates and the pairs that may replace each other
- [app/knowledge/AGENTS.md](app/knowledge/AGENTS.md): the knowledge base, its chunks, its store and its search
- [app/assistant/AGENTS.md](app/assistant/AGENTS.md): the assistant, its tools, its prompt, its conversation and its route
- [app/decluttering/AGENTS.md](app/decluttering/AGENTS.md): the search for the things that could replace each other
- [app/before_you_buy/AGENTS.md](app/before_you_buy/AGENTS.md): Before you buy, its recognition and its sessions
- [app/archive/AGENTS.md](app/archive/AGENTS.md): the export and the import of a catalog
- [app/transcription/AGENTS.md](app/transcription/AGENTS.md): the dictation of the chats
- [app/background_blur/AGENTS.md](app/background_blur/AGENTS.md): the background blur of a photo, its model's files and the worker that runs it
- [app/llm/AGENTS.md](app/llm/AGENTS.md): what the OpenRouter calls share, the chat models and their modes, the tunings, the embeddings and the tracing
- [evals/AGENTS.md](evals/AGENTS.md): the evals and the smoke checks
- [tests/AGENTS.md](tests/AGENTS.md): the tests' fixtures and helpers, and the rules of writing a test

## Rules

- **Configuration:** read settings only through `Settings`. Never read `os.environ` directly.
  - `npm run test:built` in `../frontend/` runs this backend on port 8011 over a temporary data directory, and `Settings` still reads `backend/.env` there, where an empty value unsets nothing. A new setting that a developer's `.env` could hold and that would change that run gets a value of its own in `frontend/playwright.built.config.ts`.
- **Local only:** bind the server to `127.0.0.1` in development. `app.start` listens on every interface, as a container needs, so run it on the host only on a trusted network. Anyone who reaches the API can create the first catalog of an instance that has none, or another with `SIGNUP_PASSWORD`, and once signed in spend the OpenRouter credits. Nothing plans the other limits of a public service.
- **Dependencies:** what the app puts on `app.state` reaches a route through a `get_*()` dependency with a `*Dep` annotation, declared next to its type, such as `SessionDep`, `SettingsDep` or `PhotoStoreDep`. A route takes what it needs as parameters and never reads `request.app.state` itself, so that its signature says what it needs and a test can override it.
- **Authentication:** every route but the seven public ones, the creation's options and the creation, the health check, the two of a sign-in with a passkey and the two of a sign-in with a one-time code, depends on `current_account` or `current_credential`, through a `CurrentAccount` or `CurrentCredential` parameter or in `dependencies`. Both take only a sign-in that has not expired, from the `Authorization: Bearer` header when the request has one, else from the `loot_sign_in` cookie ([ADR-0040](../docs/adr/0040-the-sign-in-in-a-cookie.md)).
  - A route that opens a sign-in sets the cookie with `set_sign_in_cookie()`, and one that ends a sign-in expires it with `end_sign_in_cookie()`, both of `app/auth/cookie.py`, because a browser replaces a cookie only under the same name and path. No body holds a sign-in's secret.
  - A route that changes what outlives a sign-in, the passkeys, a code for a new device or the account itself, takes a passkey's confirmation through `ConfirmedRequest` and calls the router's `confirm()` before anything else ([ADR-0043](../docs/adr/0043-accounts-with-passkeys-alone.md)).
  - List `require_client_header` first in the route's `dependencies`, so the client header is checked before the sign-in. Only the health check and the three GETs that the browser loads by their URL go without it, the thumbnail, the photo and the export, which `tests/test_accounts.py` lists in `LOADED_BY_URL`.
  - No GET changes state: another site's link opens a GET with the cookie.
  - `tests/test_accounts.py` fails for any route that answers without a valid sign-in, except those in its `PUBLIC_ROUTES`, and for any route outside the contract.
- **Tunings by model:** a chat model's prompt and reasoning effort live in a tuning, in the mapping of their use, `ASSISTANT_TUNINGS`, `BEFORE_YOU_BUY_TUNINGS`, `JUDGE_TUNINGS`, `EXTRACTION_TUNINGS` or `SUMMARY_TUNINGS`, under the model's exact OpenRouter ID ([ADR-0037](../docs/adr/0037-tunings-by-model.md)). The code reads them through `tuned_for()`, never a prompt's constant. The assistant and the Before you buy sessions run on `CHAT_MODEL` or `THOROUGH_CHAT_MODEL`, by the account's mode ([ADR-0038](../docs/adr/0038-quick-and-thorough-chats.md)), so a change to their prompts is measured on both.
  - Work on a prompt for one model changes that model's tuning alone. A model without a tuning gets one in a prompt constant of its own, which starts as the default model's text, and the default model's stays as it is.
  - A model without a tuning runs on the default model's prompt at its own default reasoning effort: `tuned_for()` gives it no effort, and a request built with `reasoning_field()` or `build_chat_model()` then sends none. An effort is measured on one model, and another may refuse it.
  - A change to a judge's tuning raises its version, and a change to the judge's schema or to `render_item()` raises every tuning's, so that the stored verdicts are judged again. Each is its own commit, with a run of the replaceable eval's judged stage on the tuning's model, which the author starts.
- **API contract:** after changing a route or an API model, run `uv run python -m app.openapi_export` and commit `openapi.json` with the change. `tests/test_openapi.py` fails while the file is stale. Then run `npm run api:types` in `../frontend/`, and commit the regenerated types in the same change.
- **Request bodies:** a JSON body's model extends `StrictApiModel`, and so does every model nested in it, because strictness does not reach nested models. Text that the app stores uses `StorableText`, which refuses NUL characters, which no stored text needs, and unpaired surrogates, which UTF-8, the encoding of SQLite's text, cannot hold.
- **Errors:** raise `ApiError` with a code from `ErrorCode` in `app/errors.py`, so the response has the `{error: {code, message, details}, usage}` shape. A new code needs its status in `ERROR_STATUS`. A route lists every code it returns in `error_responses()`. A streaming route lists there the codes of its error statuses, and its docstring names the codes of its `error` event.
  - A failed validation returns 400 `invalid_request`, never FastAPI's 422, with a `FieldError` per problem whose `code` is the failed rule's. A validator of our own therefore raises `PydanticCustomError` with a code of its own, never `ValueError`, whose problems would all share `value_error`.
  - `message` is for developers and must hold no secret: redact anything that comes from upstream.
- **Logging:** add fields to the request's log line through `request.state.log_fields`. Never log the API key, the sign-up password, the LangSmith key, the `Authorization` or `Cookie` header, an account's ID, a one-time code, a sign-in's secret, image or audio bytes or base64 data, or the model's output, a transcription included. Log the output's length instead. The secrets' filter is the second line of defense, not a reason to log a sign-in's secret, and it cannot find a one-time code or a key.
  - A photo's path holds the account ID, and the server logs the message of an unhandled exception. Photo operations therefore go through the store in `app/catalog/photos.py`, which raises a file's error again without the path.
- **Database:**
  - SQLite locks the database, never a row. A transaction that reads what it will then write calls `lock_database()` before the read, in place of `SELECT ... FOR UPDATE`, and every other write waits for its commit, up to `BUSY_TIMEOUT_SECONDS`. A transaction that only writes needs no call: its first write takes the lock. Slow work, such as decoding an image or writing a file, comes before the lock.
  - A time is stored in UTC through `UtcDateTime`, never `DateTime`, and a time without its zone is refused. SQLite sorts NULL first in ascending order, so an `ORDER BY` on a nullable column whose order matters says where they go.
  - A model change needs a migration in the same commit. `tests/test_db.py` runs `alembic check`, which fails while a model has no migration. Review what `--autogenerate` writes: SQLite rebuilds a table to change it, and the environment turns the foreign keys off for the run and checks them before its commit, or the rebuild would cascade to the rows that refer to the table.
  - A foreign key needs an index that starts with its columns, or a primary key that does. Without one, SQLite reads the whole table for each deleted row that it refers to, under the write lock. `tests/test_db.py` fails on a foreign key without one.
  - The models do not describe `knowledge_chunks_fts`, the FTS5 table, which a migration creates in SQL and `KnowledgeStore` writes beside `knowledge_chunks`.
  - Async sessions cannot lazy-load. Load what a query needs explicitly.
  - No transaction stays open during a model call or any other call out, because it would hold the database's one write lock, or a pooled connection, for the whole call ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). A query before such a call needs a commit after it. The `api` fixture fails a test whose request breaks this.
- **LangChain:** search and the assistant use it, with `ChatOpenRouter` as the chat model ([ADR-0005](../docs/adr/0005-langchain-for-search-and-the-assistant.md)).
  - `langgraph` is part of LangChain, and a feature that needs a graph, an interrupt, a checkpointer or a store may import it. Today only `app/assistant/tools.py` does, for `get_stream_writer()`.
  - Build chat models with `build_chat_model()`, at the reasoning effort of the use's tuning, never with `ChatOpenRouter()` alone: the client it builds itself retries server errors for up to an hour, even with `max_retries=0`.
  - Recognition stays a direct `httpx` call.
  - Tracing is outside this ADR: LangSmith traces the assistant's runs and the Before you buy turns, and nothing else ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). A tracer reaches a run only through the `tracer` of `stream_assistant()` and `run_turn()`, from `build_tracing()`. The app never reads LangSmith's own environment variables, and `LANGSMITH_TRACING` stays unset, so that LangChain traces nothing on its own.
- **Evals:** never run `python -m evals.recognition.run`, `evals.vectors.run`, `evals.smoke.run` or `evals.replaceable.run --judge`: each spends OpenRouter credits, and only the author starts them. `evals.vectors.run --from`, on vectors already saved, and `evals.replaceable.run` without `--judge` make no request and are free to run. Never edit the results of any of them.
- **Naming:** snake_case for modules, functions and variables, PascalCase for classes, SCREAMING_SNAKE_CASE for module-level constants.
