# Stage 1 — Recognition on FastAPI

**Status:** Done · **Depends on:** — · **Decisions:** [ADR-0001](../adr/0001-monorepo-layout.md), [ADR-0002](../adr/0002-recognition-on-backend.md), [ADR-0003](../adr/0003-single-recognition-model.md)

## Goal

Keep the current workflow, from photo to reviewable item cards, and move the provider call, prompt, output schema and validation to a Python FastAPI backend. The browser stops holding an OpenRouter key and stops choosing a model.

The browser keeps these jobs: photo preparation (resize, rotate, crop), preview, item confirmation, and local persistence through `saveItemWithPhoto()` and IndexedDB.

**Out of scope:**
- server-side catalog storage (Stage 3)
- choosing the final model (Stage 2)
- manual item entry, which is not planned
- changes to item fields or the Dexie schema
- any public deployment

## 1.0 Green baseline (prerequisite)

On 2026-09-23 the checks that the acceptance criteria rely on fail on `main`:

- **`npm run build` fails.** `tsc -b` reports 16 type errors, in `App.tsx`, `CapturePreview.tsx`, `NewItemCard.tsx`, `capturePreviewUtils.ts`, `AddItemForm.tsx`, `AnnualUsageFrequencyField.tsx`, `ItemCategoryChip.tsx`, `SettingsStorageSection.tsx` and `storageTransfer.ts`.
- **The old instructions hid this.** They said to run `npx tsc --noEmit`. The root `tsconfig.json` is a solution file with `"files": []`, so that command checks nothing and always passes. The real check is `npx tsc -b`.
- **The misplaced `strict` key has no effect.** `"strict": true` sits outside `compilerOptions` in `tsconfig.json`, so TypeScript ignores it. Strict mode is on only because TypeScript 6 enables it by default.
- **`npm run lint` fails.** Biome reports 6 formatting errors, in `HomeItemTable.tsx`, `ItemDetail.tsx`, `PriceModeControl.tsx` and the three `sections/*SectionDialog.tsx`. It also warns 3 times with `useExhaustiveDependencies`.

Fix these first, before the move, so every later commit can be checked against a green build:

- Fix the type errors, with no behavior changes.
- Move `strict` into `compilerOptions`.
- Apply the Biome formatting in a separate commit, and review the three warnings.

## 1.1 Monorepo layout

### Target structure

```text
loot/
├── AGENTS.md                 # repository-wide agent instructions
├── CLAUDE.md                 # "@AGENTS.md"
├── .gemini/settings.json     # makes Gemini CLI read AGENTS.md
├── .agents/  .claude/  skills-lock.json
├── docs/
├── README.md
├── frontend/
│   ├── AGENTS.md  CLAUDE.md
│   ├── src/  public/  tests/  material/
│   ├── index.html  package.json  package-lock.json
│   ├── vite.config.ts  playwright.config.ts  tsconfig*.json  biome.json  components.json
│   └── README.md
└── backend/
    ├── AGENTS.md  CLAUDE.md
    ├── app/
    │   ├── main.py               # app factory, CORS, routers, error handlers, request log
    │   ├── config.py             # pydantic-settings
    │   ├── openapi_export.py     # writes openapi.json
    │   ├── responses.py          # JSON responses with non-ASCII characters escaped
    │   └── recognition/
    │       ├── constants.py      # enums and limits        ← recognition/constants.ts, itemCategory.ts
    │       ├── prompt.py         # build_recognition_prompt ← recognition/prompt.ts
    │       ├── output_schema.py  # static model-facing JSON schema ← recognition/schema.ts
    │       ├── validation.py     # parse and normalize model output ← recognition/validation.ts
    │       ├── js_compat.py      # JavaScript string, number and JSON behavior, for parity
    │       ├── model_catalog.py  # known models, temperature support ← aiModels.ts
    │       ├── schemas.py        # Pydantic API models
    │       ├── service.py        # OpenRouter call, usage, error mapping
    │       └── router.py         # POST /api/recognize
    ├── tests/fixtures/golden/    # exported from the TypeScript implementation
    ├── openapi.json              # committed API contract
    ├── pyproject.toml  uv.lock  .python-version
    ├── .env.example              # committed; .env is gitignored
    └── README.md
```

The file is named `model_catalog.py` rather than `models.py`. In a FastAPI project, `models.py` usually means ORM models, and Stage 3 will add those.

### Steps

1. **Pure rename commit.** Use `git mv` to move these into `frontend/`: `src/ public/ tests/ material/ index.html package.json package-lock.json vite.config.ts playwright.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json biome.json components.json`. Make no content changes in this commit, so `git log --follow` and blame keep working.
2. **Fix what the move breaks,** in a separate commit and only if needed. By default Biome reads `.gitignore` from its own directory (`vcs.root`). Either set `vcs.root` to `..` or add a `frontend/.gitignore`. Relative paths in the TS, Vite, Playwright and shadcn configs should keep working. Verify with `npm ci && npm run build && npm run lint` in `frontend/`. Locally, delete the root `node_modules/` and `dist/`; both are gitignored.
3. **Split agent instructions:**
   - Frontend rules move from the root `AGENTS.md` into `frontend/AGENTS.md`.
   - Python rules go into `backend/AGENTS.md`.
   - Each gets a `CLAUDE.md` that contains only `@AGENTS.md`.
   - The root `AGENTS.md` keeps the repository-wide rules and the layout.
4. **READMEs:**
   - The root README covers what Saccus is, the layout, how to run both apps, and links to `docs/`.
   - `frontend/README.md` drops the Vite template text and the stale `usageHistory` section. It keeps the `storedIn`/`isContainer` notes.
   - `backend/README.md` covers setup, env vars, how to run and test, and the OpenAPI export.
5. **Python `.gitignore` entries:** `__pycache__/`, `*.pyc`, `.venv/`, `.pytest_cache/`, `.ruff_cache/`, `.coverage`, `htmlcov/`.
6. **Backend skeleton:**
   - Set up the project with uv. Pin a Python version of 3.13 or newer in `.python-version`, and commit `uv.lock`.
   - Dependencies: `fastapi`, `uvicorn[standard]`, `pydantic-settings`, `httpx`, `python-multipart`. Dev dependencies: `pytest`, `respx`, `ruff`.
   - `GET /api/health` returns `{"status": "ok"}` and never calls OpenRouter.
   - `config.py` reads `backend/.env` relative to `backend/`, not the working directory. Settings:

     | Variable | Default | Notes |
     |----------|---------|-------|
     | `OPENROUTER_API_KEY` | none | `SecretStr`. The app starts without it, and `/api/recognize` then returns `not_configured`. |
     | `RECOGNITION_MODEL` | `google/gemini-3.5-flash-lite` | Must be in `model_catalog`. Checked at startup, and the app fails fast if it is not. |
     | `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
     | `OPENROUTER_TIMEOUT_SECONDS` | `60` | |
     | `MAX_UPLOAD_BYTES` | `8388608` | Same as the frontend's `RECOGNITION_MAX_IMAGE_BYTES`. |
     | `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated list. |

   - `.env.example` lists every variable, with every value empty. Empty values fall back to the defaults (`env_ignore_empty`), so a plain copy works. **`backend/.env` already exists locally and holds the real key. Do not overwrite it, print it or commit it.**
   - Run the app with `uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload`. The factory replaces a module-level `app`, so importing `app.main` reads no settings, and tests never read `backend/.env`.
   - Vite dev proxy: `server.proxy['/api'] = 'http://127.0.0.1:8000'`. The frontend uses relative `/api/...` URLs by default. `VITE_API_BASE_URL` overrides that when the API is not proxied.
   - `npm run dev-host` exposes the proxy, and so the server-owned key, to the local network. Use it only on a trusted network.

## 1.2 API contract

### `POST /api/recognize`

**Request:**
- Body: `multipart/form-data` with one field, `image`, holding the photo the frontend has already resized.
- There is no model parameter. The backend always uses `RECOGNITION_MODEL` ([ADR-0003](../adr/0003-single-recognition-model.md)).
- Required header: `X-Requested-With: saccus`. It makes the request non-simple, so the browser must send a preflight, which the CORS allowlist blocks. Other sites the developer visits therefore cannot spend credits by sending form posts to `127.0.0.1:8000`. Requests without the header get 403 `forbidden`.

**Response `200`:**

```json
{
  "items": [
    {
      "box_2d": [120, 80, 640, 410],
      "name": "Canvas tote bag",
      "description": "…",
      "category": "bags",
      "tags": ["tote", "shopping"],
      "color": "beige",
      "material": "canvas",
      "weight": 0.3,
      "size": "M",
      "purchasePrice": 25,
      "volumeEstimate": {
        "dimensionsCm": { "width": 40, "height": 42, "depth": 10 },
        "compressibility": "high",
        "confidence": 0.7
      }
    }
  ],
  "usage": {
    "model": "google/gemini-3.5-flash-lite",
    "promptTokens": 1850,
    "completionTokens": 420,
    "totalTokens": 2270,
    "costCents": 0.0321
  }
}
```

- Item fields match today's TypeScript `DetectedItem` exactly, including `box_2d` as `[ymin, xmin, ymax, xmax]` on a 0–1000 scale. *(Since 2026-09-27, `orientation` is gone and `longDescription` is merged into `description`.)*
- `usage.model` is the configured model ID.
- The token counts come from OpenRouter's snake_case `usage` (`prompt_tokens`, `completion_tokens`, `total_tokens`).
- `costCents` is `round(usage.cost × 100, 6)`, the same as today's `roundCents`.

**Error response** (every non-2xx status):

```json
{ "error": { "code": "low_confidence", "message": "developer-facing text" }, "usage": { "…": "…" } }
```

- `usage` is present whenever the provider billed the request. Otherwise it is `null`.
- `message` is for logs and developers. The frontend owns every user-facing text and picks it by `code`.

| `code` | HTTP | When | Billed |
|--------|------|------|--------|
| `invalid_request` | 400 | Missing or empty `image` field, malformed multipart | no |
| `forbidden` | 403 | Missing or wrong `X-Requested-With` header | no |
| `unsupported_image` | 415 | Magic bytes are not JPEG, PNG, WebP or GIF. The client-declared type is ignored. | no |
| `image_too_large` | 413 | Upload exceeds `MAX_UPLOAD_BYTES` | no |
| `sensitive_content` | 422 | `safetyBlock.reason = sensitive_content`, a `refusal`, or `finish_reason = content_filter` | yes |
| `low_confidence` | 422 | `safetyBlock.reason = low_confidence` | yes |
| `unsupported_content` | 422 | `safetyBlock.reason = unsupported_content` | yes |
| `invalid_model_output` | 502 | Empty output, output that is not JSON, or output that fails validation | yes |
| `provider_error` | 502 | OpenRouter non-2xx, an unreadable OpenRouter response, network failure, or no choices | if reported |
| `provider_timeout` | 504 | Exceeded `OPENROUTER_TIMEOUT_SECONDS` | unknown (`null`) |
| `not_configured` | 503 | `OPENROUTER_API_KEY` is missing | no |

The backend replaces FastAPI's default validation handler, so every error, including the 400, uses the shape above. Routing errors, such as 404 and 405, keep FastAPI's default `{"detail": ...}` body. *(Since 2026-09-27, `error` also has `details`: the problems of a failed validation, each with the field, the code of the rule it broke and a message, and `null` for every other error.)*

- For `provider_error` after a non-2xx response, `message` includes OpenRouter's own error message, with the key replaced by `<api key>` and cut to 300 characters.
- Responses escape every non-ASCII character as `\uXXXX`. Model output can hold unpaired surrogates, which JavaScript strings allow and UTF-8 cannot encode, and escaped they reach the browser unchanged.

### Contract mechanics

- **Pydantic response models (`schemas.py`):**
  - Use camelCase aliases, but give `box_2d` an explicit alias, because `to_camel` would turn it into `box2D`.
  - A contract test compares the exact JSON keys against a golden response.
- **Model-facing schema (`output_schema.py`):**
  - It is a static dict, identical to `schema.ts`.
  - It is not generated from Pydantic, because generated schemas bring in `$defs`/`$ref`, `title` keys and `anyOf` wrappers that strict structured-output providers may reject.
- **OpenAPI:**
  - `uv run python -m app.openapi_export` writes `backend/openapi.json` with sorted keys and a trailing newline. The file is committed.
  - A test fails if the committed file differs from `app.openapi()`.
- **Frontend types:**
  - `openapi-typescript` (a devDependency) generates `frontend/src/api/schema.gen.ts` from `../backend/openapi.json` via `npm run api:types`.
  - openapi-typescript 7 declares a peer dependency on TypeScript 5. An `overrides` entry in `package.json` gives it the project's TypeScript 6 instead.
  - The generated file is committed, so the frontend builds without `backend/`. Only regeneration needs the monorepo.
- **Enums:**
  - The backend owns the recognition enums: category, color, material, size and compressibility. *(The orientation was removed on 2026-09-27: nothing showed it.)*
  - `frontend/src/api/contractChecks.ts` asserts at type level that the generated unions equal `ItemCategory`, `ItemColor`, `ItemSize`, the material union and `VolumeCompressibility`. Any drift fails `tsc`.
  - The frontend keeps display labels and icons.

## 1.3 Port the recognition service

### Parity first

Port the TypeScript behavior exactly, quirks included. Improvements go in later, separate commits.

**Golden fixtures.** Before the TypeScript code is deleted, a one-off Node script writes `backend/tests/fixtures/golden/`. The script is removed in the final commit of this stage, and the fixtures stay.

| Fixture | Source | Python test asserts |
|---------|--------|---------------------|
| `prompt.txt` | `buildRecognitionPrompt()` | `build_recognition_prompt()` is byte-identical |
| `output_schema.json` | `RECOGNITION_RESPONSE_JSON_SCHEMA` | `OUTPUT_SCHEMA` is equal, key order included |
| `request_body.json` | The SDK's actual HTTP request body, captured with a stub fetcher, image replaced by a placeholder | The service builds the same body |
| `request_headers.json` | The SDK's request method, URL and headers, key replaced by a placeholder | The service sends the same headers |
| `model_catalog.json` | `aiModels.ts`: the default model and each model's temperature flag | `model_catalog.py` has the same models and flags |
| `validation_cases.json` | `parseRecognitionResponse()` run on crafted inputs | The same normalized output, or a failure, for each case |
| `service_cases.json` | `analyzeImage()` run on canned OpenRouter responses, plus a hand-written expected backend response | `POST /api/recognize` returns the expected status, code and usage, and the same items |

The fixtures' [README](../../backend/tests/fixtures/golden/README.md) describes the formats, the deliberate differences and what the fixtures do not cover.

*(Since 2026-09-27, `prompt.txt`, `output_schema.json` and `request_body.json` are snapshots of the backend's own code. A deliberate change to the prompt or the schema regenerates them in the same commit with `uv run pytest tests/test_recognition_parity.py --update-golden`, so the diff shows the change. The first such changes removed the item orientation and merged the long description into the description. The validation and service cases stay the TypeScript outputs, and the parity test lists what deliberate changes altered.)*

*(Later on 2026-09-27, the parity apparatus went altogether: the golden fixtures, `js_compat.py`, `tests/test_recognition_parity.py` and `--update-golden`. The recognition code uses Python's own `str.strip()`, `\s`, `round()` and `json.loads()`, `tests/test_recognition_validation.py` states the validation rules in readable cases, and a change to the prompt or the schema shows in the diff of its module.)*

**Validation cases cover:**
- reversed corners, which are normalized with min/max
- zero-area boxes and boxes smaller than 8 units, which are rejected
- coordinates outside 0–1000
- non-finite numbers
- whitespace collapsing and the length limits (name 120, description 320, longDescription 1200, tag 32)
- tags: lowercased, and the 2–5 count checked *before* deduplication, so a result can end up with a single tag (a quirk of the TypeScript code)
- weight between 0 and 500 kg, price between 0 and 100 000 USD
- volume dimensions between 0 and 500 cm, the compressibility enum, and confidence between 0 and 1
- unknown categories normalized to the default category
- more than 24 items
- one invalid item failing the whole response
- a missing or `null` `safetyBlock`, and each safety reason
- JSON that JavaScript parses differently from Python: `NaN` and `Infinity` literals, `1e400`, huge integers and duplicate keys

**Service cases cover:**
- ```` ```json ```` and bare fences stripped before parsing, including fence markers inside strings
- content given as parts, a refusal, and `finish_reason` values `content_filter` and `length`
- each safety reason, and a safety block next to items
- a missing `usage`, a `null` cost, and the rounding of `costCents`
- OpenRouter 4XX responses, no choices, and 200 responses whose body is not JSON

### OpenRouter call (`service.py`)

- Use a single shared `httpx.AsyncClient` created in the app lifespan. Call `POST {OPENROUTER_BASE_URL}/chat/completions` with the timeout set to `OPENROUTER_TIMEOUT_SECONDS`.
- Headers: `Authorization: Bearer <key>` and `X-OpenRouter-Title: Saccus`, which is the header the TypeScript SDK sends for `appTitle`.
- Body, in REST snake_case, as in `request_body.json`:
  - `model`, and `stream: false`
  - one user message with the text prompt and `image_url: {url: <data URL>, detail: "high"}`
  - `provider: {require_parameters: true}`
  - `response_format: {type: "json_schema", json_schema: {name: "inventory_photo_analysis", strict: true, schema}}`
  - `temperature: 0`, sent only when `model_catalog` marks the model as supporting it
- The data URL's MIME type comes from the detected magic bytes.
- `model_catalog.py` carries over the model IDs and temperature flags from `aiModels.ts`. It is the candidate list for Stage 2. Production uses only `RECOGNITION_MODEL`.

### Robustness and hygiene

- **Timeout chain:** frontend `AbortSignal.timeout(75 s)` > backend-to-OpenRouter `60 s`. The backend's `provider_timeout` therefore reaches the user as a coherent message instead of a browser abort.
- **Upload limit:** read at most `MAX_UPLOAD_BYTES + 1` bytes and reject anything larger. Stage 1 needs no image-decoding library.
- **Logging:** each request logs a request ID (also returned in the `X-Request-ID` header), model, image byte size, latency, token counts, cost, error code and upstream status.
- **Never log** the API key, the `Authorization` header, image bytes or base64 data, or the full model output. Log the output's length instead.
- **Local-only security:**
  - bind to `127.0.0.1`
  - CORS allowlist
  - the `X-Requested-With` requirement
  - a small prepaid balance on the OpenRouter key, which bounds what a bug or a leak can spend. The author decided on 2026-09-24 that no separate credit limit is needed.
- **Public deployment** is blocked until access control and usage limits exist (Stage 3b and Stage 6). *(Since 2026-09-27 no stage plans a deployment, and [debt.md](../debt.md) says what one would need.)*

## 1.4 Connect the frontend

- **`analyzeImage(base64Image)`** moves to a new `features/capture/services/recognitionApi.ts`. It keeps its signature and its return type `{items, totalTokenCount, totalCents}`, so `CapturePreview` changes only its import. Inside, it:
  1. converts the data URL to a `Blob`
  2. posts `FormData` to `${VITE_API_BASE_URL ?? ''}/api/recognize` with the `X-Requested-With` header and a 75 s timeout
  3. maps `usage.totalTokens` and `usage.costCents` to the return value
- **Usage log:** write an `ai-requests` record whenever the response, success or error, includes `usage`, so billed failures count in the statistics. The record holds:
  - `model: usage.model`
  - `requestSize: blob.size`
  - `tokens: {promptTokens, completionTokens, totalTokens}`, the key `getRequestTokens()` already reads
  - `cents: usage.costCents`
  - `response: JSON.stringify({itemCount, errorCode})`
  
  The Dexie schema does not change.
- **Error messages:**
  - Map `code` to text using the generated `code` union, so a new backend code fails `tsc` until it is handled.
  - Existing texts stay:
    - `sensitive_content` and `low_confidence` use their current messages.
    - `unsupported_content` and `invalid_model_output` both use the "invalid result" message.
    - `unsupported_image` and `image_too_large` use the current upload messages.
  - Every other code shows a neutral fallback: "Photo analysis is unavailable right now. Try again later."
  - A network failure shows "Can't reach the Saccus server. Check your connection and try again."
  - A timeout, or a response that is not the API's JSON, such as the dev proxy's empty 500 while the backend is down, shows the neutral fallback.
  - Drop the old "Check your API key" text.
- **Remove:**
  - `@openrouter/sdk` and `src/aiModels.ts`
  - the TypeScript prompt, schema and validation modules, which now live in the backend
  - the model select and the API key field in `SettingsAiStatsSection`, which then shows only statistics
  - the golden export script
- **Persisted settings:** bump `useUserStore` from version 8 to 9. The migration deletes `openRouterApiKey` and `recognitionModel`, so a key saved earlier is removed from `localStorage` on first load.
- **Service worker:** return early for `/api/` paths. POST requests are already skipped, but this keeps future GET endpoints and navigations away from the cache and the offline app shell.
- **Frontend env:** add `frontend/.env.example` with `VITE_API_BASE_URL=`. Anything prefixed `VITE_` ends up in the public bundle, so it must never hold a secret.

## Acceptance criteria

- With both apps running, uploading a photo produces reviewable cards. Cropping, thumbnails and the full-photo detail view work as before.
- The browser sends recognition traffic only to same-origin `/api/recognize`, with no requests to `openrouter.ai`.
  - `grep -r "openrouter.ai" frontend/dist` finds nothing.
  - After the migration, `user-storage` in `localStorage` has no `openRouterApiKey`.
- `git grep -nE 'sk-or-v1-[0-9a-f]{16,}'` finds nothing, and `git check-ignore backend/.env` reports the file as ignored.
- The Settings statistics count requests, tokens and cost, including billed failures.
- Backend tests run with no network access (respx mocks OpenRouter; the tests use a dummy key) and cover:
  - golden parity
  - a valid recognition
  - reversed and invalid boxes
  - every error code, with `usage` present on billed errors
  - OpenAPI freshness
- `uv run ruff check`, `uv run ruff format --check` and `uv run pytest` pass. In `frontend/`, `npm run build` and `npm run lint` pass.
- **One Playwright spec, allowed by this plan,** mocks `/api/recognize` with `page.route`. A success shows cards, and an error code shows its mapped message. `demo-small-stuff-01.jpg` stays in `frontend/tests/assets/` for it.
- A manual smoke test with the real model runs against the synthetic photos in `frontend/tests/assets/`: objects, duplicates, many items and clothing.
- Make a fresh `git clone` so the local `.env` is not included, and copy `backend/` out of it. The copy passes `uv sync && uv run pytest`. A copy of `frontend/` passes `npm ci && npm run build`.

## Commit sequence

0. Green baseline: fix the existing type errors and the `tsconfig` `strict` placement, then apply Biome formatting in a separate commit (1.0).
1. Move the frontend into `frontend/` (pure `git mv`).
2. Fix tooling paths after the move (only if step 2 of 1.1 finds anything).
3. Split agent instructions and READMEs per application.
4. Add the FastAPI backend skeleton, health endpoint and dev proxy.
5. Export golden recognition fixtures from the TypeScript implementation.
6. Port the recognition constants, prompt, output schema, validation and model catalog, with parity tests.
7. Add `POST /api/recognize` with error mapping, usage, tests and the committed `openapi.json`.
8. Generate frontend API types and enum contract checks.
9. Call the backend for recognition: error messages, usage logging, service worker bypass and the Playwright spec.
10. Remove the browser OpenRouter SDK, API key, model selection and TypeScript recognition modules, and add the settings v9 migration.

## Outcome

Done on 2026-09-24, in the commit sequence above plus a few small follow-up commits.

- **Fresh clone:** a copy of `backend/` passed `uv sync --offline && uv run pytest`, and a copy of `frontend/` passed `npm ci --offline && npm run build`. The packages came from the local caches, not the network.
- **Smoke test:** `demo-stuff-01.jpg` and `demo-duplicated-stuff-01.jpg` produced reviewable cards, and saving, list thumbnails and the full-photo detail view worked. `demo-many-stuff-01.png` and `demo-clothing-01.png` failed with `invalid_model_output`, most likely because of the 24-item limit that the TypeScript code already had. [Stage 2](stage-2-recognition-eval.md#stage-1-smoke-test) records the numbers and the decision.
