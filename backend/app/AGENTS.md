# AGENTS.md — backend/app

The modules at the top of `app/`, and its two small packages, `profile/` and `usage/`. Each larger package has an `AGENTS.md` of its own. [backend/AGENTS.md](../AGENTS.md) holds the backend's commands and rules, and this file never repeats them.

## Code map

- `app/main.py`: `create_app()`, the application factory. There is no module-level app, so imports have no side effects. There is no CORS: the app has one origin.
  - The lifespan builds the app's resources on `app.state`, the chats' models for each ID of `chat_model_ids()` among them, and runs the periodic jobs unless `PERIODIC_JOBS` is off.
  - `RequestLog` sets `request.state.request_id` and writes the log line once the response has ended, a stream's too.
  - `BodyLimit` refuses a body over `max_upload_bytes`, or over `max_import_bytes` on the import's path, with 413 `request_too_large`. It is a middleware because FastAPI reads the body before the dependencies check the client header and the sign-in.
  - `GET /api/health` needs no sign-in, and gives the status, the version and `SOURCE_URL`.
  - With `STATIC_DIR` set, FastAPI's docs pages are off, because their scripts come from a CDN that the site's policy refuses.
- `app/frontend.py`: the built frontend on the API's origin, only with `STATIC_DIR` ([ADR-0033](../../docs/adr/0033-one-image-with-sqlite.md)). `Frontend` answers what no route answers: a file of the build, `index.html` for a path outside `/api` whose last part has no dot, and 404 for the rest, every path under `/api` included. `serve_frontend()` makes it the router's default, so a route called with the wrong method keeps its 405. `SecurityHeaders` puts the Content Security Policy on every response, the API's too. `MEDIA_TYPES` names the build's content types, because the image has no table of them.
- `app/start.py`: the image's start, `python -m app.start`. `prepare()` reads the settings, drops to the image's user, logs the settings without a secret, and runs `MIGRATE` and `INGEST`, each in a process of its own, because Alembic's logging setup would silence the app's loggers. A failed migration stops the start; a failed ingestion only logs that the knowledge base is behind. Then uvicorn serves with one worker.
  - `StartSettings` requires the OpenRouter key, which `Settings` leaves optional, so one start logs a missing key and every wrong value together, by name, never by value.
  - The kernel drops a signal without a handler for the container's first process, so the start handles SIGTERM itself until uvicorn serves, and exits with 143. Its handler is set before the imports, which is why Ruff's E402 is off for this file.
- `app/periodic.py`: the periodic jobs ([ADR-0027](../../docs/adr/0027-periodic-jobs.md)), each run at start and then at its interval. A new job must be safe to run again after a failure halfway, and beside a request that does the same work. Add it to the lifespan's list in `app/main.py`.
- `app/responses.py`: `AsciiJSONResponse` and `ascii_event()`, JSON with every non-ASCII character escaped, because model output can hold lone surrogates, which UTF-8 cannot encode.
- `app/errors.py`: `ApiError`, `ErrorCode`, `FieldError`, `invalid_request()` for a validation that a route does itself, and `error_responses()`.
- `app/schemas.py`: `ApiModel`, the base of the API models, with camelCase JSON keys, `StrictApiModel`, `Usage`, `IsoDate` and `unix_ms()`. The API's times are Unix milliseconds.
- `app/dependencies.py`: `SettingsDep`, `HttpClientDep` and `UsageRecorder`. A usage record that cannot be written adds `usage_record_error` to the log line, and the request still succeeds. The dependencies that guard the routes are in `app/auth/dependencies.py`.
- `app/request_limit.py`: the limit of the requests that call a model, per account, in a sliding minute, kept in the process. `within_request_limit()` refuses a request beyond it with 429 `rate_limited`, and counts no refused request. Every route that calls a model lists it after `require_client_header`, the import of a catalog included for its embeddings; the saves' embeddings count against nothing. `tests/test_request_limit.py` lists the routes.
- `app/uploads.py`: `ImageUpload` and `read_image()`, the checks of every image upload, with `detect_image_type()` by magic bytes.
- `app/openapi_export.py`: writes `openapi.json`.
- `app/config.py`: `Settings`, read from the environment and `backend/.env`. [docs/settings.md](../../docs/settings.md) has every setting with its default.
  - The model settings take any OpenRouter ID: nothing lists the accepted models. `DEFAULT_CHAT_MODEL` is also the model whose tunings a model without its own runs on. The same ID in `chat_model` and `thorough_chat_model` offers no choice of mode ([ADR-0038](../../docs/adr/0038-quick-and-thorough-chats.md)).
  - `base_url` is kept as its origin as a browser writes it, an international name in its IDNA form, because it is the one origin that may answer a passkey ceremony. `passkey_rp_id` is its host.
  - `app_version()` reads `pyproject.toml`, which `scripts/release.py` writes ([ADR-0035](../../docs/adr/0035-releases-and-versions.md)). `REPOSITORY_URL` is the one place in the backend that names the repository.
  - `max_import_bytes` bounds both the import's body and what its archive holds unpacked, beside `catalog.json`.
  - A relative `data_dir` or `static_dir` is taken from `backend/`.
- `app/db.py`: the database, one SQLite file ([ADR-0033](../../docs/adr/0033-one-image-with-sqlite.md)): `Base`, `UtcDateTime`, `create_engine()`, `lock_database()`, `SessionmakerDep` and `SessionDep`. Each connection gets a busy timeout, WAL mode and the foreign keys on, and errors hold no query parameters. A background task opens its own session from the factory.
- `app/models.py`: the ORM models, one per table, which `migrations/env.py` imports for Alembic.
  - `Account` holds the name, `name_key`, the name as the instance compares it, and the password's hash ([ADR-0034](../../docs/adr/0034-password-accounts-and-an-instance-key.md)). `Item.number` comes from `last_item_number`, and is never reused ([ADR-0019](../../docs/adr/0019-item-handles.md)).
  - A sign-in stores only its secret's SHA-256.
  - `Item`'s ID is the client's, unique only within the account. `payload` is one JSON column of the fields that a client sets, but the container, with the functions. `thumbnail`, `embedding` and `function_embeddings` are deferred, so only their readers load them. `Item.notes` is a view: the writes go through `app/catalog/notes.py`.
  - A JSON column notices only a value that is set, never one changed in place, so a write sets a new dict or list.
  - The foreign keys of `Note` and of `PairVerdict`, a judge's verdict on a pair ([ADR-0036](../../docs/adr/0036-decluttering-in-the-chat.md)), to `items` include the account, so a row never points into another account, and an item's deletion takes them.
  - `AssistantMessage` is keyed by the account and the client's ID. `AssistantSummary`'s revision rises with each write, so a fold that another overtook writes nothing.
  - `PhotoDeletion` has no foreign key, because it outlives its account, and never reuses an ID, because the queue deletes its rows by ID.
- `app/profile/`: `GET` and `PUT` on `/api/profile`, the notes about the person, over `read_notes()` and `replace_notes()` of `app/catalog/notes.py` with no item. There is no service.
- `app/usage/`: `GET /api/usage`. `record_usage()` writes one row per billed call under its `UsageKind`, a failed call's too. `with_usage()` hands a call's usage to a recorder, on success and on a billed failure.
- `app/commands.py`: what the five commands share. `open_command()` opens a run's resources after `run_as_image_user()`, which as root in the image gives the data directory to the image's user and drops to it, so a command run with `docker compose exec` writes nothing that the server cannot. `report_failure()` words a stopped run.
- `app/seed.py`: `uv run python -m app.seed`. `load_seed()` creates an account outside the rules of sign-up, saves the seed through the item API's service functions, and embeds it. When an embedding fails it says so on stderr, and the backfill embeds the rest.
