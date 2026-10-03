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
- **Image:** `Dockerfile`, `python:3.13-slim` with uv, both pinned by digest, for Render from Stage 7. Development does not use it.
- **LangChain,** for search from Stage 4 and the assistant from Stage 5: `langchain-core`, `langchain-openrouter` for the chat model, `langchain-postgres` for the knowledge-base store, `langchain-text-splitters` for chunking, and `langchain` for the agent, which brings `langgraph` along as the agent's runtime. `pgvector` gives SQLAlchemy the `Vector` column type.
  - The `openrouter` SDK under `langchain-openrouter` pins pydantic below 2.13, so pydantic stays on 2.12 until the SDK allows a newer one.
- **LangSmith,** through `langsmith`, which `langchain-core` brings along and the app declares, because it imports it: the traces of the assistant's runs, when `LANGSMITH_API_KEY` is set ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Its client sends with `requests`, from a thread of its own.
- **Tests:** pytest, with respx mocking httpx. testcontainers starts a throwaway Postgres, and anyio's plugin runs the async tests.
- **Lint and format:** Ruff, configured in `pyproject.toml`
- **Eval judge:** deepeval, a dev dependency, for the description judge of the recognition eval

## Code map

- `app/main.py`: `create_app()`, the application factory, with CORS, the error handlers, the request log, the routes, and the OpenAPI schema without FastAPI's default 422. uvicorn calls it through `--factory`. There is no module-level app, so imports have no side effects. Its lifespan creates the engine, the HTTP client, the photo store, the embeddings client, with a key the chat model, and with a LangSmith key the tracing, which it flushes at shutdown. The request log middleware also gives each request its ID, `request.state.request_id`.
- `app/responses.py`: `AsciiJSONResponse`, JSON with every non-ASCII character escaped.
- `app/errors.py`: `ApiError`, the error codes with their HTTP statuses, the error body with `FieldError`, one problem of a failed validation, and `error_responses()`, which documents the codes a route returns in its OpenAPI entry.
- `app/schemas.py`: `ApiModel`, the base of the API models, with camelCase JSON keys, and `StrictApiModel`, its strict variant for request bodies. Also the shared models `Usage` and `DimensionsCm`, and `unix_ms()`, because the API's times are Unix milliseconds.
- `app/dependencies.py`: `require_client_header`, the `X-Requested-With` check, and `current_account` with its `CurrentAccount` annotation, the account whose `Authorization: Bearer` token the request carries. It commits its lookup, so that a route starts with no transaction open. `bearer_token` declares the scheme in `openapi.json`. `usage_recorder`, with its `UsageRecorder` annotation, records what the provider billed for a request of the account. A record that cannot be written adds `usage_record_error` to the request log line, and the request still succeeds.
- `app/uploads.py`: `ImageUpload`, the multipart parameter of an image, `read_image()`, the checks that every image upload gets, and `detect_image_type()`, which reads an upload's magic bytes.
- `app/openapi_export.py`: writes `openapi.json`, the committed API contract that the frontend generates its types from.
- `app/config.py`: `Settings`, read from the environment and `backend/.env`.
- `app/db.py`: `Base`, the base of the ORM models, which maps `str` to `text` and `float` to `double precision`, `create_engine()`, which adds `POSTGRES_PASSWORD` to `DATABASE_URL` and keeps query parameters out of its errors, `get_sessionmaker()`, the app's session factory, with its `SessionmakerDep` annotation, and `get_session()`, the request's session, with its `SessionDep` annotation. A background task opens its own session with the factory, and the tests override it. The lifespan in `app/main.py` creates the engine.
- `app/models.py`: the ORM models, one per table. `migrations/env.py` imports it, so Alembic sees them all. From Stage 4, `ItemEmbedding` and `KnowledgeChunk` hold embeddings in `vector` columns of `EMBEDDING_DIMENSION`.
- `app/accounts/`: token accounts, from Stage 3a.
  - `tokens.py`: making and hashing tokens, and `RedactTokens`, the log filter that `create_app()` adds to the app's and uvicorn's handlers
  - `service.py`: `create_account()`, `find_account()` and `delete_account()`, which deletes the account's photos after the commit, and `signup_password_matches()`, which compares the sign-up password in constant time
  - `schemas.py` and `router.py`: `POST /api/accounts`, which asks for the sign-up password when `SIGNUP_PASSWORD` is set, and `GET` and `DELETE` on `/api/accounts/me`. `schemas.py` holds the password's length bounds, which `Settings` checks too.
- `app/recognition/`: photo recognition.
  - `constants.py`: the enums, their defaults and the text limits
  - `prompt.py` and `output_schema.py`: the prompt and the JSON schema that the model gets
  - `validation.py`: `parse_recognition_response()`, which checks and normalizes the model output and drops bad items
  - `model_catalog.py`: the known models, and whether each accepts `temperature`. `RECOGNITION_MODEL` must be one of them.
  - `schemas.py`: the response models of `POST /api/recognize`
  - `service.py`: `recognize_image()`, the OpenRouter call, with usage and the error mapping
  - `router.py`: `POST /api/recognize`
- `app/catalog/`: the item catalog, from Stage 3a.
  - `schemas.py`: `ItemInput` and `Item`, with the text limits, `StorableText` and the rules of the numeric fields, such as the usage frequency options and the `storedIn` pattern. `Item.thumbnail` turns the stored JPEG into a data URL.
  - `photos.py`: thumbnails, `PhotoStore`, the interface of the photo storage, and its two stores: `DirectoryPhotoStore`, the files in `PHOTO_DIR`, an account's directory included, and `SupabasePhotoStore`, the objects in a private bucket of Supabase Storage, through its REST API on the app's HTTP client, for the cloud. `build_photo_store()` builds the one that `PHOTO_STORE` names, and the lifespan puts it on `app.state.photos`. The service functions take one. `PhotoStoreError` is a failed Storage request.
  - `service.py`: the queries, each filtered by the account. `save_item()` upserts an item and deletes its embedding entry if it is stale. It returns the text to embed, or None for a current entry. `save_photo()` and `delete_item()` order the store operations around the commit, so a row never names a missing photo.
  - `router.py`: `GET /api/items`, `GET`, `PUT` and `DELETE` on `/api/items/{id}`, and `GET` and `PUT` on `/api/items/{id}/photo`. From Stage 4, a `PUT` of an item embeds it in a background task, unless its entry is current.
- `app/usage/`: the usage records, from Stage 3a. Recognition, the item embeddings, the duplicate check and the assistant record each request that the provider billed. The assistant writes one row per model call, of the kind `chat`, and one per embedding of its tools.
  - `service.py`: `record_usage()` and `summarize_usage()`, each for one account
  - `schemas.py` and `router.py`: `GET /api/usage`
- `app/llm/`: the model clients, from Stage 4.
  - `openrouter.py`: what every OpenRouter call shares: `APP_TITLE`, `round_cents()`, `decode_body()` and `upstream_error_message()`
  - `model_catalog.py`: the known models, each chat model with its lowest reasoning effort and each embedding model with its dimension and its duplicate threshold, with the template version that the threshold was calibrated for. `CHAT_MODEL` and `EMBEDDING_MODEL` must be among them.
  - `chat.py`: `build_chat_model()`, a `ChatOpenRouter` on an OpenRouter SDK client of our own, `read_usage()`, which reads what a call billed from the model's reply, and `get_chat_model()`, with its `ChatModelDep` annotation: the model that the lifespan built, which the tests override. Without a key there is none, and the assistant answers `not_configured`.
  - `embeddings.py`: `OpenRouterEmbeddings`, LangChain's `Embeddings` over OpenRouter's `/embeddings` on the app's HTTP client. `embed()` checks the vectors and returns what the request billed. LangChain's `aembed_*` methods drop the usage.
  - `tracing.py`: `build_tracing()`, the LangSmith client and the project that the assistant's runs go to, or None without `LANGSMITH_API_KEY`, and `Tracing.tracer()`, the callback handler of one run, with optional metadata. The route builds one per request, the checks one per case, and `flush()` sends what is queued, for a few seconds at most ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)).
- `app/search/`: catalog search and the duplicate check, from Stage 4.
  - `template.py`: `render()`, the text that an item's embedding is made from, with its `TEMPLATE_VERSION`, and `text_hash()`
  - `index.py`: the embedding entries. `delete_stale_entry()` serves the save, `embed_item()` is its background task, and `embed_account()` embeds an account for the backfill and the seed. Every writer compares the text hashes under a row lock before its upsert, so an entry never holds a vector of old text.
  - `backfill.py`: the command `uv run python -m app.search.backfill`
  - `catalog.py`: `search_catalog()`, the search itself: the account's items nearest to a query's embedding, at most ten. It has no endpoint: the assistant's `search_catalog` tool calls it, and the eval calls it.
  - `duplicates.py`: `find_duplicates()`, the stored items that unsaved ones may be. It embeds the unsaved items in one request, and `find_candidates()` compares each with the account's entries by cosine similarity. The eval calls `find_candidates()` for the similarities.
  - `schemas.py` and `router.py`: `POST /api/items/duplicates`. The route records the usage after its queries, because a record that fails leaves the session unusable.
- `app/knowledge/`: the knowledge base, from Stage 4, on langchain-postgres's `PGVectorStore`.
  - `chunking.py`: `chunk_library()`, the chunks of the library in `knowledge/`. Each chunk's content starts with its title, section path and tags. `CHUNK_SETTING` is the one that the Stage 4 eval kept, and `CHUNKER_REVISION` changes with the content's format.
  - `store.py`: `open_store()`, the store over `knowledge_chunks` on the app's engine, and `hybrid_search_config()`. Each write of the store commits on a connection of its own. `get_knowledge_store()`, with its `KnowledgeStoreDep` annotation, opens the store for the first request that needs it, because opening one queries the table, and keeps it on the app's state. The tests override it.
  - `ingest.py`: the command `uv run python -m app.knowledge.ingest`. It embeds the chunks that the table lacks, then deletes the ones that no document produces. `chunk_id()` derives an ID from the embedding model, the chunker version, the document path and the content, so the table needs no model or hash column.
  - `search.py`: `search_knowledge()`, which embeds the question, and `search_by_vector()`, which passes the store a config of its own. `asimilarity_search()` would keep the first question's full-text query for every later search. The eval embeds each question once, then calls `search_by_vector()`, and `to_result()` on the results of its vector-only search. The assistant's `search_knowledge_base` tool calls `search_by_vector()` too.
- `app/assistant/`: the assistant chat, from Stage 5.
  - `tools.py`: `build_tools()`, the four tools as closures over a `ToolContext`: the account, the app's session factory, the embeddings client, the knowledge-base store and the request's `Trace`. Each tool opens a session of its own, only reads, and returns JSON text, or `{"error": …}` when it fails, so the model never mistakes a failure for data. The trace holds each call, the items and chunks that the tools returned, which the grounding check needs, and what the provider billed, which the route records after the run. The docstrings are the descriptions that the model reads.
  - `prompt.py`: `SYSTEM_PROMPT`, the router: each tool and the questions it answers, the citation rules, the scope, and that item fields and tool results are data, not instructions.
  - `agent.py`: `run_assistant()`, which builds the agent with `create_agent()` per request, with the tools, the call limits, `UsageMiddleware`, which notes what each model call billed, and `ToolStrategy(AssistantReply)`, so the model answers through a tool call and never in free text. A tracer, when the caller passes one, gets the run as `assistant`, with the given run ID, and every model and tool call under it. `ground()` keeps only the IDs that the tools returned in this request, and returns what it dropped for the log.
  - `schemas.py` and `router.py`: `POST /api/assistant/messages`. The route builds the trace and the tool context, runs the agent, with a tracer from the app's tracing when there is one and the request's ID as the run's, then records what the run billed, one row per call, with the request's error code when the request failed, and sums it for the response, in an error body too.
- `migrations/`: the Alembic migrations. `env.py` takes the URL from `Settings`, or the connection that the tests pass. `alembic.ini` runs Ruff on each new migration.
- `compose.yaml`: the local database, with the pinned image that the tests start too.
- `Dockerfile` and `.dockerignore`: the image that Render runs, and the allowlist of what enters its build. It runs as a user of its own, with the login shell and `~/.ssh` that Render's shell needs, on every interface and `PORT`, and the README says how to check it against a throwaway database.
- `predeploy.sh`: Render's pre-deploy command, in the image: the migrations, then the ingestion. Render runs the command without a shell, so `render.yaml` cannot chain the two with `&&`.
- `tests/conftest.py`: the fixtures, including `make_settings`, `client`, `app_settings`, `app`, the app on the test database with those settings, and `api`, a client for it. `postgres` starts the test database on first use, `db_engine` migrates it once, and `db_connection` wraps a test in a transaction that is rolled back.
  - `api` is an httpx client for the app on the test database, and `create_account()` and `bearer()` give a test its token. The app's sessions, its background tasks' included, come from `joined_session()`, which a test can use too. A request returns only after its background tasks.
  - `embeddings_route` mocks the embeddings for `api`, whose saves embed each item, with a vector for each text and no usage. A test can mock other answers. Any request that nothing mocks fails.
  - `client` and `without_accounts()` let requests in without a token and record no usage, for the routes that store nothing else, so their tests need no database.
  - `knowledge_engine` is the engine for the knowledge-base store. It empties `knowledge_chunks` after the test, because the store's commits escape `db_connection`'s rollback.
- `tests/test_recognize.py`: `POST /api/recognize` against a mocked OpenRouter: the upload checks, the request it sends, what it makes of the model output, every error code, the response encoding and the request log.
- `tests/test_recognition_validation.py`: `parse_recognition_response()`: what it repairs, what makes an item bad, and the responses it rejects.
- `tests/test_accounts.py`: creating and deleting an account, the token check on every route, no transaction open during a model call, and the log filter.
- `tests/test_signup_password.py`: creating an account on a server with a sign-up password: the requests it refuses, the one it accepts, the bodies it rejects, and the password kept out of the logs. Its `app_settings` sets the password.
- `tests/test_items.py`: the item routes, with validation and isolation between accounts.
- `tests/test_photos.py`: the photo routes, with the files on disk, the upload checks, and failed writes and commits.
- `tests/test_supabase_photos.py`: the photo routes and the account deletion on the Supabase store, against a fake of the Storage API: what the store sends, the paged deletion of an account's objects, and its failures. Its `app_settings` puts `app` on that store.
- `tests/test_usage.py`: the records that recognition writes, the totals of `GET /api/usage`, and a record that cannot be written.
- `tests/test_chat_model.py`: the chat model's request, headers and timeout, that it retries nothing, and its usage.
- `tests/test_tracing.py`: the LangSmith tracing: what the settings build, a run's tracer, the flush, and the app's lifespan, with a fake in the place of the client.
- `tests/test_embeddings.py`: the embeddings' request, batches, deadline and usage, and the responses they reject.
- `tests/test_search_schema.py`: the foreign key of the embedding entries.
- `tests/test_search_template.py`: the embedding text of an item and its hash.
- `tests/test_search_index.py`: the entries that a save and its background task write, two saves in a race, the usage, and the log line of a failure.
- `tests/test_search_backfill.py`: the backfill, with stale entries, `--all`, accounts and batches, a failed request, an item saved during its request, and what it prints.
- `tests/test_search_catalog.py`: the search on the test database: the ranking, the limit of ten, and isolation between accounts.
- `tests/test_search_duplicates.py`: `POST /api/items/duplicates`: the candidates and the threshold, isolation between accounts, the embedding request and its failures, the bodies it rejects, and the log line.
- `tests/test_knowledge_chunking.py`: the chunks of the fixture library, the second split, and the documents that cannot be chunked.
- `tests/test_knowledge_ingest.py`: the ingestion: what it embeds, adds and deletes, a new setting or model, the libraries it refuses, a failed request, and what it prints.
- `tests/test_knowledge_search.py`: the knowledge-base search: its results and usage, each question's own full-text query, and the vector channel.
- `tests/knowledge.py`: the fixture library, `ingest_library()`, and `embed_with_fake_vectors()`, which answers with `DeterministicFakeEmbedding`'s vector for each text.
- `tests/test_assistant_tools.py`: the assistant's tools on the seed catalog and the fixture library: the eval's listing cases as `list_catalog` checks, the filter rules and the cap, the seed's statistics, the error results, the trace, and the account's items only.
- `tests/test_assistant_agent.py`: the agent with a scripted model: the tool calls and their results, the grounding check, the clarifying question, the limits, the model's errors, what a run bills, the trace that a tracer gets, and the real client against a mocked OpenRouter, whose trace holds no key and no account.
- `tests/test_assistant_api.py`: `POST /api/assistant/messages` with a scripted model: the response, the conversation that reaches the model, the bodies it rejects, the error codes with their usage records, a failed tool, the log line, the trace under the request's ID, and, with the real client against a mocked OpenRouter, no transaction open during the run.
- `tests/assistant.py`: the seed catalog in an account, a tool context on the test database, the fixture library in the store, `ScriptedChatModel`, a `GenericFakeChatModel` that accepts tools and replays scripted tool calls, and `completion_with_tool_call()`, OpenRouter's answer with a tool call, for the real client.
- `tests/tracing.py`: `RecordingClient`, a stand-in for the LangSmith client, which records the runs that the tracer sends.
- `tests/fixtures/knowledge/`: the fixture library, two short documents.
- `tests/helpers.py`: builders for recognize requests and canned OpenRouter responses.
- `tests/items.py`: `ITEM`, a valid item body, and helpers for the item requests.
- `tests/photos.py`: images to upload, and helpers for the photo requests.
- `seed/`: the seed catalog, synthetic items and a few photos for a demo account and the evals. Its README holds the format and the rules. Never change an existing item ID, because the evals refer to them. `tests/test_seed_data.py` checks the data.
- `app/seed.py`: the command `uv run python -m app.seed`. `load_seed()` creates an account, loads the seed into it through the service functions of the item API, and embeds the items. Without a key, or when the request fails, it says so on stderr, and the backfill embeds them later. The token goes only to stdout. `tests/test_seed.py` loads the seed into the test database.
- `knowledge/`: the knowledge-base library, 15 Markdown documents of advice, each with a `title` and `tags` in its front matter. A model wrote them, and the author approved them before they were committed. A change to the advice needs the author's review too, because wrong care advice can damage belongings.
- `evals/recognition/`: the Stage 2 recognition eval. `images/` and `cases/` hold the photos and their ground truth, golden descriptions included, `scoring.py` the matching and the metrics, `run.py` the command, and `judge.py` the description judge. `results/` holds the committed results of the author's runs. `tests/test_eval_recognition.py` and `tests/test_eval_judge.py` test them offline.
- `evals/search/`: the Stage 4 search eval.
  - `cases/` holds the catalog queries and the duplicate pairs, which name seed items by ID, and the knowledge-base questions, which name sections of `knowledge/`. `ground_truth.py` reads them.
  - `capture.py`: the capture round, which recognizes the Stage 2 photos with `RECOGNITION_MODEL`. `captures/` holds its output, each captured item with the golden label that its box matches.
  - `database.py`: the throwaway Postgres that each run starts from the image in `compose.yaml`, and its migration. The eval imports nothing from `tests/`.
  - `scoring.py`: the metrics, and the records of the runs.
  - `run.py`: the command. It meters each call against `--max-cost-usd`, runs the phases, and writes `results/<date>-<hash>/`.
  - `tests/test_eval_search.py` checks the cases against the seed, the Stage 2 labels and the library, and tests the harness offline: the metrics, the capture round, each phase on the test database, and a whole run.
- `evals/assistant/`: the Stage 5 real-model checks.
  - `cases.json` holds the item of the checks, whose description carries an injected instruction, and the seven cases: each a question, the tool it expects, if any, the items or the document it expects, and its reply check. Items are named by their seed IDs, or by the check item's.
  - `run.py`: the command. It starts a throwaway database with `evals/search/database.py`, loads the seed and the item of the checks, ingests the library at `CHUNK_SETTING`, runs each case through `run_assistant()` with `--model`, judges the answer by rules, no model judge, meters the spend against `--max-cost-usd`, and writes `results/<date>-<hash>/`. With `LANGSMITH_API_KEY`, `evals_tracing()` traces each case into the project `<LANGSMITH_PROJECT>-evals`, with the case's ID in the metadata, and the run flushes the traces before it exits.
  - `tests/test_eval_assistant.py` checks the cases against the seed and the library, and tests the harness offline: the judging rules, the cases on the test database with the scripted model, the trace of each case, the checks' project, and a whole run.

## Rules

- **Configuration:** read settings only through `Settings`. Never read `os.environ` directly.
- **Local only:** bind the server to `127.0.0.1` in development. Anyone who reaches the API can create an account, unless `SIGNUP_PASSWORD` is set, and spend the OpenRouter credits, and nothing plans the limits of a public service. Only the image listens on every interface, behind Render's proxy, and going live waits for the gates in `docs/backlog.md`.
- **Authentication:** every route except `POST /api/accounts` and the health check depends on `current_account`, through a `CurrentAccount` parameter or in `dependencies`.
  - List `require_client_header` first in the route's `dependencies`, so the client header is checked before the token.
  - `tests/test_accounts.py` collects the routes from the app, and fails for any route that answers without a valid token.
- **Tests:**
  - Build the app with `create_app()` and settings from the `make_settings` fixture. Never construct `Settings` without `_env_file`, because that reads the real `backend/.env`.
  - Tests never reach the network. Mock every outbound request with respx, and use the dummy key from `conftest.py`. No test builds a `langsmith.Client`, which sends with `requests` from a thread of its own: a test of the tracing uses `RecordingClient` from `tests/tracing.py`, and `isolate_environment` in `conftest.py` removes LangSmith's own variables from the environment.
- **Recognition output:** `parse_recognition_response()` repairs what it can and drops only an unusable item, and `tests/test_recognition_validation.py` states the rules. A change to the prompt or the output schema is its own commit, and it gets an evaluation run, as [architecture.md](../docs/architecture.md#recognition-eval) describes.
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
  2. `ItemFields` in `app/catalog/schemas.py`, with the field's rules. The column must have the field's name, because `save_item()` maps the fields to the columns by name.
  3. the items in `seed/items.json`, if the field is required
  4. `openapi.json`, and the frontend types from `npm run api:types`
- **From Stage 4:** search and the assistant use LangChain, with `ChatOpenRouter` as the chat model ([ADR-0005](../docs/adr/0005-langchain-without-langgraph.md)).
  - Never import `langgraph`. LangChain's agents run on it internally, and that is fine. Graphs, interrupts and checkpointers are out of scope. Ruff's `banned-api` rule, TID251, fails on any import of it.
  - Build chat models with `build_chat_model()`, never with `ChatOpenRouter()` alone. The client it builds itself retries server errors for up to an hour, even with `max_retries=0`.
  - Recognition stays a direct `httpx` call.
  - Tracing is outside this ADR. LangSmith traces the assistant's runs when `LANGSMITH_API_KEY` is set, and nothing else ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). A tracer reaches a run only through `run_assistant()`'s `tracer`, from `build_tracing()`. The app never reads LangSmith's own environment variables, and `LANGSMITH_TRACING` stays unset, so that LangChain traces nothing on its own.
- **Recognition eval:** never run `python -m evals.recognition.run` or `python -m evals.recognition.judge`. Both spend OpenRouter credits, and only the author starts them. Never edit their results.
  - Import deepeval only in `judge.py`, after the lines that turn off its `.env` loading and telemetry. Without them, it copies `.env`, key included, into the environment. Its pytest plugin stays off in `pyproject.toml`.
- **Search eval:** never run `python -m evals.search.run` or `python -m evals.search.capture`. Both spend OpenRouter credits, and only the author starts them. Never edit their results or the captures.
- **Assistant checks:** never run `python -m evals.assistant.run`. It spends OpenRouter credits, and only the author starts it. Never edit its results.
- **Naming:** snake_case for modules, functions and variables, PascalCase for classes, SCREAMING_SNAKE_CASE for module-level constants.
