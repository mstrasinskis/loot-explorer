# AGENTS.md — backend

Rules for the FastAPI app in `backend/`. The [root AGENTS.md](../AGENTS.md) holds the rules for the whole repository, and this file never repeats them.

## Commands

Run these in `backend/`.

```bash
uv sync                  # install dependencies into .venv
docker compose up -d --wait           # start the local database
uv run alembic upgrade head           # apply the migrations
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
uv run pytest            # all tests, offline, with Docker
uv run pytest tests/test_config.py -k cors   # one file or test
uv run ruff check        # lint
uv run ruff format       # format; add --check to verify only
uv run python -m app.openapi_export   # rewrite openapi.json after an API change
uv run python -m app.seed             # a new account with the seed catalog, embedded; prints its token
uv run python -m app.search.backfill  # embed the items without a current entry; spends credits
uv run python -m app.knowledge.ingest # make the knowledge base match knowledge/; spends credits
uv run alembic revision --autogenerate -m "Add the items table"   # after a model change
docker build -t loot-explorer-backend .      # the image for Render; development runs on the host
```

## Stack

- Python 3.13, managed with uv. `uv.lock` is committed.
- FastAPI on Starlette, served by uvicorn
- pydantic-settings for configuration
- httpx for outbound HTTP
- Pillow for decoding photo uploads and making thumbnails
- **Database:** Postgres 18 with pgvector, run by Docker Compose from `compose.yaml`. SQLAlchemy 2 async with asyncpg, and Alembic for the migrations.
- **Image:** `Dockerfile`, `python:3.13-slim` with uv, both pinned by digest, for Render. Development does not use it.
- **LangChain,** for the embeddings, the knowledge base and the assistant: `langchain-core`, `langchain-openrouter` for the chat model, `langchain-postgres` for the knowledge-base store, `langchain-text-splitters` for chunking, and `langchain` for the agent, which brings `langgraph` along as the agent's runtime. `pgvector` gives SQLAlchemy the `Vector` column type.
  - The `openrouter` SDK under `langchain-openrouter` pins pydantic below 2.13, so pydantic stays on 2.12 until the SDK allows a newer one.
- **LangSmith,** through `langsmith`, which `langchain-core` brings along and the app declares, because it imports it: the traces of the assistant's runs, when `LANGSMITH_API_KEY` is set ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Its client sends with `requests`, from a thread of its own.
- **Tests:** pytest, with respx mocking httpx. testcontainers starts a throwaway Postgres, and anyio's plugin runs the async tests.
- **Lint and format:** Ruff, configured in `pyproject.toml`

## Code map

- `app/main.py`: `create_app()`, the application factory: CORS, the error handlers, the request log middleware, which also sets `request.state.request_id`, the routes, and the OpenAPI schema without FastAPI's default 422. There is no module-level app, so imports have no side effects. The lifespan creates the engine, the HTTP client, the photo store, the embeddings client, with a key the chat model, and with a LangSmith key the tracing, which it flushes at shutdown.
- `app/responses.py`: `AsciiJSONResponse`, JSON with every non-ASCII character escaped.
- `app/errors.py`: `ApiError`, `ErrorCode` with the HTTP statuses, the error body with `FieldError`, and `error_responses()`, which documents a route's codes in `openapi.json`.
- `app/schemas.py`: `ApiModel`, the base of the API models, with camelCase JSON keys, `StrictApiModel` for request bodies, the shared model `Usage`, and `unix_ms()`, because the API's times are Unix milliseconds.
- `app/dependencies.py`: `require_client_header`; `current_account` with its `CurrentAccount` annotation, which commits its lookup, so that a route starts with no transaction open; `bearer_token`, the scheme in `openapi.json`; `get_app_settings()` with `SettingsDep` and `get_http_client()` with `HttpClientDep`, the app's settings and HTTP client; and `usage_recorder` with its `UsageRecorder` annotation. A record that cannot be written adds `usage_record_error` to the log line, and the request still succeeds.
- `app/uploads.py`: `ImageUpload`, `read_image()`, the checks that every image upload gets, and `detect_image_type()`, by magic bytes.
- `app/openapi_export.py`: writes `openapi.json`, the API contract.
- `app/config.py`: `Settings`, read from the environment and `backend/.env`. The model settings take any OpenRouter ID: nothing lists the accepted models.
- `app/db.py`: `Base`, which maps `str` to `text` and `float` to `double precision`; `create_engine()`, which adds `POSTGRES_PASSWORD` to `DATABASE_URL` and keeps query parameters out of its errors; `get_sessionmaker()` with `SessionmakerDep`; and `get_session()` with `SessionDep`. A background task opens its own session from the factory, and the tests override it.
- `app/models.py`: the ORM models, one per table. `migrations/env.py` imports it, so Alembic sees them all. The `vector` columns have `EMBEDDING_DIMENSION`.
- `app/accounts/`: `tokens.py`, making and hashing tokens, and `RedactTokens`, the log filter; `service.py`, `create_account()`, `find_account()`, `delete_account()`, which deletes the photos after the commit, and `signup_password_matches()`, a constant-time comparison; `schemas.py` and `router.py`, `POST /api/accounts` and `GET` and `DELETE` on `/api/accounts/me`. The password's length bounds are in `app/config.py`, and the request body and `Settings` both check them.
- `app/recognition/`: `constants.py`, what only recognition needs beyond the catalog's vocabulary: the category hints of the prompt, the safety reasons and the box scale; `prompt.py` and `output_schema.py`, what the model gets; `validation.py`, `parse_recognition_response()`; `schemas.py`; `service.py`, `recognize_image()`; `router.py`, `POST /api/recognize`.
- `app/catalog/`: `fields.py`, the item's vocabulary and the rules of its fields, which recognition, the search and the assistant import: `Category`, `Color` and `Material` with their lists, the category labels and the defaults, the text limits and the `Storable*` types, `USAGE_FREQUENCIES` with `DaysBetweenUses`, and `DimensionsCm`; `schemas.py`, `ItemInput` and `Item`, with `Item.thumbnail`, the stored JPEG as a data URL; `photos.py`, the thumbnails, `PhotoStore` with its two stores, `DirectoryPhotoStore` and `SupabasePhotoStore`, which `build_photo_store()` picks by `PHOTO_STORE`, `get_photo_store()` with `PhotoStoreDep`, and `PhotoStoreError`; `service.py`, the queries, each filtered by the account, where `save_item()` returns the text to embed, or None for a current entry, and `save_photo()` and `delete_item()` order the store operations around the commit, so a row never names a missing photo; `router.py`, the item and photo routes. A `PUT` of an item embeds it in a background task, unless its entry is current.
- `app/usage/`: `service.py`, `record_usage()` and `summarize_usage()`; `schemas.py` and `router.py`, `GET /api/usage`. The assistant writes one row per model call, of the kind `chat`, and one per embedding of its tools.
- `app/llm/`: `openrouter.py`, what every OpenRouter call shares: `api_key()`, `post()`, which maps a failure to `provider_timeout` or `provider_error`, `read_usage()` and `upstream_error_message()`; `chat.py`, `REASONING_EFFORT`, `build_chat_model()`, `message_usage()` and `get_chat_model()` with `ChatModelDep`, None without a key; `embeddings.py`, `OpenRouterEmbeddings`, whose `embed()` returns what the request billed, because LangChain's `aembed_*` methods drop the usage, and `get_embeddings()` with `EmbeddingsDep`; `tracing.py`, `build_tracing()`, `Tracing.tracer()` and `flush()`, and `get_tracing()` with `TracingDep` ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)).
- `app/search/`: `template.py`, `render()` with `TEMPLATE_VERSION`, and `text_hash()`; `index.py`, the embedding entries: `delete_stale_entry()` for the save, `embed_item()` for its background task and `embed_account()` for the backfill and the seed, every writer comparing the text hashes under a row lock before its upsert; `backfill.py`, the command; `catalog.py`, `search_catalog()`, which has no endpoint; `duplicates.py`, `DUPLICATE_THRESHOLD`, with the template version it is for, `find_duplicates()` and `find_candidates()`; `schemas.py` and `router.py`, `POST /api/items/duplicates`, which records the usage after its queries, because a record that fails leaves the session unusable.
- `app/knowledge/`: `chunking.py`, `chunk_library()`, `CHUNK_SETTING` and `CHUNKER_REVISION`, which changes with the content's format; `store.py`, `open_store()` over `knowledge_chunks`, `hybrid_search_config()`, and `get_knowledge_store()` with `KnowledgeStoreDep`, which opens the store on the first request that needs it, because opening one queries the table; `ingest.py`, the command, with `chunk_id()`, the UUIDv5 of the model, the chunker version, the path and the content; `search.py`, `search_knowledge()` and `search_by_vector()`, which passes the store a config of its own, because `asimilarity_search()` would keep the first question's full-text query for every later search.
- `app/assistant/`: `tools.py`, `build_tools()`, the four tools as closures over a `ToolContext`, each with a session of its own, read-only, returning JSON text or `{"error": …}`, and recording its call in the request's `Trace`, with docstrings that are the descriptions the model reads; `prompt.py`, `SYSTEM_PROMPT`; `agent.py`, `run_assistant()`, which builds the agent per request with the call limits, `UsageMiddleware` and `ToolStrategy(AssistantReply)`, and `ground()`; `schemas.py` and `router.py`, `POST /api/assistant/messages`, which records what the run billed, one row per call, in an error body too.
- `app/seed.py`: the command `uv run python -m app.seed`. `load_seed()` creates an account, loads the seed through the service functions of the item API, and embeds the items. Without a key, or when the request fails, it says so on stderr, and the backfill embeds them later. The token goes only to stdout.
- `migrations/`: the Alembic migrations. `env.py` takes the URL from `Settings`, or the connection that the tests pass. `alembic.ini` runs Ruff on each new migration.
- `compose.yaml`: the local database, with the pinned image that the tests start too.
- `Dockerfile`, `.dockerignore` and `predeploy.sh`: the image that Render runs, the allowlist of what enters its build, and Render's pre-deploy command, the migrations then the ingestion. The image runs as a user of its own, with the login shell and `~/.ssh` that Render's shell needs, on every interface and `PORT`. Render runs the pre-deploy command without a shell, so `render.yaml` cannot chain the two with `&&`. The README says how to check the image against a throwaway database.
- `seed/`: the seed catalog, synthetic items and a few photos. Its README holds the format and the rules. Never change an existing item ID, because the evals refer to them.
- `knowledge/`: the library, 15 Markdown documents with a `title` and `tags` in their front matter. A change to the advice needs the author's review, because wrong care advice can damage belongings.
- `evals/recognition/`: the recognition eval, which puts a candidate model beside the configured one: `images/`, the two photos; `compare.py`, the rows and the flags; `report.py`, the HTML report; `run.py`; `results/`, the author's runs, whose `report.html` git ignores.
- `evals/search/`: the search eval: `cases/`, which name seed items by ID and sections of `knowledge/`, with the golden labels and boxes of the photos in `cases/labels/`, and `ground_truth.py`, which reads them; `capture.py` and `captures/`, the capture round and its output; `database.py`, the throwaway Postgres from the image in `compose.yaml`, which the assistant checks use too; `scoring.py`; `run.py`; `results/`. The evals import nothing from `tests/`.
- `evals/assistant/`: the assistant checks: `cases.json`, the seven cases and the item with the injected instruction, named by seed IDs; `run.py`; `results/`.
- `tests/`: one `test_*.py` per module or route, named after it: `test_search_index.py` for `app/search/index.py`, `test_assistant_api.py` for the assistant's route, `test_eval_*.py` for the eval harnesses, and `test_openapi.py`, `test_db.py` and `test_seed_data.py` for the contract, the database and the seed data. Read the file of the feature you change before adding a test. The shared pieces: `helpers.py`, `items.py` and `photos.py`, request builders, bodies and images; `knowledge.py`, the fixture library in `fixtures/knowledge/` and `embed_with_fake_vectors()`; `assistant.py`, the seed in an account, a tool context and `ScriptedChatModel`; `tracing.py`, `RecordingClient`, the stand-in for the LangSmith client.
  - `conftest.py`: `make_settings`; `client` with `without_accounts()`, for the routes that store nothing, so their tests need no database; `postgres`, `db_engine` and `db_connection`, the test database, migrated once, with each test in a transaction that is rolled back; `app_settings`, `app` and `api`, the settings, the app on them and the test database, and an httpx client for it, with `create_account()` and `bearer()`, where a module overrides `app_settings` for a sign-up password or the Supabase store; `joined_session()`, where the app's sessions come from, background tasks included, and a request returns only after its background tasks; `embeddings_route`, mocked embeddings with a vector per text and no usage; `knowledge_engine`, which empties `knowledge_chunks` after the test, because the store's commits escape the rollback. Any request that nothing mocks fails.

## Rules

- **Configuration:** read settings only through `Settings`. Never read `os.environ` directly.
- **Local only:** bind the server to `127.0.0.1` in development. Anyone who reaches the API can create an account, unless `SIGNUP_PASSWORD` is set, and spend the OpenRouter credits, and nothing plans the limits of a public service. Only the image listens on every interface, behind Render's proxy, and going live waits for the gates in `docs/backlog.md`.
- **Dependencies:** everything that the lifespan puts on `app.state` has a `get_*()` dependency with a `*Dep` annotation, declared next to its type: `SessionmakerDep`, `SessionDep`, `SettingsDep`, `HttpClientDep`, `PhotoStoreDep`, `EmbeddingsDep`, `ChatModelDep`, `KnowledgeStoreDep` and `TracingDep`. A route takes what it needs as parameters and never reads `request.app.state` itself, so that its signature says what it needs and a test can override it.
- **Authentication:** every route except `POST /api/accounts` and the health check depends on `current_account`, through a `CurrentAccount` parameter or in `dependencies`.
  - List `require_client_header` first in the route's `dependencies`, so the client header is checked before the token.
  - `tests/test_accounts.py` collects the routes from the app, and fails for any route that answers without a valid token.
- **Tests:**
  - Build the app with `create_app()` and settings from the `make_settings` fixture. Never construct `Settings` without `_env_file`, because that reads the real `backend/.env`.
  - Tests never reach the network. Mock every outbound request with respx, and use the dummy key from `conftest.py`. No test builds a `langsmith.Client`, which sends with `requests` from a thread of its own: a test of the tracing uses `RecordingClient` from `tests/tracing.py`, and `isolate_environment` in `conftest.py` removes LangSmith's own variables from the environment.
- **Recognition output:** `parse_recognition_response()` repairs what it can and drops only an unusable item, and `tests/test_recognition_validation.py` states the rules. A change to the prompt or the output schema is its own commit, and it gets a run of the recognition eval with the configured model, put beside the run before it with `evals.recognition.report --against`, as [architecture.md](../docs/architecture.md#recognition-eval) describes.
- **Item validation:** the item API rejects an invalid value instead of normalizing it, with a `FieldError` per problem. A rule of its own, such as the usage frequency options or `stored_in_self`, has a code of its own. The frontend trusts what the API returns and normalizes nothing on read.
- **API contract:** after changing a route or an API model, run `uv run python -m app.openapi_export` and commit `openapi.json` with the change. `tests/test_openapi.py` fails while the file is stale. Then run `npm run api:types` in `../frontend/`, and commit the regenerated types in the same change.
- **Request bodies:** a JSON body's model extends `StrictApiModel`, and so does every model nested in it, because strictness does not reach nested models. Text that the database stores uses `StorableText`, because Postgres cannot store NUL characters or unpaired surrogates.
- **Errors:** raise `ApiError` with a code from `ErrorCode` in `app/errors.py`, so the response has the `{error: {code, message, details}, usage}` shape. A new code needs its status in `ERROR_STATUS`. A route lists every code it returns in `error_responses()`. A failed validation returns 400 `invalid_request`, never FastAPI's 422, with a `FieldError` per problem in `details`, whose `code` is the failed rule's: Pydantic's error type, or the type of a `PydanticCustomError`. A validator of our own therefore raises `PydanticCustomError` with a code of its own, never `ValueError`, whose problems would all share `value_error`. `message` is for developers and must hold no secret: redact anything that comes from upstream.
- **Logging:** add fields to the request log line through `request.state.log_fields`. Never log the API key, the sign-up password, the LangSmith key, the `Authorization` header, an account token or ID, image bytes or base64 data, or the model output. Log the output's length instead. The token filter is the second line of defense, not a reason to log a token.
  - A photo's path holds the account ID, and the server logs the message of an unhandled exception. Photo operations therefore go through the stores in `app/catalog/photos.py`, which raise their errors without the path: `PhotoStoreError` names the status and the operation, never the path or the response body.
- **Database:**
  - Tests run against a real Postgres container, never SQLite. A test that needs the database is async, with `pytest.mark.anyio`, and creates its accounts through the API with `create_account()`.
  - A test that writes through the knowledge-base store uses `knowledge_engine`, because the store commits outside the test's transaction.
  - A model change needs a migration in the same commit. Review what `--autogenerate` writes. `tests/test_db.py` runs `alembic check`, which fails while a model has no migration.
  - Every table in `public` has row-level security enabled, with no policy ([ADR-0013](../docs/adr/0013-render-and-supabase.md)). The backend owns the tables, so it reads and writes past it, while the roles of Supabase's Data API get no row even with a grant. A migration that creates a table enables it there, as `--autogenerate` does not, and `tests/test_db.py` fails for a table without it.
  - Alembic cannot autogenerate a change to a generated column's expression, and only warns about one. `tests/test_db.py` turns the warning into a failure. A model with such a column writes the expression as Postgres prints it back, casts included, because the check compares the two texts.
  - Async sessions cannot lazy-load. Load what a query needs explicitly.
  - No transaction stays open during a model call, because it keeps a pooled connection busy for the whole call ([ADR-0007](../docs/adr/0007-postgres-pgvector.md)). A query before a model call needs a commit after it.
- **Adding an item field** follows the checklist in `../frontend/AGENTS.md`, and on this side:
  1. `Item` in `app/models.py`, and a migration
  2. `ItemFields` in `app/catalog/schemas.py`, with the field's rules, and a list or a rule of its own in `app/catalog/fields.py`. The column must have the field's name, because `save_item()` maps the fields to the columns by name.
  3. the items in `seed/items.json`, if the field is required
  4. `openapi.json`, and the frontend types from `npm run api:types`
- **LangChain:** search and the assistant use it, with `ChatOpenRouter` as the chat model ([ADR-0005](../docs/adr/0005-langchain-for-search-and-the-assistant.md)).
  - `langgraph` is part of LangChain, and a feature that needs a graph, an interrupt, a checkpointer or a store may import it. Today nothing does.
  - Build chat models with `build_chat_model()`, never with `ChatOpenRouter()` alone. The client it builds itself retries server errors for up to an hour, even with `max_retries=0`.
  - Recognition stays a direct `httpx` call.
  - Tracing is outside this ADR. LangSmith traces the assistant's runs when `LANGSMITH_API_KEY` is set, and nothing else ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). A tracer reaches a run only through `run_assistant()`'s `tracer`, from `build_tracing()`. The app never reads LangSmith's own environment variables, and `LANGSMITH_TRACING` stays unset, so that LangChain traces nothing on its own.
- **Evals:** never run `python -m evals.recognition.run`, `evals.search.run`, `evals.search.capture` or `evals.assistant.run`. Each spends OpenRouter credits, and only the author starts them. Never edit their results or the captures.
- **Naming:** snake_case for modules, functions and variables, PascalCase for classes, SCREAMING_SNAKE_CASE for module-level constants.
