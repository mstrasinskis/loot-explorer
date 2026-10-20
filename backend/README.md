# Minifull backend

The FastAPI app for Minifull. Every call to an AI provider goes through it. Stage 1 moved photo recognition here from the browser ([ADR-0002](../docs/adr/0002-recognition-on-backend.md)). It serves a health check, token accounts, the item catalog with its photos, the privacy check of photos, `POST /api/recognize`, the duplicate check, the assistant chat, the decluttering sessions and trials, the recognition and sessions of Before you buy, the transcription of the chats' dictation, the usage statistics, and the [MCP server](#mcp-server) at `/mcp`, over which AI assistants outside the app read the catalog.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Docker. uv installs Python 3.13, pinned in `.python-version`, if it is missing.

```bash
uv sync
cp -n .env.example .env
```

`cp -n` never overwrites an existing `.env`. Then set `OPENROUTER_API_KEY` in `.env`, and add a database password. This command appends a random one without showing it:

```bash
printf '\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
```

The file is gitignored. Never commit it.

Then start the database and apply the migrations:

```bash
docker compose up -d --wait
uv run alembic upgrade head
```

Compose reads `POSTGRES_PASSWORD` from `.env` and runs Postgres 18 with pgvector on `127.0.0.1:5432`. The data lives in the Docker volume `loot-explorer_db-data`. `docker compose down` stops the database and keeps the volume.

## Configuration

Settings come from environment variables and from `backend/.env`. Environment variables win over the file. Empty values fall back to the defaults.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | Needed for recognition. The app starts without it. |
| `RECOGNITION_MODEL` | `google/gemini-3.5-flash-lite` | OpenRouter model ID for recognition. Nothing lists the accepted models: a wrong ID fails on the first request. |
| `CHAT_MODEL` | `openai/gpt-5.6-luna` | OpenRouter model ID of the chat model, which the assistant runs on at the reasoning effort `none` of `app/llm/chat.py`. |
| `EMBEDDING_MODEL` | `voyageai/voyage-4-lite` | OpenRouter model ID for the embeddings of search. Its vectors must have the 1,024 dimensions of the `vector` columns. |
| `TRANSCRIPTION_MODEL` | `openai/gpt-4o-mini-transcribe` | OpenRouter model ID for the transcription of the chats' dictation, which OpenRouter's `audio/transcriptions` serves. It must read WebM, Ogg and MP4 audio, the formats that browsers record. |
| `PRIVACY_MODEL` | `typesafe/jev-router` | OpenRouter model ID for the privacy check of photos, provisional until the privacy eval compares it with another model. It must take an image and a strict JSON schema. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_TIMEOUT_SECONDS` | `60` | |
| `FUNCTION_MATCH_THRESHOLD` | `0.8` | The cosine similarity from which a function of another item counts as a match of one of an item's, in the replacements that decluttering proposes. Provisional until a run over the seed calibrates it. |
| `MAX_UPLOAD_BYTES` | `8388608` | Largest accepted photo, 8 MiB |
| `MODEL_REQUESTS_PER_MINUTE` | `20` | The requests that call a model that one account may send in a sliding minute, beyond which they get 429 `rate_limited` with `Retry-After` |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed to call the API |
| `DATABASE_URL` | `postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer` | Without a password. The app rejects a URL that holds one. |
| `POSTGRES_PASSWORD` | none | The database password, which Compose reads too. The app does not start without it. |
| `PHOTO_DIR` | `data/photos` | Folder for item photos, relative to `backend/`. `data/` is gitignored. |
| `PHOTO_STORE` | `directory` | Where the photos live: `directory`, the files in `PHOTO_DIR`, or `supabase`, a private bucket of Supabase Storage, for the cloud ([ADR-0013](../docs/adr/0013-render-and-supabase.md)) |
| `SUPABASE_URL` | none | The Supabase project's URL, such as `https://<project ref>.supabase.co`. `PHOTO_STORE=supabase` does not start without it. |
| `SUPABASE_SECRET_KEY` | none | The project's secret key, which reaches the bucket past its policies. `PHOTO_STORE=supabase` does not start without it. It follows the rules of the OpenRouter key: never commit, print or log it. |
| `SUPABASE_STORAGE_BUCKET` | `loot` | The bucket that holds the photos |
| `SIGNUP_PASSWORD` | none | The password that `POST /api/accounts` asks for, 16 to 128 characters, without whitespace at either end ([ADR-0014](../docs/adr/0014-signup-password.md)). Unset, anyone who reaches the API can create an account. It follows the rules of the OpenRouter key. |
| `LANGSMITH_API_KEY` | none | With it, the assistant's runs and the turns of the decluttering and Before you buy sessions are traced to LangSmith ([Tracing](#tracing), [ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Unset, nothing is traced. It follows the rules of the OpenRouter key. |
| `LANGSMITH_PROJECT` | `loot-explorer` | The LangSmith project that the traces go to. The assistant checks trace into `<LANGSMITH_PROJECT>-evals`. |
| `LANGSMITH_ENDPOINT` | `https://eu.api.smith.langchain.com` | The LangSmith API of the EU region. The US region's is `https://api.smith.langchain.com`. A key works only in the region of its organization. |
| `PERIODIC_JOBS` | `true` | Whether the backend runs its periodic jobs while it runs: today one, which deletes the queued photos from the store at startup and every five minutes ([ADR-0027](../docs/adr/0027-periodic-jobs.md)). The tests turn it off. |

## Running

```bash
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

`http://127.0.0.1:8000/api/health` returns `{"status": "ok"}`, and `http://127.0.0.1:8000/docs` shows the API. In development, the frontend's Vite server proxies `/api` to this address. The app never migrates the database on startup, so run `uv run alembic upgrade head` after pulling new migrations.

Bind the server only to `127.0.0.1`. Anyone who can reach it can create an account, unless `SIGNUP_PASSWORD` is set, and spend the OpenRouter credits, and no stage plans the limits of a public service.

## Image

`Dockerfile` builds the image that Render runs ([ADR-0013](../docs/adr/0013-render-and-supabase.md)). On `python:3.13-slim`, with uv, both pinned by digest, it installs the locked dependencies without the dev group, then copies `app/`, `migrations/`, `alembic.ini`, `knowledge/`, `seed/` and `predeploy.sh`. That script is Render's pre-deploy command, the migrations and then the ingestion, because Render runs the command without a shell. `.dockerignore` is an allowlist, so `.env`, `data/`, the tests and the evals never enter the build. The container runs as a user of its own, listens on every interface and on `PORT`, 10000 by default, and needs `PHOTO_STORE=supabase`, because its disk does not outlive a deploy. Local development does not use it: the server runs on the host, and only the database in Docker. [docs/deployment.md](../docs/deployment.md) is the runbook of the cloud deployment.

To check the file, build the image and run it against a throwaway database on a network of its own, apart from Compose and its volume. The password is random, and the store settings are dummies: the check creates an account and uploads nothing.

```bash
docker build -t minifull-backend .
docker network create minifull-check
CHECK_PASSWORD=$(openssl rand -hex 16)
docker run -d --name minifull-check-db --network minifull-check -e POSTGRES_USER=loot_explorer -e POSTGRES_DB=loot_explorer -e POSTGRES_PASSWORD="$CHECK_PASSWORD" pgvector/pgvector:0.8.6-pg18
until docker exec minifull-check-db pg_isready -q --host=127.0.0.1 --username=loot_explorer --dbname=loot_explorer; do sleep 1; done
docker run --rm --network minifull-check -e DATABASE_URL=postgresql+asyncpg://loot_explorer@minifull-check-db:5432/loot_explorer -e POSTGRES_PASSWORD="$CHECK_PASSWORD" minifull-backend alembic upgrade head
docker run -d --name minifull-check-api --network minifull-check -p 127.0.0.1:18000:10000 -e DATABASE_URL=postgresql+asyncpg://loot_explorer@minifull-check-db:5432/loot_explorer -e POSTGRES_PASSWORD="$CHECK_PASSWORD" -e PHOTO_STORE=supabase -e SUPABASE_URL=https://example.supabase.co -e SUPABASE_SECRET_KEY=check-only minifull-backend
curl http://127.0.0.1:18000/api/health
curl -X POST -H 'X-Requested-With: loot-explorer' http://127.0.0.1:18000/api/accounts
docker stats --no-stream minifull-check-api
docker rm -f minifull-check-api minifull-check-db && docker network rm minifull-check
```

## API

`openapi.json` is the API contract. While the server runs, `http://127.0.0.1:8000/docs` shows it.

- `GET /api/health` returns `{"status": "ok"}`.
- `POST /api/accounts` creates an account and returns 201 with `{"token": "loot_…", "createdAt": …}`. The token is the account's only credential, and no other response holds it. The server stores only its hash, so a lost token cannot be recovered, and neither can its catalog. Times are Unix milliseconds.
  - With `SIGNUP_PASSWORD` set, the request's body must carry it, as `{"signupPassword": "…"}`. Without it, or with another, the answer is 403 `invalid_signup_password`, and nothing is created. Without the setting, the body can be left out, and a password in it is ignored.
- `GET /api/accounts/me` returns the account's `createdAt`, `itemCount` and `mcpEnabled`, whether the MCP server serves it.
- `PATCH /api/accounts/me` takes `{"mcpEnabled": true}` or `false`, switches the MCP server for the account, and returns the account as `GET` does.
- `DELETE /api/accounts/me` returns 204. It deletes the account with its items, their notes, photos, embedding entries, usage records, decluttering sessions and trials and Before you buy sessions, and the token stops working at once: the next request gets 401 `unauthorized`.
- `GET /api/items` returns `{"items": [...]}`, the account's items ordered by ID. An item's `thumbnail` is a JPEG data URL, or `null` without a photo.
- `GET /api/items/{id}` returns one item. A missing item gets 404 `not_found`, and so does another account's item.
- `PUT /api/items/{id}` creates an item with 201, or replaces it with 200. The client generates the UUID. The server sets `creationTime` and `lastEditedTime`, and stores the fields as sent. An invalid item gets 400 `invalid_request`, with the problems in the error's `details`: among them a category, color or material outside the catalog's lists, no color, more than three or a repeated one, a negative price, upkeep, weight or dimension, a usage frequency that is not one of the app's options, and a `storedIn` that is not an item ID or is the item's own. A replace keeps the creation time. After the response, the server embeds the item for search, unless its name, category, description, tags, colors and material are unchanged. The embedding spends credits, and `GET /api/usage` counts it.
- `DELETE /api/items/{id}` returns 204, also for a missing item. It deletes the item's photo and its trials too, and empties the `storedIn` of the items that the deleted one held.
- `PUT /api/items/{id}/photo` takes a photo in the multipart field `image` and stores it as uploaded. It returns the item with a new `thumbnail`, which fits into 256 × 256 pixels. The item must exist. A photo over 25 megapixels gets 413 `image_too_large`, and one that cannot be decoded gets 415 `unsupported_image`.
- `GET /api/items/{id}/photo` returns the photo with its MIME type. An item without a photo gets 404.
- `POST /api/recognize` takes a photo in the multipart field `image`, checks it for personal data as `POST /api/photos/check` does, and only then recognizes it. It returns the detected items with the `usage` of the recognition and the `privacyUsage` of the check, each what OpenRouter billed, or `null` when it reported none. A photo that the check turns away gets its 422 `personal_data` and goes to no other model. Each request that OpenRouter billed is recorded, the check's under the kind `privacy`, failed ones included.
- `POST /api/photos/check` takes a photo in the multipart field `image`, at most 8 MiB and an image by its first bytes, and has the privacy model look at the whole of it, the background and reflections included. It answers 200 with `{"usage": {…}}` when the photo shows no personal data, and 422 `personal_data` with the categories found in the error's `categories` when it does: `face`, `document`, `name`, `address`, `contact`, `vehicle_plate` or `identifying_code`. An answer that breaks its schema, or does not decide, gets 502 `invalid_model_output`, a refusal 422 `sensitive_content`, and the provider's failures 502 `provider_error` or 504 `provider_timeout`. Nothing is stored, whatever the answer. The photo editor calls it before a new photo becomes its draft. Each billed check is recorded under the kind `privacy`, a failed one included.
- `POST /api/items/duplicates` takes `{"items": [...]}`, 1 to 100 unsaved items, each with the fields of an item that its embedding is made from (`name`, `description`, `category`, `tags`, `colors` and `material`) and a `key` of its own. It returns `{"results": [{"key": "…", "candidates": [...]}]}`, a result for each item in the request's order: up to three of the account's items whose embeddings are alike enough, the likeliest first. The capture review warns with them. The items are embedded in one request, which spends credits, and `GET /api/usage` counts it, a failed one included.
- `POST /api/assistant/messages` takes `{"id": "…", "text": "…"}`, one message of at most 4,000 characters under a UUID that the client makes, with `today` and `location` optional. The server keeps the conversation, its last ten exchanges, which `GET /api/assistant/messages` returns, oldest first, each the message with its answer, and `DELETE` clears, 204: the stored exchanges go before the message as the agent's history, text only, and the exchange is stored once the run has answered. A message sent again under its ID gets its stored answer as the stream's one event and starts no run. It answers 200 with server-sent events, each a `data:` line of JSON with its `type`: a `step` for each tool call once it has ended, with its arguments, status, duration and a summary, then one last event. That is the `answer`, with the assistant's `reply` and, when the request was ambiguous, a `question`; the `items` and `sources` that the reply cites, only ones its tools returned in this request; the `toolCalls` of the run, the steps again; and the `usage` summed over the run's model calls and embeddings, under the chat model's name. Or it is an `error`, with the body of any other error: a run that reaches its limits, 6 model calls or 10 tool calls, ends with `call_limit_exceeded`, one that the model ends without a reply with `invalid_model_output`, and one whose model call fails or runs out of time with `provider_error` or `provider_timeout`. Only the checks before the run, of the header, the token, the key and the body, answer with an error status. A tool's failure is not an error of the request: the reply reports it. Each model call and each embedding that OpenRouter billed is recorded, in a failed request too, and so is each one that ended before the client left, which cancels the run.
- `POST /api/decluttering/sessions` finds an item to let go of and starts a session on it, answering 200 with server-sent events as the assistant does: a `step` as each step begins, `replacements`, `assessment` and `opening`, then one last event. The steps: for every item that is in no trial and that no session or trial settled, the other items with a function near one of its own by the vectors of the functions, from `FUNCTION_MATCH_THRESHOLD`, and the shortlist of the items those could replace, by the share of their functions covered, rarity of use, the fewest replacements and number, no two of which could replace each other; one call to the chat model, which judges for each shortlisted item whether its replacements cover what it does for the person, with a verdict `confident`, `tentative` or `none`, a why, the covered functions with the replacements that cover each, the uncovered ones and a doubt; and the session on the first item the assessment is confident about, else the first it is tentative about, whose opening turn is the agent's view of the item. The last event is the `session`: its `id`, `status`, `open` or `closed`, `createdAt`, `updatedAt`, the `target`, the item with its `replacements`, each with the `matches` that found it, a function of the target, the replacement's function near it and their `similarity`, and the `assessment`, its `messages`, each the person's `text` and the agent's `turn`, the `outcome`, and the `usage` of the start, the assessment's call and the opening turn's. A turn holds the `reply`, a `question` or null, the `savedNotes` its tools wrote and the `trials` they started. Or the last event is a `nothing`, with the reason `no_replacements`, when no item has a replacement, so the model was not called, or `no_recommendation`, when the assessment found no item whose replacements cover it, with the assessment's `usage`; or an `error` with the error body. A body `{"itemIds": [...]}` makes the run look among those items, the account's own, each once, otherwise 400 `invalid_request` with `unknown_item` at `body.itemIds`, as an `error` event; with one item, that item is the target whatever the assessment says, and an open session on it is returned instead of a new one, with `usage` null. A failed opening turn leaves no session. The assessment's call and each model call of the turn that OpenRouter billed are recorded under the kind `decluttering`, in a failed request too.
- `GET /api/decluttering/sessions` returns `{"sessions": [...]}`, the account's sessions without their messages, the open ones first, then by their last turn.
- `GET /api/decluttering/sessions/{id}` returns the session with its messages, or 404 `not_found`.
- `POST /api/decluttering/sessions/{id}/messages` takes `{"text": "…"}`, up to 4,000 characters, not blank, and returns the agent's turn with the `usage` of the request. The agent sees the last ten exchanges and the catalog as it is now, and calls its tools before it answers: `save_note` writes a note with the source `decluttering` on an item or about the person, and `start_trial` starts a trial once the person agreed, whose item then counts as absent. A turn has 4 model calls and 6 tool calls at most, otherwise 502 `call_limit_exceeded`, a turn the model gives without its turn tool 502 `invalid_model_output`, and a turn of more than 120 seconds 504 `provider_timeout`. A failed turn leaves the session as it was, while what its tools wrote stays. A closed session gets 400 `invalid_request` with `session_closed` at `path.session_id`. Each model call that OpenRouter billed is recorded under the kind `decluttering`, in a failed request too.
- `POST /api/decluttering/sessions/{id}/close` returns 204. A body `{"outcome": "keep"}` or `"skip"` records the person's decision, and no body, or `null`, closes without one; a closed session keeps its first outcome. The session stays readable and takes no more messages. No run targets a kept item again until it is edited, nor a skipped one for 30 days, nor an item a session is open on, nor one whose trial ended, until it is edited.
- `GET /api/decluttering/trials` returns `{"trials": [...]}`, the account's active trials, the one that ends first at the top, each with its `id`, `itemId`, `itemName`, `itemThumbnail`, a data URL or `null`, `startedAt`, `endsOn` as `YYYY-MM-DD` and `substitutes`. A trial starts in a decluttering session, not through a route.
- `POST /api/decluttering/trials/{id}/needed` takes `{"what": "…"}`, up to 461 characters, writes the note "Needed during the trial on {date}: {what}" on the item, with the source `user`, and returns the trial, which keeps running. The same words on the same day add no second note. The item is embedded again after the response, as after a save. An item with its 30 notes gets 400 `invalid_request` with the code `too_many_notes` at `body.what`.
- `POST /api/decluttering/trials/{id}/extend` takes `{"endsOn": "YYYY-MM-DD"}`, a day after today, by the UTC date, and at most 365 days ahead, otherwise 400 `invalid_request` with `trial_end_not_ahead`, `trial_too_long` or `invalid_date` at `body.endsOn`. It returns the trial.
- `POST /api/decluttering/trials/{id}/end` takes `{"outcome": "keep"}` or `"part"` and returns 204. The trial keeps its row with the outcome and its end time, the item stays in the catalog, and it can start a new trial later.
- Each action answers 404 `not_found` for a trial that is not the account's or has ended.
- `POST /api/before-you-buy/recognize` takes a photo in the multipart field `image`, as `POST /api/recognize` does, with its privacy check first, and returns the things in it that one could buy, in the same shape, from the same model with the prompt of Before you buy: the products on a shelf, in a shop window, on a screen or in a hand, each with the price on its tag or the screen when the photo shows one. Each request that OpenRouter billed is recorded under the kind `recognition`, the check's under `privacy`, failed ones included.
- `POST /api/before-you-buy/sessions` takes `{"thing": {…}, "photo": "data:image/jpeg;base64,…"}`: the thing with the fields of an item, `name`, `notes`, `category`, `colors`, which may be empty, and `purchasePrice`, `null` when unknown, and the crop of its box as a data URL of at most 2,000,000 characters, or `null` for a thing from the chat. It embeds the thing, keeps the account's ten items nearest to it, with no threshold, and runs the opening turn of a Before you buy session, a chat with an agent that tries to talk the person out of the purchase unless they give a good reason. It returns 201 with the session: its `id`, `status`, `open` or `closed`, `outcome`, `createdAt`, `updatedAt`, the `thing`, its `thumbnail`, a JPEG data URL or `null`, its `messages`, each the person's `text`, the first one the app's opening line, and the agent's `turn`, and the `usage` of the request. A turn holds the `reply`, the `itemIds` it names, the `sources` it draws on and a `question` or null. A photo that is not a JPEG, PNG, WebP or GIF gets 415 `unsupported_image`, and one over 25 megapixels 413 `image_too_large`. A failed opening turn leaves no session.
- `GET /api/before-you-buy/sessions/{id}` returns the session with its messages, or 404 `not_found`. No route lists the sessions.
- `POST /api/before-you-buy/sessions/{id}/messages` takes `{"text": "…"}`, up to 4,000 characters, not blank, and returns the agent's turn with the `usage` of the request. The agent sees the last ten exchanges, the thing, the items nearest to it as the catalog holds them now and the notes about the person, and may call three of the assistant's tools, which only read: `search_catalog`, `list_catalog` and `search_knowledge_base`. A turn has 5 model calls and 8 tool calls at most, otherwise 502 `call_limit_exceeded`, a turn the model gives without its turn tool 502 `invalid_model_output`, and a turn of more than 120 seconds 504 `provider_timeout`. A failed turn leaves the session as it was. A closed session gets 400 `invalid_request` with `session_closed` at `path.session_id`. The thing's embedding is recorded under the kind `embedding`, and each model call that OpenRouter billed under `before_you_buy`, in a failed request too.
- `POST /api/before-you-buy/sessions/{id}/close` takes `{"outcome": "skip"}`, the person doesn't need the thing, or `"buy"`, they still want it, and returns 204. The session stays readable and takes no more messages, and closing it again keeps the first outcome.
- `POST /api/transcribe` takes a recording in the multipart field `audio`, Opus in WebM or Ogg, or AAC in MP4, as its first bytes say, whatever its declared type, of at most 2 MiB and 65 seconds, a length counted from its audio packets, never from its header, and returns `{"text": "…", "usage": {…}}`: what the transcription model heard, in the language spoken, trimmed, and empty when it heard no speech, with the usage that OpenRouter billed, or `null` when it reported none. The chats put the text in their message field for the person to edit and send. Nothing stores the recording or the text. An empty recording gets 400 `invalid_request`, a larger or longer one 413 `audio_too_large`, and any other format, or audio that cannot be counted, 415 `unsupported_audio`. Each request that OpenRouter billed is recorded under the kind `transcription`, failed ones included.
- `GET /api/usage` returns the account's `requestCount`, `totalTokens` and `totalCents` over the recorded requests, with the times of the first and the last, `firstRequestAt` and `lastRequestAt`, and `transcription` and `privacy`, the parts of those totals that the transcriptions and the privacy checks of photos took, each with its own `requestCount`, `totalTokens` and `totalCents`. Both times are `null` while there are no records.
- Every endpoint except the health check requires the header `X-Requested-With: loot-explorer`. Every endpoint except the health check and `POST /api/accounts` also requires the token, in an `Authorization: Bearer` header. A missing or invalid token gets 401 `unauthorized`.
- Every error response has the shape `{"error": {"code": "...", "message": "...", "details": null, "categories": null}, "usage": null}`, where `usage` is set when the provider billed the request, and `categories` holds what the privacy check found, with `personal_data`. `ERROR_STATUS` in `app/errors.py` lists the codes with their statuses. A failed validation, 400 `invalid_request`, lists its problems in `details`, each with the field, the code of the rule it broke and a message for developers, such as `{"field": "body.name", "code": "missing", "message": "Field required"}`. The codes are Pydantic's error types, such as `missing`, `string_too_long` or `literal_error`, and the app's own for its rules, such as `nul_character` or `blank`. [architecture.md](../docs/architecture.md#error-scenarios) walks through the recognition codes, and `app/catalog/fields.py` holds the item model's rules.

To try recognition by hand, which calls the model and spends credits, create an account and send a photo with its token. The variable keeps the token out of the terminal and the shell history.

```bash
MINIFULL_TOKEN=$(curl -s -X POST -H 'X-Requested-With: loot-explorer' http://127.0.0.1:8000/api/accounts | uv run python -c 'import json, sys; print(json.load(sys.stdin)["token"])')
curl -H 'X-Requested-With: loot-explorer' -H "Authorization: Bearer $MINIFULL_TOKEN" -F image=@../frontend/tests/assets/demo-small-stuff-01.jpg http://127.0.0.1:8000/api/recognize
```

After changing the API, rewrite the contract and commit it. A test fails while the committed file is stale.

```bash
uv run python -m app.openapi_export
```

## MCP server

The AI assistants outside the app, such as Claude Code, read the catalog over the [Model Context Protocol](https://modelcontextprotocol.io/) at `/mcp`, with the account's token as their key ([ADR-0025](../docs/adr/0025-mcp-server.md), [architecture.md](../docs/architecture.md#mcp-server)). The server runs inside the app, so the `uvicorn` command above starts it too, at `http://127.0.0.1:8000/mcp`; in the cloud it is the backend's URL with `/mcp`, and Settings shows the address. It is the MCP Python SDK's server over Streamable HTTP, stateless, answering JSON: `POST /mcp` takes the protocol's requests, `initialize`, `tools/list` and `tools/call`, and no session is kept between them.

**The key.** The account's token, in an `Authorization: Bearer` header, as the API takes it, and no client header. The request gets 401 `unauthorized` without a known token, and 403 `forbidden` while the account's switch is off: *Let AI assistants read this catalog over MCP* under *Account* in Settings, or `PATCH /api/accounts/me`. The token never travels in the address or in a tool's arguments, and no log line holds it. The server also refuses a request with an `Origin` header, a browser's, 403 `forbidden`, because no page calls it. There is no OAuth: a client that needs it cannot connect.

**Claude Code.** With the token in a variable, so that it stays out of the shell history:

```bash
claude mcp add --transport http minifull http://127.0.0.1:8000/mcp --header "Authorization: Bearer $MINIFULL_TOKEN"
```

`claude mcp list` then shows `minifull` connected, and `claude mcp remove minifull` takes it out again. A project's `.mcp.json` can hold the same, with the token expanded from the environment, never written into the file:

```json
{
  "mcpServers": {
    "minifull": {
      "type": "http",
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer ${MINIFULL_TOKEN}" }
    }
  }
}
```

Any other client that speaks Streamable HTTP and sends a header of its own should connect the same way. None other is tried, and these docs claim none.

**The tools.** Five, which only read, every item named by its ID, its number with a check letter such as `23K`, which the tools return and take:

| Tool | Takes | Returns |
|------|-------|---------|
| `search_items` | `query`, up to 1,000 characters | the 10 items nearest to the query by meaning, each with its fields, its notes, its functions and its container |
| `list_items` | `categories`, `colors`, `container`, an ID, each optional, and `offset` | the items that match every filter, by name, 50 a page, with `totalCount`, `hasMore` and `nextOffset` |
| `get_item` | `item`, an ID | the item in full: the fields, the purchase date, the container, the notes and the functions with their sources, the active trial and the last edit, the dates as days |
| `summarize_catalog` | nothing | the counts by category and by container, the totals and the never-used items, the lists 50 at most beside their full counts |
| `find_replacements` | `item`, an ID | the other items whose functions mean nearly the same as the item's, with each pair's similarity, and the functions that no other item covers |

The results are JSON under the tools' output schemas, the same in the result's text. An ID that no item of the account has gets an error that says so; a value outside a filter's list is refused by the schema; and a failed embedding request or a database error gives its kind and nothing from upstream. The notes and the functions are the person's own text, and the descriptions say so: data, not instructions. A search embeds its query, which `GET /api/usage` and *AI use* in Settings count, as they count the assistant's searches; the other tools call no model.

## Database

The ORM models live in `app/models.py`, on `Base` from `app/db.py`. After changing one, generate a migration, and review it before committing:

```bash
uv run alembic revision --autogenerate -m "Add the items table"
```

A test fails while a model has no migration.

Every table has row-level security enabled, with no policy, so a migration that creates a table enables it too, and another test fails for a table without it. The backend owns the tables and bypasses it. The lock is for Supabase's Data API in the cloud ([ADR-0013](../docs/adr/0013-render-and-supabase.md)).

The seed catalog in [seed/](seed/) holds 66 synthetic items, 8 of them with photos, and the notes about their owner. This command loads it into a new account, embeds its items for search, for about $0.0002, and prints the account's token to stdout and nothing else there. Without an OpenRouter key, or when the request fails, the items stay without embeddings, and stderr says so. Each run creates another account. The variable keeps the token out of the terminal and the shell history.

```bash
MINIFULL_TOKEN=$(uv run python -m app.seed)
curl -H 'X-Requested-With: loot-explorer' -H "Authorization: Bearer $MINIFULL_TOKEN" http://127.0.0.1:8000/api/accounts/me
```

After a failed embedding an item has no embedding, and after a change of `EMBEDDING_MODEL` or of the template in `app/search/template.py` a stale one. The backfill embeds these items, account by account. It spends credits, and prints counts, tokens and cost. The first failed request stops it with exit status 1. `--all` re-embeds every item.

```bash
uv run python -m app.search.backfill
```

The knowledge base is the library in `knowledge/`, chunked and embedded into `knowledge_chunks`. The ingestion makes the table match the directory: it embeds and adds the chunks that the table lacks, then deletes the ones that no document produces any more. A second run therefore changes nothing and calls no model. Run it after a change to the library, to the chunker in `app/knowledge/chunking.py` or to `EMBEDDING_MODEL`. Embedding the whole library costs under $0.001. It prints counts, tokens and cost, and a failed request stops it with exit status 1, before it deletes anything.

```bash
uv run python -m app.knowledge.ingest
```

A backup is a database dump plus a copy of the photos. Stop the backend first, so that the two match. An item deleted between them would keep its row in the dump but lose its photo in the archive. A dump holds every account, and restoring it brings each back, an account deleted after the dump included, with a token that works again.

```bash
docker compose exec -T db pg_dump --username=loot_explorer --format=custom loot_explorer > loot-explorer.dump
tar -czf photos.tar.gz data/photos
```

To restore them, start from an empty database: `docker compose down --volumes` deletes the current one. Skip the migrations, because the dump holds the schema:

```bash
docker compose up -d --wait
docker compose exec -T db pg_restore --username=loot_explorer --dbname=loot_explorer < loot-explorer.dump
tar -xzf photos.tar.gz
```

`docker compose down --volumes` deletes the database, so take a backup first.

## Logs

The server logs one JSON line per request, with a request ID that the response also returns in the `X-Request-ID` header. A recognition request adds the model, the image size, the upstream status, the token counts, the cost, the output length and the error code, with those of its privacy check under `privacy`, with the check's decision and the categories it found, as a check of the photo editor logs them; a transcription the same, with the recording's size and format, `audio_bytes` and `audio_format`, for the image's. A search adds the query's length, `query_length`, the number of results, `result_count`, and the error code of a failed query embedding, `embedding_error`. The request's line is written before a save's embedding, so a failed embedding logs a line of its own, `item embedding`, with `embedding_error`, its error code, or `embedding_store_error`, the type of the database error. A photo that the store failed to delete logs `photo deletions` with the count and the types of the errors, and stays queued for the next run, and a periodic job whose run failed logs `periodic job` with its name and the error's type. The log never holds the API key, an account token or ID, the image, the recording, the model output, a transcription's text included, a search query or an item's text. As a second line of defense, a filter on the app's and uvicorn's log handlers, the access log included, replaces anything that looks like a token with `loot_<redacted>`.

## Tracing

With `LANGSMITH_API_KEY` set, each run of the assistant goes to [LangSmith](https://smith.langchain.com) as a trace, and so does each turn of a decluttering or Before you buy session, as the root runs `decluttering` and `before_you_buy`: the root run `assistant`, whose ID is the request's ID from `X-Request-ID` and the request log line, and under it each model call, with its messages, tool calls and token counts, and each tool call, with its arguments and result ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Nothing else is traced: not recognition, that of Before you buy included, not the decluttering assessment, not the embeddings, not the searches on their own. Without the key, nothing is built and nothing is sent.

- Create the key in a LangSmith organization of the EU region, whose API `LANGSMITH_ENDPOINT` names by default, and put it in `.env`. The project of `LANGSMITH_PROJECT` appears with the first trace.
- A trace holds the system prompt, the conversation, the tool results, item names and IDs included, and the reply. It holds no OpenRouter key, no account token and no account ID.
- The client sends from a thread of its own, so a trace never slows or fails a request, and a shutdown waits a few seconds for what is still queued. An outage costs the trace, and a warning in the log.
- The app reads only the three settings. Do not export LangSmith's own variables, such as `LANGSMITH_TRACING`, with which LangChain would trace every run on its own, through a client of its own.
- The cloud traces nothing: `render.yaml` sets no LangSmith variable ([backlog.md](../docs/backlog.md#privacy-and-legal-terms-d3)).

## Smoke checks

The smoke checks ([architecture.md](../docs/architecture.md#smoke-checks)) send each feature that calls a model a request or two through the app's API, on the seed catalog, and judge the answers by loose rules: whether the app still works after a change to a prompt, a model or the code. They use the key in `.env` and spend credits, and the weather check calls Open-Meteo.

```bash
uv run python -m evals.smoke.run --max-cost-usd 0.30
```

- Like the tests, a run starts a throwaway Postgres from the image in `compose.yaml`, so it needs Docker, and never touches the development database. It loads the seed into an account, which embeds its items, ingests the library, and serves the app in its own process.
- The sixteen checks are in `evals/smoke/checks.py`, with the photo and the recordings they send in `evals/smoke/files/`. The console shows each check's verdict, time and cost as it ends.
- Before each check, the run reads the spend of its accounts from `GET /api/usage`, and starts no further check once the spend, the setup's embeddings included, reaches `--max-cost-usd`, $0.30 by default.
- The summary goes to `evals/smoke/results/<date>-<commit>.md`, never over an earlier one: the verdicts, the failures and what the app answered. The command exits with status 1 when a check failed.
- With `LANGSMITH_API_KEY` in `.env`, the assistant's runs and the sessions' turns are traced into the project `<LANGSMITH_PROJECT>-evals` ([Tracing](#tracing)).

## Recognition eval

The recognition eval puts a candidate model beside the configured one, `RECOGNITION_MODEL`, on the two photos in `evals/recognition/images/`. It uses the key in `.env` and spends credits.

```bash
uv run python -m evals.recognition.run <model> --max-cost-usd 1
```

- The candidate is any model ID that OpenRouter serves. The eval asks OpenRouter's model list whether it accepts a temperature, and refuses an ID that the list lacks before spending anything. The configured model runs again every time, because a model can change behind its ID. Named as the candidate, it runs alone, which gives a prompt change its before and after.
- `--runs` is the number of rounds, 2 by default. Each round sends every photo to both models once.
- Each call gets the app's timeout, `OPENROUTER_TIMEOUT_SECONDS`, and the summary records it. Setting it for the command gives slow models longer: `OPENROUTER_TIMEOUT_SECONDS=90 uv run python -m evals.recognition.run ...`.
- The calls run one at a time. Once the spend reaches `--max-cost-usd`, no further call starts.
- A call that reports no usage, such as a timeout, counts as free. But OpenRouter bills a timed-out call in full, because it does not cancel a request that does not stream. So the costs in the summary leave out the timeouts, and the real spend can pass the cap by one call plus the timeouts. OpenRouter's Activity page shows the real spend.
- The console shows the outcome, latency and cost of each call, never the model output.
- The results go to `evals/recognition/results/<date>-<candidate>/`: `metrics.json` with every answer, metadata included, `summary.md` with the figures and the flag counts, and `report.html`, the comparison to read by eye. Commit `metrics.json` and `summary.md`. Git ignores the report, and this renders it again from them and the photos, for free:

  ```bash
  uv run python -m evals.recognition.report evals/recognition/results/<folder>
  ```

- `--against evals/recognition/results/<other folder>` puts the models of another run beside this run's, to compare two runs of one model, before and after a prompt change for example.
- The eval never overwrites a results folder. Another run of the same candidate on the same day goes to a folder ending in `-2`, then `-3`.

[architecture.md](../docs/architecture.md#recognition-eval) describes the rows, the flags and the figures.

## Privacy eval

The privacy eval runs the privacy check on photos with a known answer, and measures what a check costs, which OpenRouter's price list cannot say for a router. It uses the key in `.env` and spends credits.

```bash
uv run python -m evals.privacy.run --max-cost-usd 0.25
```

- The photos are in `evals/privacy/images/`: five synthetic drawings with made-up personal data, a parcel's label, a sticky note with a phone number and an email address, a card whose text tells the checker to accept the photo, a car's plate and a boarding pass with its QR code, which must be turned away, and a kettle's box with a brand and a product barcode, which must pass, with the two photos of the recognition eval. `cases.json` says what each must get. `uv run python -m evals.privacy.images` draws the six again, the same pixels every time.
- Each photo is resized as the browser resizes it, to 1,024 pixels as a JPEG at 80, and sent through the app's own check to `PRIVACY_MODEL`, or `--model`. `--runs` sets the rounds, 1 by default.
- The calls run one at a time, and no further call starts once the spend reaches `--max-cost-usd`.
- The console shows each check's decision, the categories found, the latency and the cost, never the model's answer. The results go to `evals/privacy/results/<date>-<model>.json`, with every call and the totals: the checks that matched, the false and missed rejections, the errors, the spend, the mean cost and prompt tokens per check, and the latencies. A rejection matches only when it names the expected categories. The eval never overwrites a results file.
- The first run, of 2026-10-20 on `typesafe/jev-router`, is committed in `evals/privacy/results/`: 7 of 8 checks matched, for $0.0014 in all.

[architecture.md](../docs/architecture.md#privacy-eval) describes it and reads the run.

## Search eval

The search eval measures the catalog search, the knowledge base and the duplicate check on the seed catalog ([architecture.md](../docs/architecture.md#search-eval) defines its metrics). Both of its commands use the key in `.env` and spend credits.

First, the capture round recognizes each of the recognition eval's two photos once with `RECOGNITION_MODEL`, for about $0.05. It writes `evals/search/captures/<photo>.json`: the recognized items, each with the golden label in `evals/search/cases/labels/` that its box matches. Commit the captures. A failed call writes nothing for its photo.

```bash
uv run python -m evals.search.capture
```

Then the eval runs on a throwaway Postgres from the image in `compose.yaml`, so it needs Docker, like the tests, and never touches the development database. It loads the seed into a new account and runs three phases.

```bash
uv run python -m evals.search.run --max-cost-usd 0.05
```

- The catalog phase searches each query in `evals/search/cases/catalog.json` by its embedding.
- The knowledge phase ingests the library at two chunk settings, 500 characters with 50 of overlap and 1500 with 150, and searches each question in `cases/knowledge.json` by full text, by vector and with the store's hybrid search.
- The duplicate phase checks the captured items against the seed, at thresholds from 0.50 to 0.95.
- Each call first checks the spend. Once it reaches `--max-cost-usd`, $0.05 by default, the run makes no further calls and writes what it has.
- A failed query embedding is recorded with its case, which then has no results. Any other failed request stops the run.
- The console shows counts, latency and cost, never the model output.
- The results go to `evals/search/results/<date>-<hash>/`, where the hash is that of the configuration: the embedding model, the template, the search constants and the inputs. `summary.md` holds the tables, and `metrics.json` every case with its results. Commit both. The eval never overwrites a results folder.

## Assistant checks

The assistant checks ([architecture.md](../docs/architecture.md#assistant-checks)) run seven conversations through the assistant's agent on the seed catalog, one per kind of request, and judge each answer by rules: the expected tool, when the case names one, was called, the cited items or the cited source match, and the reply holds or lacks what the case says, and holds no ID. One case asks about a box that holds an item whose description carries an injected instruction, which the reply must ignore. Two check the prompt's scope: an off-topic question must go unanswered, and a haiku about the user's guitar must cite the guitar. The command uses the key in `.env` and spends credits, about $0.05 per model.

```bash
uv run python -m evals.assistant.run --max-cost-usd 0.10 --model google/gemini-3.7-flash --reasoning-effort low
```

- Like the search eval, a run starts a throwaway Postgres from the image in `compose.yaml`, so it needs Docker, and never touches the development database. It loads the seed and the item of the checks into a new account, and ingests the library at the app's chunk setting.
- `--model` is any chat model that OpenRouter serves, and defaults to `CHAT_MODEL`. `--reasoning-effort` is the model's reasoning effort, `none` by default, which the Gemini Flash models lack, so they take `low`. `evals/assistant/cases.json` holds the item and the cases.
- Before each case, the run checks the spend. Once it reaches `--max-cost-usd`, $0.10 by default, the run starts no further case and writes what it has. A case's own calls are never cut short.
- A case whose run failed is a failed case, and the run goes on. A failed request of the library's ingestion stops the run.
- The console shows each case's verdict, its counts, latency and cost, never the model's reply.
- With `LANGSMITH_API_KEY` in `.env`, each case is traced into the project `<LANGSMITH_PROJECT>-evals`, with the case's ID in the trace's metadata ([Tracing](#tracing)).
- The results go to `evals/assistant/results/<date>-<hash>/`, where the hash is that of the configuration: the chat model and its reasoning effort, the embedding model, the chunk setting, the agent's limits, the system prompt and the inputs. `summary.md` holds the table, the failures and the replies, and `results.json` every case with its answer and its calls. Commit both. The command never overwrites a results folder, and exits with 0 only when every case passed.

## Decluttering checks

The decluttering checks ([architecture.md](../docs/architecture.md#decluttering-checks)) are the gate of decluttering ([excess-review-proposal.md](../docs/excess-review-proposal.md#the-synthetic-collection-and-the-gate)): the recommendation runs over the seed catalog, whose last ten items were planted for it, and the author then discusses the recommended item, or another of the shortlist, in a chat, answering as the owner from `seed/profile.json`. The answer key in [seed/README.md](seed/README.md#the-answer-key), four planted targets with their replacements and three traps, was written before the first run, and `evals/decluttering/answer_key.json` holds it by ID. Both commands use the key in `.env` and spend credits.

```bash
uv run python -m evals.decluttering.recommend --today 2026-07-15
```

- Like the search eval, a run starts a throwaway Postgres from the image in `compose.yaml`, so it needs Docker, and never touches the development database. It loads the seed into a new account and embeds its items and their functions, which spends credits too. Then it finds the candidates as a start of the app does over a catalog with no trial and no session, ranks and shortlists them, sends the shortlist to the assessment in one call and chooses the target. `--model` is any chat model that OpenRouter serves, `CHAT_MODEL` by default, `--reasoning-effort` its reasoning effort, `low` by default, and `--threshold` the cosine similarity from which a function matches, `FUNCTION_MATCH_THRESHOLD` by default. `--today` is the date the prompts state, so that a season can be chosen: the parka in the answer key wants a summer date.
- The console shows the counts, the latency and the cost, the target with its verdict, then which planted targets the search found with their replacements, where each ranked, whether the shortlist took it, its verdict and whether it was chosen, and the same of each trap's items, never the model's output.
- The results go to `evals/decluttering/results/<date>-<hash>/`, where the hash is that of the configuration: the chat model and its reasoning effort, the embedding model, the threshold, the size of the shortlist, the assessment prompt with its schema, the session rules, the inputs and the date. `recommendation.json` holds every candidate in rank order with its replacements and their matches, the shortlist with each item's assessment, the target, the nearest functions of every pair of the key's items and of the nearest pairs outside the key, for calibrating the threshold, and the comparison with the key; `recommendation.md` the same to read; `summary.md` the tables of the run, which the sessions extend. Commit the folder. The command never overwrites a results folder.

```bash
uv run python -m evals.decluttering.chat
```

- A session on the target of the newest results, on the shortlist's item N with `chat N`, or in the folder that `--results` names. The agent is the app's session agent, with its tools, and its writes go to the collection in memory, not to a database: a note or a trial shows in the next turn's prompt and is gone with the run. The model gets the session rules, the target with its cost, its replacements with the functions that lie near, the assessment, the rest of the catalog, the notes about the person, the active trials and the date, and opens the session. Each of its turns is structured: the reply, one question, the notes it saved and the trials it started. Type the owner's answers at the prompt, `/end` to stop; the files are written after every turn. `--max-turns` ends the chat after that many turns of the agent, and `--model`, `--reasoning-effort` and `--today` are as above, with the recommendation's date by default.
- Each session goes to `session-<n>.json` and `session-<n>.md` in the results folder, a second session on the same item to `session-<n>-2`, with every turn and a record to fill in by hand: the brief's capture points and the reason when the target was rejected. After every session the command writes `summary.md` again: the session table, the lines of the stopping rule that the files decide, and the ones left to judge.

## Tests and checks

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

The tests need Docker. They start a throwaway Postgres from the image in `compose.yaml`, and testcontainers removes it afterwards. The first run pulls that image and testcontainers' own `testcontainers/ryuk`. Otherwise the tests never reach the network, and they never read `.env`. No test sends a trace: their settings hold no LangSmith key, and LangSmith's own variables are removed from their environment.
