# Stage 3 — Accounts and catalog storage on the server

**Status:** 3a Done, 3b Done · **Depends on:** Stage 1 · **Decisions:** [ADR-0006](../adr/0006-token-accounts.md), [ADR-0007](../adr/0007-postgres-pgvector.md), [ADR-0008](../adr/0008-server-catalog.md)

## Goal

Move the catalog to the server, so that search (Stage 4) and the assistant (Stage 5) can use it. Each catalog belongs to an anonymous token account.

There are no users or stored catalogs yet, so nothing is migrated from browsers. The stage has two parts. 3a builds accounts, the storage and the API against seed data. 3b adds account deletion, and documents the backup and the lost token.

## 3a — Accounts, item model, CRUD API, seed data

### Scope

**In scope:** token accounts, Postgres with migrations, the item and photo API with normalization and thumbnails on the server, usage records, seed data, and the frontend's switch from Dexie to the API.

**Out of scope:**

- export and import through the API, token rotation, account deletion and limits (3b) *(Since 2026-09-27, 3b keeps only account deletion. The daily limit left it on 2026-09-28.)*
- the `vector` extension, embeddings and search (Stage 4)
- offline writes and sync ([ADR-0008](../adr/0008-server-catalog.md))
- moving browser catalogs to the server. None exist, and the old IndexedDB database stays untouched in browsers.
- any non-local deployment

### Downloads

The author approves these before step 7 of the commit sequence. Steps 1–6 and 14 need no downloads.

| What | Kind | Why |
|------|------|-----|
| `sqlalchemy[asyncio]` 2.x, which pulls in `greenlet` | Python, runtime | async ORM and Core |
| `asyncpg` | Python, runtime | Postgres driver |
| `alembic` | Python, runtime | migrations |
| `pillow` | Python, runtime | decoding uploads, making thumbnails |
| `testcontainers`, which pulls in `docker` | Python, dev | a throwaway Postgres for each test session |
| `pgvector/pgvector`, with pgvector 0.8 or later | Docker image | the database, pinned by tag and digest when first pulled |
| `testcontainers/ryuk` | Docker image | testcontainers pulls it on first use to remove containers left by a crashed test run |

The frontend needs no new packages. Async tests use the pytest plugin that ships with `anyio`, which is already installed.

### 3a.1 Database and configuration

- **`backend/compose.yaml`:**
  - One `db` service with the pinned image, the user and database `loot_explorer`, and a named volume.
  - It publishes port 5432 on `127.0.0.1` only.
  - `POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?…}` is interpolated from `backend/.env`, which Compose reads on its own. The service has no `env_file`, so the OpenRouter key never reaches the container.
  - Postgres 18 images keep their data under `/var/lib/postgresql`. Mount the volume where the pinned image's documentation says.
- **Settings** in `app/config.py`:

  | Variable | Default | Notes |
  |----------|---------|-------|
  | `DATABASE_URL` | `postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer` | Never holds a password. The app rejects a URL that contains one. |
  | `POSTGRES_PASSWORD` | none | A `SecretStr`, shared by Compose and the app |
  | `PHOTO_DIR` | `data/photos` | Relative to `backend/`. `backend/data/` is gitignored. |

  - **Why the password is separate:** Compose needs the password on its own, so one variable serves both, and the two cannot drift apart. The URL then holds no secret and may appear in docs, logs and error messages.
  - `Settings` sets `hide_input_in_errors`, so a validation error never echoes a value.
  - The app refuses to start without `POSTGRES_PASSWORD` and names the variable in the error. The check runs in the lifespan, so importing `app.main` and exporting OpenAPI still work without a `.env`.
  - `.env.example` gains empty `DATABASE_URL`, `POSTGRES_PASSWORD` and `PHOTO_DIR` entries. The author adds a generated password to `backend/.env`. Agents never edit that file.
- **Engine and sessions** in `app/db.py`:
  - The lifespan creates one `AsyncEngine` and one `async_sessionmaker`, and disposes of the engine on shutdown. Importing the app opens no connection.
  - A `get_session` dependency gives each request one session. Each write endpoint commits once, so a request's writes land together or not at all.
  - Sessions use `expire_on_commit=False`, and queries load what they need explicitly, because async SQLAlchemy cannot lazy-load.
- **Migrations:**
  - Alembic lives in `backend/migrations/`, with `alembic.ini` in `backend/`. `env.py` builds the URL from `Settings`, so no password ever appears in `alembic.ini`.
  - `uv run alembic upgrade head` applies the migrations. The app never migrates on startup.
  - *(On 2026-09-27, the migrations of Stages 3 and 4 were squashed into one, `Create the schema`. No database held data yet, and one file now shows the whole schema.)*
  - 3a creates relational tables only. Stage 4 adds the `vector` extension and the embeddings table.
- **Backups until 3b:** `pg_dump` plus a copy of `PHOTO_DIR`, both taken while the backend is stopped, so that they match. The backend README gives the commands for both, and for restoring into a fresh database. *(Since 2026-09-27, when the export and import left 3b, this is the backup, full stop.)*
- **Tests:**
  - A session-scoped fixture starts the image named in `compose.yaml` with testcontainers, so tests and development always use the same image. It runs the migrations once.
  - The container starts only when a test needs the database. The recognition and parity tests still run without Docker.
  - Each test runs inside a transaction that is rolled back at the end. The app's session joins it through a dependency override with `join_transaction_mode="create_savepoint"`, so the app's commits become savepoints.
  - Each test gets its own temporary `PHOTO_DIR`.
  - Async tests use anyio's pytest plugin with `httpx.AsyncClient` over `ASGITransport`, and enter the app's lifespan explicitly. Starlette's `TestClient` would run the app on a second event loop, which asyncpg connections do not allow.
  - A migration test runs Alembic's `check`. It fails when a model changes without a migration.
  - `uv run pytest` needs Docker but no `.env`.

### 3a.2 Accounts and authentication

- **`POST /api/accounts`** returns 201:

  ```json
  { "token": "saccus_…", "createdAt": 1790208000000 }
  ```

  - The token is `saccus_` followed by `secrets.token_hex(16)`. This response is the only place it ever appears.
  - The server stores the token's SHA-256 digest as `bytea`, with a unique index. The account's UUID stays internal and is never returned.
- **`GET /api/accounts/me`** returns 200 with `{ "createdAt": 1790208000000, "itemCount": 12 }`. The frontend uses it to check an entered token, and in Settings.
- **Authentication:**
  - A dependency reads `Authorization: Bearer <token>`. Every endpoint requires it except `POST /api/accounts` and the health check. This now includes `POST /api/recognize`.
  - A missing header, a malformed token and an unknown token all get 401 `unauthorized` with `WWW-Authenticate: Bearer`. A token that does not match `saccus_[0-9a-f]{32}` is rejected before any database query.
  - Every query filters by the account. Another account's item gets the same 404 as a missing item, so an ID reveals nothing.
  - The OpenAPI schema declares the bearer scheme, so the published contract shows which endpoints need a token.
- **`X-Requested-With: saccus`** stays required on every endpoint except the health check, and is checked before the token. `POST /api/accounts` has no token to protect it, and one rule for every endpoint is simpler than two.
- **CORS:** the methods `GET`, `POST`, `PUT` and `DELETE`, and the headers `Authorization`, `Content-Type` and `X-Requested-With`.
- **Logs:**
  - A logging filter on the app's handlers and on uvicorn's replaces anything that matches `saccus_[0-9a-f]{32}` with `saccus_<redacted>`. It is the second line of defense. The first is that tokens never reach a URL or a message.
  - The request log line gets no account ID, so the logs never pair an IP address with an account ([ADR-0006](../adr/0006-token-accounts.md)).
- **Secret scan:** step 2 adds the token pattern, and a pattern for database URLs that contain a password, to the pre-commit scan in `AGENTS.md`.

### 3a.3 Schema

Times in the API are Unix milliseconds, as in the frontend today.

**`accounts`**

| Column | Type | Notes |
|--------|------|-------|
| `id` | `uuid` | primary key |
| `token_hash` | `bytea` | unique |
| `created_at` | `timestamptz` | |

**`items`**

| Column | Type | Notes |
|--------|------|-------|
| `account_id` | `uuid` | references `accounts` with `ON DELETE CASCADE` |
| `id` | `uuid` | generated by the client. The primary key is `(account_id, id)`. |
| `creation_time`, `last_edited_time` | `bigint` | set by the server |
| `name`, `description`, `color`, `material`, `category` | `text` | |
| `tags` | `text[]` | |
| `purchase_date` | `bigint` | `-1` means unknown |
| `purchase_price`, `annual_upkeep`, `days_between_uses`, `weight` | `double precision` | |
| `dimensions_cm` | `jsonb` | width, height and depth in centimeters |
| `stored_in` | `text` | `''` means no container. No foreign key, as today. |
| `is_container` | `boolean` | |
| `thumbnail` | `bytea` | JPEG, nullable |
| `photo_file`, `photo_type` | `text` | the photo's file name and MIME type, nullable |

- The text fields are plain columns, so Stage 4 can add a generated `tsvector` column over them.
- Item IDs are unique within an account, not globally. A 3b backup can then be restored into a new account while the old account still exists. *(The export and import left 3b on 2026-09-27, and a dump restores into a fresh database. The uniqueness stays as it is.)*

**`usage_records`**

| Column | Type | Notes |
|--------|------|-------|
| `id` | `bigint` | identity |
| `account_id` | `uuid` | references `accounts` with `ON DELETE CASCADE` |
| `created_at` | `timestamptz` | |
| `kind` | `text` | `recognition` for now |
| `model` | `text` | |
| `prompt_tokens`, `completion_tokens`, `total_tokens` | `integer` | |
| `cost_cents` | `double precision` | |
| `error_code` | `text` | nullable. Set when a billed request failed. |

### 3a.4 Item API

| Method and path | Success | Notes |
|-----------------|---------|-------|
| `GET /api/items` | 200 `{ "items": [Item, …] }` | Ordered by ID, as Dexie returns them. Thumbnails are inline. |
| `GET /api/items/{id}` | 200 `Item` | |
| `PUT /api/items/{id}` | 201 when created, 200 when replaced | The body is an `ItemInput`. Returns the `Item`. |
| `DELETE /api/items/{id}` | 204 | Also deletes the photo, and clears `storedIn` references to the item. A missing item also gets 204, as Dexie's delete does. |
| `PUT /api/items/{id}/photo` | 200 `Item` | Multipart field `image`. The item must exist. No other field changes, `lastEditedTime` included. |
| `GET /api/items/{id}/photo` | 200 with the image bytes | The stored MIME type and `Cache-Control: private, no-store`. 404 when the item has no photo. |

- **Why `PUT` instead of `POST` and `PATCH`:** `saveItemWithPhoto()` is an upsert keyed by a UUID the client generates, and `PUT` keeps exactly that. A retried save is harmless: the item ends up the same, and only `lastEditedTime` moves, as on every save in the frontend today. No caller needs a partial update, because every save sends the whole item.
- **`Item`** uses the frontend's field names. `thumbnail` is a `data:image/jpeg;base64,…` URL or `null`. An example, with a made-up ID:

  ```json
  {
    "id": "3f6c2a8e-5b1d-4c7a-9e2f-8a4b6d1c0e57",
    "creationTime": 1790208000000,
    "lastEditedTime": 1790208000000,
    "name": "Canvas tote bag",
    "description": "Natural canvas shopping tote with long handles",
    "tags": ["tote", "canvas", "shopping"],
    "color": "beige",
    "material": "canvas",
    "purchaseDate": -1,
    "purchasePrice": 12,
    "annualUpkeep": 0,
    "daysBetweenUses": 7,
    "storedIn": "",
    "isContainer": false,
    "category": "bags",
    "weight": 0.3,
    "dimensionsCm": { "width": 38, "height": 42, "depth": 2 },
    "thumbnail": "data:image/jpeg;base64,…"
  }
  ```

- **`ItemInput`** is `Item` without `id`, `creationTime`, `lastEditedTime` and `thumbnail`. *(The `detected` snapshot of the recognized values, which `Item` carried and `ItemInput` took optionally, was removed on 2026-09-27: nothing read it. The `orientation` went the same day: nothing showed it. So did the seasonal `usageFrequencyInput`: the cost model reads only `annualUsageFrequency`, and the months were editor state. The `isPresent` flag went too: a present is an item with a price of 0. And the `longDescription` was merged into the `description`: one text of 3–5 sentences, which the item page shows in full. On 2026-09-28, `annualUsageFrequency` was renamed `daysBetweenUses`, which says what it holds, with the same values: the days between two uses, and 0 for never. The same day, the `size` went, and the `volumeEstimate` became `dimensionsCm`, the width, height and depth in centimeters, without the compressibility and the confidence. `purchaseDateInput` went too: the editor keeps whether the date is exact, approximate or unknown as its own state, and the item stores only the date. The initial migration was edited in place, because no database holds data that must survive.)*
  - **Create:** the server sets both times.
  - **Replace:** the server keeps `creationTime` and sets `lastEditedTime`.
  - **Validation** returns 400 `invalid_request` for unknown fields, wrong types, unknown enum values, NaN or infinite numbers, and strings over the safety limits. It also rejects integers that a JavaScript number cannot hold exactly, and text that Postgres cannot store: NUL characters and unpaired surrogates. *(Since 2026-09-27, the error's `details` list every problem with the field and the code of the rule it broke, such as `missing`, `string_too_long`, `literal_error` or `nul_character`, one code per rule.)*
    - The models are strict: `true` is not a number, and `"5"` is not a number.
    - `category` uses the enum that `openapi.json` already publishes for recognition. `color` and `material` stay free strings, as in `db.ts`. *(`size` and `compressibility` used their enums too, until both went on 2026-09-28.)*
    - The safety limits sit far above what the form produces: 200 characters for `name`, 2,000 for `description`, 100 for `color`, `material` and `storedIn`, and at most 50 tags of 100 characters each.
    - Recognition clips its text to the same limits, so a recognized item always fits them. The item API takes the shared ones from `app/recognition/constants.py`.
  - **Normalization:** values of the right type go through the ported `normalizeItem()` (3a.6). A negative price becomes 0, `annualUsageFrequency` snaps to an option, and `storedIn` never points to the item itself. *(Since 2026-09-27, the server validates instead: a negative price, upkeep, weight or dimension, a usage frequency that is not one of the options, and a `storedIn` that is not an item ID or is the item's own get 400 `invalid_request`, each problem with a code of its own. The stored values are what the client sent, upkeep unrounded.)*
- **Errors:** two new codes, `unauthorized` (401) and `not_found` (404). Step 4 first moves the error model out of `app/recognition/` into `app/errors.py`, without changing `openapi.json`.
- **Adding an item field** now also touches the backend: the ORM model and an Alembic migration, the API schema, the normalizer and its golden cases *(since 2026-09-27, the field's rules in the API schema instead)*, and `npm run api:types`. `backend/AGENTS.md` gets that checklist, and the frontend checklist points to it.

### 3a.5 Photos

- **Upload checks:** the same size limit (`MAX_UPLOAD_BYTES`, 413) and magic-byte check (JPEG, PNG, GIF or WebP, else 415) as `POST /api/recognize`. Pillow must then decode the file, or the upload gets 415. An image over 25 megapixels gets 413 before it is decoded, which also stops decompression bombs.
- **Stored photo:** the uploaded bytes, unchanged. The frontend already sends a canvas-encoded JPEG crop, which carries no EXIF data ([ADR-0006](../adr/0006-token-accounts.md)).
- **Thumbnail:** Pillow applies the EXIF orientation, converts to RGB, fits the image into 256 × 256 without enlarging it, and encodes a JPEG at quality 80. This matches `resizeImage(photo, 256)` in the frontend.
- **One module,** `app/catalog/photos.py`, owns every file operation. Files live at `PHOTO_DIR/<account id>/<random name>.<ext>`, and no part of a path comes from the client. A later move to object storage changes only this module.
- **Replacing a photo:** write the new file under a temporary name and rename it into place, update the row and commit, then delete the old file. If the commit fails, the new file is deleted instead. A crash can leave an orphaned file, but never a row without its file.
- **Deleting an item:** delete the row and commit, then delete the file.
- Pillow and file access run in a worker thread, so they never block the event loop.

### 3a.6 Normalization parity

*(On 2026-09-27, the port, its golden cases and the export script were removed: the server validates the item fields instead of normalizing them (3a.4), and the frontend trusts what the API returns, so neither side normalizes on read. The domain helpers stay only where a form parses its inputs.)*

- The backend normalizes on write with a port of `normalizeItem()` from `frontend/src/itemStore.ts`, and of the domain normalizers it calls.
- **Golden fixtures,** as in Stage 1:
  - `frontend/scripts/exportNormalizationGolden.mjs` loads the TypeScript modules through Vite's SSR loader, runs every case, and writes `backend/tests/fixtures/golden/normalization_cases.json`.
  - It stubs `Date.now()`, because `normalizeItem()` falls back to it for `lastEditedTime`.
  - The cases hold only JSON values, because nothing else can reach the API.
  - The script stays after 3a, because the frontend keeps normalizing on read. A change to a normalizer on either side regenerates the fixtures and updates the other side in the same commit.
- **The cases cover:**
  - unknown enum values
  - negative prices
  - rounding of `annualUpkeep`, including halves
  - usage frequencies within 0.01 of an option and just outside it
  - incomplete volume estimates, and confidence outside 0–1
  - `storedIn` with surrounding whitespace, and equal to the item's own ID
  - the `lastEditedTime` fallbacks
  - the legacy `isDead` field
- **Python:** `app/catalog/normalization.py` reuses the enums in `app/recognition/constants.py` and the helpers in `app/recognition/js_compat.py`. These JavaScript semantics need care:
  - `Math.round()` rounds halves toward +∞. Python's `round()` rounds them to even.
  - Python's `bool` is a subclass of `int`, but `Number.isFinite(true)` is false.
  - `String.prototype.trim()` strips a different set of characters than `str.strip()`.
  - `Array.prototype.find()` returns the first match, so the order of the options matters.

### 3a.7 Usage records

- `POST /api/recognize` writes one `usage_records` row for each request the provider billed, including billed failures. Requests without usage write nothing, as the frontend does today. A failure to write the row is logged and does not fail the recognition response.
- **`GET /api/usage`** returns 200:

  ```json
  {
    "requestCount": 3,
    "totalTokens": 12345,
    "totalCents": 0.42,
    "firstRequestAt": 1790208000000,
    "lastRequestAt": 1790211600000
  }
  ```

  Both times are `null` while there are no records.
- The frontend stops writing the `ai-requests` table, and Settings → AI statistics reads `/api/usage`. Old browser statistics are not migrated.
- **Why in 3a:** the 3b quotas and spending budget need records on the server, and Stages 4 and 5 add embedding and chat calls to the same table. A catalog used from two devices would otherwise also have two partial statistics. *(No limit uses the records any more: the quotas and the budget left 3b on 2026-09-27, and the daily limit on 2026-09-28.)*

### 3a.8 Seed data

- **`backend/seed/items.json`:** about 50 synthetic items in the `ItemInput` shape, with fixed UUIDs, so the Stage 4 eval can name its expected results. The set includes:
  - every category at least once
  - containers, and items stored in them
  - near-duplicates, such as two black T-shirts, for the Stage 4 duplicate check
  - unknown purchase dates and never-used items
- **`backend/seed/photos/<id>.jpg`:** a few photos, cropped from the synthetic eval photos in `backend/evals/recognition/images/`.
- **`uv run python -m app.seed`** creates a new account, loads the seed through the same service functions as the API, and prints the token to stdout once. It never logs the token.
- A test loads the seed into the test database.

### 3a.9 Frontend

- **API client** in `src/api/client.ts`:
  - One place adds `X-Requested-With` and `Authorization` to every request.
  - It turns error responses into a typed `ApiRequestError` with the status and `code`, and a failed `fetch` into a "server unreachable" error.
  - `recognitionApi.ts` moves onto it.
- **Start screen** in `src/features/account/`, shown instead of the routes while no token is stored:
  - **"Create a new catalog"** calls `POST /api/accounts` and stores the token at once, so closing the tab loses nothing. The screen shows the token in a password field with show and copy buttons, says that a lost token cannot be recovered, and continues only after the user confirms they saved it.
  - **"I have a token"** checks the format locally, then calls `GET /api/accounts/me`, and stores the token only if the server knows it.
  - Both views are forms with a hidden username field and matching `autocomplete` values, so password managers offer to save and fill the token.
  - Copying falls back to selecting the text where the Clipboard API is unavailable, such as over plain HTTP from `npm run dev-host`.
- **Rejected token:** any 401 brings back the start screen with a notice, and the stored token stays in the "I have a token" field. The rejected state lives in memory only, in `src/api/authState.ts`, because the settings store persists all its state.
- **Token storage:** `accountToken` in `useUserStore`, with a version bump from 9 to 10 and a migration.
- **Settings:**
  - A new Account section shows the token, hidden, with show and copy buttons, plus the creation date and the item count. Sign out warns that the catalog cannot be reached without the token, then removes the token and clears the query cache.
  - The Storage section is removed, with its IndexedDB export, import and usage figures. 3b brings export and import back through the API. *(Not any more: the export and import left 3b on 2026-09-27.)*
  - The developer tool that clears all items is removed too. Deleting a whole catalog becomes 3b's account deletion.
  - AI statistics read `GET /api/usage`.
- **Catalog switch,** in three steps:
  1. **Queries over Dexie:** TanStack Query hooks in `src/itemQueries.ts` replace `useLiveQuery`, while their query functions still call `itemStore.ts`. Writes invalidate the item queries. The query client moves to `src/api/queryClient.ts`, so that sign-out and the 401 handler can clear it.
  2. **The API underneath:** `itemStore.ts` calls the API, for items and photos in the same step. Its signatures change only where the API needs it: `getItemPhoto()` returns the data URL, `saveItemWithPhoto()` is told whether the item is already stored, which sets the order of its two requests, and the functions that read many full photos are gone.
     - Full photos are fetched with the token and kept as data URLs, which crop, rotate and save already use. [ADR-0006](../adr/0006-token-accounts.md) mentions blob URLs. Data URLs meet the same need, and there are no object URLs to revoke.
     - The save hook uploads the photo only for a new item, or when the photo differs from the cached one. An empty photo leaves the stored photo alone. No caller removes a photo today.
     - Full photos have query keys outside the item prefix, so that saving an item's fields does not download its photo again.
     - The item list and the capture screen's similar items use thumbnails. The capture screen no longer loads every full photo, which `calculateItemSameness()` never used.
     - A failed load shows a retry button. A failed save keeps the form open and shows an error.
     - The query client retries network errors and 5xx responses, never 4xx.
  3. **Delete Dexie:** remove `dexie`, `dexie-react-hooks`, the Dexie instance and the `ai-requests` logging. The types stay, and `db.ts` is renamed to `itemTypes.ts` in a commit of its own. The old Dexie database stays in browsers untouched.
- **Guardrail:** a Biome `noRestrictedImports` rule forbids `@supabase/*` imports ([ADR-0007](../adr/0007-postgres-pgvector.md)).
- **Playwright:** this plan asks for two specs. Both mock the API with `page.route`, so they need no backend.
  - `tests/capture-recognition.spec.ts` stores a token generated at run time through `addInitScript`, and mocks the item endpoints the capture screen calls. Its statistics test mocks `GET /api/usage`.
  - The new `tests/account-start.spec.ts` covers creating a catalog, entering a known and an unknown token, and the notice after a 401.

### 3a.10 Backend tests

- **Isolation:** account B gets 404 for account A's items and photos, and its list and usage stay empty.
- **Authentication:** every protected route answers 401 without a token, with a malformed token, and with an unknown one. The test collects the routes from the app, so a new endpoint cannot skip authentication unnoticed.
- **Logs:** no token appears in the captured log output, uvicorn's access log included.
- **Files:** deleting an item and replacing a photo leave exactly the expected files.
- **Photos:** rejected types and sizes, the pixel limit, and the thumbnail's size and format.
- **Parity:** the normalizers against the golden fixtures.
- **Migrations:** an upgrade from an empty database, and `alembic check`.
- **Contract:** `openapi.json` is up to date, as in Stage 1.
- **Seed:** the seed loads.

### Commit sequence

Each step is pushed when it is done. A step may take more than one commit, because moves and renames stay separate from behavior changes.

Steps 8 to 12 change only the backend. Between steps 8 and 13, the branch's frontend therefore gets 401 from recognition, because it sends no token yet. `main` gets the stage in one merge, after step 16.

1. Detail this plan.
2. Extend the pre-commit secret scan in `AGENTS.md`.
3. Add the Biome `@supabase/*` restriction.
4. Move the error model and the shared API models out of `app/recognition/` into `app/errors.py` and `app/schemas.py`, and rename `RecognitionError` to `ApiError`. Neither behavior nor `openapi.json` changes.
5. Export the golden normalization fixtures.
6. Port the normalizers, with parity tests.
7. Postgres foundation: dependencies, `compose.yaml`, settings, engine, Alembic and test fixtures.
8. Accounts and authentication, `POST /api/recognize` included.
9. Item model, migration and API, with `itemCount` in `GET /api/accounts/me`, the `not_found` code, and `PUT`, `DELETE` and `Content-Type` in CORS.
10. Photos: the photo columns, `thumbnail` in `Item`, and the photo routes.
11. Usage records and `GET /api/usage`.
12. Seed data and the seed command.
13. Frontend: API client, start screen, settings v10, Account section, and the two specs.
14. Frontend: TanStack Query hooks over Dexie.
15. Frontend: items, photos and usage through the API.
16. Frontend: delete Dexie, the Storage section and the clear-items tool, and rename `db.ts`.

### Changes from the proposal

- **`PUT /api/items/{id}`** replaces `POST /api/items` and `PATCH`, for the upsert semantics of `saveItemWithPhoto()` and harmless retries.
- **`POSTGRES_PASSWORD`** is a variable of its own, and `DATABASE_URL` holds no secret.
- **Usage statistics** move to the server (3a.7).
- **Settings → Storage** and the clear-items tool are removed in 3a, instead of staying until 3b.
- **Full photos** are data URLs, not blob URLs.
- **`X-Requested-With`** stays required next to the token.
- **The capture screen's similar items** show thumbnails instead of full photos.
- **`DELETE`** answers 204 for a missing item.
- **There is no endpoint that deletes only a photo.**

### Known limits

- The list returns every thumbnail inline. At 10–20 KB of base64 each, 500 items make a response of several megabytes. Pagination or a separate thumbnail endpoint can follow when a catalog grows that large.
- An item and its photo are written by two requests. A new item is created before its photo, so a failed upload leaves it without the photo. A stored item gets its new photo first, so a failed item write leaves the new photo with the old fields. Either way the UI reports the error, and saving again repairs it.
- A crash between a commit and a file deletion leaves an orphaned file, which can be a deleted item's photo. It stays on disk until the 3b sweep deletes it. *(The sweep left 3b on 2026-09-27. Such a file stays until the operator deletes it by hand.)*
- Two devices that edit the same item overwrite each other. The last save wins, without a warning. A version check needs a way to show the conflict in the UI, and the [backlog](../backlog.md#edit-conflicts-between-devices) holds it.
- The API checks `storedIn` only against the item's own ID, as the frontend does. It can name a missing item or an item that is not a container, and two containers can name each other.
- Recognition passes NUL characters and unpaired surrogates in the model output through, and the item API rejects them. Such an item cannot be saved until the user edits the text. Dropping them in recognition would be a deliberate parity change.

### Outcome

Done on 2026-09-25, in the commit sequence above.

- **The local check:** a scripted browser run went through the whole stack, on a separate Compose project that it removed afterwards.
  - It created a catalog on the start screen and captured four items with one real recognition request, which cost about $0.004. Then it edited, rotated and deleted items, with reloads in between.
  - A second browser entered the token and got the same items and photos. The seed account showed its 56 items and 8 photos.
  - After each write, the photo files matched the records. No request URL and no line of the backend log held a token.
- **A fresh clone:** its `backend/` passed `uv sync`, `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` without a `.env`.

## 3b — Backup, account deletion

*(Narrowed on 2026-09-27. Until then, 3b was to add export and import through the API with a byte-for-byte round trip, token rotation, a sweep of orphaned photos, and the limits of a public service: account creation per IP address, an invite code, storage quotas per account, a daily spending budget, and 429 for each. The course requires no deployment, and [debt.md](../debt.md) allows none before D3, so all of that served a deployment that this project does not plan. What stays is what the author's own machine needs, and the one limit that the course's optional rate-limiting task asks for.)*

*(Narrowed again on 2026-09-28. The daily limit left the stage: the author decided to run without a limit for now, and the [backlog](../backlog.md#a-daily-limit-per-account) keeps the limit with its design. What stays is account deletion, and the documentation of the backup and of the lost token.)*

*(Detailed on 2026-09-28, in the sections after the bullets. The bullets stay as the record of what was proposed.)*

- **Backup:** `pg_dump` plus a copy of `PHOTO_DIR`, both taken while the backend is stopped, as the backend README has described since 3a. There is no export or import through the API. A dump restores the whole database into a fresh one, accounts included, so the same token opens the restored catalog.
- **Account deletion:** `DELETE /api/accounts/me` deletes the account with its items, photos, embedding entries and usage records. Settings offers it next to sign-out, behind a confirmation that names the item count. Since 3a removed the clear-items tool, this is the only way to empty a catalog, and it is the answer to "how deletion works" in D3.
- **Lost tokens:** there is no recovery. A lost token means a lost catalog, and the UI says so when it creates the account ([ADR-0006](../adr/0006-token-accounts.md)). The server stores only the token's hash, so not even the operator can read a token back.
- **A daily limit:** each account may make a set number of requests that call a model per day: recognition, the embeddings of saved items, the duplicate check and, from Stage 5, the assistant. The usage records of 3a count them, and the number is a setting. A request over the limit returns 429 with an error code of its own, which the frontend explains. This is the course's optional rate limiting ([course.md](../course.md)). The hard cap on spending stays the key itself: its small prepaid balance, as Stage 1 decided. The records cannot cap spending alone: a request that times out after the provider billed it leaves no record, and concurrent requests pass the check together. *(Left the stage on 2026-09-28, for the backlog.)*
- **Privacy (D3):** write the ADR before any deployment beyond the author's machine. The data is pseudonymous rather than anonymous ([ADR-0006](../adr/0006-token-accounts.md)). D3 blocks a deployment in [debt.md](../debt.md), and none is planned.

### Scope

**In scope:** `DELETE /api/accounts/me`, the Settings action that calls it, the tests of both, and the documentation of the backup and of the lost token.

**Out of scope:** the daily limit ([backlog](../backlog.md#a-daily-limit-per-account)), token rotation, export and import, recovery, and anything a deployment would need ([debt.md](../debt.md)).

### 3b.1 Account deletion

- **`DELETE /api/accounts/me`** answers 204. It needs the token like every other route, and the client header first. It deletes the account's row, and the foreign keys delete its items, their embedding entries and its usage records with it, as the 3a schema already cascades. No migration.
- **The photo files** go after the commit, as an item's photo does: `photos.delete_account_photos()` removes the account's directory under `PHOTO_DIR`, in a thread, and a missing directory is no error. A failed removal after the commit leaves orphaned files and an error without the path, never an account whose token still works.
- **The token stops working at once,** because every request looks the token's hash up. There is no grace period and no way back.
- **Tests,** in `tests/test_accounts.py`: an account with an item, its photo, its embedding entry and a usage record is deleted, and only another account's rows and files remain; its token gets 401 at once; an account without photos deletes cleanly; a failed directory removal keeps the files and names no path. The tests that collect every route cover the new one: 401 without a token, 403 without the client header, the security scheme in the contract.
- **The contract:** `openapi.json` and the frontend's generated types change, without a new error code.

### 3b.2 Settings

- **A "Delete catalog" button** next to sign-out, disabled until the account has loaded, because the confirmation names the item count: "This permanently deletes the catalog with its N items, their photos and the AI statistics. The token stops working at once."
- **On success** the app goes to the hub and signs out, which clears the token and the cache, so the start screen shows and the next catalog opens at the hub. **On failure** an alert says so, and the page stays.
- **One spec** in `tests/account-start.spec.ts`: the confirmation shows the item count, the request goes out with the token, the start screen comes back, and the stored token is gone.

### 3b.3 Documentation

- **Backup:** the backend README already describes the dump and the copy of the photos, taken with the backend stopped. It gains what deletion means for it: a dump holds every account, and restoring it brings back an account deleted after the dump, token included. The architecture overview gets a Known limits entry for accounts and backups, and the D3 entry in [debt.md](../debt.md) records how deletion works in backups.
- **Lost tokens:** there is no recovery. The server stores only the token's hash, so not even the operator can read one back. The README, the architecture overview and, by a dated note, [ADR-0006](../adr/0006-token-accounts.md) say so.
- **The deletion flow** in the architecture overview's request flows, and in the demo script's Settings step.

### Paid calls

None. The tests mock every model call, and the stage runs no browser check on a real stack: the tests delete on a real Postgres with real files, and the spec covers the Settings flow.

### Commit sequence

Each step is pushed when it is done.

1. Narrow and detail this plan, with the daily limit moved to the backlog.
2. `DELETE /api/accounts/me`, with its tests, the contract and the backend docs.
3. The Settings action, with its spec and the frontend docs.
4. The documentation of deletion, the backup and the lost token.
5. Mark the stage done: the Outcome, the roadmap and the `AGENTS.md` files.

### Changes from the proposal

- **The daily limit left the stage** on 2026-09-28, by the author's decision to run without a limit for now. The backlog keeps it with its design.
- **Nothing else changed.** Deletion, the backup and the lost token are as proposed.

### Known limits

- A failed directory removal after the commit leaves an account's photos as orphaned files, as a failed file deletion after an item's commit does. The operator deletes them by hand.
- A dump taken before a deletion still holds the account, and restoring it brings the account back with a working token. Deleting from backups is the operator's business, and D3's.
- The deletion has no grace period. The confirmation in Settings is the only safeguard.

### Outcome

Done on 2026-09-28, in the commit sequence above.

- **Deletion:** `DELETE /api/accounts/me` deletes the account's row, the foreign keys take its items, their embedding entries and its usage records, and the photo directory goes after the commit. The three tests in `tests/test_accounts.py` show it on a real Postgres with real files: only another account's rows and files remain, an account without photos deletes cleanly, a failed directory removal keeps the files and names no path, and the token gets 401 at once. The route tests that collect every route cover the token and the client header. The contract and the generated types changed without a new error code.
- **Settings:** "Delete catalog" next to sign-out, disabled until the account has loaded, with the confirmation that names the item count. On success the app signs out and moves to the hub, and on failure it shows an alert. The new spec in `tests/account-start.spec.ts` shows the confirmation, the request with the token, the start screen and the cleared token.
- **Documentation:** the deletion flow, the cascade and the Known limits entry for accounts and backups in the architecture overview; the lost token and the backup in the backend README; D3 in [debt.md](../debt.md) and the roadmap; a dated note in ADR-0006; the demo script; and [course.md](../course.md).
- **Paid calls:** none.
- **The acceptance criteria:** met. The tests cover the first, the spec the second, and the documents the third.

## Acceptance criteria

### 3a

- With the database, the backend and the frontend running locally, a new catalog starts empty. Captured items with their thumbnails and full photos, edits and deletions persist across reloads.
- Entering the token in another browser, or after clearing site data, brings back all items and their photos.
- Edits and deletions keep the records and the photo files consistent.
- One account's token cannot reach another account's records, photos or usage.
- No token appears in any URL or log line, and the pre-commit secret scan passes.
- `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` pass. `npm run build`, `npm run lint` and the two Playwright specs pass.
- `git grep -nE "dexie|useLiveQuery" frontend/src frontend/package.json` finds nothing.
- `uv run python -m app.seed` creates a seeded account whose token works in the app.
- A copy of `backend/` from a fresh clone passes `uv sync && uv run pytest` on a machine with Docker, without a `.env`.

### 3b

- A deleted account leaves no records or files behind, and its token stops working at once. A test shows it.
- Settings deletes the catalog after a confirmation that names the item count, and the start screen comes back. A spec shows it.
- The backup and the lost-token behavior are documented.
