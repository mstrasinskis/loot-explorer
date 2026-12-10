# AGENTS.md — backend

Rules for the FastAPI app in `backend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `backend/`.

```bash
uv sync                  # install dependencies into .venv
uv run alembic upgrade head           # create the database in data/, or apply the new migrations
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
uv run pytest            # all tests, offline
uv run pytest tests/test_config.py -k base_url   # one file or test
uv run ruff check        # lint
uv run ruff format       # format; add --check to verify only
uv run python -m app.openapi_export   # rewrite openapi.json after an API change
uv run python -m app.seed             # a new account with the seed catalog, embedded, under the name and password it asks for
uv run python -m app.search.backfill  # embed the items and functions without a current vector, of one account by its name or of every account; spends credits
uv run python -m app.auth.accounts    # list the accounts' names with the days they were made
uv run python -m app.auth.reset_password NAME   # set a new password for an account, which ends its sign-ins
uv run python -m app.knowledge.ingest # make the knowledge base match knowledge/, the help in knowledge/help/ included; spends credits
uv run alembic revision --autogenerate -m "Add the items table"   # after a model change
uv run python -m app.start            # the image's start: the migrations, the ingestion, then the server on PORT of every interface; spends credits
```

## Stack

- Python 3.13, managed with uv. `uv.lock` is committed.
- FastAPI on Starlette, served by uvicorn
- pydantic-settings for configuration, and `idna` for the IDNA form of the host of `BASE_URL`, as UTS 46 maps it in browsers
- httpx for outbound HTTP
- Pillow for decoding photo uploads and making thumbnails
- `cryptography` for the seal of the data at rest, HKDF and AES-256-GCM ([ADR-0028](../docs/adr/0028-encryption-at-rest.md)), and for the passwords' Argon2id hashes ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md))
- numpy for the searches over the items' vectors, which the account key seals, so that no database can compare them, and over the knowledge base's
- `webauthn`, py_webauthn, for the passkeys: it makes the options of a ceremony and verifies the browser's responses, in the process, with no external service ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md))
- **Database:** SQLite, one file in the data directory, `data/loot-explorer.db` in development, with its FTS5 for the knowledge base's full text ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). SQLAlchemy 2 async with aiosqlite, and Alembic for the migrations. Development and the tests run nothing in Docker; the image of an instance comes from the root `Dockerfile`.
- **LangChain,** for the embeddings, the knowledge base's chunking and the assistant: `langchain-core`, `langchain-openrouter` for the chat model, `langchain-text-splitters` for chunking, and `langchain` for the agent, which brings `langgraph` along as the agent's runtime.
  - The `openrouter` SDK under `langchain-openrouter` pins pydantic below 2.13, so pydantic stays on 2.12 until the SDK allows a newer one.
- **LangSmith,** through `langsmith`, which `langchain-core` brings along and the app declares, because it imports it: the traces of the assistant's runs and the turns of the Before you buy sessions, when `LANGSMITH_API_KEY` is set ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Its client sends with `requests`, from a thread of its own.
- **Tests:** pytest, with respx mocking httpx, over a database file of each test's own. anyio's plugin runs the async tests.
- **Lint and format:** Ruff, configured in `pyproject.toml`

## Code map

- `migrations/`: the Alembic migrations: the first creates the schema with the FTS5 table, and each later one changes it. `env.py` takes the database's file from `Settings`, or the connection that the tests pass, and runs the migrations in batch mode, in one transaction, with the foreign keys off and checked before the commit. It keeps the FTS5 table and its shadow tables out of the comparison with the models, and writes a time column as `sa.DateTime()`. `alembic.ini` runs Ruff on each new migration.
- `seed/`: the seed catalog, synthetic items, a few photos and the notes about the person in `profile.json`. Its README holds the format, the rules and the answer key of decluttering, the planted targets and traps that the last ten items were written for. Never change an existing item ID or the order of the items, because the smoke checks and the tests refer to the IDs and to the numbers that the order gives.
- `knowledge/`: the library: 16 Markdown documents of advice on belongings, and in `help/` 8 of help with the app, each with a `title` and `tags` in its front matter. A change to the advice needs the author's review, because wrong care advice can damage belongings. The help describes only what the app does, as the person sees it, by the rule of the [root AGENTS.md](../AGENTS.md#working-rules): a change to a user-facing flow updates it in the same change.

Each part of `app/`, the evals and the tests have an `AGENTS.md` beside them with their code map:

- [app/AGENTS.md](app/AGENTS.md): the modules at the top of `app/`, the application factory, the image's start, the settings, the database and its models, the seal, the errors, the request limit, and the packages `profile/` and `usage/`
- [app/auth/AGENTS.md](app/auth/AGENTS.md): who a request is, the accounts, the passwords, the instance key, the passkeys, the sign-ins and the dependencies that guard every route
- [app/catalog/AGENTS.md](app/catalog/AGENTS.md): the items, their sealed content, notes, functions and photos, with the rules of the item's fields
- [app/recognition/AGENTS.md](app/recognition/AGENTS.md): the recognition of a photo, with the rule of its output
- [app/functions/AGENTS.md](app/functions/AGENTS.md): the functions of the items and their refresh
- [app/search/AGENTS.md](app/search/AGENTS.md): the items' vectors, the catalog search, the duplicates and the pairs that may replace each other
- [app/knowledge/AGENTS.md](app/knowledge/AGENTS.md): the knowledge base, its chunks, its store and its search
- [app/assistant/AGENTS.md](app/assistant/AGENTS.md): the assistant, its tools, its prompt, its conversation and its route
- [app/decluttering/AGENTS.md](app/decluttering/AGENTS.md): the search for the things that could replace each other
- [app/before_you_buy/AGENTS.md](app/before_you_buy/AGENTS.md): Before you buy, its recognition and its sessions
- [app/archive/AGENTS.md](app/archive/AGENTS.md): the export and the import of a catalog
- [app/transcription/AGENTS.md](app/transcription/AGENTS.md): the dictation of the chats
- [app/llm/AGENTS.md](app/llm/AGENTS.md): what the OpenRouter calls share, the chat models and their modes, the tunings, the embeddings and the tracing
- [evals/AGENTS.md](evals/AGENTS.md): the evals and the smoke checks
- [tests/AGENTS.md](tests/AGENTS.md): the tests' fixtures and helpers, and the rules of writing a test

## Rules

- **Configuration:** read settings only through `Settings`. Never read `os.environ` directly.
- **Local only:** bind the server to `127.0.0.1` in development, and run `app.start`, which listens on every interface as a container needs, on the host only on a trusted network. Anyone who reaches the API can create the first catalog of an instance that has none, or another with `SIGNUP_PASSWORD`, guess at the passwords at the limit's pace, and once signed in spend the OpenRouter credits, at 20 requests that call a model a minute, and nothing plans the other limits of a public service.
- **Dependencies:** everything that the lifespan puts on `app.state` has a `get_*()` dependency with a `*Dep` annotation, declared next to its type: `SessionmakerDep`, `SessionDep`, `SettingsDep`, `RequestLimitDep`, `HttpClientDep`, `PhotoStoreDep`, `EmbeddingsDep`, `ChatModelDep`, `BeforeYouBuyModelDep`, `KnowledgeStoreDep` and `TracingDep`. A route takes what it needs as parameters and never reads `request.app.state` itself, so that its signature says what it needs and a test can override it.
- **Authentication:** every route except the creation, `POST /api/accounts`, the health check and the three sign-in routes, `POST /api/sign-ins/password`, `POST /api/sign-ins/options` and `POST /api/sign-ins`, depends on `current_account` or `current_credential`, through a `CurrentAccount` or `CurrentCredential` parameter or in `dependencies`. Both take a sign-in that has not expired.
  - A route that changes what outlives a sign-in, the password, the passkeys or the account itself, takes the current password in its body, through `ConfirmedRequest`, and calls `confirm_password()` with `PasswordGuessesDep` before anything else ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md)).
  - A route that reads or writes sealed data takes the key through an `AccountKey` parameter, and hands it to the functions and the background tasks that need it. Nothing stores it or logs it.
  - List `require_client_header` first in the route's `dependencies`, so the client header is checked before the sign-in.
  - `tests/test_accounts.py` collects the routes from the app, and fails for any route that answers without a valid sign-in, but those in its `PUBLIC_ROUTES`, which lists the five routes above.
  - `tests/test_accounts.py` fails for any route outside the contract.
- **Tunings by model:** a prompt of the chat model and its reasoning effort live in a tuning, in the mapping of their use, `ASSISTANT_TUNINGS`, `BEFORE_YOU_BUY_TUNINGS`, `JUDGE_TUNINGS`, `EXTRACTION_TUNINGS` or `SUMMARY_TUNINGS`, under the model's exact OpenRouter ID ([ADR-0037](../docs/adr/0037-tunings-by-model.md)). The code reads them through `tuned_for()`, never a prompt's constant. The assistant and the Before you buy sessions run on the model of the account's mode, `CHAT_MODEL` or `THOROUGH_CHAT_MODEL` ([ADR-0038](../docs/adr/0038-quick-and-thorough-chats.md)), so a change to their prompts is measured on both.
  - Work on a prompt for one model changes that model's tuning alone. A model without a tuning gets one in a prompt constant of its own, which starts as the default model's text, and the default model's stays as it is.
  - A change to a judge's tuning raises its version, and a change to the judge's schema or to `render_item()` raises every tuning's. Each is its own commit, with a run of the replaceable eval's judged stage on the tuning's model, which the author starts.
- **API contract:** after changing a route or an API model, run `uv run python -m app.openapi_export` and commit `openapi.json` with the change. `tests/test_openapi.py` fails while the file is stale. Then run `npm run api:types` in `../frontend/`, and commit the regenerated types in the same change.
- **Request bodies:** a JSON body's model extends `StrictApiModel`, and so does every model nested in it, because strictness does not reach nested models. Text that the app stores uses `StorableText`, which refuses NUL characters, which no stored text needs, and unpaired surrogates, which UTF-8, the encoding of a sealed text, cannot hold.
- **Errors:** raise `ApiError` with a code from `ErrorCode` in `app/errors.py`, so the response has the `{error: {code, message, details}, usage}` shape. A new code needs its status in `ERROR_STATUS`. A route lists every code it returns in `error_responses()`. A streaming route lists there the codes of its error statuses, and its docstring names the codes of its `error` event. A failed validation returns 400 `invalid_request`, never FastAPI's 422, with a `FieldError` per problem in `details`, whose `code` is the failed rule's: Pydantic's error type, or the type of a `PydanticCustomError`. A validator of our own therefore raises `PydanticCustomError` with a code of its own, never `ValueError`, whose problems would all share `value_error`. `message` is for developers and must hold no secret: redact anything that comes from upstream.
- **Logging:** add fields to the request log line through `request.state.log_fields`. Never log the API key, the instance key, the sign-up password, the LangSmith key, the `Authorization` header, an account's ID, a password, a sign-in's secret, image or audio bytes or base64 data, or the model output, a transcription included. Log the output's length instead. The secrets' filter is the second line of defense, not a reason to log a sign-in's secret, and it cannot find a password or a key.
  - A photo's path holds the account ID, and the server logs the message of an unhandled exception. Photo operations therefore go through the store in `app/catalog/photos.py`, which raises a file's error again without the path.
- **Database:**
  - SQLite locks the database, never a row. A transaction that reads what it will then write calls `lock_database()` before the read, in place of `SELECT ... FOR UPDATE`: it takes the write lock as it begins, and every other write waits until its commit, for up to `BUSY_TIMEOUT_SECONDS`. A transaction that only writes needs no call: its first write takes the lock. Slow work, such as decoding an image or writing a file, comes before the lock, which every other write waits on.
  - A time is stored in UTC through `UtcDateTime`, never `DateTime`, and a time without its zone is refused. SQLite sorts NULL first in ascending order: an `ORDER BY` on a column that can be NULL whose order matters says where they go.
  - A model change needs a migration in the same commit. Review what `--autogenerate` writes: SQLite rebuilds a table to change it, in a batch, and the environment turns the foreign keys off for the run and checks them before its commit, or the rebuild would cascade to the rows that refer to the table. `tests/test_db.py` runs `alembic check`, which fails while a model has no migration.
  - A foreign key needs an index that starts with its columns, or the primary key doing so. SQLite finds the rows that refer to a deleted row by those columns, and without the index it reads the whole table for each deleted row, under the write lock. `tests/test_db.py` fails on a foreign key without one.
  - The models do not describe `knowledge_chunks_fts`, the FTS5 table of the knowledge base's full text, which a migration creates in SQL and `KnowledgeStore` writes beside `knowledge_chunks`.
  - Async sessions cannot lazy-load. Load what a query needs explicitly.
  - No transaction stays open during a model call or any other call out, because it would hold the database's one write lock, or a pooled connection, for the whole call ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). A query before such a call needs a commit after it. The `api` fixture fails a test whose request breaks this.
- **LangChain:** search and the assistant use it, with `ChatOpenRouter` as the chat model ([ADR-0005](../docs/adr/0005-langchain-for-search-and-the-assistant.md)).
  - `langgraph` is part of LangChain, and a feature that needs a graph, an interrupt, a checkpointer or a store may import it. Today only `app/assistant/tools.py` does, for `get_stream_writer()`, through which `find_replaceable` writes the search's progress to the run's stream.
  - Build chat models with `build_chat_model()`, at the reasoning effort of the use's tuning, never with `ChatOpenRouter()` alone. The client it builds itself retries server errors for up to an hour, even with `max_retries=0`.
  - Recognition stays a direct `httpx` call.
  - Tracing is outside this ADR. LangSmith traces the assistant's runs and the turns of the Before you buy sessions when `LANGSMITH_API_KEY` is set, and nothing else ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). A tracer reaches a run only through the `tracer` of `stream_assistant()`, `run_assistant()` and `run_turn()`, from `build_tracing()`. The app never reads LangSmith's own environment variables, and `LANGSMITH_TRACING` stays unset, so that LangChain traces nothing on its own.
- **Evals:** never run `python -m evals.recognition.run`, `evals.vectors.run` or `evals.smoke.run`, except `evals.vectors.run --from` on vectors already saved, which makes no request. Each spends OpenRouter credits, and only the author starts them. `evals.replaceable.run` without `--judge` makes no request and is free to run; with `--judge` it spends credits too, and is the author's. Never edit the results of any of them.
- **Naming:** snake_case for modules, functions and variables, PascalCase for classes, SCREAMING_SNAKE_CASE for module-level constants.
