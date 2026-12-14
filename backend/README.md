# Loot Explorer backend

The FastAPI app for Loot Explorer. Every call to an AI provider goes through it. Stage 1 moved photo recognition here from the browser ([ADR-0002](../docs/adr/0002-recognition-on-backend.md)). It serves a health check, accounts with a name and passkeys, and no password, the item catalog with its photos, `POST /api/recognize`, the duplicate check, the assistant chat, with the search for the things that could replace each other among its tools, the recognition and sessions of Before you buy, the transcription of the chats' dictation, and the usage statistics.

## Setup

You need [uv](https://docs.astral.sh/uv/). uv installs Python 3.13, pinned in `.python-version`, if it is missing, and the database is a SQLite file, so nothing else runs beside the app.

```bash
uv sync
cp -n .env.example .env
```

`cp -n` never overwrites an existing `.env`. Then set `OPENROUTER_API_KEY` in `.env`. The file is gitignored. Never commit it.

Then apply the migrations, which create the database:

```bash
uv run alembic upgrade head
```

The background blur of a photo needs its model's files, which this writes into `models/`, ignored by git, from IS-Net's weights that it downloads from rembg's release on GitHub, 176 MB, and checks by their hash ([ADR-0044](../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). Without them the blur's routes answer 503 `not_configured`, and the rest of the app works.

```bash
uv run python -m app.background_blur.prepare
```

The data lives in the data directory, `data/` by default, which git ignores ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)): the database, `loot-explorer.db`, in WAL mode, so `loot-explorer.db-wal` and `loot-explorer.db-shm` appear beside it while the server runs, and the photos, in `photos/`. It holds every catalog in the clear ([ADR-0039](../docs/adr/0039-no-encryption-at-rest.md)).

## Configuration

Settings come from environment variables and from `backend/.env`. Environment variables win over the file. Empty values fall back to the defaults.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | Needed for recognition. The app starts without it. |
| `RECOGNITION_MODEL` | `google/gemini-3.5-flash-lite` | OpenRouter model ID for recognition. Nothing lists the accepted models: a wrong ID fails on the first request. |
| `CHAT_MODEL` | `openai/gpt-5.6-luna` | OpenRouter model ID of the chat model: the assistant's and the Before you buy sessions' in the quick mode, and the judge's and the functions' always, each at the reasoning effort of its tuning ([ADR-0037](../docs/adr/0037-tunings-by-model.md)). |
| `THOROUGH_CHAT_MODEL` | `openai/gpt-6.1-terra` | OpenRouter model ID of the assistant and the Before you buy sessions of an account in the thorough mode, a new account's, until it chooses *Quick* in Settings ([ADR-0038](../docs/adr/0038-quick-and-thorough-chats.md)). The same ID as `CHAT_MODEL` offers no choice. |
| `EMBEDDING_MODEL` | `voyageai/voyage-4-lite` | OpenRouter model ID for the embeddings of search. Its vectors must have 1,024 dimensions, the size of the stored vectors. |
| `TRANSCRIPTION_MODEL` | `openai/gpt-4o-mini-transcribe` | OpenRouter model ID for the transcription of the chats' dictation, which OpenRouter's `audio/transcriptions` serves. It must read WebM, Ogg and MP4 audio, the formats that browsers record. |
| `BACKGROUND_BLUR_MODEL` | `isnet-768` | The input of the background blur's model, IS-Net, which runs on the CPU in a worker process of its own: `isnet-1024`, `isnet-768`, `isnet-640`, or `off`, which hides the blur's buttons and answers 404 on its routes ([ADR-0044](../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). A larger input holds more memory while the worker runs, about 0.76, 0.57 and 0.48 GB, and the worker exits a minute after its last photo ([settings.md](../docs/settings.md#the-background-blur)). |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_TIMEOUT_SECONDS` | `60` | |
| `FUNCTION_MATCH_THRESHOLD` | `0.75` | The cosine similarity of two functions from which their two items are a pair that the search for replaceable things has the chat model judge. Provisional: at 0.75 the replaceable eval finds every pair of the seed's answer key among the pairs, and the judge that reads them is not calibrated yet. |
| `MAX_UPLOAD_BYTES` | `8388608` | Largest accepted photo, 8 MiB |
| `MAX_IMPORT_BYTES` | `536870912` | Largest catalog archive that *Import* takes, 512 MiB, the body of `POST /api/catalog/import`, which may also unpack to no more than that beside its `catalog.json`. Each photo in it stays within `MAX_UPLOAD_BYTES`. |
| `LOG_LEVEL` | `info` | The least level of what the log writes, the server's and the background blur's worker's: `debug`, `info`, `warning` or `error`. uvicorn's own `--log-level` sets its lines in development. |
| `LOG_FORMAT` | `json` | How a log line gives its fields: `json`, one JSON object, or `plain`, `key=value` pairs ([settings.md](../docs/settings.md#the-log)). |
| `MODEL_REQUESTS_PER_MINUTE` | `20` | The requests that call a model that one account may send in a sliding minute, beyond which they get 429 `rate_limited` with `Retry-After` |
| `BASE_URL` | `http://localhost:8000` | The address that people open, a scheme, a host and a port if it is not the scheme's, with no path, such as `https://loot.example.com` ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). The host is a domain name or an IP address, and the server keeps it as a browser writes it, in lower case, with an international name in its IDNA form: `http://пример.рф` becomes `http://xn--e1afmkfd.xn--p1ai`. Its origin is the one that may answer a passkey ceremony, and its host is the passkeys' relying party: every passkey belongs to it, and one made for another host works here no more ([ADR-0043](../docs/adr/0043-accounts-with-passkeys-alone.md)). The server refuses to start with a host that is an IP address, or with plain `http` and a host other than `localhost`, since no browser makes a passkey there. In development, with the frontend's dev server, it is the dev server's address, `http://localhost:5173`. |
| `DATA_DIR` | `data` | The data directory, relative to `backend/` unless it is absolute: the database, `loot-explorer.db`, and the photos, in `photos/`. The engine creates it. |
| `STATIC_DIR` | none | The built frontend, relative to `backend/` unless it is absolute, such as `../frontend/dist`, which the backend then serves beside the API, on one origin, with the site's Content Security Policy ([ADR-0033](../docs/adr/0033-one-image-with-sqlite.md)). Unset, as with the dev server, it serves none, and `/docs` shows the API. A directory that does not exist stops the server. |
| `PORT` | `8000` | The port of `python -m app.start`, the image's start. uvicorn's `--port` sets it otherwise. |
| `SOURCE_URL` | the repository at the version's tag | Where the link to the source in Settings leads, which `/api/health` gives: an http or https address with a host, or the start stops. Whoever runs a changed version sets it to that version's source, as the license's section 13 asks ([ADR-0035](../docs/adr/0035-releases-and-versions.md)). |
| `SIGNUP_PASSWORD` | none | The password that `POST /api/accounts/options` asks for, 16 to 128 characters, without whitespace at either end ([ADR-0014](../docs/adr/0014-signup-password.md)). Unset, the instance takes its first catalog from anyone who reaches it, and no other. It follows the rules of the OpenRouter key. |
| `LANGSMITH_API_KEY` | none | With it, the assistant's runs and the turns of the Before you buy sessions are traced to LangSmith ([Tracing](#tracing), [ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Unset, nothing is traced. It follows the rules of the OpenRouter key. |
| `LANGSMITH_PROJECT` | `loot-explorer` | The LangSmith project that the traces go to. The smoke checks trace into `<LANGSMITH_PROJECT>-evals`. |
| `LANGSMITH_ENDPOINT` | `https://eu.api.smith.langchain.com` | The LangSmith API of the EU region. The US region's is `https://api.smith.langchain.com`. A key works only in the region of its organization. |

## Running

```bash
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --reload
```

`http://127.0.0.1:8000/api/health` returns the status with the version and the address of the source, and `http://127.0.0.1:8000/docs` shows the API. In development, the frontend's Vite server proxies `/api` to this address. uvicorn never migrates the database, so run `uv run alembic upgrade head` after pulling new migrations. Each start, before it serves, deletes the photos that no item names, the folders of deleted accounts and the files of a photo's write that stopped halfway ([ADR-0041](../docs/adr/0041-photos-deleted-after-the-commit.md)). SQLite has one writer at a time: a write waits for the one before it for up to five seconds, and then fails.

`uv run python -m app.start` is the image's start: it names the settings in effect in the log, without a secret, applies the migrations, makes the knowledge base match the library, which spends credits, and serves on `PORT`. A failed migration stops it; a failed ingestion leaves the knowledge base behind the library, says so in the log, and the server starts all the same. It listens on every interface, as a container needs, so on the host it belongs on a trusted network only.

Bind the server only to `127.0.0.1`. Anyone who can reach it can create the first catalog of an instance that has none, or another with `SIGNUP_PASSWORD`, and no stage plans the limits of a public service.

### HTTPS on the local network

For passkeys on a phone, the frontend's `npm run dev-https` serves the app over HTTPS under the Mac's `.local` name ([frontend README](../frontend/README.md#https-on-the-local-network)). The backend stays as it is, on HTTP at `127.0.0.1:8000` behind the dev server's proxy, and `BASE_URL` in `.env` names the HTTPS address, with its port, in lower case, as the browser writes it:

```
BASE_URL=https://my-mac.local:5173
```

Restart the server after changing it. While `BASE_URL` names the Mac, the passkeys of `http://localhost:5173` stop working, and `BASE_URL=http://localhost:5173` brings them back.

## API

`openapi.json` is the API contract. While the server runs without `STATIC_DIR`, `http://127.0.0.1:8000/docs` shows it.

- `GET /api/health` returns `{"status": "ok", "version": "…", "sourceUrl": "…", "backgroundBlur": true, "backgroundBlurStops": 0, "lastBackgroundBlurStop": null}`, with no header and no sign-in: the version from `pyproject.toml` and `SOURCE_URL`, which Settings shows ([ADR-0035](../docs/adr/0035-releases-and-versions.md)), whether the instance offers the background blur, by which the app shows its buttons, and how many times the blur's worker stopped unexpectedly on this data directory, with the last stop's `stoppedAt`, `model` and `exitStatus`: -9 for SIGKILL, which Linux sends when the memory runs out, or null when the whole server stopped while the worker ran.
- `POST /api/accounts/options` takes `{"name": "…"}`, with `"signupPassword": "…"` where the instance asks for one, and returns `creation`, the options of the catalog's first passkey for `navigator.credentials.create()`, with a resident key and user verification required, the account's future ID as the user handle and the name as the user's name ([ADR-0043](../docs/adr/0043-accounts-with-passkeys-alone.md)). The name has 3 to 40 characters, unique on the instance whatever its case, with no space at either end, or 400 `invalid_request` with the code `untrimmed_name`. The challenge holds the name and lasts five minutes. A name that the instance has gets 409 `name_taken`.
  - Sign-up closes once the instance has a catalog: without `SIGNUP_PASSWORD`, a creation after the first gets 403 `signup_closed`. With it, every creation carries it, the first too, or gets 403 `invalid_signup_password`, and nothing is created. Without the setting, a sign-up password in the body is ignored.
- `POST /api/accounts` takes `{"label": "…", "registration": {…}}`: the passkey's name, 1 to 40 characters, and the creation's response as the JSON of the browser's `PublicKeyCredential`. It checks the rules of sign-up and the name again, adds the account with its passkey, and returns 201 with `{"expiresAt": …}`, a sign-in of 30 days, whose secret only its cookie holds, `loot_sign_in`: `HttpOnly`, `SameSite=Lax`, `Path=/api`, `Max-Age` the seconds until it expires, and `Secure` when `BASE_URL` is `https`. The browser sends the cookie with every request to `/api`, and a script sends the secret in the `Authorization: Bearer` header, which wins over the cookie. The server stores the sign-in's secret as its SHA-256. A name taken since the options gets 409 `name_taken`, and the passkey that the device made stays unused. Times are Unix milliseconds.
- `GET /api/accounts/me` returns the account's `name`, `createdAt`, `itemCount` and `chatMode`.
- The requests that outlive a sign-in, a passkey's adding and removal, a code for a new device and the deletion, carry a passkey's confirmation as `confirmation` in their JSON body: the `PublicKeyCredential` of a `get()` with the options of `POST /api/confirmations/options`, which allow only the account's passkeys, under a challenge of five minutes that one confirmation spends. Without it, or with a passkey that is not the account's, they get 403 `unconfirmed`, and a challenge that is unknown, spent or expired 400 `invalid_request`.
- `DELETE /api/accounts/me` takes `{"confirmation": {…}}` and returns 204. It deletes the account with its passkeys and sign-ins, its items, their notes, photos and vectors, usage records, the stored verdicts of its searches for replaceable things and Before you buy sessions, and the sign-ins stop working at once: the next request gets 401 `unauthorized`. The response expires the cookie and answers `Clear-Site-Data: "cache"`, so that the browser drops the pictures it cached.
- `POST /api/one-time-codes` takes `{"confirmation": {…}}` and returns 201 with `{"code": "…", "name": "…", "expiresAt": …}`: a one-time code for a new device, sixteen characters in four groups, which lives ten minutes, serves once and replaces the account's last code. It ends no sign-in. The server stores only its SHA-256.
- `POST /api/passkeys/options` returns the options of adding a passkey: `creation`, as a creation's, with the account's passkeys excluded and the account's ID as the user handle.
- `POST /api/passkeys` takes `{"label": "…", "registration": {…}, "confirmation": {…}}`, and checks the confirmation before it spends the registration's challenge. It returns 201 with the passkey, its `id`, `label`, `createdAt`, `lastUsedAt` and `backedUp`, whether its authenticator syncs it, which each use updates. A challenge that is unknown, spent or expired, a response that does not verify, or a passkey already added gets 400 `invalid_request`. Nothing asks for the PRF, and a passkey seals nothing.
- `GET /api/passkeys` returns `{"passkeys": [...]}`, the account's, oldest first.
- `DELETE /api/passkeys/{id}` takes `{"confirmation": {…}}` and returns 204, or 404 `not_found` for a passkey of another account or of none. The account's last passkey stays, with 409 `last_passkey`. The sign-ins that the passkey opened stay.
- `POST /api/sign-ins/options` needs no sign-in and returns `request`, the options of `navigator.credentials.get()` with any passkey of the site.
- `POST /api/sign-ins` needs no sign-in and takes `{"assertion": {…}}`. It verifies the assertion against the stored passkey and its sign count, and returns 201 with `{"expiresAt": …}` and the cookie of a sign-in of 30 days, as a creation's. An unknown passkey or a signature that does not verify gets 401 `unauthorized`, and a challenge that is unknown, spent or expired 400 `invalid_request`.
- `POST /api/sign-ins/code/options` needs no sign-in and takes `{"name": "…", "code": "…"}`, the code as a person types it, in either case, with or without the spaces or hyphens between its groups. It returns `creation`, the options of the device's passkey. An unknown name and a wrong or expired code get the same 401 `unauthorized`. `POST /api/sign-ins/code` takes `{"label": "…", "registration": {…}}`, spends the code, adds the passkey and returns 201 with the cookie of a sign-in of this device. A recovery code also ends every other sign-in of the account, and a code for a new device ends none. A code spent or replaced since the options gets 401 and changes nothing.
- `DELETE /api/sign-ins/current` returns 204 and ends the request's sign-in. `DELETE /api/sign-ins` returns 204 and ends every sign-in of the account, the request's too; the passkeys stay. Both expire the cookie, with its name, path and attributes and `Max-Age=0`, and answer `Clear-Site-Data: "cache"`.
- `GET /api/items` returns `{"items": [...]}`, the account's items ordered by ID, without their pictures. An item's `photoVersion` changes with each new photo, so that a client can ask for the photo and its thumbnail under a URL of their own, and is `null` without a photo.
- `GET /api/items/{id}` returns one item. A missing item gets 404 `not_found`, and so does another account's item.
- `PUT /api/items/{id}` creates an item with 201, or replaces it with 200. The client generates the UUID. The server sets `creationTime` and `lastEditedTime`, and stores the fields as sent. An item's `mark` is `loved`, `in_question` or `null`, the person's own word on it, and a body without it sets none. An invalid item gets 400 `invalid_request`, with the problems in the error's `details`: among them a category or color outside the catalog's lists, no color, more than three or a repeated one, a negative price or upkeep, a usage frequency that is not one of the app's options, and a `storedIn` that is not an item ID or is the item's own. A replace keeps the creation time. After the response, the server embeds the item for search, unless its name, category, colors and notes are unchanged, and each of its functions whose embedding is not current. The embedding spends credits, and `GET /api/usage` counts it.
- `DELETE /api/items/{id}` returns 204, also for a missing item. It deletes the item's photo, with its original when it is blurred, and the stored verdicts of its pairs too, and empties the `storedIn` of the items that the deleted one held.
- `PUT /api/items/{id}/photo` takes a photo in the multipart field `image` and stores it as uploaded. It makes a thumbnail that fits into 256 × 256 pixels, and returns the item with a new `photoVersion`. The item must exist. A photo over 25 megapixels gets 413 `image_too_large`, and one that cannot be decoded gets 415 `unsupported_image`. A photo whose background the capture review blurred comes with the photo as it was in the field `original`, which the item keeps as its original, with `originalPhotoVersion`; a photo without it replaces an original too.
- `GET /api/items/{id}/photo` returns the photo with its MIME type, and `GET /api/items/{id}/thumbnail` the thumbnail as a JPEG, each `private, max-age=31536000, immutable`: the app asks for them with `?v=` and the item's `photoVersion`, which the server does not read, so a new photo has a new URL and the browser's cache keeps each version. An `<img>` loads them with the cookie and without the client header. An item without a photo gets 404.
- `POST /api/items/{id}/photo/background-blur` blurs and slightly lightens the background of the item's photo, by IS-Net in a worker process that the first photo starts, and keeps the photo as it was as its original ([ADR-0044](../docs/adr/0044-background-blur-by-a-model-in-the-image.md)). It returns the item with a new `photoVersion` and an `originalPhotoVersion`; a blurred photo stays as it is. `DELETE` there puts the original back and returns the item. `GET /api/items/{id}/original-photo` returns the original, with the client header, for the photo's editor. A photo on which the model finds no item gets 422 `nothing_found`, an item without a photo 404, an instance whose `BACKGROUND_BLUR_MODEL` is `off` 404 on the three, and one without the model's files 503 `not_configured`. A worker that the system stops with SIGKILL, as Linux does when the memory runs out, gets 503 `out_of_memory` on the two that blur. Photos take their turn one at a time, and the worker exits a minute after the last. No model of a provider is called and nothing is billed.
- `POST /api/background-blur` takes a photo in the multipart field `image`, and the item's box on it as four fields `box`, `ymin`, `xmin`, `ymax` and `xmax` from 0 to 1000, and returns the photo with its background blurred in its own type, upright and without metadata, storing neither. Only what the model finds inside the box stays sharp. The capture review sends each item's square, and saves the item with both photos.
- `POST /api/recognize` takes a photo in the multipart field `image`, at most 8 MiB and an image by its first bytes, and sends it to the recognition model as it is. It returns the detected items with the `usage` of the recognition, what OpenRouter billed, or `null` when it reported none. Each request that OpenRouter billed is recorded under the kind `recognition`, failed ones included.
- `POST /api/items/duplicates` takes `{"items": [...]}`, 1 to 100 unsaved items, each with the fields of an item that its embedding is made from (`name`, `category`, `colors` and `notes`, the texts of its notes) and a `key` of its own. It returns `{"results": [{"key": "…", "candidates": [...]}]}`, a result for each item in the request's order: up to three of the account's items whose embeddings are alike enough, the likeliest first. The capture review warns with them. The items are embedded in one request, which spends credits, and `GET /api/usage` counts it, a failed one included.
- `POST /api/assistant/messages` takes `{"id": "…", "text": "…"}`, one message of at most 4,000 characters under a UUID that the client makes, with `today` and `location` optional. The server keeps the conversation, its latest exchanges, which `GET /api/assistant/messages` returns, oldest first, each the message with its answer, and a summary of the older ones, both of which `DELETE` clears, 204: the stored exchanges go before the message as the agent's history, text only, each answer with the items it cited by their handles, the notes about the person, which `PUT /api/profile` writes, and the summary go into the agent's prompt, and the exchange is stored once the run has answered. Once the exchanges pass 30, or 40,000 characters, the oldest are folded into the summary after the response, by one call to the chat model recorded under the kind `summary`, until 20 are left. A message sent again under its ID gets its stored answer as the stream's one event and starts no run. It answers 200 with server-sent events, each a `data:` line of JSON with its `type`: a `step` for each tool call once it has ended, with its arguments, status, duration and a summary, a `progress` while a search for replaceable things compares, as it starts and after each of its calls, with `pairsTotal`, `pairsCompared` and `secondsLeft`, an estimate, then one last event. That is the `answer`, with the assistant's `reply` and, when the request was ambiguous, a `question`; the `items` and `sources` that the reply cites, only items that its tools returned in this request or the conversation named, and sources that its tools returned; the `toolCalls` of the run, the steps again; the `usage` summed over the run's model calls and embeddings, the calls of a search's judge too, under the chat model's name; and `replaceable`, what a search for replaceable things found, `null` without one: the `groups`, twelve at most, each a `job` with its `items`, an item's `id`, `name`, `only`, what only it does, and `canGo`, with `moreGroups`, `pairsCompared` and `pairsWaiting`, from the tool's own result and never from the model's text. Or it is an `error`, with the body of any other error: a run that reaches its limits, 6 model calls or 10 tool calls, ends with `call_limit_exceeded`, one that the model ends without a reply with `invalid_model_output`, and one whose model call fails or runs out of time with `provider_error` or `provider_timeout`, or with `out_of_credit` when the key's credit is spent. Only the checks before the run, of the header, the sign-in and the body, answer with an error status. A tool's failure is not an error of the request: the reply reports it. A request to declutter has the agent call `find_replaceable`, over the whole catalog or the items it found first ([ADR-0036](../docs/adr/0036-decluttering-in-the-chat.md)): every two items with functions as near as `FUNCTION_MATCH_THRESHOLD`, but those marked `in_question` and the pairs of two `loved` ones, go to the chat model, twenty pairs a call and six calls at once, which says of each pair whether either item could go because the other does its job, and the code forms the groups, in which a `loved` item never could go. The verdicts are stored, so the next search judges only the pairs that are new or whose items changed, at most 240 of them a search, within three minutes, which do not count against the run's own time; the rest wait for the next search. Each call of the judge is recorded under the kind `decluttering`. Each model call and each embedding that OpenRouter billed is recorded, in a failed request too, and so is each one that ended before the client left, which cancels the run.
- `POST /api/before-you-buy/recognize` takes a photo in the multipart field `image`, as `POST /api/recognize` does, and returns the things in it that one could buy, in the same shape, from the same model with the prompt of Before you buy: the products on a shelf, in a shop window, on a screen or in a hand, each with the price on its tag or the screen when the photo shows one. Each request that OpenRouter billed is recorded under the kind `recognition`, failed ones included.
- `POST /api/before-you-buy/sessions` takes `{"thing": {…}, "photo": "data:image/jpeg;base64,…"}`: the thing with the fields of an item, `name`, `notes`, `category`, `colors`, which may be empty, and `purchasePrice`, `null` when unknown, and the crop of its box as a data URL of at most 2,000,000 characters, or `null` for a thing from the chat. It embeds the thing, keeps the account's ten items nearest to it, with no threshold, and runs the opening turn of a Before you buy session, a chat with an agent that tries to talk the person out of the purchase unless they give a good reason. It returns 201 with the session: its `id`, `status`, `open` or `closed`, `outcome`, `createdAt`, `updatedAt`, the `thing`, its `thumbnail`, a JPEG data URL or `null`, its `messages`, each the person's `text`, the first one the app's opening line, and the agent's `turn`, and the `usage` of the request. A turn holds the `reply`, the `itemIds` it names, the `sources` it draws on and a `question` or null. A photo that is not a JPEG, PNG, WebP or GIF gets 415 `unsupported_image`, and one over 25 megapixels 413 `image_too_large`. A failed opening turn leaves no session.
- `GET /api/before-you-buy/sessions/{id}` returns the session with its messages, or 404 `not_found`. No route lists the sessions.
- `POST /api/before-you-buy/sessions/{id}/messages` takes `{"text": "…"}`, up to 4,000 characters, not blank, and returns the agent's turn with the `usage` of the request. The agent sees the last ten exchanges, the thing, the items nearest to it as the catalog holds them now and the notes about the person, and may call three of the assistant's tools, which only read: `search_catalog`, `list_catalog` and `search_knowledge_base`. A turn has 5 model calls and 8 tool calls at most, otherwise 502 `call_limit_exceeded`, a turn the model gives without its turn tool 502 `invalid_model_output`, and a turn of more than 120 seconds 504 `provider_timeout`. A failed turn leaves the session as it was. A closed session gets 400 `invalid_request` with `session_closed` at `path.session_id`. The thing's embedding is recorded under the kind `embedding`, and each model call that OpenRouter billed under `before_you_buy`, in a failed request too.
- `POST /api/before-you-buy/sessions/{id}/close` takes `{"outcome": "skip"}`, the person doesn't need the thing, or `"buy"`, they still want it, and returns 204. The session stays readable and takes no more messages, and closing it again keeps the first outcome.
- `POST /api/transcribe` takes a recording in the multipart field `audio`, Opus in WebM or Ogg, or AAC in MP4, as its first bytes say, whatever its declared type, of at most 2 MiB and 65 seconds, a length counted from its audio packets, never from its header, and returns `{"text": "…", "usage": {…}}`: what the transcription model heard, in the language spoken, trimmed, and empty when it heard no speech, with the usage that OpenRouter billed, or `null` when it reported none. The chats put the text in their message field for the person to edit and send. Nothing stores the recording or the text. An empty recording gets 400 `invalid_request`, a larger or longer one 413 `audio_too_large`, and any other format, or audio that cannot be counted, 415 `unsupported_audio`. Each request that OpenRouter billed is recorded under the kind `transcription`, failed ones included.
- `GET /api/usage` returns the account's `requestCount`, `totalTokens` and `totalCents` over the recorded requests, with the times of the first and the last, `firstRequestAt` and `lastRequestAt`, and `transcription`, the part of those totals that the transcriptions took, with its own `requestCount`, `totalTokens` and `totalCents`. Both times are `null` while there are no records.
- Every endpoint except the health check requires the header `X-Requested-With: loot-explorer`, but the three that the browser loads by their URL, the thumbnail, the photo and `GET /api/catalog/export`, which only read. Every endpoint except the health check, `POST /api/accounts/options`, `POST /api/accounts`, `POST /api/sign-ins/options`, `POST /api/sign-ins`, `POST /api/sign-ins/code/options` and `POST /api/sign-ins/code` also requires a sign-in: its secret in an `Authorization: Bearer` header, or else the `loot_sign_in` cookie. A missing, invalid or expired one gets 401 `unauthorized`.
- Every error response has the shape `{"error": {"code": "...", "message": "...", "details": null}, "usage": null}`, where `usage` is set when the provider billed the request. `ERROR_STATUS` in `app/errors.py` lists the codes with their statuses. A failed validation, 400 `invalid_request`, lists its problems in `details`, each with the field, the code of the rule it broke and a message for developers, such as `{"field": "body.name", "code": "missing", "message": "Field required"}`. The codes are Pydantic's error types, such as `missing`, `string_too_long` or `literal_error`, and the app's own for its rules, such as `nul_character` or `blank`. [architecture.md](../docs/architecture.md#error-scenarios) walks through the recognition codes, and `app/catalog/fields.py` holds the item model's rules.

To try recognition by hand, which calls the model and spends credits, sign in in the browser, copy the value of the cookie `loot_sign_in` from the developer tools' storage, and paste it at the first command, which reads it without an echo, so that the secret stays out of the terminal and the shell history. Then send a photo with it as the Bearer.

```bash
read -rs SIGN_IN_SECRET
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

The migrations start from one that creates the whole schema. A database that an older migration made is recreated rather than migrated, with its photos, and its accounts are lost. The migration that stores the content in the clear refuses a database that holds an account, because an instance key sealed its catalogs: export each catalog with the build before, delete the data directory, then migrate and import them ([ADR-0039](../docs/adr/0039-no-encryption-at-rest.md)). The release 0.1.0 kept its catalog in Postgres, which nothing reads any more, and its photos in `data/photos/`, where they would lie beside the new ones, sealed by keys that the new database lacks. With the server stopped, delete the data directory, migrate, then run the ingestion and, if wanted, the seed, both below:

```bash
rm -rf data
uv run alembic upgrade head
```

The seed catalog in [seed/](seed/) holds 66 synthetic items, 8 of them with photos, and the notes about their owner. This command loads it into a new account and embeds its items for search, for about $0.0002. It asks for the account's name at the terminal, or reads it from stdin, and creates the account outside the rules of sign-up, since whoever runs it runs the instance. The account has no passkey yet, so the command prints a recovery code, which lives an hour: *Use a code* on the start screen takes the name and the code, and adds a passkey of the device. Without an OpenRouter key, or when the request fails, the items stay without embeddings, and stderr says so. Each run creates another account, under a name of its own.

```bash
uv run python -m app.seed
```

After a failed embedding an item has no embedding, or a function no vector, and after a change of `EMBEDDING_MODEL` or of the template in `app/search/template.py` a stale one. The backfill embeds these items of the account that its argument names, or of every account without one, and the image's start runs it over every account after the ingestion. It needs no credential of an account. It spends credits, and prints counts, tokens and cost, never an account's content. The first failed request stops it with exit status 1. `--all` re-embeds every item.

```bash
uv run python -m app.search.backfill demo
uv run python -m app.search.backfill
```

There is no administrator and no role: whoever runs the instance runs these commands. A person whose devices hold no passkey that the server knows, and who has no device still signed in to give a code from *Add a device*, asks them for a recovery code. The first command prints one, sixteen characters that live an hour, in place of the account's last code, and ends no sign-in; *Use a code* on the start screen takes the name and the code, adds a passkey of the device, and ends every other sign-in of the account then. The catalog stays as it is. The second command lists the accounts' names with the days they were made. The third deletes an account with everything it holds, its photos included, once its name is typed again as the command shows it, and signs its devices out.

```bash
uv run python -m app.auth.recovery_code demo
uv run python -m app.auth.accounts
uv run python -m app.auth.delete_account demo
```

The knowledge base is the library in `knowledge/`, chunked and embedded into `knowledge_chunks`. The ingestion makes the table match the directory: it embeds and adds the chunks that the table lacks, then deletes the ones that no document produces any more. A second run therefore changes nothing and calls no model. Run it after a change to the library, to the chunker in `app/knowledge/chunking.py` or to `EMBEDDING_MODEL`. Embedding the whole library costs under $0.001. It prints counts, tokens and cost, and a failed request stops it with exit status 1, before it deletes anything.

```bash
uv run python -m app.knowledge.ingest
```

A backup is a copy of the data directory, which this command writes into `data/backup/` while the server runs, or into the directory that its argument names. The database is copied as it stood at one moment, and the photos are hard links, which take no space until the app deletes the originals. It prints where it wrote. A copy holds every account, in the clear, and restoring it brings each back, an account deleted after the copy included, with the passkeys and the sign-ins it had then. Whoever holds the copy reads every catalog in it, so keep it encrypted, with a backup tool that encrypts, such as restic or borg ([running.md](../docs/running.md#backup-and-restore)).

```bash
uv run python -m app.backup
```

To restore it, stop the server, and put the copy in place of `data/`:

```bash
mv data data.before-restore
mv data.before-restore/backup data
```

## Logs

The server logs one JSON line per request, with a request ID that the response also returns in the `X-Request-ID` header, except a health check that answered 200: Docker asks `/api/health` every 30 seconds, and a host's checks may ask more often. A health check that failed keeps its line. A recognition request adds the model, the image size, the upstream status, the token counts, the cost, the output length and the error code; a transcription the same, with the recording's size and format, `audio_bytes` and `audio_format`, for the image's. A search adds the query's length, `query_length`, the number of results, `result_count`, and the error code of a failed query embedding, `embedding_error`. The request's line is written before a save's embedding, so a failed embedding logs a line of its own, `item embedding`, with `embedding_error`, its error code, or `embedding_store_error`, the type of the database error. A photo that could not be deleted after its commit logs a warning with the count and the types of the errors, and waits for the next start, which logs how many leftover photos, folders and temporary files it deleted. A background blur's worker that the system stops, or that ran when the whole server stopped, logs an error that says what to change, at once or at the next start. The log never holds the API key, a one-time code, a sign-in's secret, an account's ID or name, the image, the recording, the model output, a transcription's text included, a search query or an item's text. As a second line of defense, a filter on the app's and uvicorn's log handlers, the access log included, replaces anything that looks like a sign-in's secret with `loot_<redacted>`.

## Tracing

With `LANGSMITH_API_KEY` set, each run of the assistant goes to [LangSmith](https://smith.langchain.com) as a trace, and so does each turn of a Before you buy session, as the root run `before_you_buy`: the root run `assistant`, whose ID is the request's ID from `X-Request-ID` and the request log line, and under it each model call, with its messages, tool calls and token counts, and each tool call, with its arguments and result ([ADR-0015](../docs/adr/0015-langsmith-tracing.md)). Nothing else is traced: not recognition, that of Before you buy included, not the calls of the judge of a search for replaceable things, of which a trace holds the tool's call with its result, not the embeddings, not the searches on their own. Without the key, nothing is built and nothing is sent.

- Create the key in a LangSmith organization of the EU region, whose API `LANGSMITH_ENDPOINT` names by default, and put it in `.env`. The project of `LANGSMITH_PROJECT` appears with the first trace.
- A trace holds the system prompt, the conversation, the tool results, item names and IDs included, and the reply. It holds no OpenRouter key, no one-time code, no sign-in's secret and no account ID.
- The client sends from a thread of its own, so a trace never slows or fails a request, and a shutdown waits a few seconds for what is still queued. An outage costs the trace, and a warning in the log.
- The app reads only the three settings. Do not export LangSmith's own variables, such as `LANGSMITH_TRACING`, with which LangChain would trace every run on its own, through a client of its own.

## Smoke checks

The smoke checks ([testing.md](../docs/testing.md#smoke-checks)) send each feature that calls a model a request or two through the app's API, on the seed catalog, and judge the answers by loose rules: whether the app still works after a change to a prompt, a model or the code. They use the key in `.env` and spend credits, and the weather check calls Open-Meteo.

```bash
uv run python -m evals.smoke.run --max-cost-usd 0.30
```

- A run makes a temporary data directory with a new database in it, so it never touches the development database. It loads the seed into an account, which embeds its items, puts the account in the quick mode, so that the chats run on `CHAT_MODEL`, ingests the library, and serves the app in its own process.
- The fifteen checks are in `evals/smoke/checks.py`, with the photo and the recordings they send in `evals/smoke/files/`. The console shows each check's verdict, time and cost as it ends.
- Before each check, the run reads the spend of its accounts from `GET /api/usage`, and starts no further check once the spend, the setup's embeddings included, reaches `--max-cost-usd`, $0.30 by default.
- The summary goes to `evals/smoke/results/<date>-<commit>.md`, never over an earlier one: the verdicts, the failures and what the app answered. The command exits with status 1 when a check failed.
- With `LANGSMITH_API_KEY` in `.env`, the assistant's runs and the sessions' turns are traced into the project `<LANGSMITH_PROJECT>-evals` ([Tracing](#tracing)).
- The runs are committed in `evals/smoke/results/`: the latest, of 2026-12-14 on the commit e910dacf and the first with the check of an injection, 15 of 15 on the chat model for $0.0315; one of 2026-11-22 on the commit fe83b471, 15 of 15 on the chat model for $0.0305; three of the same day on the commit 0cf0e7e8, 15 of 15 each, on the chat model for $0.0284 and, with `CHAT_MODEL` set in the run's environment, on `openai/gpt-6-luna` for $0.0201 and on `openai/gpt-6.1-terra` for $0.0637; three of the same day on 02f62a82, 15 of 15 each on the same three models; and the first, of 2026-10-20, 16 of 16 for $0.0365, by the checks of that day, which had none of the search for replaceable things. Every one of those of 2026-11-22 and before ran the privacy check of a photo too, which today's fifteen no longer hold.

## Recognition eval

The recognition eval puts a candidate model beside the configured one, `RECOGNITION_MODEL`, on the three photos in `evals/recognition/images/`. It uses the key in `.env` and spends credits.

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
- The judged runs of 2026-11-22 are committed there: three by `openai/gpt-5.6-luna`, two by `openai/gpt-6-luna` and four by `openai/gpt-6.1-terra`.

[testing.md](../docs/testing.md#replaceable-eval) describes the measures and reads the runs.

## Tests and checks

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
uv run ty check
```

The tests need no Docker. They migrate one database file in a temporary directory, and each test works on a copy of it in a data directory of its own. They never reach the network, and they never read `.env`. No test sends a trace: their settings hold no LangSmith key, and LangSmith's own variables are removed from their environment.
