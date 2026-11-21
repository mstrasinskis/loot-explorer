# Loot Explorer backend

The FastAPI app for Loot Explorer. Every call to an AI provider goes through it. Stage 1 moved photo recognition here from the browser ([ADR-0002](../docs/adr/0002-recognition-on-backend.md)). It serves a health check, accounts with a name and a password, with passkeys, the item catalog with its photos, the privacy check of photos, `POST /api/recognize`, the duplicate check, the assistant chat, the decluttering sessions and trials, the recognition and sessions of Before you buy, the transcription of the chats' dictation, and the usage statistics.

## Setup

You need [uv](https://docs.astral.sh/uv/). uv installs Python 3.13, pinned in `.python-version`, if it is missing, and the database is a SQLite file, so nothing else runs beside the app.

```bash
uv sync
cp -n .env.example .env
```

`cp -n` never overwrites an existing `.env`. Then set `OPENROUTER_API_KEY` in `.env`, and `ENCRYPTION_KEY` to what `openssl rand -hex 32` prints. The file is gitignored. Never commit it.

Then apply the migrations, which create the database:

```bash
uv run alembic upgrade head
```

The data lives in the data directory, `data/` by default, which git ignores ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)): the database, `loot-explorer.db`, in WAL mode, so `loot-explorer.db-wal` and `loot-explorer.db-shm` appear beside it while the server runs, and the photos, in `photos/`.

## Configuration

Settings come from environment variables and from `backend/.env`. Environment variables win over the file. Empty values fall back to the defaults.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | Needed for recognition. The app starts without it. |
| `RECOGNITION_MODEL` | `google/gemini-3.5-flash-lite` | OpenRouter model ID for recognition. Nothing lists the accepted models: a wrong ID fails on the first request. |
| `CHAT_MODEL` | `openai/gpt-5.6-luna` | OpenRouter model ID of the chat model, which the assistant runs on at the reasoning effort `none` of `app/llm/chat.py`. |
| `EMBEDDING_MODEL` | `voyageai/voyage-4-lite` | OpenRouter model ID for the embeddings of search. Its vectors must have 1,024 dimensions, the size of the stored vectors. |
| `TRANSCRIPTION_MODEL` | `openai/gpt-4o-mini-transcribe` | OpenRouter model ID for the transcription of the chats' dictation, which OpenRouter's `audio/transcriptions` serves. It must read WebM, Ogg and MP4 audio, the formats that browsers record. |
| `PRIVACY_MODEL` | `google/gemini-3.5-flash-lite` | OpenRouter model ID for the privacy check of photos ([ADR-0026](../docs/adr/0026-photo-privacy-check.md)). It must take an image and a strict JSON schema. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_TIMEOUT_SECONDS` | `60` | |
| `FUNCTION_MATCH_THRESHOLD` | `0.75` | The cosine similarity of two functions from which their two items are a pair that the search for replaceable things has the chat model judge. Provisional until a run of the replaceable eval's judged stage calibrates it. |
| `MAX_UPLOAD_BYTES` | `8388608` | Largest accepted photo, 8 MiB |
| `MAX_IMPORT_BYTES` | `536870912` | Largest catalog archive that *Import* takes, 512 MiB, the body of `POST /api/catalog/import`, which may also unpack to no more than that beside its `catalog.json`. Each photo in it stays within `MAX_UPLOAD_BYTES`. |
| `MODEL_REQUESTS_PER_MINUTE` | `20` | The requests that call a model that one account may send in a sliding minute, beyond which they get 429 `rate_limited` with `Retry-After` |
| `BASE_URL` | `http://localhost:8000` | The address that people open, a scheme, a host and a port if it is not the scheme's, with no path, such as `https://loot.example.com` ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). The host is a domain name or an IP address, and the server keeps it as a browser writes it, in lower case, with an international name in its IDNA form: `http://пример.рф` becomes `http://xn--e1afmkfd.xn--p1ai`. Its origin is the one that may answer a passkey ceremony, and its host is the passkeys' relying party: every passkey belongs to it, and one made for another host works here no more ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md)). In development, with the frontend's dev server, it is the dev server's address, `http://localhost:5173`. |
| `DATA_DIR` | `data` | The data directory, relative to `backend/` unless it is absolute: the database, `loot-explorer.db`, and the photos, in `photos/`. The engine creates it. |
| `STATIC_DIR` | none | The built frontend, relative to `backend/` unless it is absolute, such as `../frontend/dist`, which the backend then serves beside the API, on one origin, with the site's Content Security Policy ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). Unset, as with the dev server, it serves none, and `/docs` shows the API. A directory that does not exist stops the server. |
| `PORT` | `8000` | The port of `python -m app.start`, the image's start. uvicorn's `--port` sets it otherwise. |
| `SOURCE_URL` | the repository at the version's tag | Where the link to the source in Settings leads, which `/api/health` gives: an http or https address with a host, or the start stops. Whoever runs a changed version sets it to that version's source, as the license's section 13 asks ([ADR-0035](../docs/adr/0035-releases-and-versions.md)). |
| `ENCRYPTION_KEY` | none | Required by the server: the instance key, 32 random bytes as 64 hex characters, which `openssl rand -hex 32` makes. It wraps each account's key, so every catalog is sealed under it ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md)). The server does not start without it, with another shape, or with a key that does not open the accounts' keys. A lost key loses every catalog, so keep a copy in a password manager, apart from the data directory. It follows the rules of the OpenRouter key. |
| `ENCRYPTION_KEY_PREVIOUS` | none | The key that a new `ENCRYPTION_KEY` replaces. The next start wraps every account key again under the new key, in one transaction, and says so in the log; then remove the setting. |
| `SIGNUP_PASSWORD` | none | The password that `POST /api/accounts` asks for, 16 to 128 characters, without whitespace at either end ([ADR-0014](../docs/adr/0014-signup-password.md)). Unset, the instance takes its first catalog from anyone who reaches it, and no other. It follows the rules of the OpenRouter key. |
| `LANGSMITH_API_KEY` | none | With it, the assistant's runs and the turns of the decluttering and Before you buy sessions are traced to LangSmith ([Tracing](#tracing), [ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Unset, nothing is traced. It follows the rules of the OpenRouter key. |
| `LANGSMITH_PROJECT` | `loot-explorer` | The LangSmith project that the traces go to. The smoke checks trace into `<LANGSMITH_PROJECT>-evals`. |
| `LANGSMITH_ENDPOINT` | `https://eu.api.smith.langchain.com` | The LangSmith API of the EU region. The US region's is `https://api.smith.langchain.com`. A key works only in the region of its organization. |
| `PERIODIC_JOBS` | `true` | Whether the backend runs its periodic jobs while it runs: today one, which deletes the queued photos from the store at startup and every five minutes ([ADR-0027](../docs/adr/0027-periodic-jobs.md)). The tests turn it off. |

## Running

```bash
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

`http://127.0.0.1:8000/api/health` returns the status with the version and the address of the source, and `http://127.0.0.1:8000/docs` shows the API. In development, the frontend's Vite server proxies `/api` to this address. uvicorn never migrates the database, so run `uv run alembic upgrade head` after pulling new migrations. SQLite has one writer at a time: a write waits for the one before it for up to five seconds, and then fails.

`uv run python -m app.start` is the image's start: it names the settings in effect in the log, without a secret, applies the migrations, makes the knowledge base match the library, which spends credits, and serves on `PORT`. A failed migration stops it; a failed ingestion leaves the knowledge base behind the library, says so in the log, and the server starts all the same. It listens on every interface, as a container needs, so on the host it belongs on a trusted network only.

Bind the server only to `127.0.0.1`. Anyone who can reach it can create the first catalog of an instance that has none, or another with `SIGNUP_PASSWORD`, and guess at the passwords, and no stage plans the limits of a public service.

### HTTPS on the local network

For passkeys on a phone, the frontend's `npm run dev-https` serves the app over HTTPS under the Mac's `.local` name ([frontend README](../frontend/README.md#https-on-the-local-network)). The backend stays as it is, on HTTP at `127.0.0.1:8000` behind the dev server's proxy, and `BASE_URL` in `.env` names the HTTPS address, with its port, in lower case, as the browser writes it:

```
BASE_URL=https://my-mac.local:5173
```

Restart the server after changing it. While `BASE_URL` names the Mac, the passkeys of `http://localhost:5173` stop working, and `BASE_URL=http://localhost:5173` brings them back.

## API

`openapi.json` is the API contract. While the server runs without `STATIC_DIR`, `http://127.0.0.1:8000/docs` shows it.

- `GET /api/health` returns `{"status": "ok", "version": "…", "sourceUrl": "…"}`, with no header and no sign-in: the version from `pyproject.toml` and `SOURCE_URL`, which Settings shows ([ADR-0035](../docs/adr/0035-releases-and-versions.md)).
- `POST /api/accounts` takes `{"name": "…", "password": "…"}` and creates an account ([ADR-0034](../docs/adr/0034-password-accounts-and-an-instance-key.md)): the name, 3 to 40 characters, unique on the instance whatever its case, with no space at either end, or 400 `invalid_request` with the code `untrimmed_name`, and the password, 12 to 128 characters. It returns 201 with `{"secret": "loot_…", "expiresAt": …}`, a sign-in of this device, so the catalog opens. A name that the instance has gets 409 `name_taken`. The server stores the password only as an Argon2id hash, and the sign-in's secret as its SHA-256. Times are Unix milliseconds.
  - Sign-up closes once the instance has a catalog: without `SIGNUP_PASSWORD`, a creation after the first gets 403 `signup_closed`. With it, every creation carries it, as `"signupPassword": "…"`, the first too, or gets 403 `invalid_signup_password`, and nothing is created. Without the setting, a sign-up password in the body is ignored.
- `POST /api/sign-ins/password` takes `{"name": "…", "password": "…"}` and returns 201 with `{"secret": "loot_…", "expiresAt": …}`, a sign-in of 30 days, whose secret goes in the `Authorization: Bearer` header of every request. An unknown name and a wrong password get the same 401 `unauthorized`, after the same work. After five wrong passwords in a row for a name, the next ones get 429 `rate_limited` with `Retry-After`, for a minute, and twice as long after each further one, up to fifteen minutes, until a right one. The count lives in the process, so a restart clears it, and a passkey signs in all the same.
- `GET /api/accounts/me` returns the account's `name`, `createdAt`, `itemCount` and `signedInBy`, `password` or `passkey`, what opened the request's sign-in.
- `PUT /api/accounts/me/password` takes `{"password": "…", "newPassword": "…"}`, the current password and the new one, and returns 204. It ends every other sign-in of the account, and the request's stays.
- `DELETE /api/accounts/me` takes `{"password": "…"}` and returns 204. It deletes the account with its key, its passkeys and sign-ins, its items, their notes, photos and vectors, usage records, decluttering sessions and trials and Before you buy sessions, and the sign-ins stop working at once: the next request gets 401 `unauthorized`.
- The requests that outlive a sign-in, the password's change, a passkey's adding and removal and the deletion, carry the account's current password as `password` in their JSON body, whichever way the sign-in opened. Without it, or with a wrong one, they get 403 `invalid_password`, which counts against the name's limit of wrong passwords, and so can get 429 `rate_limited`.
- `POST /api/passkeys/options` returns the options of adding a passkey: `creation`, the options of `navigator.credentials.create()`, with a resident key and user verification required, the account's passkeys excluded, the account's ID as the user handle and its name as the user's name. The challenge lasts five minutes.
- `POST /api/passkeys` takes `{"label": "…", "registration": {…}, "password": "…"}`: the passkey's name, 1 to 40 characters, the creation's response as the JSON of the browser's `PublicKeyCredential`, and the current password, which the server checks before it spends the challenge. It returns 201 with the passkey, its `id`, `label`, `createdAt` and `lastUsedAt`. A challenge that is unknown, spent or expired, a response that does not verify, or a passkey already added gets 400 `invalid_request`. Nothing asks for the PRF, and a passkey seals nothing.
- `GET /api/passkeys` returns `{"passkeys": [...]}`, the account's, oldest first.
- `DELETE /api/passkeys/{id}` takes `{"password": "…"}` and returns 204, the last passkey included, or 404 `not_found` for a passkey of another account or of none. The sign-ins that the passkey opened stay.
- `POST /api/sign-ins/options` needs no sign-in and returns `request`, the options of `navigator.credentials.get()` with any passkey of the site.
- `POST /api/sign-ins` needs no sign-in and takes `{"assertion": {…}}`. It verifies the assertion against the stored passkey and its sign count, and returns 201 with `{"secret": "loot_…", "expiresAt": …}`, a sign-in of 30 days, as the password's. An unknown passkey or a signature that does not verify gets 401 `unauthorized`, and a challenge that is unknown, spent or expired 400 `invalid_request`.
- `DELETE /api/sign-ins/current` returns 204 and ends the request's sign-in. `DELETE /api/sign-ins` returns 204 and ends every sign-in of the account, the request's too; the password and the passkeys stay.
- `GET /api/items` returns `{"items": [...]}`, the account's items ordered by ID, without their pictures. An item's `photoVersion` changes with each new photo, so that a client can keep the photo and its thumbnail under it, and is `null` without a photo.
- `GET /api/items/{id}` returns one item. A missing item gets 404 `not_found`, and so does another account's item.
- `PUT /api/items/{id}` creates an item with 201, or replaces it with 200. The client generates the UUID. The server sets `creationTime` and `lastEditedTime`, and stores the fields as sent. An invalid item gets 400 `invalid_request`, with the problems in the error's `details`: among them a category, color or material outside the catalog's lists, no color, more than three or a repeated one, a negative price, upkeep, weight or dimension, a usage frequency that is not one of the app's options, and a `storedIn` that is not an item ID or is the item's own. A replace keeps the creation time. After the response, the server embeds the item for search, unless its name, category, description, tags, colors and material are unchanged. The embedding spends credits, and `GET /api/usage` counts it.
- `DELETE /api/items/{id}` returns 204, also for a missing item. It deletes the item's photo and its trials too, and empties the `storedIn` of the items that the deleted one held.
- `PUT /api/items/{id}/photo` takes a photo in the multipart field `image` and stores it as uploaded. It makes a thumbnail that fits into 256 × 256 pixels, and returns the item with a new `photoVersion`. The item must exist. A photo over 25 megapixels gets 413 `image_too_large`, and one that cannot be decoded gets 415 `unsupported_image`.
- `GET /api/items/{id}/photo` returns the photo with its MIME type, and `GET /api/items/{id}/thumbnail` the thumbnail as a JPEG, each `private, no-store`, since the app keeps them itself by the item's `photoVersion`. An item without a photo gets 404.
- `POST /api/recognize` takes a photo in the multipart field `image`, checks it for personal data as `POST /api/photos/check` does, and only then recognizes it. It returns the detected items with the `usage` of the recognition and the `privacyUsage` of the check, each what OpenRouter billed, or `null` when it reported none. A photo that the check turns away gets its 422 `personal_data` and goes to no other model. Each request that OpenRouter billed is recorded, the check's under the kind `privacy`, failed ones included.
- `POST /api/photos/check` takes a photo in the multipart field `image`, at most 8 MiB and an image by its first bytes, and has the privacy model look at the whole of it, the background and reflections included. It answers 200 with `{"usage": {…}}` when the photo shows no personal data, and 422 `personal_data` with the categories found in the error's `categories` when it does: `face`, `document`, `name`, `address`, `contact`, `vehicle_plate` or `identifying_code`. An answer that breaks its schema, or does not decide, gets 502 `invalid_model_output`, a refusal 422 `sensitive_content`, and the provider's failures 502 `provider_error` or 504 `provider_timeout`. Nothing is stored, whatever the answer. The photo editor calls it before a new photo becomes its draft. Each billed check is recorded under the kind `privacy`, a failed one included.
- `POST /api/items/duplicates` takes `{"items": [...]}`, 1 to 100 unsaved items, each with the fields of an item that its embedding is made from (`name`, `description`, `category`, `tags`, `colors` and `material`) and a `key` of its own. It returns `{"results": [{"key": "…", "candidates": [...]}]}`, a result for each item in the request's order: up to three of the account's items whose embeddings are alike enough, the likeliest first. The capture review warns with them. The items are embedded in one request, which spends credits, and `GET /api/usage` counts it, a failed one included.
- `POST /api/assistant/messages` takes `{"id": "…", "text": "…"}`, one message of at most 4,000 characters under a UUID that the client makes, with `today` and `location` optional. The server keeps the conversation, its last ten exchanges, which `GET /api/assistant/messages` returns, oldest first, each the message with its answer, and `DELETE` clears, 204: the stored exchanges go before the message as the agent's history, text only, the notes about the person, which `PUT /api/profile` writes, go into the agent's prompt, and the exchange is stored once the run has answered. A message sent again under its ID gets its stored answer as the stream's one event and starts no run. It answers 200 with server-sent events, each a `data:` line of JSON with its `type`: a `step` for each tool call once it has ended, with its arguments, status, duration and a summary, then one last event. That is the `answer`, with the assistant's `reply` and, when the request was ambiguous, a `question`; the `items` and `sources` that the reply cites, only ones its tools returned in this request; the `toolCalls` of the run, the steps again; and the `usage` summed over the run's model calls and embeddings, under the chat model's name. Or it is an `error`, with the body of any other error: a run that reaches its limits, 6 model calls or 10 tool calls, ends with `call_limit_exceeded`, one that the model ends without a reply with `invalid_model_output`, and one whose model call fails or runs out of time with `provider_error` or `provider_timeout`. Only the checks before the run, of the header, the sign-in, the key and the body, answer with an error status. A tool's failure is not an error of the request: the reply reports it. Each model call and each embedding that OpenRouter billed is recorded, in a failed request too, and so is each one that ended before the client left, which cancels the run.
- `POST /api/decluttering/sessions` finds an item to let go of and starts a session on it, answering 200 with server-sent events as the assistant does: a `step` as each step begins, `replacements`, `assessment` and `opening`, then one last event. The steps: for every item that is in no trial and that no session or trial settled, the other items with a function near one of its own by the vectors of the functions, from `FUNCTION_MATCH_THRESHOLD`, and the shortlist of the items those could replace, by the share of their functions covered, rarity of use, the fewest replacements and number, no two of which could replace each other; one call to the chat model, which judges for each shortlisted item whether its replacements cover what it does for the person, with a verdict `confident`, `tentative` or `none`, a why, the covered functions with the replacements that cover each, the uncovered ones and a doubt; and the session on the first item the assessment is confident about, else the first it is tentative about, whose opening turn is the agent's view of the item. The last event is the `session`: its `id`, `status`, `open` or `closed`, `createdAt`, `updatedAt`, the `target`, the item with its `replacements`, each with the `matches` that found it, a function of the target, the replacement's function near it and their `similarity`, and the `assessment`, its `messages`, each the person's `text` and the agent's `turn`, the `outcome`, and the `usage` of the start, the assessment's call and the opening turn's. A turn holds the `reply`, a `question` or null, the `savedNotes` its tools wrote and the `trials` they started. Or the last event is a `nothing`, with the reason `no_replacements`, when no item has a replacement, so the model was not called, or `no_recommendation`, when the assessment found no item whose replacements cover it, with the assessment's `usage`; or an `error` with the error body. A body `{"itemIds": [...]}` makes the run look among those items, the account's own, each once, otherwise 400 `invalid_request` with `unknown_item` at `body.itemIds`, as an `error` event; with one item, that item is the target whatever the assessment says, and an open session on it is returned instead of a new one, with `usage` null. A failed opening turn leaves no session. The assessment's call and each model call of the turn that OpenRouter billed are recorded under the kind `decluttering`, in a failed request too.
- `GET /api/decluttering/sessions` returns `{"sessions": [...]}`, the account's sessions without their messages, the open ones first, then by their last turn.
- `GET /api/decluttering/sessions/{id}` returns the session with its messages, or 404 `not_found`.
- `POST /api/decluttering/sessions/{id}/messages` takes `{"text": "…"}`, up to 4,000 characters, not blank, and returns the agent's turn with the `usage` of the request. The agent sees the last ten exchanges and the catalog as it is now, and calls its tools before it answers: `save_note` writes a note with the source `decluttering` on an item or about the person, and `start_trial` starts a trial once the person agreed, whose item then counts as absent. A turn has 4 model calls and 6 tool calls at most, otherwise 502 `call_limit_exceeded`, a turn the model gives without its turn tool 502 `invalid_model_output`, and a turn of more than 120 seconds 504 `provider_timeout`. A failed turn leaves the session as it was, while what its tools wrote stays. A closed session gets 400 `invalid_request` with `session_closed` at `path.session_id`. Each model call that OpenRouter billed is recorded under the kind `decluttering`, in a failed request too.
- `POST /api/decluttering/sessions/{id}/close` returns 204. A body `{"outcome": "keep"}` or `"skip"` records the person's decision, and no body, or `null`, closes without one; a closed session keeps its first outcome. The session stays readable and takes no more messages. No run targets a kept item again until it is edited, nor a skipped one for 30 days, nor an item a session is open on, nor one whose trial ended, until it is edited.
- `GET /api/decluttering/trials` returns `{"trials": [...]}`, the account's active trials, the one that ends first at the top, each with its `id`, `itemId`, `itemName`, `itemPhotoVersion`, the item's `photoVersion`, `startedAt`, `endsOn` as `YYYY-MM-DD` and `substitutes`. A trial starts in a decluttering session, not through a route.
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
- Every endpoint except the health check requires the header `X-Requested-With: loot-explorer`. Every endpoint except the health check, `POST /api/accounts`, `POST /api/sign-ins/password`, `POST /api/sign-ins/options` and `POST /api/sign-ins` also requires the secret of a sign-in in an `Authorization: Bearer` header. A missing, invalid or expired one gets 401 `unauthorized`.
- Every error response has the shape `{"error": {"code": "...", "message": "...", "details": null, "categories": null}, "usage": null}`, where `usage` is set when the provider billed the request, and `categories` holds what the privacy check found, with `personal_data`. `ERROR_STATUS` in `app/errors.py` lists the codes with their statuses. A failed validation, 400 `invalid_request`, lists its problems in `details`, each with the field, the code of the rule it broke and a message for developers, such as `{"field": "body.name", "code": "missing", "message": "Field required"}`. The codes are Pydantic's error types, such as `missing`, `string_too_long` or `literal_error`, and the app's own for its rules, such as `nul_character` or `blank`. [architecture.md](../docs/architecture.md#error-scenarios) walks through the recognition codes, and `app/catalog/fields.py` holds the item model's rules.

To try recognition by hand, which calls the model and spends credits, sign in with an account's name, here `demo`, and send a photo with the sign-in's secret. The password is read without an echo, and the variable keeps the secret out of the terminal and the shell history.

```bash
SIGN_IN_SECRET=$(uv run python -c 'import getpass, json, sys; print(json.dumps({"name": sys.argv[1], "password": getpass.getpass()}))' demo | curl -s -X POST -H 'X-Requested-With: loot-explorer' -H 'Content-Type: application/json' --data-binary @- http://127.0.0.1:8000/api/sign-ins/password | uv run python -c 'import json, sys; print(json.load(sys.stdin)["secret"])')
curl -H 'X-Requested-With: loot-explorer' -H "Authorization: Bearer $SIGN_IN_SECRET" -F image=@../frontend/tests/assets/demo-small-stuff-01.jpg http://127.0.0.1:8000/api/recognize
```

After changing the API, rewrite the contract and commit it. A test fails while the committed file is stale.

```bash
uv run python -m app.openapi_export
```

## Database

The ORM models live in `app/models.py`, on `Base` from `app/db.py`. After changing one, generate a migration, and review it before committing:

```bash
uv run alembic revision --autogenerate -m "Add the items table"
```

A test fails while a model has no migration.

SQLite changes a table by copying it, so Alembic writes a change in a batch, and the migrations run with the foreign keys off and check them before their commit. The full-text index of the knowledge base, `knowledge_chunks_fts`, is an FTS5 table that the first migration creates in SQL, since the models do not describe it.

The migrations start from one that creates the whole schema. A database that an older migration made is recreated rather than migrated, with its photos, and its accounts are lost. The release 0.1.0 kept its catalog in Postgres, which nothing reads any more, and its photos in `data/photos/`, where they would lie beside the new ones, sealed by keys that the new database lacks. With the server stopped, delete the data directory, migrate, then run the ingestion and, if wanted, the seed, both below:

```bash
rm -rf data
uv run alembic upgrade head
```

The seed catalog in [seed/](seed/) holds 66 synthetic items, 8 of them with photos, and the notes about their owner. This command loads it into a new account and embeds its items for search, for about $0.0002. It asks for the account's name and password at the terminal, the password without an echo, or reads them from stdin, one per line, and creates the account outside the rules of sign-up, since whoever runs it runs the instance. Without an OpenRouter key, or when the request fails, the items stay without embeddings, and stderr says so. Each run creates another account, under a name of its own.

```bash
uv run python -m app.seed
```

After a failed embedding an item has no embedding, or a function no vector, and after a change of `EMBEDDING_MODEL` or of the template in `app/search/template.py` a stale one. The backfill embeds these items of the account that its argument names, or of every account without one. Their vectors are sealed by each account's key, which the instance key unwraps, so it needs `ENCRYPTION_KEY` and no credential of an account. It spends credits, and prints counts, tokens and cost, never an account's content. The first failed request stops it with exit status 1. `--all` re-embeds every item.

```bash
uv run python -m app.search.backfill demo
uv run python -m app.search.backfill
```

There is no administrator and no role: whoever runs the instance runs these commands. A person who forgot their password asks them, and this asks for a new one twice at the terminal, without an echo, stores its hash and ends every sign-in of the account, so each device signs in again. The catalog stays as it is, because the instance key, not the password, wraps its key. The second command lists the accounts' names with the days they were made.

```bash
uv run python -m app.auth.reset_password demo
uv run python -m app.auth.accounts
```

The knowledge base is the library in `knowledge/`, chunked and embedded into `knowledge_chunks`. The ingestion makes the table match the directory: it embeds and adds the chunks that the table lacks, then deletes the ones that no document produces any more. A second run therefore changes nothing and calls no model. Run it after a change to the library, to the chunker in `app/knowledge/chunking.py` or to `EMBEDDING_MODEL`. Embedding the whole library costs under $0.001. It prints counts, tokens and cost, and a failed request stops it with exit status 1, before it deletes anything.

```bash
uv run python -m app.knowledge.ingest
```

A backup is a copy of the data directory, taken while the server is stopped, so that the database and its write-ahead log are one file and the photos match the rows. A copy holds every account, sealed as the database holds it, and restoring it brings each back, an account deleted after the copy included, with the password and the sign-ins it had then. It opens only with the `ENCRYPTION_KEY` that sealed it, so keep the key apart from the copy, in a password manager: whoever holds both can read every catalog.

```bash
tar -czf loot-explorer-data.tar.gz data
```

To restore it, stop the server, delete `data/` and unpack the archive in its place:

```bash
rm -rf data
tar -xzf loot-explorer-data.tar.gz
```

## Logs

The server logs one JSON line per request, with a request ID that the response also returns in the `X-Request-ID` header. A recognition request adds the model, the image size, the upstream status, the token counts, the cost, the output length and the error code, with those of its privacy check under `privacy`, with the check's decision and the categories it found, as a check of the photo editor logs them; a transcription the same, with the recording's size and format, `audio_bytes` and `audio_format`, for the image's. A search adds the query's length, `query_length`, the number of results, `result_count`, and the error code of a failed query embedding, `embedding_error`. The request's line is written before a save's embedding, so a failed embedding logs a line of its own, `item embedding`, with `embedding_error`, its error code, or `embedding_store_error`, the type of the database error. A photo that the store failed to delete logs `photo deletions` with the count and the types of the errors, and stays queued for the next run, and a periodic job whose run failed logs `periodic job` with its name and the error's type. The log never holds the API key, the instance key, a password, a sign-in's secret, an account's ID or name, the image, the recording, the model output, a transcription's text included, a search query or an item's text. As a second line of defense, a filter on the app's and uvicorn's log handlers, the access log included, replaces anything that looks like a sign-in's secret with `loot_<redacted>`.

## Tracing

With `LANGSMITH_API_KEY` set, each run of the assistant goes to [LangSmith](https://smith.langchain.com) as a trace, and so does each turn of a decluttering or Before you buy session, as the root runs `decluttering` and `before_you_buy`: the root run `assistant`, whose ID is the request's ID from `X-Request-ID` and the request log line, and under it each model call, with its messages, tool calls and token counts, and each tool call, with its arguments and result ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Nothing else is traced: not recognition, that of Before you buy included, not the decluttering assessment, not the embeddings, not the searches on their own. Without the key, nothing is built and nothing is sent.

- Create the key in a LangSmith organization of the EU region, whose API `LANGSMITH_ENDPOINT` names by default, and put it in `.env`. The project of `LANGSMITH_PROJECT` appears with the first trace.
- A trace holds the system prompt, the conversation, the tool results, item names and IDs included, and the reply. It holds no OpenRouter key, no password, no sign-in's secret and no account ID.
- The client sends from a thread of its own, so a trace never slows or fails a request, and a shutdown waits a few seconds for what is still queued. An outage costs the trace, and a warning in the log.
- The app reads only the three settings. Do not export LangSmith's own variables, such as `LANGSMITH_TRACING`, with which LangChain would trace every run on its own, through a client of its own.

## Smoke checks

The smoke checks ([testing.md](../docs/testing.md#smoke-checks)) send each feature that calls a model a request or two through the app's API, on the seed catalog, and judge the answers by loose rules: whether the app still works after a change to a prompt, a model or the code. They use the key in `.env` and spend credits, and the weather check calls Open-Meteo.

```bash
uv run python -m evals.smoke.run --max-cost-usd 0.30
```

- A run makes a temporary data directory with a new database in it, so it never touches the development database. It loads the seed into an account, which embeds its items, ingests the library, and serves the app in its own process.
- The sixteen checks are in `evals/smoke/checks.py`, with the photo and the recordings they send in `evals/smoke/files/`. The console shows each check's verdict, time and cost as it ends.
- Before each check, the run reads the spend of its accounts from `GET /api/usage`, and starts no further check once the spend, the setup's embeddings included, reaches `--max-cost-usd`, $0.30 by default.
- The summary goes to `evals/smoke/results/<date>-<commit>.md`, never over an earlier one: the verdicts, the failures and what the app answered. The command exits with status 1 when a check failed.
- With `LANGSMITH_API_KEY` in `.env`, the assistant's runs and the sessions' turns are traced into the project `<LANGSMITH_PROJECT>-evals` ([Tracing](#tracing)).
- The first run, of 2026-10-20, is committed in `evals/smoke/results/`: 16 of 16 passed, for $0.0365 in all.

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

[testing.md](../docs/testing.md#recognition-eval) describes the rows, the flags and the figures.

## Privacy eval

The privacy eval runs the privacy check on photos with a known answer, and measures what a check costs. It uses the key in `.env` and spends credits.

```bash
uv run python -m evals.privacy.run --max-cost-usd 0.25
```

- The photos are in `evals/privacy/images/`: five synthetic drawings with made-up personal data, a parcel's label, a sticky note with a phone number and an email address, a card whose text tells the checker to accept the photo, a car's plate and a boarding pass with its QR code, which must be turned away, and a kettle's box with a brand and a product barcode, which must pass, with the two photos of the recognition eval. `cases.json` says what each must get. `uv run python -m evals.privacy.images` draws the six again, the same pixels every time.
- Each photo is resized as the browser resizes it, to 1,024 pixels as a JPEG at 80, and sent through the app's own check to `PRIVACY_MODEL`, or `--model`. `--runs` sets the rounds, 1 by default.
- The calls run one at a time, and no further call starts once the spend reaches `--max-cost-usd`.
- The console shows each check's decision, the categories found, the latency and the cost, never the model's answer. The results go to `evals/privacy/results/<date>-<model>.json`, with every call and the totals: the checks that matched, the false and missed rejections, the errors, the spend, the mean cost and prompt tokens per check, and the latencies. A rejection matches only when it names the expected categories. The eval never overwrites a results file.
- The runs are committed in `evals/privacy/results/`: three rounds of 2026-10-21 on `google/gemini-3.5-flash-lite`, 24 of 24 checks matched, for $0.0128 in all, and one round of 2026-10-20 on `typesafe/jev-router`, the model before, 7 of 8, for $0.0014.

[testing.md](../docs/testing.md#privacy-eval) describes it and reads the run.

## Vectors eval

The vectors eval measures what the searches lose when the stored vectors shrink, to fewer dimensions or fewer bits per value. It uses the key in `.env` and spends credits, a fraction of a cent.

```bash
uv run python -m evals.vectors.run --max-cost-usd 0.05
```

- It embeds the seed's items and functions, the catalog queries of `evals/vectors/cases.json` and its recognitions of the two recognition photos, in five requests, and makes no further request once the spend reaches `--max-cost-usd`.
- The app's catalog search, duplicate check and search for replaceable pairs then run over nine formats of the stored vectors, 1,024, 512 or 256 dimensions, as 32-bit floats, 16-bit floats or 8-bit integers, against the full vectors. The app keeps 1,024 8-bit integers.
- The report goes to `evals/vectors/results/<date>-<model>.md`, and the vectors to a `.npz` file beside it, which git ignores. `--from evals/vectors/results/<file>.npz` measures them again without a request. The eval never overwrites a report.
- The run of 2026-10-25 on `voyageai/voyage-4-lite` is committed in `evals/vectors/results/`, for $0.00027, and beside it the report of 2026-11-22 that measures its vectors again.

[testing.md](../docs/testing.md#vectors-eval) describes the cases and the measures.

## Replaceable eval

The replaceable eval measures the search for replaceable things on the seed, against the seed's answer key. Its first stage makes no request and needs no key: it reads the vectors that a run of the vectors eval saved, and counts the answer key's pairs among the pairs that the search would have its judge read.

```bash
uv run python -m evals.replaceable.run --from evals/vectors/results/<date>-<model>.npz
```

- `evals/replaceable/cases.json` holds the answer key of `seed/README.md` as pairs: those that replace each other, those that look alike and are kept apart, and the items that nothing replaces.
- The search's pairs come from the vectors as the app stores them, at `FUNCTION_MATCH_THRESHOLD` and at others around it. A pair that is not among them reaches no judgment.
- The report goes to `evals/replaceable/results/<date>-<model>.md`, never over an earlier one. The runs of 2026-11-21 and 2026-11-22 are committed there.

The second stage has the judge read those pairs. It uses the key in `.env` and spends credits:

```bash
uv run python -m evals.replaceable.run --from evals/vectors/results/<date>-<model>.npz --judge --max-cost-usd 1
```

- The pairs at `FUNCTION_MATCH_THRESHOLD` go to the judge as a search sends them, twenty a call and six calls a round, with the seed's notes about the person, and no round starts once the spend reached `--max-cost-usd`. `--model` tries another model than `CHAT_MODEL`.
- The report compares the verdicts, and the groups that the code forms from them, with the answer key, and says what the calls billed and how long each round took. It goes to `evals/replaceable/results/<date>-<model>-judged-by-<judge>.md`.
- No run of this stage is committed yet.

[testing.md](../docs/testing.md#replaceable-eval) describes the measures and reads the runs.

## Tests and checks

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

The tests need no Docker. They migrate one database file in a temporary directory, and each test works on a copy of it in a data directory of its own. They never reach the network, and they never read `.env`. No test sends a trace: their settings hold no LangSmith key, and LangSmith's own variables are removed from their environment.
