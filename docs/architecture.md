# Architecture

This document describes how Loot Explorer works, with the diagrams: its components and their modules, the API, how a request flows between them, the search and RAG pipeline, the two agents, the assistant and its tools, decluttering, the data directory and the image, the error scenarios and the known limits. The root [README.md](../README.md) is the short account, and [install.md](install.md), [settings.md](settings.md) and [running.md](running.md) are the guides for whoever runs an instance. [testing.md](testing.md) describes the smoke checks and the evals, and [demo.md](demo.md) shows the system from the outside, step by step.

The [ADRs](adr/) record why the system is built this way. [frontend/AGENTS.md](../frontend/AGENTS.md) and [backend/AGENTS.md](../backend/AGENTS.md) map the code file by file.

## Components

```mermaid
flowchart LR
    user(["The user"]) --> spa
    subgraph browser["Browser"]
        spa["React SPA<br/>frontend/"]
    end
    subgraph backend["Backend, the only place with keys"]
        api["FastAPI app<br/>backend/"]
    end
    spa -- "our API only<br/>a sign-in's secret as the Bearer + client header" --> api
    api -- "privacy checks, recognition, chat,<br/>embeddings, transcription" --> openrouter["OpenRouter"]
    openrouter --> models["google/gemini-3.5-flash-lite<br/>openai/gpt-5.6-luna<br/>voyageai/voyage-4-lite<br/>openai/gpt-4o-mini-transcribe"]
    api --> db[("SQLite<br/>data/loot-explorer.db")]
    api --> photos[("Photo store<br/>files in data/photos")]
    api -- "the weather of What to wear:<br/>a rounded location or a place name" --> openmeteo["Open-Meteo"]
    api -. "the agents' traces,<br/>only with a key" .-> langsmith["LangSmith"]
```

| Part | What it is | What it holds |
|------|-----------|---------------|
| **Frontend** | A React SPA in `frontend/`, built to static files. It shows the assistant chat as its home page, with the groups of a search for replaceable things under the answers that found them, an item in a sheet over the chat on the phone and in a panel beside it on the desktop, the catalog page, *Your things*, the capture review, the pick and the sessions of Before you buy and the settings. Each chat's message field takes dictation, which the browser records. It calls our API with the secret of the device's sign-in, which the name and the password or a passkey opened, as the Bearer, and a client header, and nothing else: no database, no provider SDK. It makes and uses the passkeys through the browser's WebAuthn. In an instance the backend serves the build on the API's origin, under a strict Content Security Policy, and in development the dev server serves it and proxies `/api` ([One origin](#one-origin)). | The sign-in's secret and the settings in `localStorage`, and the items' pictures in Cache Storage, by version, until they change or *Sign out*. The catalog and the conversation only in an in-memory query cache, the location once shared only in the chat page's state, and a dictation's recording only in memory until its transcription. |
| **Backend** | A FastAPI app in `backend/`. It authenticates each request, stores the catalog and its photos, runs the two agents, for the assistant and Before you buy, and the assistant's search for replaceable things, makes every model call and every weather lookup, checks every photo for personal data before a model recognizes it or the photo editor keeps it ([ADR-0026](adr/0026-photo-privacy-check.md)), transcribes the chats' dictation, and records what each model call billed. It binds to `127.0.0.1` on the author's machine, serves the built frontend beside the API in the image ([The image](#the-image)), keeps all its data in one directory, `DATA_DIR` ([ADR-0033](adr/0033-one-image-with-sqlite.md)), and does not start without the instance key, `ENCRYPTION_KEY`, or with one that does not open the data ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)). | Nothing between requests: no copy of the catalog, no session, no conversation and no account key, which a request unwraps with the instance key and forgets. A process holds only its settings, the instance key among them, the counts of the request limit and of the wrong passwords, and clients: the database pool, the HTTP client, the photo store, the assistant's and the Before you buy sessions' models, one of each for each of the two chat models, and the embeddings client. |
| **Database** | SQLite, one file, `loot-explorer.db` in the data directory: the accounts with their names, password hashes, passkeys and sign-ins, the items with their thumbnails, their notes, their functions and their vectors, the knowledge chunks with their full-text index, the usage records, the assistant's conversations, each account's latest exchanges with a summary of the older ones, the verdicts of the search for replaceable things, and the Before you buy sessions. The content of every account is sealed by the account's key, which the instance key wraps ([Keys and sealed values](#keys-and-sealed-values)). Only the backend opens it, through async SQLAlchemy on aiosqlite, with WAL, the foreign keys on and a busy timeout of five seconds. It has one writer at a time: a transaction that reads what it will write takes the write lock as it begins, `lock_database()`, and every other write waits until its commit ([ADR-0033](adr/0033-one-image-with-sqlite.md)). | The source of truth |
| **Photo store** | `PhotoStore`, files in `photos/` of the data directory, a directory per account ([ADR-0033](adr/0033-one-image-with-sqlite.md)). | One photo per item, the crop that the review confirmed, or a photo that replaced it, sealed by the account's key. The originals are not kept ([ADR-0008](adr/0008-server-catalog.md)). |
| **AI providers** | OpenRouter, the only provider, with one model per purpose. Its key lives only in the backend's environment, and the browser never contacts it ([ADR-0002](adr/0002-recognition-on-backend.md)). LangSmith receives the traces of the assistant's runs and the turns of the Before you buy sessions only when `LANGSMITH_API_KEY` is set: a trace holds the conversation, each model and tool call and the reply, never a key, a sign-in's secret or an account ID ([ADR-0015](adr/0015-langsmith-tracing.md)). | Nothing of ours. Every call has a deadline, nothing retries, and every billed call writes a usage record. |
| **Weather** | Open-Meteo, the provider of What to wear: free for non-commercial use, without a key, called only by the backend, with the person's location rounded to two decimals or a place name, and credited in the chat beside every answer that used it ([ADR-0018](adr/0018-open-meteo-weather.md)). | Nothing of ours. It receives the rounded location or the place name with the server's IP address, and keeps them for 90 days by its privacy policy. |

### Models

| Purpose | Model | Chosen by | Client |
|---------|-------|-----------|--------|
| Privacy check | `google/gemini-3.5-flash-lite` | the author, for its fixed price, the recognition's model, after a router whose price varied, and kept on the privacy eval, 24 of 24 checks at $0.00053 a check ([ADR-0026](adr/0026-photo-privacy-check.md)) | a direct `httpx` call with a strict JSON schema, the whole photo at high detail and no text but the system prompt, once per photo, before its recognition or for the photo editor |
| Recognition | `google/gemini-3.5-flash-lite` | the recognition eval of Stage 2 ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)) | a direct `httpx` call with a strict JSON schema, with one of two prompts: the capture's, or that of Before you buy, for the things in a photo that one could buy |
| Chat | `openai/gpt-5.6-luna`, provisional, and `openai/gpt-6.1-terra` for the chats' thorough mode | the assistant checks of Stage 5, against two Gemini models, at a tenth of their cost ([D6](backlog.md#provisional-chat-model-d6)) | LangChain's `ChatOpenRouter`, on an OpenRouter SDK client of our own that retries nothing, built once at startup. The assistant's agent runs on it, and the Before you buy sessions' agent on a second one, each built for both models of the two modes, of which the account's mode picks one at each request ([ADR-0038](adr/0038-quick-and-thorough-chats.md)). The judge, the extraction and the summary of the assistant's conversation stay on `CHAT_MODEL`. The judge of the search for replaceable things calls the same model directly, as recognition does, with a strict JSON schema, twenty pairs a call, and so do the refresh of the functions, once per item, and the fold of a long conversation into its summary, once per fold. Each of the five has its prompt and its reasoning effort by the model's ID, its tuning. |
| Embeddings | `voyageai/voyage-4-lite`, 1,024 dimensions, provisional | without an evaluation ([D4](backlog.md#provisional-embedding-model-d4)) | `OpenRouterEmbeddings`, our own LangChain `Embeddings` class over `httpx`, because the stock one drops the cost that OpenRouter reports ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md)) |
| Transcription | `openai/gpt-4o-mini-transcribe` | the author, without an evaluation | a direct `httpx` call to OpenRouter's `audio/transcriptions`, with the recording as base64 and no language, so that the text stays in the language spoken |

- Each purpose has one model, set in the backend's settings, and no request and no screen chooses one ([ADR-0003](adr/0003-single-recognition-model.md)), but for the two chats: a person chooses *Quick* or *Thorough*, a new account's, under *Answers* in Settings, a mode of the account in `accounts.chat_mode`, which runs the assistant and the Before you buy sessions on `CHAT_MODEL` or on `THOROUGH_CHAT_MODEL`, by default `openai/gpt-6.1-terra`, and no model ID shows in the app ([ADR-0038](adr/0038-quick-and-thorough-chats.md)). The same ID in both settings offers no choice. Nothing lists the models the app accepts: a switch is a new ID in the settings, with an ADR.
- The five uses of the chat model, the assistant, the Before you buy sessions, the judge, the extraction of the functions and the summary of the assistant's conversation, each keep a tuning per model, a prompt and a reasoning effort, in a mapping by the model's exact OpenRouter ID beside the call, which the code reads through `tuned_for()` of `app/llm/tuning.py` ([ADR-0037](adr/0037-tunings-by-model.md)). `openai/gpt-5.6-luna`, the default, has a tuning in each: the assistant at `none`, the sessions, the extraction and the summary at `low`, and the judge at `medium`. `openai/gpt-6.1-terra` has one of its own for the judge, a prompt with one rule more at `low` ([The judge](#the-judge)). A use without a tuning for the model runs on the default chat model's. What the code adds to a prompt in a request, the output schemas, the tools and the limits are the same for every model.
- The clients share the app's `httpx.AsyncClient` and the key. None of them retries, and each call has a deadline for the whole call: 60 seconds for the privacy check of a photo, for recognition and for a transcription by default, 15 for an embedding request, 30 for a model call of the assistant, whose whole run has 90, and 180 more while a search for replaceable things compares, 120 for each call of the judge, which compares twenty pairs, 60 for a model call of a Before you buy session, whose whole turn has 120, and the recognition's 60 for each call of the functions refresh, whose run has no deadline of its own. The Open-Meteo client of What to wear shares the HTTP client, without the key, with 10 seconds per call and no retry either. Every billed call, failed ones included, writes a usage record that Settings sums up.
- Each chat completion caps the tokens that its answer may write, its reasoning included, with `max_tokens`, so that the output of one call has a price ceiling: 32,768 for a recognition, room for some 160 items at about 200 tokens each, 4,096 for the privacy check and for the functions of an item, 16,384 for each call of the judge, and 8,192 for each model call of the two agents. The provider cuts an answer off at its cap. A direct call then fails with 502 `invalid_model_output`, with what it billed, and an agent's cut-off turn is no tool call, so its run ends as one without a reply. The cap bounds no input: a judge's call holds twenty pairs at most, but the notes about the person in it, as in the agents' prompts, grow with the notes. A transcription's text is bounded by its minute of audio, and an embedding writes no text.

```mermaid
flowchart LR
    subgraph ops["What calls a model"]
        privacy["The privacy check of a photo<br/>before each recognition,<br/>POST /api/photos/check"]
        rec["POST /api/recognize,<br/>POST /api/before-you-buy/recognize"]
        dup["POST /api/items/duplicates"]
        save["PUT /api/items/{id}<br/>background tasks after the save:<br/>the item's text, its new functions"]
        tools["The tools of the assistant and Before you buy<br/>search_catalog, search_knowledge_base, search_help"]
        thing["POST /api/before-you-buy/sessions<br/>the thing's embedding"]
        chat["The assistant's agent<br/>up to 6 model calls per request"]
        judge["The assistant's find_replaceable<br/>the judge, 20 pairs a call, 6 calls at a time"]
        refresh["POST /api/functions/refresh<br/>one call per item, then its functions' embeddings"]
        catalogImport["POST /api/catalog/import<br/>the imported items' and functions' embeddings"]
        beforeYouBuy["The Before you buy session's agent<br/>up to 5 model calls per turn"]
        cmd["Commands: seed, backfill,<br/>knowledge ingest"]
        transcribe["POST /api/transcribe<br/>the dictation of the two chats"]
    end
    privacy & rec -- "a direct httpx call,<br/>strict JSON schema" --> m1["google/gemini-3.5-flash-lite<br/>privacy check, recognition"]
    dup & save & tools & thing & refresh & catalogImport & cmd -- "OpenRouterEmbeddings,<br/>our own client" --> m2["voyageai/voyage-4-lite<br/>embeddings, 1,024 dimensions"]
    chat & beforeYouBuy -- "ChatOpenRouter<br/>on our own SDK client" --> m3["openai/gpt-5.6-luna<br/>chat"]
    judge & refresh -- "a direct httpx call,<br/>strict JSON schema" --> m3
    transcribe -- "a direct httpx call,<br/>the recording as base64" --> m4["openai/gpt-4o-mini-transcribe<br/>transcription"]
    m1 & m2 & m3 & m4 --> openrouter(["OpenRouter<br/>one key, on the backend only"])
    openrouter --> usage[("usage_records<br/>one row per billed call:<br/>kind, model, tokens, cost")]
```

### Data

The browser keeps no catalog data but the items' pictures, which it keeps until they change or the catalog closes ([ADR-0029](adr/0029-pictures-on-the-device.md)). The server holds the catalog and the photos, the repository holds the knowledge library and the seed, and the secrets live only in the backend's environment.

```mermaid
flowchart TB
    subgraph browser["Browser"]
        ls["localStorage, the Zustand store<br/>the secret of the device's sign-in,<br/>and the settings"]
        mem["Memory only<br/>the TanStack Query cache of the catalog<br/>and of the conversation"]
        pictures["Cache Storage<br/>the items' thumbnails and photos by version,<br/>until they change or Sign out"]
    end
    subgraph server["Backend process"]
        env["Environment, backend/.env locally<br/>OpenRouter key, ENCRYPTION_KEY,<br/>sign-up password, LangSmith key"]
        appstate["app.state<br/>engine, HTTP client, photo store, chat models,<br/>Before you buy models, embeddings client"]
    end
    subgraph db["SQLite: loot-explorer.db in the data directory"]
        accounts["accounts, passkeys, sign_ins<br/>the names and the passwords' Argon2id hashes,<br/>the account key wrapped by the instance key,<br/>each passkey's public key,<br/>the SHA-256 of each sign-in's secret"]
        items["items<br/>sealed: the fields with the functions,<br/>the 256 px JPEG thumbnail, the vectors"]
        chunks["knowledge_chunks<br/>shared by all accounts, open"]
        usage["usage_records<br/>one per billed call, open"]
        verdicts["pair_verdicts<br/>sealed: the judge's verdicts on pairs of items"]
        chat["assistant_messages, assistant_summaries<br/>sealed: the assistant's conversation,<br/>the latest exchanges and a summary per account"]
        beforeYouBuy["before_you_buy_sessions<br/>the Before you buy chats, one thing each"]
    end
    subgraph photos["Photo store: photos/ in the data directory"]
        crop["one sealed file per item, under the account's ID:<br/>the confirmed crop, originals are not kept"]
    end
    subgraph repo["Repository"]
        lib["backend/knowledge/<br/>the library: advice, and help in help/"]
        seed["backend/seed/<br/>66 synthetic items, photos and the owner's notes"]
        evals["backend/evals/*/results/<br/>the committed eval results"]
        openapi["backend/openapi.json<br/>the API contract"]
    end
    lib -- "python -m app.knowledge.ingest" --> chunks
    seed -- "python -m app.seed" --> items
    %% The invisible links only order the layers from top to bottom.
    ls ~~~ env
    mem ~~~ appstate
    env ~~~ lib
    appstate ~~~ evals
    appstate ~~~ openapi
    evals ~~~ accounts
    openapi ~~~ usage
    evals ~~~ items
    chunks ~~~ crop
```

Twelve tables hold the app's data. A fourteenth, `alembic_version`, is Alembic's own, and holds the migration that the database is at, and `knowledge_chunks_fts`, an FTS5 table with the shadow tables of its index, holds the full text of the knowledge chunks. The content of an account's rows is sealed by the account's key, and the rest stays open ([Keys and sealed values](#keys-and-sealed-values)): the table below says which columns are sealed.

| Table | What it holds | Written by | Read by |
|-------|---------------|------------|---------|
| `accounts` | One row per catalog ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)): its ID; `name`, as the person chose it, and `name_key`, unique, the name as the instance compares it, NFKC-normalized and case-folded, so that `Ana` and `ana` are one name; `password_hash`, the password's Argon2id hash as a PHC string, with its parameters and its salt; `wrapped_key`, the account's key sealed by the key that the instance key derives; when it was created; `last_item_number`, the counter that numbers its items ([ADR-0019](adr/0019-item-handles.md)); and `chat_mode`, `thorough`, a new account's, or `quick`, the mode of its two chats ([ADR-0038](adr/0038-quick-and-thorough-chats.md)). The name, the hash and the mode are open. No email, and never the password or a key that opens anything. | `POST /api/accounts` and the seed command. `PUT /api/accounts/me/password` and `python -m app.auth.reset_password` write a new hash, and so does a sign-in with the password whose hash has older parameters. A start with `ENCRYPTION_KEY_PREVIOUS` seals every `wrapped_key` again. `PUT /api/accounts/me/chat-mode` sets the mode. `DELETE /api/accounts/me` deletes the row, and the cascade takes everything the account owns. | Every request, through its sign-in, for the account and its wrapped key; the creation and the sign-in with the password, by `name_key`; `GET /api/accounts/me`, for the name, the creation time, the item count and the mode; the assistant's and the Before you buy routes, for the mode, which picks their model; and `python -m app.auth.accounts`, which lists the names |
| `passkeys` | One row per passkey of an account ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)): the credential's ID, by which the browser names it, its COSE public key, its sign count, the name that the person gave it, when it was added and when it last signed in. It seals nothing, and all of it is open, the name included, which is the person's own text. | `POST /api/passkeys`, which adds one. `POST /api/sign-ins`, which updates its sign count and its last use. `DELETE /api/passkeys/{id}` deletes it, the last one included. | `GET /api/passkeys`, which Settings lists, `POST /api/passkeys/options`, which excludes the account's passkeys from a new one, and `POST /api/sign-ins`, by the credential's ID |
| `sign_ins` | One row per sign-in, a device's credential, which the password or a passkey opened: the SHA-256 of its secret, `signed_in_by`, `password` or `passkey`, when it opened and when it expires, 30 days later. Never the secret, and no key. | `POST /api/accounts`, `POST /api/sign-ins/password` and `POST /api/sign-ins`, which open one, the last two deleting the account's expired ones. `DELETE /api/sign-ins/current` deletes the request's, `DELETE /api/sign-ins`, *Sign out everywhere*, all of the account's, `PUT /api/accounts/me/password` all but the request's, and `python -m app.auth.reset_password` all of them. Removing a passkey deletes none. | Every request with a sign-in's secret, by its hash, while it has not expired, and `GET /api/accounts/me`, for what opened it |
| `passkey_challenges` | One row per challenge of a passkey ceremony, for five minutes: the challenge, its purpose, `registration` or `sign_in`, the account of a registration, or none for a sign-in, and when it expires | `POST /api/passkeys/options` and `POST /api/sign-ins/options`, one each, each deleting the expired ones first | `POST /api/passkeys` and `POST /api/sign-ins`, each of which deletes its challenge, whatever the verification then finds |
| `items` | One row per item, containers included. Sealed: `payload`, the fields of the API's `Item` but its container and its notes, with its functions, each a short phrase of up to 100 characters with its source, `recognition`, `user` or `refresh`, and when it was first saved, and the SHA-256 of the item's text that the refresh read ([ADR-0022](adr/0022-item-functions.md)), and its mark, `loved`, `in_question` or none, which only the person sets ([ADR-0036](adr/0036-decluttering-in-the-chat.md)); the 256 px JPEG thumbnail; `embedding`, the item's 1,024-dimension vector with the SHA-256 of the text it was made from and the template's version; and `function_embeddings`, a vector for each function, by its text. A vector is kept as 8-bit integers. Open: the key, the account and the ID that the client made; `number`, the item's number in the account, from the account's counter, never reused, by which the models name the item, as its handle ([ADR-0019](adr/0019-item-handles.md)); `stored_in`, which names the container by its ID, as text without a foreign key, or is empty; the times; the name and type of the photo in the photo store; and `embedding_model`, the model of the vectors, so that a stale vector shows without opening the row. | `PUT /api/items/{id}`, which creates or replaces the item, keeps the functions whose text it repeats, and drops the vectors that no longer fit its text, and the seed. `POST /api/functions/refresh`, which writes the model's functions after the person's own. The background task after a save, the refresh, the backfill and the seed, which set the vectors under the database's write lock. `PUT /api/items/{id}/photo` sets the thumbnail and the photo. `DELETE /api/items/{id}` deletes the row with its photo, and empties the `stored_in` of the items it held. | The item API, the judge of the search for replaceable things, the Before you buy prompt, and the assistant's `search_catalog`, `list_catalog` and `summarize_catalog`, which open the payload. The catalog search, the duplicate check and the items near a Before you buy thing read `embedding`, and the search for replaceable things reads `function_embeddings`. |
| `notes` | One row per note: one statement in free text of up to 500 characters, sealed, with its source, `recognition`, `user` or `decluttering`, its position in its list and when it was first saved. `decluttering` is the source of the notes that the decluttering sessions of earlier releases saved from what the person said: nothing writes it now, and the notes that have it keep it. A note with an item is about that item: what it is, what it is made of, its features, its purposes, what the person said about it. A note without an item is about the person. A note with a related item is a link to that item, and its text says which. Both foreign keys to `items` include the account, so a note never points into another account ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)). | `PUT /api/items/{id}`, which replaces the item's notes with the request's list: a note whose text and related item the request repeats keeps its row, with its source and its time, and the others are deleted or written anew. `PUT /api/profile`, which replaces the notes about the person the same way. The seed, through the same function. An item's deletion takes its notes and the links to it. | The item API, the profile API, the embedding text, the assistant's `search_catalog`, the judge of the search for replaceable things and the Before you buy prompt |
| `knowledge_chunks` | The knowledge base, shared by every account: one row per chunk of the library, with its text, its vector as bytes, 1,024 32-bit floats, and where it comes from: the document's path, its kind, `advice`, or `help` for a document of the help with the app, its title, its section path and the chunker's version. The store writes each chunk's text, ID and kind into `knowledge_chunks_fts` too, the FTS5 index under Porter stemming, in the same transaction. | Only `python -m app.knowledge.ingest`, run by hand. It adds the chunks that the table lacks, and deletes the ones that no document produces any more. | The assistant's `search_knowledge_base` and `search_help`, each within its kind, through the store's hybrid search |
| `usage_records` | One row per request that the provider billed, failed ones included: its kind, `privacy`, `recognition`, `embedding`, `chat`, `decluttering`, `before_you_buy`, `functions` or `transcription`, the model, the tokens, the cost in cents, and the error code of a failed request | The privacy check of each photo, before its recognition and for the photo editor, recognition, that of Before you buy included, the duplicate check, the embedding after a save, that of the functions included, the refresh of the functions, one row per model call and per embedding request, the assistant, one row per model call and per embedding of its tools, and one per call of the judge of its search for replaceable things, under `decluttering`, a Before you buy session's embedding of the thing and each model call of its turns, the transcription of each dictation, and the backfill and the seed. The ingest writes none, because the library belongs to no account. Only an account's deletion deletes them. | `GET /api/usage`, whose totals Settings shows, with the transcriptions' part and the privacy checks' part apart |
| `pair_verdicts` | One row per pair of an account's items that the judge of the search for replaceable things has compared ([ADR-0036](adr/0036-decluttering-in-the-chat.md)): the two items' IDs, open, the first the one whose ID sorts first, which a unique index keeps to one row per pair; the verdict, sealed, the job the two share, what only each does, whether each could go, and the SHA-256 of what the judge read of the two items, with the judge's version, model and reasoning effort; and when it was stored. Both foreign keys to `items` include the account, so a verdict never points into another account. | The assistant's `find_replaceable`, after each round of the judge's calls, under the database's write lock, a new row in place of the pair's earlier one. The deletion of either item and an account's deletion delete it. | The next search, which reuses a verdict whose hash still matches what the judge would read, and judges the pair again otherwise |
| `before_you_buy_sessions` | One row per session: the thing as the recognition or the chat described it and the 256 px JPEG thumbnail of its crop when it came from a photo, both sealed, the IDs of the account's items nearest to it, its status, `open` or `closed`, its outcome once closed, `skip` or `buy`, and its messages, sealed, each the person's text, the agent's turn and what its request billed, as the API returns them | `POST /api/before-you-buy/sessions`, which creates it with its opening turn, `…/messages`, which appends an exchange, and `…/close`, which keeps the first outcome. Only an account's deletion deletes it. | `GET /api/before-you-buy/sessions/{id}`, which the session page shows, and the next turn, which replays the last ten exchanges and reads the nearest items as the catalog holds them then |
| `assistant_messages` | The assistant's conversation, one row per exchange, at most 40 per account and about 20 to 30 while the folds succeed: the person's message and the answer as the run returned it, both sealed, under the ID that the chat made, with when it was stored ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)) | `POST /api/assistant/messages`, once its run has answered, which deletes the exchanges beyond the last 40; the fold after its response, which deletes the exchanges it put into the summary. `DELETE /api/assistant/messages`, Clear chat, deletes them all. | `GET /api/assistant/messages`, which the chat shows after a reload, the next request, which replays them as its history, and a message sent again under its ID, which gets its stored answer |
| `assistant_summaries` | The summary of an account's older exchanges, one row per account: the text, sealed, at most 4,000 characters, which names the items with their handles, and a revision that each write raises ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)) | the fold after a response whose exchange passed the window, unless another fold or Clear chat came first. `DELETE /api/assistant/messages` deletes it. | the next request, which puts it into the assistant's prompt, and the next fold, which writes it anew with the exchanges leaving |
| `photo_deletions` | The queue of the photos to delete from the store: one row per photo that no row names any more, with its account's ID and its name, or with no name for the whole folder of a deleted account. It has no foreign key, since it outlives its account ([ADR-0027](adr/0027-periodic-jobs.md)) | The deletion of an item, the replacement of its photo and the deletion of an account, each in its own transaction | The request's background task, for its account, and the periodic job, for every account, which delete each photo from the store, then its row |

`items`, `notes`, `usage_records`, `assistant_messages`, `assistant_summaries`, `pair_verdicts` and `before_you_buy_sessions` hold the account's ID, every query on them filters by it, and their foreign keys cascade: deleting an account deletes its rows in all seven, and queues its photos ([Account deletion](#account-deletion)). The foreign keys of `passkeys`, `sign_ins` and `passkey_challenges` cascade too, but a sign-in with a passkey finds the passkey by the credential's ID, a sign-in with the password the account by its name, and a request its sign-in by the secret's hash, before the account is known.

```mermaid
erDiagram
    accounts ||--o{ items : owns
    accounts ||--o{ notes : owns
    accounts ||--o{ usage_records : "is billed for"
    accounts ||--o{ assistant_messages : "talks in"
    accounts ||--o| assistant_summaries : "is remembered in"
    accounts ||--o{ pair_verdicts : owns
    accounts ||--o{ before_you_buy_sessions : owns
    accounts ||--o{ passkeys : "signs in with"
    accounts ||--o{ sign_ins : "is opened on a device by"
    accounts |o--o{ passkey_challenges : "adds a passkey with"
    items ||--o{ pair_verdicts : "is judged in"
    items ||--o{ notes : "is described by"
    items ||--o{ notes : "is linked by related_item_id"
    items }o--o| items : "stored_in, the container"

    accounts {
        uuid id PK
        text name "as the person chose it"
        text name_key UK "the name, whatever its case"
        text password_hash "Argon2id, a PHC string"
        blob wrapped_key "the account key, sealed by the instance's wrapping key"
        datetime created_at
        int last_item_number "the counter of the items' numbers"
    }
    passkeys {
        uuid id PK
        uuid account_id "FK to accounts, cascade"
        blob credential_id UK "the browser's name of the passkey"
        blob public_key "COSE"
        int sign_count
        text label "the person's name for it"
        datetime created_at
        datetime last_used_at
    }
    sign_ins {
        uuid id PK
        uuid account_id "FK to accounts, cascade"
        blob secret_hash UK "SHA-256, never the secret"
        text signed_in_by "password or passkey"
        datetime created_at
        datetime expires_at "30 days later"
    }
    passkey_challenges {
        blob challenge PK
        text purpose "registration or sign_in"
        uuid account_id "FK to accounts, cascade, NULL for a sign-in"
        datetime expires_at "five minutes later"
    }
    items {
        uuid account_id PK "FK to accounts, cascade"
        uuid id PK "made by the client"
        int number "the account's number of the item, never reused"
        blob payload "sealed: the fields and the functions"
        text stored_in "the container's item ID, or empty"
        blob thumbnail "sealed: 256 px JPEG"
        text photo_file "the name in the photo store"
        text photo_type
        blob embedding "sealed: int8, 1,024 dimensions, with the text's hash"
        blob function_embeddings "sealed: int8, one per function, by its text"
        text embedding_model "the model of the vectors"
        bigint creation_time
        bigint last_edited_time
    }
    notes {
        uuid id PK
        uuid account_id "FK to accounts, cascade"
        uuid item_id "FK to items with the account, cascade, null for a note about the person"
        uuid related_item_id "FK to items with the account, cascade, set for a link"
        int position "the place in its list"
        blob text "sealed: up to 500 characters"
        text source "recognition, user or decluttering"
        datetime created_at "the first save"
    }
    knowledge_chunks {
        uuid id PK "UUIDv5 of model, chunker, path, content"
        text content
        blob embedding "1,024 32-bit floats"
        text document_path
        text kind "advice or help"
        text title
        text section_path
        text chunker_version
    }
    usage_records {
        bigint id PK
        uuid account_id FK "cascade"
        datetime created_at
        text kind "privacy, recognition, embedding, chat, decluttering, before_you_buy, functions or transcription"
        text model
        int prompt_tokens
        int completion_tokens
        int total_tokens
        float cost_cents
        text error_code "set when the billed request failed"
    }
    assistant_messages {
        uuid account_id PK "FK to accounts, cascade"
        uuid id PK "made by the chat"
        datetime created_at
        blob text "sealed: the person's message"
        blob answer "sealed: as the run returned it"
    }
    assistant_summaries {
        uuid account_id PK "FK to accounts, cascade"
        int revision "raised by each write"
        blob text "sealed: the summary of the older exchanges"
    }
    photo_deletions {
        bigint id PK
        uuid account_id "no FK, it outlives the account"
        text photo_file "null for the account's whole folder"
    }
    pair_verdicts {
        uuid id PK
        uuid account_id "FK to accounts, cascade"
        uuid first_item_id "FK to items with the account, cascade"
        uuid second_item_id "FK to items with the account, cascade"
        blob verdict "sealed: the verdict and the hash of what the judge read"
        datetime created_at
    }
    before_you_buy_sessions {
        uuid id PK
        uuid account_id "FK to accounts, cascade"
        datetime created_at
        datetime updated_at
        text status "open or closed"
        text outcome "skip or buy, once closed"
        blob thing "sealed: as the recognition or the chat described it"
        blob thumbnail "sealed: 256 px JPEG of the crop, or NULL"
        json similar_ids "the IDs of the items nearest to the thing"
        blob messages "sealed: the exchanges, as the API returns them"
    }
```

### Keys and sealed values

The content of an account's rows and its photos are sealed with the account's key, which the database holds only wrapped by a key of the instance, in `app/crypto.py` and `app/auth/keys.py` ([ADR-0028](adr/0028-encryption-at-rest.md), [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)).

```mermaid
flowchart LR
    instance(["ENCRYPTION_KEY<br/>64 hex characters,<br/>in the settings only"]) -- "HKDF-SHA256,<br/>loot-explorer account key wrapping v1" --> wrapping["The wrapping key<br/>derived from the settings, never stored"]
    secret(["A sign-in's secret,<br/>on every request of its device"]) -- "SHA-256" --> secretHash["sign_ins.secret_hash<br/>finds the account"]
    secretHash --> wrapped["accounts.wrapped_key"]
    wrapping -- "opens" --> wrapped
    wrapped --> accountKey["The account key<br/>256 random bits,<br/>in the request's memory only"]
    accountKey -- "AES-256-GCM,<br/>under table.column:row" --> sealed[("The sealed columns<br/>and the photos")]
```

- **The instance key** is `ENCRYPTION_KEY`, 32 random bytes as 64 hex characters, which `openssl rand -hex 32` makes. It lives only in the settings, `backend/.env` locally, and follows the rules of the OpenRouter key. Without it, or with a value of another shape, the server does not start, and its message gives that command.
- **The wrapping key** is HKDF-SHA256 of the instance key, with no salt and `loot-explorer account key wrapping v1` as the info. It wraps the account keys, and nothing else. No slow derivation: the instance key has 256 random bits, unlike a password.
- **The account key** is 256 random bits, made with the account, and stored once, in `accounts.wrapped_key`, sealed by the wrapping key under the place `accounts.wrapped_key` and the account's ID, so a wrapping copied to another row does not open. The password and the passkeys seal nothing: they open a sign-in, and the sign-in names the account.
- **The request unwraps the account key** in the `AccountKey` dependency, `account_key()` in `app/auth/dependencies.py`, after `current_credential` has found the account by the hash of a sign-in that has not expired. The key lives in the request's memory and in the closures of its background tasks. Its repr hides its bytes, and no log line, error, response or row holds it or the instance key.
- **A start checks the key:** the lifespan opens the wrapped key of the oldest account, where there is one, with `check_instance_key()`, and stops the server, saying that `ENCRYPTION_KEY` is not the key of this data, when it does not open. No start seals under a second key, and a new data directory has nothing to check.
- **A new instance key** takes two settings and a restart, and no command: the new key in `ENCRYPTION_KEY`, and the old one in `ENCRYPTION_KEY_PREVIOUS`. A start whose account keys open with the old key and not the new one wraps each of them again under the new key, in one transaction under the write lock, and logs how many, after which the second setting is removed. An account key that opens with neither stops it, and nothing changes. The account keys stay the same, so no sealed value changes, and a copy taken before the change still opens with the old key.
- **A sealed value** is a version byte, a random 96-bit nonce, and the AES-256-GCM ciphertext with its 128-bit tag, 29 bytes more than the plaintext. Its associated data name where it is stored, `table.column:row`, and for a photo its path in the store, so a value copied to another row, column or account does not open. A JSON value is sealed as its compact text. The format is WebCrypto's, so a browser with the account key could open it too.
- **Sealed:** the columns that the tables above mark: an item's payload, with its mark, thumbnail and vectors, a note's text, a pair's verdict, a Before you buy session's thing, thumbnail and turns, and the assistant's exchanges. Every photo in the store is sealed too.
- **Open:** the IDs, the numbers and the times; the links between rows: the container of an item, the related item of a note, the two items of a verdict and the items near a Before you buy thing; the statuses and the outcomes of the Before you buy sessions; the photo's file name and type; the model of an item's vectors; the sources and the positions of the notes; the usage records; the photo deletions; the accounts' names and password hashes; the passkeys, their names included; the sign-ins, with their times and what opened each; the challenges' times; and the knowledge base, which all accounts share.
- **Every reader opens what it reads.** A reader of the catalog opens each item once, with `open_item()` in `app/catalog/content.py`, and the filters, the order and the sums of the catalog run in Python over the opened items. The ORM defers the two vector columns, so a read of items loads no vector, and each search opens only the column it compares ([Catalog search](#catalog-search)).
- **Whoever holds the instance key and the data reads every catalog,** the person who runs the instance first: the key unwraps every account key, and the backfill, which needs no credential of an account, opens content with it. A copy of the data directory without the key opens no content, such as a backup, a host's snapshot or a disk that changes hands: the `sqlite3` shell shows ciphertext, and the photos are sealed. A lost instance key loses every catalog on the instance for good, while a forgotten password loses nothing, since whoever runs the instance sets a new one ([Commands](#commands)). What a breach of the database still reads is in [security-review.md](security-review.md#trust-boundaries).
- **The export is the one way content leaves unsealed,** at the person's own request: *Export catalog* opens the account's items, notes and photos with the request's key and streams them to the browser as a ZIP that holds no key, so the file reads without the instance, and it is the person's to guard ([Export and import](#export-and-import)). An import seals what it reads under the account's key before it stores anything.

### Code

`backend/app/` is one package per feature, each with its router, its schemas and its service, over a shared HTTP layer and a shared infrastructure. [backend/AGENTS.md](../backend/AGENTS.md) maps it file by file.

```mermaid
flowchart TB
    subgraph http["HTTP layer"]
        main["main.py<br/>create_app(): error handlers,<br/>request log, lifespan"]
        frontend["frontend.py<br/>the built frontend with STATIC_DIR,<br/>the security headers"]
        deps["dependencies.py, auth/dependencies.py<br/>client header, the sign-in's Bearer secret,<br/>the account key, the password guesses,<br/>usage recorder"]
    end
    subgraph features["Feature packages, one router each"]
        auth["auth/<br/>accounts, passwords and their guesses,<br/>sign-ins, sign-up password,<br/>passkeys over py_webauthn,<br/>the instance key and the account keys"]
        privacy["privacy/<br/>the privacy check of a photo,<br/>POST /api/photos/check"]
        recognition["recognition/<br/>prompt, JSON schema, validation"]
        catalog["catalog/<br/>items, notes, their sealed content,<br/>validation, PhotoStore,<br/>the queue of photo deletions"]
        profile["profile/<br/>the notes about the person"]
        archive["archive/<br/>the export and the import<br/>of a catalog"]
        search["search/<br/>embedding template, the items' vectors,<br/>catalog search, duplicates,<br/>the pairs by the functions, backfill"]
        knowledge["knowledge/<br/>chunking, the store,<br/>ingest, search"]
        assistant["assistant/<br/>tools, prompt, agent,<br/>grounding check"]
        decluttering["decluttering/<br/>the search for replaceable things:<br/>the judge, the stored verdicts, the groups"]
        beforeYouBuy["before_you_buy/<br/>the thing, the nearest items,<br/>the session agent"]
        functions["functions/<br/>the rule of the functions in the prompts,<br/>the extraction, the refresh"]
        usage["usage/<br/>records and totals"]
        transcription["transcription/<br/>the checks of a recording,<br/>its transcription"]
    end
    subgraph infra["Infrastructure"]
        llm["llm/<br/>chat model, embeddings client,<br/>LangSmith tracing"]
        db["db.py + models.py<br/>SQLAlchemy async, Alembic migrations"]
        crypto["crypto.py<br/>the sealed values, a key sealed by another"]
        periodic["periodic.py<br/>the periodic jobs"]
    end
    main --> deps --> features
    main --> frontend
    deps -- "unwraps the account key" --> crypto
    features -- "seal and open the content" --> crypto
    main -- "the lifespan runs the jobs" --> periodic
    periodic -- "the photo deletions" --> catalog
    profile -- "the notes module" --> catalog
    archive -- "the items' payload, the notes module,<br/>PhotoStore and the thumbnails" --> catalog
    archive -- "the imported items' embeddings" --> search
    catalog -- "background task after a save" --> search
    assistant --> search
    assistant --> knowledge
    assistant -- "find_replaceable" --> decluttering
    decluttering -- "the items and their notes" --> catalog
    decluttering -- "the pairs by the functions' vectors" --> search
    beforeYouBuy -- "three read-only tools, the trace,<br/>the usage middleware, the grounding helpers" --> assistant
    beforeYouBuy -- "the rendering of the notes" --> decluttering
    beforeYouBuy -- "the second prompt" --> recognition
    beforeYouBuy -- "the nearest items" --> search
    recognition -- "the privacy check first" --> privacy
    beforeYouBuy -- "the privacy check first" --> privacy
    privacy -- "a direct httpx call" --> openrouter
    recognition -- "the rule of the functions" --> functions
    functions -- "the functions in the item" --> catalog
    functions -- "the functions' embeddings" --> search
    recognition -- "a direct httpx call" --> openrouter(["OpenRouter"])
    functions -- "a direct httpx call" --> openrouter
    transcription -- "a direct httpx call" --> openrouter
    decluttering -- "a direct httpx call" --> openrouter
    search --> llm
    knowledge --> llm
    assistant --> llm
    beforeYouBuy --> llm
    llm --> openrouter
    auth & catalog & profile & archive & search & knowledge & assistant & decluttering & beforeYouBuy & usage --> db
```

| Package | Responsibility |
|---------|----------------|
| `auth/` | who a request is: the accounts, with their names and passwords, their creation under the rules of sign-up, the check of a sign-in on every route, the confirmation by the current password, a new password, and the deletion of an account with everything it owns; the passwords' Argon2id hashes and the limit of the wrong guesses per name; the sign-ins, which the password or a passkey opens and which end one, all but one, or all at once; the passkeys: the options and the challenges of their two ceremonies, each with its purpose, adding one, listing and removing them, and signing in with one, each response verified by py_webauthn ([Passwords, passkeys and sign-ins](#passwords-passkeys-and-sign-ins)); the instance key, the account keys that it wraps and the start's check of it ([Keys and sealed values](#keys-and-sealed-values)); and the commands `reset_password` and `accounts` ([Commands](#commands)) |
| `privacy/` | the privacy check of a photo: one call to the privacy model with a strict JSON schema, a decision and the categories of personal data found, never a transcription, which both recognitions run first and `POST /api/photos/check` runs for the photo editor ([Photo privacy check](#photo-privacy-check)) |
| `recognition/` | the two recognition prompts, the capture's and that of Before you buy, the strict JSON schema the model must fill, the call, and the validation that repairs or drops what comes back |
| `catalog/` | the item API, the item rules, the item's sealed content, which every reader opens once per item, the thumbnails, `PhotoStore`, the files of the photos, sealed, and the queue of the photos to delete ([Photo deletions](#photo-deletions)) |
| `search/` | the text an item is embedded from, the item's sealed vectors and their freshness, its embedding and its functions', the catalog search, the duplicate check, the pairs of items with functions that lie near each other, which the search for replaceable things judges, each comparing the account's vectors in numpy, and the backfill command, for one account by its name or for every account |
| `knowledge/` | the knowledge base: chunking, with the kind of each chunk, advice or help, the store over `knowledge_chunks` and its FTS5 index, the ingest command and the hybrid search, within one kind |
| `assistant/` | the LangChain agent: its eight tools, six that only read, among them `search_help` over the help with the app, with the Open-Meteo client of `get_weather`, `find_replaceable`, which runs the search for replaceable things of `decluttering/` and stores only its verdicts, and `update_item`, which changes an item, its system prompt, the call limits, the grounding check, `POST /api/assistant/messages` with the progress of a search in its stream, and what Before you buy shares with it: the trace, the tool runner, the usage middleware, three of the tools and the grounding helpers |
| `profile/` | the notes about the person, `GET` and `PUT /api/profile`, over the notes module of `catalog/` |
| `archive/` | the export and the import of a catalog: the archive's format, a ZIP of `catalog.json` and the photos with a version of its own, the export streamed as it is built, the checks of an uploaded archive before anything is unpacked, and the import through the checks of a save, with the embeddings after its commit ([Export and import](#export-and-import)) |
| `decluttering/` | the search for replaceable things, a fixed pipeline with no agent and no router of its own, which the assistant's `find_replaceable` runs ([Decluttering](#decluttering)): the catalog as the judge reads it, rendered as text, which Before you buy's prompt shares, the pairs that `search/` proposes, the judge, one call with a strict JSON schema per twenty pairs, the verdicts stored in `pair_verdicts`, and the groups that the code forms from them |
| `before_you_buy/` | Before you buy: the thing, with the fields of an item, its recognition, `POST /api/before-you-buy/recognize`, the search for the items nearest to it, and the sessions, a second LangChain agent on one thing with three of the assistant's read-only tools, under `/api/before-you-buy/sessions` |
| `usage/` | one record per billed model call, and the totals of `GET /api/usage`, with the transcriptions' part and the privacy checks' part apart |
| `transcription/` | the dictation of the chats, `POST /api/transcribe`: the checks of a recording, by its size and its first bytes, and the call that transcribes it, with nothing stored |
| `llm/` | what every OpenRouter call shares, the chat model, the tunings by model, our own embeddings client and the LangSmith tracing |
| `crypto.py` | the sealed values, and a key sealed by another, as the instance's wrapping key seals each account key ([Keys and sealed values](#keys-and-sealed-values)) |
| `periodic.py` | the periodic jobs, which the lifespan runs at startup and at each interval while the app runs ([Periodic jobs](#periodic-jobs)) |
| `evals/` | the smoke checks, the recognition eval, the privacy eval, the vectors eval and the replaceable eval, with their committed results |

`frontend/src/` is a set of features over one data layer. Every request goes through `api/client.ts`, `apiRequest()` for JSON, `apiRequestBlob()` for a photo and `apiRequestEvents()` for the assistant's stream of server-sent events, and the catalog only through the query hooks in `item/itemQueries.ts`. The API types are generated from `backend/openapi.json`, the API contract. [frontend/AGENTS.md](../frontend/AGENTS.md) has the details.

```mermaid
flowchart TB
    gate["AccountGate<br/>the start screen while no sign-in is stored"]
    subgraph routes["Routes, React Router 7"]
        home["/ — the assistant chat"]
        item["/item/:id — the item, a child route<br/>over the chat or beside it"]
        capture["/capture — photo, recognition, review"]
        settings["/settings"]
        catalog["/things — every item as a photo,<br/>searched, filtered and sorted in the browser"]
        catalogItem["/things/:id — the item, a child route<br/>over the grid or beside it"]
        beforeYouBuy["/before-you-buy — a photo, the things on it, the pick"]
        beforeYouBuySession["/before-you-buy/sessions/:id — a thing and its session"]
    end
    subgraph features["src/features/*"]
        authF["auth/<br/>the start screen: Sign in, Sign in with a passkey,<br/>Create a new catalog,<br/>WebAuthn, the password dialog,<br/>the accounts, passkeys and sign-ins API,<br/>the Account and Passkeys sections of Settings"]
        assistantF["assistant/<br/>AssistantChat, AssistantMessage,<br/>ReplaceableGroups"]
        captureF["capture/<br/>CaptureButton, CapturePreview"]
        catalogF["catalog/<br/>Catalog, catalogView"]
        inventory["inventory/<br/>ItemDialog, ItemDetail, ItemEditDialog,<br/>ItemMarkButtons,<br/>PhotoEditDialog with the privacy check"]
        settingsF["settings/<br/>the page, the notes about you,<br/>AI statistics, the refresh of the functions,<br/>the export and import of the catalog,<br/>the version"]
        beforeYouBuyF["beforeYouBuy/<br/>useBeforeYouBuyCamera, BeforeYouBuy, BeforeYouBuySession"]
        dictation["dictation/<br/>useDictation, DictationControls,<br/>in the Composer of the two chats"]
    end
    subgraph data["Data layer"]
        queries["item/itemQueries.ts<br/>TanStack Query hooks, in-memory cache"]
        pictureStore["item/itemPictures.ts<br/>the pictures in Cache Storage, by version"]
        store["item/itemApi.ts<br/>every catalog read and write"]
        client["api/client.ts<br/>apiRequest(), apiRequestBlob(), apiRequestEvents():<br/>adds the sign-in's secret and X-Requested-With"]
        zustand["store.ts, Zustand<br/>the sign-in's secret and the settings,<br/>persisted in localStorage"]
        types["api/schema.gen.ts<br/>generated from backend/openapi.json"]
    end
    gate --> routes
    gate --> authF
    home --> assistantF
    item & catalogItem --> inventory
    catalog --> catalogF
    capture --> captureF
    settings --> settingsF
    beforeYouBuy & beforeYouBuySession --> beforeYouBuyF
    assistantF & beforeYouBuyF --> dictation
    assistantF -- "the mark buttons" --> inventory
    assistantF & captureF & catalogF & inventory & settingsF & beforeYouBuyF --> queries --> store --> client
    store --> pictureStore
    settingsF --> authF
    authF & dictation --> client
    client --> zustand
    client -.-> types
    client --> backend(["Backend API"])
```

### API

The contract is [backend/openapi.json](../backend/openapi.json), and the frontend's types are generated from it. Every route needs a sign-in, but the health check, the creation of an account and the three routes that sign in. A new password, a passkey's adding and removal, and the catalog's deletion carry the current password, whichever way the sign-in opened, or get 403 `invalid_password` ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)).

| Method | Path | What it does |
|--------|------|--------------|
| `GET` | `/api/health` | the health check, with no header and no sign-in: the status, the version and the address of the source ([Releases](#releases)) |
| `POST` | `/api/accounts` | creates a catalog with a name and a password, with no sign-in, 201: the account, its account key and a sign-in of the device, whose secret it returns with its expiry. Sign-up closes once the instance has a catalog: without `SIGNUP_PASSWORD`, a second creation gets 403 `signup_closed`, and with it, every creation carries that password, or gets 403 `invalid_signup_password`. A name that the instance has, whatever its case, gets 409 `name_taken`. |
| `GET` | `/api/accounts/me` | checks the sign-in, and returns the account's name, its creation time, its item count, `signedInBy`, `password` or `passkey`, what opened the sign-in, and `chatMode`, `quick` or `thorough`, or null when the instance offers no choice |
| `PUT` | `/api/accounts/me/chat-mode` | sets the mode of the account's assistant and Before you buy sessions, 204, without the password; a mode set while the instance offers no choice is kept |
| `PUT` | `/api/accounts/me/password` | sets a new password, 204, with the current one, and ends every other sign-in of the account |
| `DELETE` | `/api/accounts/me` | deletes the account, its passkeys and sign-ins, its items with their notes, functions and vectors, its usage records, its conversation, the verdicts of its searches for replaceable things, its Before you buy sessions and its photos, with the current password |
| `POST` | `/api/passkeys/options` | the options of adding a passkey, a creation's alone |
| `POST` | `/api/passkeys` | adds a passkey, 201, from the creation's response and a name, with the current password |
| `GET` | `/api/passkeys` | the account's passkeys, oldest first, each with its name, when it was added and when it last signed in |
| `DELETE` | `/api/passkeys/{id}` | removes a passkey, the last one included, with the current password. The sign-ins it opened stay. |
| `POST` | `/api/sign-ins/password` | signs in with the name and the password, with no sign-in, 201, and returns the secret of a sign-in, which lasts 30 days. An unknown name and a wrong password get the same 401, and five wrong passwords in a row for a name 429 `rate_limited`, as does a sign-in while the instance checks four others |
| `POST` | `/api/sign-ins/options` | the options of a sign-in with any passkey of the site, with no sign-in |
| `POST` | `/api/sign-ins` | signs in with a passkey, with no sign-in, 201: verifies its assertion, and returns the secret of a sign-in, which lasts 30 days |
| `DELETE` | `/api/sign-ins/current` | ends the request's sign-in, *Sign out* |
| `DELETE` | `/api/sign-ins` | ends every sign-in of the account, this one included, *Sign out everywhere* |
| `GET` | `/api/items` | the account's items, each with its photo's version, without the pictures |
| `GET`, `PUT`, `DELETE` | `/api/items/{id}` | one item: read, upsert with validation, delete with its photo. The person's mark, `loved`, `in_question` or none, which the buttons *Loved* and *Rethink* set, is one of its fields. |
| `GET`, `PUT` | `/api/items/{id}/photo` | the item's photo: read it, or replace it and its thumbnail, which gives it a new version |
| `GET` | `/api/items/{id}/thumbnail` | the item's 256 px JPEG thumbnail |
| `POST` | `/api/photos/check` | the privacy check of a photo that the photo editor would keep: nothing on it, or 422 `personal_data` with the categories found |
| `POST` | `/api/recognize` | the items in a photo, from the recognition model, after the photo's privacy check, whose cost the answer gives apart |
| `POST` | `/api/items/duplicates` | which stored items the pending ones may be, by embedding similarity |
| `POST` | `/api/functions/refresh` | refreshes the functions of every item, what each can do: one call to the chat model per item whose text the model has not read, as server-sent events, each item once it is done, then the counts and the cost |
| `POST`, `GET`, `DELETE` | `/api/assistant/messages` | the assistant's conversation, which the server keeps, its latest exchanges with a summary of the older ones: one message under an ID the chat makes, with the date of today where the person is and, once shared, the person's location, answered over the stored exchanges as server-sent events, each tool call once it has ended, the progress of a search for replaceable things while it compares, then the answer, which says when it needs the location and holds the groups of a search, where a message sent again under its ID gets its stored answer and no run; the stored exchanges, oldest first, without the summary; or the clearing of both |
| `POST` | `/api/before-you-buy/recognize` | the things in a photo that one could buy, from the recognition model with the prompt of Before you buy, after the photo's privacy check |
| `POST` | `/api/before-you-buy/sessions` | starts a Before you buy session on a thing, with the photo of its crop or none: finds the account's items nearest to it, and runs the opening turn |
| `GET` | `/api/before-you-buy/sessions/{id}` | one session with its messages |
| `POST` | `/api/before-you-buy/sessions/{id}/messages`, `…/close` | one turn of the session's agent on the person's message, or the close with the person's decision, `skip` or `buy` |
| `GET`, `PUT` | `/api/profile` | the notes about the person: read them, or replace the list, keeping the notes it repeats with their times and sources |
| `GET` | `/api/catalog/export` | the catalog as a ZIP to download, unsealed: `catalog.json`, the items' fields, notes and functions and the notes about the person, and the photos, built as it streams, never kept, with `Cache-Control: private, no-store` |
| `POST` | `/api/catalog/import` | adds the items of such a ZIP, sent as the body, up to `MAX_IMPORT_BYTES`, each as a new one, with the notes about the person that the catalog lacks, or with `replace=true` puts them and the archive's notes about the person in place of the catalog's, once the whole archive has passed the checks of a save; then embeds them, and returns what it added, whether every embedding succeeded and what they cost |
| `POST` | `/api/transcribe` | the text of a dictation, a WebM, Ogg or MP4 recording of up to 2 MiB and a minute in a multipart body, in the language spoken, which nothing stores |
| `GET` | `/api/usage` | what the account's model calls cost: the billed requests, their tokens and their cents, with the times of the first and the last, and the transcriptions' part and the privacy checks' part apart |

**What the app does not show.** The catalog search, `search_catalog()` in `backend/app/search/catalog.py`, and the knowledge-base search, `search_knowledge()` in `backend/app/knowledge/search.py`, have no endpoint of their own in the HTTP API: the assistant's tools and the evals call them. Neither has the search for replaceable things, which only the assistant's `find_replaceable` runs. `GET /api/items` returns the whole catalog with thumbnails, which the app uses for its queries and the catalog page shows whole; the page's search matches words in the browser and is not this search. The statistics of `summarize_catalog` reach the user only through the assistant. `GET /api/usage` returns totals, the count, the tokens and the cents, with only the transcriptions' and the privacy checks' parts apart, though every record holds its kind and its model, so Settings cannot break the rest of the cost down. Each of these is a small endpoint or screen away, and none is planned.

## Request flows

### The user's journey

The user reaches an item through the catalog page, *Your things* in the menu, an answer's cards or groups, or a Before you buy turn, or by its URL. [demo.md](demo.md) walks through it step by step.

```mermaid
flowchart TD
    open(["Open the app"]) --> gate{"A sign-in<br/>in localStorage?"}
    gate -- no --> start["Start screen: Sign in"]
    start -- "the name and the password" --> signIn["POST /api/sign-ins/password:<br/>a sign-in for 30 days"]
    start -- "Sign in with a passkey" --> passkey["POST /api/sign-ins<br/>after the device's unlock:<br/>a sign-in for 30 days"]
    start -- "Create a new catalog" --> create["POST /api/accounts<br/>a name and a password,<br/>with the sign-up password when one is set:<br/>a sign-in for 30 days"]
    signIn --> home
    passkey --> home
    create --> home
    gate -- yes --> home["Home: the assistant chat"]
    home -- "the camera" --> capture["Capture: the camera or a file"]
    capture --> privacyCheck{"Privacy check:<br/>personal data on the photo?"}
    privacyCheck -- "yes: what it found,<br/>retake the photo" --> capture
    privacyCheck -- no --> recognize["Recognition: the model lists<br/>the items in the photo"]
    recognize --> review["Review: a marker and a row per item,<br/>Needs a look for the duplicates,<br/>edit, keep or skip"]
    review -- "save: the chat opens<br/>with the saved items" --> home
    home -- "ask a question" --> answer["Answer: reply, item cards,<br/>sources, tool calls, price"]
    answer -- "an item card" --> item["The item, over its page or beside it:<br/>photo, Loved and Rethink, cost per use, figures, notes,<br/>arrows through the answer's, the group's or the page's items"]
    item -- "Edit / Delete" --> item
    item -- close --> home
    home -- "Help me declutter" --> search["The search for replaceable things:<br/>Comparing your things: N of M pairs"]
    search --> groups["The groups under the answer:<br/>what each group's things share, Could go,<br/>Only this one, Loved and Rethink"]
    groups -- "a thing's name" --> item
    home -- "Your things" --> catalogPage["Your things: every item as a photo,<br/>a search, the marks, the categories, the order"]
    catalogPage -- "a photo" --> item
    item -- "close, from the page" --> catalogPage
    home -- "Settings" --> settings["Settings: the name, Change password,<br/>the passkeys, the notes about you, usage statistics,<br/>the prices shown or hidden, the export and import,<br/>sign out, delete the catalog"]
    settings -- "sign out, sign out everywhere<br/>or delete" --> start
    home -- "Before you buy, from the menu" --> buyPhoto["The camera: a thing in a shop<br/>or on a screen"]
    buyPhoto --> buyPick["Recognition: the things one could buy,<br/>a marker and a row each, pick one"]
    buyPick -- "Think it over, or at once<br/>for a single thing" --> buySession["The Before you buy session: what you own like it,<br/>a question per turn, the advice,<br/>I don't need it or Still wanna buy"]
    answer -- "Think it over" --> buySession
    buySession --> home
```

### Every request

- The frontend sends each request through `src/api/client.ts`, which adds the client header `X-Requested-With: loot-explorer` and the secret of the device's sign-in as `Authorization: Bearer loot_…`. Creating a catalog and the three requests that sign in send none.
- The backend checks the client header first, then the sign-in. The health check needs neither, and `POST /api/accounts`, `POST /api/sign-ins/password`, `POST /api/sign-ins/options` and `POST /api/sign-ins` need no sign-in ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)). Creating a catalog follows the rules of sign-up: without `SIGNUP_PASSWORD`, the instance takes its first catalog and no other, and with it, every creation carries that password in its body, which the backend compares in constant time ([ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0014](adr/0014-signup-password.md)).
  - Without the header, it answers 403 `forbidden`. A cross-site page cannot add the header without a CORS preflight, which nothing admits: the site and the API share one origin, and the backend allows no other ([One origin](#one-origin)).
  - It checks the Bearer's format, hashes it and looks the hash up among the sign-ins that have not expired. Without a match, it answers 401 `unauthorized`. With one, it commits the lookup, so that no request waits for a model with a transaction open ([ADR-0033](adr/0033-one-image-with-sqlite.md)), and a route that reads or writes the account's content unwraps the account's key with the instance key ([Keys and sealed values](#keys-and-sealed-values)).
  - A new password, a passkey's adding or removal, and the catalog's deletion check the current password in their body next, whichever way the sign-in opened: without it, or with a wrong one, 403 `invalid_password`. The wrong ones count against the name's limit of guesses, so a sign-in that leaked cannot guess the password either ([Passwords, passkeys and sign-ins](#passwords-passkeys-and-sign-ins)).
- A request that calls a model counts against its account's limit, `MODEL_REQUESTS_PER_MINUTE`, 20 by default, in a sliding minute. Beyond it, the request gets 429 `rate_limited` before it reaches a model, with `Retry-After`, the seconds until the oldest request of the minute leaves it, and a refused request does not count. The limited routes are the two recognitions, the privacy check, the transcription, the duplicate check, the refresh of the functions, the assistant's messages, the starts and turns of the Before you buy sessions, and the import of a catalog, for its embeddings, ten in all. A search for replaceable things counts once, as the message whose run calls it, however many calls its judge makes. The saves of the items, whose background tasks embed, count against nothing. The count lives in the process, the image's one, and a restart forgets it. It bounds the pace of an account, not a day's spending.
- Every query filters by the request's account. The foreign keys between an account's rows include the account, so a row cannot point into another account, and a value sealed by one account's key opens with no other.
- Each request gets an ID and one JSON log line, with its method, path, status, latency and what the route adds, written once the response has ended, a streamed one's too. The response carries the ID in `X-Request-ID`, unless an unhandled error ends the request. No log line holds a password, a sign-in's secret, the instance key or an account key, an account ID, a query, a message, a photo, a recording, model output or an item field, other than the item IDs in request paths and the IDs that the grounding checks of the two agents dropped. A filter also redacts the sign-ins' secrets, by their format, `loot_` and 32 hex characters, from every log line, as a second line of defense. The root logger keeps no handler, so the libraries' own lines, such as httpx's line per outgoing request with its URL, are not printed. A trace of the assistant, or of a turn of a Before you buy session, when LangSmith tracing is on, does hold the conversation and the tool results, under the request's ID, but no secret and no account ID ([Assistant](#assistant), [Before you buy](#before-you-buy)).

```mermaid
flowchart LR
    req["A request"] --> hdr{"X-Requested-With:<br/>loot-explorer?"}
    hdr -- no --> f403["403 forbidden"]
    hdr -- yes --> tok{"Authorization:<br/>Bearer loot_… known?"}
    tok -- "missing or unknown" --> f401["401 unauthorized"]
    tok -- "its SHA-256 is in sign_ins,<br/>unexpired" --> commit["The lookup commits, so no transaction<br/>is open while a model thinks"]
    commit --> limit{"A route that calls a model:<br/>20 already in the minute?"}
    limit -- yes --> f429["429 rate_limited<br/>with Retry-After"]
    limit -- "no, or another route" --> route["The route: every query<br/>filtered by the account,<br/>the content opened with its key"]
```

### Capture and save

The browser prepares the photo, the backend checks it for personal data and recognizes it, the review checks for duplicates ([Duplicate check](#duplicate-check)), and each accepted item is saved with its crop, with the notes and the functions that the recognition read. The chat then opens with the saved items, their photos opening the items, and the assistant does not read them. A photo is recognized once: the review keeps the recognition's answer beside the photo in its history entry, so going back to the review, or loading the page again, shows the found things without another call, and saving or cancelling replaces the entry. The embedding of a saved item is made after its commit, in a background task, so a search never meets a vector of old text ([Item embeddings](#item-embeddings)). A second task embeds the item's new functions, each on its own ([ADR-0022](adr/0022-item-functions.md)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite
    participant P as Photo store

    B->>B: resize to 1,024 px and re-encode, which drops EXIF
    B->>A: POST /api/recognize, the photo as multipart
    A->>A: check the size, 8 MiB at most, and the type by its magic bytes
    A->>O: privacy model: the whole photo + strict JSON schema
    O-->>A: a decision and the categories found, tokens and cost
    A->>D: usage record, kind privacy
    alt personal data, or no valid decision
        A-->>B: 422 personal_data with the categories, or 502 or 504, and nothing stored
    end
    A->>O: recognition model: prompt + strict JSON schema
    O-->>A: items with boxes, tokens and cost
    A->>A: validate and normalize, drop invalid items
    A->>D: usage record, kind recognition
    A-->>B: items, usage, privacy usage
    B->>B: crop each item from the photo by its box
    B->>A: POST /api/items/duplicates, the pending items
    A->>O: embed all pending items in one request
    A->>D: read the account's sealed embeddings
    A->>A: open them, cosine similarity in numpy
    A-->>B: up to 3 stored items per pending item at 0.85 or above
    Note over B: the user edits, ignores or accepts each item
    loop each accepted item
        B->>A: PUT /api/items/{id}
        A->>D: validate, seal the fields, upsert, drop the stale vectors, commit
        A-->>B: the item
        B->>A: PUT /api/items/{id}/photo, the crop
        A->>P: store the photo under the account, sealed
        A->>D: the 256 px thumbnail, sealed, on the item's row, commit
        A-->>B: the item with its photo's new version
        B->>B: keep the crop in Cache Storage under it
        A-)O: background task: embed the item's text
        A->>D: take the write lock, check the text hash, seal the vector into the row
        A-)O: background task: embed the item's new functions
        A->>D: take the write lock, seal their vectors into the row
    end
    Note over B: the chat opens with the saved items' photos
```

### Search

- `search_catalog()` finds the account's items nearest to a query's embedding ([Catalog search](#catalog-search)). It has no endpoint: the assistant's `search_catalog` tool calls it, and the chat replaced the search bar ([Assistant](#assistant)).
- Until 2026-09-27, the item list had a search bar. It sent the query to `POST /api/search`, which embedded it, one model call, searched, recorded the usage and returned the item IDs in rank order.

In the search eval's run of 2026-09-25, a search took 0.26 seconds at the median and 0.33 at most. Until 2026-09-27, a chat model analyzed the query first, which made a search two model calls and 1.25 seconds at the median.

### Knowledge base

- `uv run python -m app.knowledge.ingest` makes `knowledge_chunks` match the library in `backend/knowledge/`, the help in its `help/` included ([Knowledge base](#knowledge-base-rag)).
- `search_knowledge()` finds the chunks that answer a question. It has no endpoint. The assistant's `search_knowledge_base` and `search_help` tools embed each question once, and call the same `search_by_vector()` that `search_knowledge()` calls, within the kind of document the question is about, the advice or the help.

### Assistant chat

The server keeps the conversation, its latest exchanges and a summary of the older ones, and the browser sends one message at a time, under an ID of its own, with the date of today where the person is, and the person's location once they have shared it ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)). The agent is built per request, with the summary in its prompt and the stored exchanges as its history, text only, each answer with the items it named by their handles, runs until the model calls the reply tool, and the grounding check keeps only what the tools returned or the conversation named. Once the exchanges pass the window, the chat model folds the oldest into the summary after the response. The response follows the run as server-sent events: each tool call reaches the chat once it has ended, the progress of a search for replaceable things while it compares, and the answer comes last, stored as an exchange before it goes out.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite
    participant L as LangSmith
    participant W as Open-Meteo

    B->>A: POST /api/assistant/messages, one message under its ID,<br/>the date of today, the location once shared
    A-->>B: 200, a stream of server-sent events
    A->>D: the account's exchanges, the summary, the items they name and the notes about the person,<br/>committed before the run, or the stored answer of a message sent again,<br/>which ends the stream
    A->>A: build the agent for the request: the chat model, the eight tools bound to the account,<br/>the system prompt with the notes about the person and the summary, the limits,<br/>the usage middleware, the structured reply
    loop until the model calls the reply tool, at most 6 model calls and 10 tool calls
        A->>O: chat model call with the conversation and the tool results so far
        O-->>A: tool calls, or the AssistantReply call
        opt search_catalog, search_knowledge_base or search_help
            A->>O: one embedding request
        end
        opt get_weather
            A->>W: the geocoding of a place, then the forecast
        end
        opt find_replaceable, once a run
            A->>D: the catalog, the functions' vectors and the stored verdicts
            A->>O: the judge, 20 pairs a call, 6 calls at a time, for 180 seconds at most
            A-->>B: a progress event as the judging starts and after each call
            A->>D: each round's verdicts, sealed, in a transaction of their own
        end
        A->>D: the tool's query, in a session of its own, committed before it returns
        A-->>B: a step event for each tool call that has ended
    end
    A->>A: grounding check: keep only the handles that a tool returned in this request<br/>or that the conversation named
    A->>D: the exchange, the message with its answer, the older ones beyond 40 deleted
    A-->>B: the answer event, the stream's last: reply, clarifying question, cited items, sources,<br/>tool calls, needsLocation, replaceable, purchase, openItemId, usage
    A->>D: once the response has ended, one usage record per billed call, kinds chat, embedding and decluttering
    opt the exchanges pass 30, or 40,000 characters
        A->>O: the summary so far and the oldest exchanges, to the chat model
        A->>D: under the write lock, the new summary, the folded exchanges deleted,<br/>and the call's usage record, kind summary
    end
    A-)L: the run's trace, only with LANGSMITH_API_KEY
```

1. The chat sends the message to `POST /api/assistant/messages`, under an ID it made, with the date of today where the person is, from which the prompt resolves "tomorrow", and the person's location, rounded to two decimals, once they have shared it since the page loaded. The backend reads the account's stored exchanges, the summary of the older ones, the items that the replayed answers and the summary name, which the catalog still holds, and the notes about the person, and commits before the run: the exchanges go before the message as the agent's history, text only, each answer as the chat showed it, its reply with its clarifying question under it and a last line, *Items named*, of the items it cited with their handles, and the notes and the summary go into the system prompt. A message whose ID is stored already, sent again after its answer was lost on its way, gets that answer as the stream's one event, and no run.
2. The backend checks the header, the sign-in and the body, and needs the chat model of the account's mode, which the app built at startup. Without a key, it answers 503 `not_configured`. These are the only failures with an error status: past them, the response starts as 200, a stream of server-sent events, and the run follows.
3. It builds the agent for the request: the model, the eight tools bound to the account and the request's location, the system prompt with the notes about the person and the date of today, the call limits, the usage middleware and the structured reply ([Assistant](#assistant)).
4. The agent runs. Each model call returns tool calls or the reply. Each tool over the catalog or the knowledge base opens a session of its own and commits before it returns, so that no transaction is open while the model thinks, the weather tool calls Open-Meteo, and each records its call and what it returned in the request's trace. Each tool call, once it has ended, goes to the browser as a `step` event, with its name, its arguments, its status, its summary and its duration. `find_replaceable`, the search for replaceable things, calls the judge for up to three minutes beside the run's own time, and sends a `progress` event as its judging starts and after each call of the judge, with the pairs it set out to compare, those compared and an estimate of the seconds left ([Decluttering: the search in the chat](#decluttering-the-search-in-the-chat)).
5. After the run, the grounding check keeps only the cited IDs that the trace holds, those that the tools returned and those that the conversation named; the item to open is one of them, and the tools that write act only on the first. The stream's last event, `answer`, carries the reply, the optional clarifying question, the cited items with their names, the cited sources with their document and section, the tool calls, `needsLocation`, true when the weather tool had neither a place nor a location, `replaceable`, the groups of a search for replaceable things that ran in the run, from the tool's result, or null, `purchase`, the thing that the person is thinking of buying, as the conversation describes it, when the reply offers to think it over in a Before you buy session, or null, `openItemId`, the item to open, when the person asked to see, change or delete one, or null, and the summed usage. A run that fails ends the stream with an `error` event instead, which carries the error body of any other request, with its code and the summed usage ([Error scenarios](#error-scenarios)). The exchange, the message with its answer, is stored before the answer goes out, and the account's exchanges beyond the last 40 are deleted; a failed run stores nothing, and an answer that cannot be stored still goes out, with the error's type on the log line. Once the response has ended, however it ended, one usage record is written per call that the provider billed, and the log line gets the counts. When the stored exchanges then pass 30, or 40,000 characters as the history replays them, a background task of the request folds the oldest into the summary, until 20 are left, or 25,000 characters: it reads them with the summary and commits, has the chat model write the new summary, one call under the kind `summary`, and under the write lock writes it and deletes the folded exchanges, unless another fold or Clear chat came first; a failed fold leaves them to the next one, and the log line gets the exchanges folded or the error's code. A client that leaves, by a reload or a closed tab, cancels the run.
6. While the run goes on, the chat lists each step under the conversation as it arrives, above its progress line, in words by the tool's name, such as "Searched your things for “boots”: 1 item"; the answer's list of tool calls shows them as they were made. The composer keeps its text, so the person can write the next message, and holds the send until the answer. The run goes on when the person leaves the chat: its answer joins the conversation wherever they are, a chat opened meanwhile shows the message, the steps and the progress again, and only the chat that sent the message opens the answer's item. Then it shows the answer with cards for its items, its sources, and a collapsible list of its tool calls, whose summary gives the answer's price, the summed usage; an answer without tool calls shows the price alone. Settings hides the price, as it hides every price of a billed request in the app: a checkbox of the device, on by default. A card opens the item on a child route, so the conversation stays: a sheet over the chat on the phone, and on the desktop a panel beside it, where the chat stays usable and its cards open their items in the panel. The item's arrows page through the answer's items. An answer with an `openItemId` opens that item the same way, as a click on its card would, so a request to see, change or delete an item ends in its card, where the edit of the other fields and the delete, after a confirmation, are; and an answer whose tool calls hold a successful `update_item` makes the chat read the catalog again, so the cards and the open item show the change.
7. When the answer needs the location, the chat offers **Share my location** under it. The browser asks the person; with the permission, the chat rounds the coordinates to two decimals, sends the turn "Use my location" with them, and carries them in every later request until the page loads again, because the server stores no location. When the browser refuses, or the page is not a secure context, a notice names the two ways out, allowing location access or naming a place, and nothing is sent. An answer that used the weather carries the credit to Open-Meteo under it.
8. When the answer carries `replaceable`, the chat shows its groups under the reply, each thing with the buttons *Loved* and *Rethink*, which save its mark at once ([Decluttering: the search in the chat](#decluttering-the-search-in-the-chat)).
9. When the answer carries a purchase, the chat shows **Think it over** under it. The button sends `POST /api/before-you-buy/sessions` with the thing and no photo, waits for the opening turn, and opens the session ([Before you buy](#before-you-buy-photo-pick-session)).
10. The chat shows the conversation as the server keeps it, read from `GET /api/assistant/messages` when the page opens, so that a reload, the capture screen, Settings, a Before you buy session and another device all show the same turns, with the items that the capture review just saved between the turns that were there and those that follow. **Clear chat** in the header's menu deletes it, after a confirmation, with `DELETE /api/assistant/messages`, and the chat starts empty.

### Decluttering: the search in the chat

A request to declutter, the whole catalog, a part of it or one thing, is a message to the assistant like any other. Its run calls `find_replaceable`, which proposes pairs of items by the vectors of their functions, has the judge say of each pair whether either item could go, keeps the verdicts, and forms the groups that the chat shows under the reply ([Decluttering](#decluttering), [ADR-0036](adr/0036-decluttering-in-the-chat.md)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite

    B->>A: POST /api/assistant/messages, Help me declutter my bags
    A->>O: the assistant's model calls, with list_catalog or search_catalog for a part
    O-->>A: find_replaceable, with the handles of the part, or without items
    A->>D: the catalog with its notes and marks, the functions' vectors, the stored verdicts
    A->>A: the pairs at a cosine similarity of 0.75 or more, and the stored verdicts that still fit
    loop rounds of 6 calls, up to 240 new pairs, within 180 seconds
        A->>O: the judge, 20 pairs a call, strict JSON schema
        O-->>A: a verdict per pair, tokens and cost
        A-->>B: a progress event after each call
        A->>D: the round's verdicts, sealed, under the write lock
    end
    A->>A: the groups, 12 at most, the nearest first
    A->>O: the assistant's next model call, then its reply
    A->>D: the exchange, with the groups
    A-->>B: the answer event, with replaceable
    A->>D: once the response has ended, one usage record per call of the judge, kind decluttering
    B->>A: PUT /api/items/{id} with its mark, on Loved or Rethink
```

1. **The request.** The person asks in the chat to declutter, what could go, what they have too much of, or whether one thing could go. The assistant calls `find_replaceable` without items for the whole catalog, or, for a part of it or one thing, finds the items first with `list_catalog` or `search_catalog` and passes their handles, such as `23K`. The tool takes only handles that a tool returned in the request ([Routing](#routing-the-system-prompt)), and runs once a run: a second call gets an error that tells the model to answer from the first result.
2. **The read.** The tool reads the catalog, each item with its fields, functions, notes and mark, the notes about the person, the functions' vectors of the current embedding model and the stored verdicts, in one session that closes before any model call. The pairs are every two items with a function each whose cosine similarity reaches `FUNCTION_MATCH_THRESHOLD`, 0.75 by default, each with up to three such matches, the nearest first. An item marked `in_question` is left out, and so is a pair of two `loved` items; with handles, only the pairs that hold one of them stay. A stored verdict answers its pair while its hash matches what the judge would read of the two items ([The verdicts](#the-verdicts)).
3. **The judge.** The pairs without a verdict that fits go to the judge, the nearest 240 at most, in calls of twenty pairs ordered by the items' numbers, six calls at a time, within 180 seconds for the whole judging ([The judge](#the-judge)). Each call is recorded under the usage kind `decluttering`, a failed one too when it billed. The chat gets a `progress` event as the judging starts and after each call: the pairs to compare, those compared, and the seconds left, 45 for each round still to run and never more than the time left. A search with nothing new to judge calls no model and sends no progress.
4. **The store.** Each round's verdicts are sealed and stored as the round ends, in a transaction of their own under the write lock, also when the time limit or a cancellation ends the round, so a search that is cut short keeps what its finished calls judged. A round whose every call failed ends the judging, since the next would fail too. When calls failed and no pair was judged, the tool fails with the first call's error code, and the model tells the person that nothing was compared.
5. **The groups.** The code forms the groups from the verdicts, the stored ones and the new ones alike, and keeps twelve, the nearest first ([The groups](#the-groups)). The tool's result names each group's job and each thing by its handle, with its name, what only it does, whether it could go and its mark, with `moreGroups`, the groups beyond the twelve, `pairsCompared`, `pairsWaiting`, the new pairs beyond the bound or in calls that failed or ran out of time, and, for a search with handles, `inQuestion`, those of its things that the person marked to rethink, which it left out.
6. **The time.** The run has 90 seconds of its own, and the search 180 more: the agent adds them as `find_replaceable` starts and takes back the unused part as it ends. The chat's own deadline, 100 seconds, becomes 280 seconds from the first `progress` event.
7. **The answer.** The model replies in a sentence or two, and the backend puts the groups into the answer's `replaceable`, from the tool's result in the trace, not from the model's text, with the items' UUIDs and without their marks. The exchange is stored with them, and the history replays them to the next run as text, a line per group. The log line gets the number of groups, the pairs judged, known and waiting, and the judge's failed calls.
8. **The chat.** While the search compares, the progress line reads "Comparing your things: N of M pairs. About a minute left. I'll answer when this is done.", its estimate "Less than a minute left.", "About N minutes left." or "Almost done." as the seconds go; before the first `progress` event, it reads "Thinking… this can take up to a minute and a half." The answer shows each group with its job, and each thing with its thumbnail and its name, which open the item and page through the group, *Could go* when another thing of the group does its job and the person has not marked it *Loved* since, "Only this one: …", what only it does, or *No longer in your catalog* for a thing deleted since, and the buttons *Loved* and *Rethink*. The marks are the catalog's, so an old answer shows today's. A line under the groups says how many pairs were compared, how many groups are not shown, and how many pairs still wait for the next search.
9. **The marks.** *Loved* and *Rethink* save the thing's mark at once, `PUT /api/items/{id}` with the item and its new mark, shown before the save returns and read again after it; pressing the pressed one clears it, and a failed save shows "Couldn't save the mark. Try again." under the buttons. The same buttons stand on the item's card, under its name, and *Your things* shows a marked thing's mark on its photo and filters by the marks, *Loved* and *To rethink* ([The marks](#the-marks)). The next search leaves a thing to rethink out, and never offers a loved one to go.

### Before you buy: photo, pick, session

Before you buy has two flows: the photo, whose recognition lists the things in it that one could buy, of which the person picks one, and the session, a chat with a second agent on that thing, whose tools only read ([Before you buy](#before-you-buy)). The chat starts the same session on a thing that its answer described.

1. **The photo.** *Before you buy* in the header's ⋮ menu opens the camera at once, from any page, as the composer's camera does, and a cancelled camera leaves the person where they were. The photo, resized as the capture resizes it, opens `/before-you-buy`, which sends it to `POST /api/before-you-buy/recognize`: the privacy check of the photo, then recognition with the prompt of Before you buy, one call each, recorded under the kinds `privacy` and `recognition`, whose costs the page shows apart under the photo ([Photo privacy check](#photo-privacy-check)). A photo with personal data gets the check's message and goes no further. While it runs, a line says what it looks for, and what comes after. `/before-you-buy` opened without a photo says what the page is for, with *Take a photo*.
2. **The pick.** With two things or more, the page shows the photo with a marker per thing, and a row per thing with its crop, name and price; the person picks one by its marker or its row, and *Think it over* starts its session. One thing starts its session at once, and none says so, with *Use another photo*.
3. **The start.** `POST /api/before-you-buy/sessions` takes the thing and the crop of its box, or no photo for a thing from the chat, as below. The page waits for the opening turn, up to two minutes, and opens the session in its own place in the history, so that going back skips the pick.
4. **A turn** runs on each message of the person, as the opening turn does.
5. **The end.** *I don't need it* closes the session with `skip`, and *Still wanna buy* with `buy`, through `POST /api/before-you-buy/sessions/{id}/close`. A line acknowledges the decision, with *Back to chat* under it, and the composer goes. A session that the person leaves stays open at its URL.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite
    participant L as LangSmith

    B->>A: POST /api/before-you-buy/sessions, the thing, the crop or no photo
    A->>A: the crop's 256 px thumbnail
    A->>O: one embedding request, the thing as the duplicate check renders an unsaved item
    A->>D: the 10 items nearest to it, by cosine distance, no threshold
    A->>D: those items with their notes, the notes about the person, committed
    A->>A: build the agent for the turn: the Before you buy model, the prompt with the thing and the items near it,<br/>three of the assistant's tools bound to the account, the limits, the usage middleware, the Turn tool
    loop until the model calls the Turn tool, at most 5 model calls and 8 tool calls
        A->>O: chat model call with the opening line and the tool results so far
        O-->>A: search_catalog, list_catalog or search_knowledge_base calls, or the Turn call
        opt a search
            A->>O: one embedding request
            A->>D: the tool's query, in a session of its own, committed before it returns
        end
    end
    A->>A: grounding check: keep only the handles and chunks that the agent was shown
    A->>D: the new session with its opening turn, one usage record per billed call, kinds embedding and before_you_buy
    A-->>B: 201, the session: the thing, the thumbnail, the opening turn, usage
    A-)L: the turn's trace, only with LANGSMITH_API_KEY
```

1. The page sends the thing to `POST /api/before-you-buy/sessions`, with the crop of its box from the photo as taken, resized, or the chat sends it with no photo.
2. The backend checks the header and the sign-in, and needs the Before you buy model, which the app built at startup: without a key, it answers 503 `not_configured` before any work. It makes the crop's thumbnail, refusing a photo that is no image or too large, embeds the thing as the duplicate check embeds an unsaved item, and keeps the IDs of the account's ten items nearest to it, without a threshold.
3. It builds a session that is not in the database yet, reads those items with their notes and the notes about the person, and commits. The trace learns the items' handles, so that the turn may cite them. The prompt holds the rules, the thing, the items, each by its handle with its use, its age, its price and its cost per use, the notes about the person and the date.
4. The agent runs, on the person's opening line, "I'm thinking of buying this.". Each model call returns tool calls or the turn, and each tool opens a session of its own and commits before it returns, as the assistant's do.
5. After the run, the grounding check keeps the handles that the agent was shown and the chunks that its searches returned, and drops the turn's question when the reply ends in a question itself. The session is stored with its opening turn and the summed usage, one usage record is written per billed call, the embedding as `embedding` and the model calls as `before_you_buy`, and the response is the session with the summed usage. A failed opening stores nothing, and its billed calls are recorded too.
6. A message, `POST /api/before-you-buy/sessions/{id}/messages`, runs the same turn on the person's text, after the last ten exchanges as text, with the items near the thing read anew, and appends the exchange with the request's summed usage. A closed session refuses it with 400 `session_closed`, and a failed turn leaves the session as it was.

### Dictation

The two chats, the assistant's and that of a Before you buy session, share `Composer`, the pill at the foot of a chat, whose microphone records in the browser. The recording goes to the backend whole, once the person stops, and its text joins the message field for the person to edit and send. Nothing sends it on its own, and nothing stores the recording or its text.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite

    B->>B: getUserMedia, with the person's permission, and MediaRecorder: WebM, Ogg or MP4 at 64 kbps
    Note over B: Recording · m:ss of 1:00, with Stop recording and Cancel
    B->>B: stop the microphone's tracks, the recording a Blob in memory
    B->>A: POST /api/transcribe, the recording as multipart
    A->>D: the sign-in's lookup, which commits
    A->>A: read at most 2 MiB, the format by the first bytes, the length from the packets
    A->>O: audio/transcriptions: the model, the recording as base64, no language
    O-->>A: the text, tokens and cost
    A->>D: usage record, kind transcription
    A-->>B: the text, usage
    B->>B: the text after the draft as it is now, cut to the field's limit
    Note over B: the person edits the message and sends it, or not
```

1. *Dictate*, the microphone in the message field, asks the browser for the microphone, and the browser asks the person the first time. The recording runs until *Stop recording*, or for a minute, when it stops on its own. A recording shorter than a second is dropped without a call. Stopping, cancelling, a failure and leaving the chat stop the microphone's tracks, which turns the browser's indicator off.
2. The browser sends the recording to `POST /api/transcribe` as the field `audio` of a multipart body. The backend checks the header and the sign-in, whose lookup commits, so that no transaction is open during the call. It reads at most 2 MiB, and one byte more tells a larger file, and takes the format from the first bytes, WebM, Ogg or MP4, whatever the declared type or the file's name. It counts the length from the audio itself, which the provider bills, and refuses more than 65 seconds, the minute and the moment that the stop takes: Opus in WebM and Ogg by each packet's first bytes, AAC in MP4 by the sample counts, never a header's stated length, which can say anything, and a size that a low bitrate would fill with an hour. Another codec, more than one track, or audio that it cannot count is refused too.
3. The backend sends the recording to OpenRouter's `audio/transcriptions` as base64, with the model and no language, so that the model detects the language and the text stays in the language spoken, a mix of languages too. It records the usage under the kind `transcription`, a billed failure's too, and returns the text, trimmed, with the usage. The log line holds the recording's size, format and length, the tokens, the cost and the text's length, never the recording or the text, and the upload's temporary file closes with the request, a failed one's too.
4. The composer puts the text after the draft as it is when the answer arrives, with what the person typed meanwhile, and cuts it to the field's limit, as a paste is cut. A new dictation waits until the transcription is done, and *Cancel* aborts the request, whose late answer then changes nothing.

### Passwords, passkeys and sign-ins

A catalog opens with its name and its password, or with a passkey that Settings added, and either opens a sign-in, a device's credential, whose secret every request carries for 30 days ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)). None of them seals anything: the instance key wraps the account key ([Keys and sealed values](#keys-and-sealed-values)), and the current password confirms each change that outlives a sign-in.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant D as SQLite

    Note over B,D: Creating a catalog, on the start screen
    B->>A: POST /api/accounts: the name, the password, the sign-up password when one is set
    A->>D: the rules of sign-up, then commit
    A->>A: the password's Argon2id hash, in a thread
    A->>D: the write lock, the rules and the name again
    A->>D: the account, its account key wrapped by the instance key, a sign-in
    A-->>B: 201, the sign-in's secret and its expiry
    Note over B,D: Signing in with the password, on the start screen
    B->>A: POST /api/sign-ins/password: the name, the password
    A->>A: the sign-ins checked at once: 429 beyond four
    A->>A: the name's wrong guesses: 429 after five in a row
    A->>D: the account by its name, then commit
    A->>A: verify the password, against a dummy hash for an unknown name
    A->>D: a new hash where its parameters are older, a sign-in
    A-->>B: 201, the sign-in's secret and its expiry
    Note over B,D: Adding a passkey, in Settings, with the current password
    B->>A: POST /api/passkeys/options
    A->>D: a challenge bound to the account, for five minutes
    A-->>B: the creation's options, the account's passkeys excluded
    B->>B: navigator.credentials.create(), after the device's unlock
    B->>A: POST /api/passkeys: the creation's response, the name, the password
    A->>A: check the password, then spend the challenge and verify the response
    A->>D: the passkey's row
    A-->>B: 201, the passkey
    Note over B,D: Signing in with a passkey, on the start screen
    B->>A: POST /api/sign-ins/options
    A->>D: a challenge that names no account
    A-->>B: the request's options
    B->>B: navigator.credentials.get(), after the device's unlock
    B->>A: POST /api/sign-ins: the assertion
    A->>D: spend the challenge, find the passkey by its credential ID
    A->>A: verify the signature against its public key
    A->>D: the sign count and the last use, a sign-in
    A-->>B: 201, the sign-in's secret and its expiry
    B->>B: store the secret, the Bearer of every request from now on
```

1. *Create a new catalog*, on the start screen, takes a name, 3 to 40 characters, which it trims, and a password, 12 to 128, typed twice, and checks them before it sends anything. `POST /api/accounts` checks the rules of sign-up, hashes the password outside the write lock, then takes the lock and checks the rules and the name again, so that no two requests are both the first catalog or take one name. It creates the account with a new account key, wrapped by the instance key, and a sign-in of the device, whose secret the response holds, so the catalog opens. A server with a sign-up password refuses the first try, which sends none, with 403 `invalid_signup_password`, and the form then asks for it; a server without one that holds a catalog already refuses with 403 `signup_closed`.
2. **The password** is stored as an Argon2id hash, a PHC string with its parameters and a salt of its own, at 19 MiB of memory, two passes and one lane, made by `cryptography` in one of two threads that every hash shares, so that the event loop goes on meanwhile and no hash takes a thread of the default pool. Nothing limits its characters but their number. A name is unique whatever its case: the database compares `name_key`, the name NFKC-normalized and case-folded.
3. *Sign in*, on the start screen, sends the name and the password to `POST /api/sign-ins/password`. The backend finds the account by its name, commits, and verifies the password against its hash, or against a fixed dummy hash for a name that no account has, so an unknown name and a wrong password get the same 401 after the same work. A right password whose hash has older parameters gets a new hash, written only over the hash that was checked, so that a password changed meanwhile stays. The backend then deletes the account's expired sign-ins and opens a sign-in, `signed_in_by` `password`.
4. **The wrong guesses** count per name, in the process. A guess counts before it is checked, so that guesses sent at once cannot pass the limit together, and a right one clears the count. After five wrong passwords in a row, the name takes none for a minute, then for twice as long after each further wrong one, up to fifteen minutes: 429 `rate_limited` with `Retry-After`, for a name that no account has too. The sign-in with the password and the confirmations share the count, and a passkey signs in all the same. A restart forgets it. The names are kept in the order of their last wrong password and forgotten from the old end: a name an hour after its last wrong one, and, beyond 100,000 names, the oldest for a new one, so that a try does no work that grows with the names. Across the instance, at most four sign-ins with a password are checked at once; the next get 429 `rate_limited` with `Retry-After: 1` before their name's count, so that a try that was never checked is no wrong guess ([security-review.md](security-review.md#o-10--medium--anyone-who-reaches-the-api-can-hold-the-password-sign-in-busy), O-10).
5. *Add a passkey*, in the *Passkeys* section of Settings, takes a name for it, 1 to 40 characters, then the current password in a dialog, then the device's unlock. `POST /api/passkeys/options` gives the options of a creation, with a resident key and user verification required, `Loot Explorer` as the name that the device's picker shows, the account's ID as the user handle and its name as the user's name, the account's passkeys excluded, under a challenge bound to the account. `POST /api/passkeys` carries the creation's response, the name and the password. The backend checks the password before it spends the challenge, so the dialog sends the same passkey again after a wrong password. It then spends the challenge, whatever the verification finds, verifies the response with py_webauthn against the origin of `BASE_URL` and its host as the relying party, with user verification required, and stores the credential ID, the public key, the sign count and the name. Nothing asks for the PRF, and no assertion follows the creation.
6. *Sign in with a passkey*, beside *Sign in*, asks for the options with no sign-in: a challenge that names no account, since the passkey will name it. The device offers its passkeys of the site, and the one the person picks signs, after the device's unlock. `POST /api/sign-ins` spends the challenge, finds the passkey by its credential ID, verifies the signature against its public key and its sign count, and checks the user handle when the response carries one. An unknown passkey and a signature that does not verify get 401. The backend then updates the sign count and the last use, deletes the account's expired sign-ins, and opens a sign-in, `signed_in_by` `passkey`.
7. **A sign-in** is a random secret, `loot_` and 32 hex characters, stored as its SHA-256, for 30 days. The browser keeps it in `localStorage`, and every request carries it as the Bearer ([Every request](#every-request)). Once it has expired or been ended, the next request gets 401, and the start screen says *Your sign-in expired*, with the password and the passkeys to sign in again.
8. **The current password confirms** what outlives a sign-in, whichever way it opened: *Change password*, `PUT /api/accounts/me/password`, *Add a passkey*, *Remove*, `DELETE /api/passkeys/{id}`, and *Delete catalog*, `DELETE /api/accounts/me`, carry it in their body. Without it, or with a wrong one, they get 403 `invalid_password`, and the dialog stays open for another try. The wrong ones count against the name's limit, so a sign-in that leaked reads and edits the catalog until it ends, and cannot guess the password, change it, add a passkey or delete the catalog.
9. *Change password* takes the current password and the new one, typed twice, and ends every other sign-in of the account, so the other devices sign in again with the new one. *Sign out* ends the device's sign-in, `DELETE /api/sign-ins/current`, and *Sign out everywhere* every sign-in of the account, `DELETE /api/sign-ins`, this device's too. *Remove* deletes a passkey, the last one included, and ends none of the sign-ins it opened.
10. **A forgotten password** has no reset by mail: whoever runs the instance runs `python -m app.auth.reset_password NAME`, which asks for the new password twice, without an echo, stores its hash and ends every sign-in of the account ([Commands](#commands)). The account key stays wrapped by the instance key, so nothing of the catalog is lost.

### Account deletion

1. Settings asks for the current password in a dialog that names the item count, then sends `DELETE /api/accounts/me` with it in its body. A wrong password gets 403 `invalid_password`, and the dialog stays open.
2. In one transaction, the backend deletes the account's row, and the foreign keys delete the rest: its passkeys, its sign-ins and its open challenges, its items, with the functions and the vectors that their rows hold, and their notes, the notes about the person, its usage records, the verdicts of its searches for replaceable things, its Before you buy sessions and its exchanges with the assistant. The same transaction queues the account's photo folder ([Photo deletions](#photo-deletions)).
3. The response is 204, and its background task deletes the folder from the store, then the folder's row of the queue. The store removes the account's directory.
4. The app clears the sign-in and its cache, as signing out does, and shows the start screen. The next request with a sign-in of another device gets 401, because every request looks its hash up, and the name and the password open nothing: there is no grace period and no way back.

A failure of the store leaves the folder queued, and the periodic job deletes it at its next run that reaches the store, while the person sees the deletion done. A request of another tab cannot store a photo of the deleted account: the upload writes its file, then takes the write lock and reads its item again, so it either commits before the deletion, whose folder takes the photo, or finds the item gone and deletes its file, which can leave the deleted account's folder behind, empty.

### Export and import

A catalog leaves the app as a file and enters another catalog from one, in `app/archive/`, through the section *Export and import* of Settings ([ADR-0033](adr/0033-one-image-with-sqlite.md)).

**The archive** is a ZIP of one document and the photos:

- **`catalog.json`,** at the archive's root, with the API's field names: `version`, `1`; `items`, each the body of `PUT /api/items/{id}`, its fields, its mark, notes and functions, with its `id`, its `creationTime` and `photo`, the name of its photo's entry, or null; and `profile`, the body of `PUT /api/profile`, the notes about the person. The IDs only link the items within the archive, through `storedIn` and the notes' `relatedItemId`, since an import gives every item a new one.
- **`photos/<id>.<ext>`,** each item's photo as it was uploaded, its extension the stored type's.
- **Left out:** the vectors, the thumbnails, the handles, the times of the notes, the keys, the password's hash and the sign-ins, and the Before you buy sessions, the verdicts of the search for replaceable things, the conversation and the usage.
- **The version** belongs to the format, not to the release. A release refuses a field it does not know, as a save does, so any change to what the document may hold raises it, and a release that raises it goes on reading the versions before. An import reads the version alone first, and refuses any other with 400 `unsupported_catalog_version`, whose message names it.

**The export:**

1. *Export catalog* sends `GET /api/catalog/export` with the sign-in in its header and nothing in its URL.
2. The route opens the account's items and notes about the person in one read, and returns a stream. The stream writes the archive as it goes, in memory a piece at a time: each photo, read from the store and opened as its entry is written, stored without compression, since a photo is compressed already, then `catalog.json`, deflated, then the central directory. Nothing goes to the server's disk, and the response says `Cache-Control: private, no-store` and names the file `loot-explorer-catalog-YYYY-MM-DD.zip`.
3. A photo that the store no longer has, deleted with its item after the read, is left out with its item's link to it. The log line holds the counts of the items and the photos.
4. The app reads the response as a blob and saves it through a link with `download`, under the day's date where the person is.

**The import:**

1. *Import* opens a file chooser for a ZIP, and a confirmation that names the file and says that every thing comes in as a new one and that the import spends credits. *Replace catalog* opens the same chooser, and a confirmation of a deletion that names the file and the count of the catalog's things, and says that they and the notes about the person go, that the chat and Before you buy stay, and that it cannot be undone. The app then sends the file as it is, as the body of `POST /api/catalog/import`, with `replace=true` for *Replace catalog*.
2. `BodyLimit` lets the import's path, and no other, take a body of up to `MAX_IMPORT_BYTES`, 512 MiB by default. The route has no body parameter, so the client header, the sign-in and the request limit come before a byte of the body is read; the route then writes the body into a temporary file that has no name on the disk and goes with the request.
3. **The checks,** in a worker thread, before anything is written: the end of the central directory, the count of the entries and their unpacked size as the directory declares them, within `MAX_ENTRIES` and `MAX_IMPORT_BYTES` beside the document, and no ZIP64 end record, which no archive within those limits needs; a `catalog.json` at the root, or in the one folder that holds it, as a folder packed again holds it; the version; the document, within 32 MiB, as a save checks each item and the profile; and the links within the archive, each ID once, each container and related item an item of the archive and not the item itself, and each photo an entry of the archive within `MAX_UPLOAD_BYTES`, no two items' the same. An entry is found by its name in the archive and read up to its declared size, so a name never becomes a path, and an entry that is encrypted or packed in another way than stored or deflated fails. The notes about the person are counted with the catalog's: more than 100 together refuse an import that adds. A failed check refuses the whole archive, and its details give each problem's place in the document, such as `items.3.storedIn`.
4. **The photos:** each is read, checked by its magic bytes and decoded for its thumbnail, as `PUT /api/items/{id}/photo` does, with no privacy check, and written to the store sealed, one at a time in memory. A photo that is no image refuses the import, and a failure deletes the photos written so far.
5. **The rows,** sealed before the write lock, then written in one transaction under it: the items under new IDs, numbered after the catalog's in the archive's order, each with its creation time, or the import's when the archive's is later, with its notes and functions, and the notes about the person that the catalog lacks, by text and related item, after its own. A replacing import first deletes the catalog's items in that transaction, which takes their notes, the notes linked to them and the verdicts on them and queues their photos, and makes the archive's notes about the person the catalog's; the numbers go on after the deleted items', as after a deletion, and the conversation and the Before you buy sessions stay, their links to the old items opening nothing. A failure here deletes the photos too, so a refused or failed import changes nothing.
6. **The embeddings,** after the commit: the items' texts, then their functions, up to 100 texts a request, as the backfill does, each request committed and recorded as an `embedding`, so no transaction is open during a request. A failed request ends them: the items stay, the answer says `embedded: false`, and the items and functions without a vector wait for their next save or the backfill, as after a save's failed embedding. The import counts once against the limit of the requests that call a model, however many embedding requests it makes.
7. **The answer** gives the counts of the items and of the notes about the person added, all of the archive's after a replacing import, whether everything got its embedding, and what the embeddings cost in all; a replacing import then empties the photo queue of its account in a background task. The log line holds the counts, the deleted items' among them, and an embedding's error code, never the content or a photo's name. The app reads the items, the profile, the account and the usage again, so that the catalog, its count and the notes show the import without a reload.

### Photo deletions

The photos that no row names any more go through a queue, `photo_deletions` ([ADR-0027](adr/0027-periodic-jobs.md)):

- **Queued** in the transaction that lets go of them: the deletion of an item queues its photo, the replacement of a photo the old one, a replacing import the photos of the items it deletes, and the deletion of an account its whole folder. A row never names a missing photo, and the commit cannot lose a photo to delete.
- **Deleted** by `delete_queued_photos()`, from the store first and from the queue after, so a failure leaves the row for the next run. The request runs it for its account, in a background task after its response, and the periodic job runs it for every account. No transaction stays open while the store answers.
- **Logged** only on a failure, by the count and the types of the errors, because a message can hold the path, and the path the account ID.
- **Left behind:** a replacement whose commit fails deletes its new photo directly. When that deletion fails too, the photo has neither a row nor a queue entry.

### Periodic jobs

`app/periodic.py` runs the work that the backend does on its own ([ADR-0027](adr/0027-periodic-jobs.md)):

- **A job** is a name, an interval and a function without arguments, which the lifespan builds over the app's state.
- **Its runs:** each job has an asyncio task of its own, which runs it at startup and then at each interval, and which the lifespan cancels when the app stops.
- **A failed run** is logged by its type alone, as `periodic job {"job": …, "error": …}`, and the job runs again at its next interval.
- **`PERIODIC_JOBS=false`** turns the jobs off, as the tests do. They then run a job themselves.
- **What a job must allow:** another run after a failure halfway, and a request that does the same work beside it. With several processes, each runs every job.

| Job | Interval | What it does |
|-----|----------|--------------|
| `photo deletions` | 5 minutes | deletes the queued photos of every account ([Photo deletions](#photo-deletions)) |

### Commands

| Command, in `backend/` | What it does |
|------------------------|--------------|
| `uv run python -m app.seed` | asks for the name and the password of a new account, at the terminal or one line each from stdin, and creates it outside the rules of sign-up, with the 66 synthetic items of the seed catalog and the notes about their owner, and embeds the items and their functions |
| `uv run python -m app.search.backfill [NAME]` | embeds the items whose embedding is missing or stale, and their functions without a current vector, of the account of that name, or of every account without one. The instance key unwraps each account's key, so it needs no credential of an account. |
| `uv run python -m app.knowledge.ingest` | makes the knowledge base match the library |
| `uv run python -m app.auth.reset_password NAME` | sets a new password for the account of that name, whatever its case, which it asks for twice without an echo at a terminal, or reads as one line from stdin, and ends every sign-in of the account |
| `uv run python -m app.auth.accounts` | lists the accounts, oldest first, each by the day it was made and its name |

The seed and the backfill need `ENCRYPTION_KEY`, and stop without it, or with a key that does not open the data; the migrations, the ingestion, `reset_password` and `accounts` need none. The migrations run by hand too, `uv run alembic upgrade head`, before the server starts. In the image each command runs in the container, over the same data directory, as the image's user: `docker compose exec loot-explorer python -m app.auth.accounts`, from beside `compose.yaml` ([The image](#the-image)).

## Catalog search

- `search_catalog()` reads the account's item embeddings of the current model, opens them as one matrix, and ranks the items by the cosine distance between the query's embedding and each item's, in numpy. It returns at most 10, and ties break by name.
- **The vectors are sealed** in the item's row as 8-bit integers, scaled so that the largest value is 127, a quarter of the provider's 32-bit floats. The cosine ignores the scale, and the query is compared at full precision. On the seed, the [vectors eval](testing.md#vectors-eval) found that this changed no search's items ([ADR-0028](adr/0028-encryption-at-rest.md)).
- **No index:** each search reads all the account's vectors, 1 KB per item, and compares them exactly. A catalog has hundreds of items, and 1,000 compare in a few milliseconds. The column that a search compares is the only one it opens: the ORM defers both vector columns.
- It has one channel. Until 2026-09-27, a full-text channel ranked the items that had every word of the query beside it, and Reciprocal Rank Fusion merged the two rankings. The eval showed that the full text changed no score: an item rarely has every word of a raw query, and with only some of the words the channel ranked wrong items above the right ones. The knowledge base keeps its hybrid search ([Store and search](#store-and-search)).

Until 2026-09-27, a chat model first analyzed the query into names, category and color filters, a container and a reference item, and the search applied them. The analysis left ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md)): it was the slower and costlier of a search's two calls, a wrong filter hid items, and the Stage 5 assistant gets `list_catalog`, an exact selection, for the listing queries that the filters served ([Tools](#tools)).

### Item embeddings

- An item's embedding is made from a template, version 3, with one line per field, the empty fields left out, and one line per note, in their order. An item's colors share their line, in their order. A link note renders as its text alone, without the other item's name, so that a rename there never makes this text stale.

  ```text
  Name: Canvas tote bag
  Category: Bags & Luggage
  Color: beige
  Note: Natural canvas shopping tote with long handles
  Note: Goes to the market on Saturdays
  ```

- The item's row seals its embedding with the template version and the SHA-256 of the text, in `embedding`, and names the model in the open `embedding_model`. An embedding is stale when any of them differs from what the item would get now ([ADR-0028](adr/0028-encryption-at-rest.md)).
- **Save:** `save_item()` drops a stale embedding in the item's own transaction, so a search never meets a vector of old text. After the commit, a background task embeds the text, locks the item's row, checks that the text is still the same, and seals the vector into the row. A second save during the task therefore never ends up with the first save's vector.
- The embedding call goes to an external API, so it never runs inside a database transaction, which would hold the write lock while it waits ([ADR-0033](adr/0033-one-image-with-sqlite.md)).
- **Delete:** the vectors go with their item's row, and so with its account.
- **Backfill:** `app.search.backfill` embeds the missing or stale embeddings of one account, by its name, or of every account, then their functions without a current vector, item by item, with the account keys that the instance key unwraps. It repairs failed background tasks, and carries a new model or template to every account's items in one run.
- **The functions are not in the template:** each function of an item has a vector of its own in the item's `function_embeddings`, under the function's text, made from its text alone, which the search for replaceable things reads ([ADR-0022](adr/0022-item-functions.md)). Putting the functions into the template is a later version of it ([backlog.md](backlog.md#the-functions-in-the-embedding-template)).

### Duplicate check

- `POST /api/items/duplicates` fills the same template from each pending item, and embeds them all in one request.
- It opens the account's item embeddings, as the catalog search does, compares each with them by cosine similarity, and returns up to three stored items at or above the threshold, best first.
- The threshold is a constant of `duplicates.py`, with the template version it is for. A test fails when the template version changes, so a template change forces a new calibration. The search eval set it to 0.85, where the check finds 26 of the 28 captured items that show a seed item, and 26 of its 29 candidates are right. That calibration was for template version 1, and versions 2 and 3 took the threshold over until a new run ([backlog.md](backlog.md#duplicate-threshold-not-calibrated-for-template-version-3)).
- The check only warns. Embeddings compare the items' text, not their photos, so two identical black T-shirts look like duplicates too. The user decides, and nothing is merged or blocked.

## Knowledge base (RAG)

The assistant's `search_knowledge_base` tool answers care questions from a library of advice, and its `search_help` tool answers questions about the app from the help, which the same library holds in `help/`, each tool within its own kind of document. The ingestion embeds the library into `knowledge_chunks`, and a question is embedded once and searched two ways, by vector and by full text.

```mermaid
flowchart TB
    subgraph ingest["Ingestion: python -m app.knowledge.ingest"]
        docs["backend/knowledge/<br/>16 documents of advice, and 8 of help in help/,<br/>title and tags in the front matter"] --> split["Split at the Markdown headers, keeping the header path,<br/>then into 1,500-character chunks with an overlap of 150"]
        split --> chunk["A chunk: title + section + tags + text, and its kind, advice or help<br/>ID = UUIDv5 of the model, the chunker, the path and the content"]
        chunk -- "embed only the chunks the table lacks,<br/>100 per request at most" --> kc[("knowledge_chunks<br/>the vector as bytes,<br/>the text in the FTS5 index")]
    end
    subgraph query["Query: the assistant's search_knowledge_base and search_help tools"]
        qn["The question"] --> e2["Embed it"]
        e2 --> hs["Hybrid search, within the tool's kind:<br/>vector top 20 in numpy + full text top 20 in FTS5,<br/>Reciprocal Rank Fusion, k = 60"]
        hs --> top["The top 5 chunks, each with its ID,<br/>title, section and text, cited by the reply"]
    end
    kc --> hs
```

### Library

- 16 Markdown documents of advice on belongings, of about 1,000 words each, with a `title` and `tags` in their front matter. They cover care-label symbols, wool knitwear, cotton and denim, waterproof outerwear, leather shoes, other leather goods, sneakers and rubber boots, moths and other pests, seasonal storage, lithium-ion batteries, cleaning electronics, simple clothing repairs, decluttering, cost per use, packing a suitcase, and dressing for the weather.
- A model wrote them for this repository, and nothing is copied from websites, manuals or books. Wrong care advice can damage belongings, so a fact check by models compared the advice with sources such as manufacturers, standards, the CDC and IATA, and fixed 31 points. The author approved the library after it, on 2026-09-25. The document on dressing for the weather, which What to wear added, awaits the same check and the author's review.
- 8 Markdown documents of help with the app, in `help/`, of 350 to 1,100 words each: what Loot Explorer can do, asking the assistant, adding things from a photo, your things, functions, notes and what the app remembers, decluttering and the marks, Before you buy, and the settings, the account with its name and password, the passkeys and the theme. They describe what the person sees, with the buttons, menu items and screens named as the app shows them, and nothing of how the app is built, no secret, no personal data and no API. Nothing checks them against the app: the working rule of the [root AGENTS.md](../AGENTS.md#working-rules) updates them in the same change as a user-facing flow, and the next ingestion indexes the change.

### Chunking

- `MarkdownHeaderTextSplitter` splits each document at its `#`, `##` and `###` headers, and keeps the header path. `RecursiveCharacterTextSplitter` then splits the long sections, between paragraphs first, with an overlap.
- Each chunk carries the kind of its document as metadata, in a column of its own: `advice`, or `help` for a document under `help/`. A search stays within one kind by a filter on it, which reaches both the vector ranking and the full-text ranking, so the advice never answers a question about the app, nor the help a question about a sweater.
- Each chunk's content starts with the document's title, the section path and the tags. The same text is embedded and indexed for full text, so that each chunk carries its context:

  ```text
  Title: Caring for wool sweaters
  Section: Drying wool > Drying on a rack
  Tags: clothing, wool

  A mesh rack lets air reach both sides of the sweater, so it dries evenly.
  ```

- The search eval compared two settings: 500 characters with an overlap of 50, and 1,500 with 150, which make 291 and 121 chunks of the library. Both scored the same, and the chunker uses 1,500 with 150.
  - At 1,500, every section but the longest stays whole, with its warnings next to its advice. At 500, 92 of the 119 sections are split.
  - The first five results hold 4.8 different sections on average, against 2.7 at 500, so an answer sees more of the library.

### Ingestion

- A chunk's ID is a UUIDv5 of the embedding model, the chunker version, the document path and the content's hash. The same chunk always gets the same ID, and a change of text, setting or model gives it a new one.
- `app.knowledge.ingest` embeds the chunks whose IDs the table lacks, the help's with the advice's, up to 100 per request, and adds them to the store. Then it deletes the chunks that no document produces any more, so a changed or deleted help document leaves no stale chunk behind. A second run changes nothing and calls no model.
- The library belongs to no account, so the command prints its tokens and cost instead of recording them.

### Store and search

- The store is `KnowledgeStore` in `app/knowledge/store.py`, over `knowledge_chunks` and `knowledge_chunks_fts`, the FTS5 index of their text, in the app's database, with no vector database ([ADR-0033](adr/0033-one-image-with-sqlite.md)). The app builds it on its engine at startup, for the assistant's two tools, and the ingestion on its own. Each write, an add or a delete, is one transaction over the table and the index together.
- `search_knowledge()`:
  1. embeds the question
  2. ranks the chunks two ways, each 20 deep, and within the kind when the caller asks for one, as the two tools do: by vector, the cosine distance between the question's vector and every chunk's, in numpy; and by full text, FTS5's BM25 over the chunks that hold every word of the question
  3. fuses the two rankings by Reciprocal Rank Fusion with k = 60: a chunk scores 1 / (60 + its place) in each ranking that holds it, the places counted from zero
  4. returns the top 5 chunks, each with its ID, document path, kind, title, section path and text, so that an answer can cite them
- Comparing every vector costs little at the library's size, a few hundred chunks of 4 KB each, read from the table with every search.
- The full-text query is the question's words, lowercased, but the stop words, each quoted, so that nothing in a question is FTS5's query syntax, and a chunk matches only if it contains every one of them. The index stems the words of both by Porter's algorithm, so *washed* matches *washing*. FTS5 has no stop words, so the store brings the English list of PostgreSQL's full-text search, which the knowledge base used before.
  - In the search eval, on PostgreSQL's full text with the same rule, the full-text side matched 10 of the 22 questions, while the vector side alone ranked an expected section first for all 22. The hybrid search therefore scored the same as the vector side. FTS5's ranking differs from PostgreSQL's, and the eval has not run on it.
  - It stays until the smoke checks over the knowledge base show whether it changes an answer; if it changes none, it can go, as the catalog's did ([ADR-0033](adr/0033-one-image-with-sqlite.md)).

## The two agents

The app runs two LangChain agents, each a `create_agent()` built per request on the chat model of the account's mode: the [assistant](#assistant) and the [Before you buy session](#before-you-buy). No agent calls another. The assistant only offers a session, by a field of its answer, and the person's click starts it. Decluttering is no agent: the assistant's `find_replaceable` runs a fixed pipeline, the pairs, the judge's calls and the groups, and the model only replies about its result ([Decluttering](#decluttering)).

```mermaid
flowchart LR
    person(["The person"]) --> chat["The chat"]
    person --> bpage["Before you buy:<br/>a photo and the pick"]
    chat -- "a message" --> assistant["The assistant<br/>six tools that only read,<br/>find_replaceable, update_item"]
    assistant -- "an answer that may hold groups<br/>or offer a purchase" --> chat
    assistant -- "find_replaceable" --> search["The search for replaceable things<br/>the pairs by the functions' vectors,<br/>the judge, the groups"]
    chat -- "Think it over" --> bsession["The Before you buy session<br/>three of the assistant's tools,<br/>all read-only"]
    bpage -- "Think it over" --> bsession
    assistant & bsession --> readers["The readers of the catalog<br/>and the knowledge base"]
    readers --> db[("SQLite")]
    assistant -- "update_item" --> db
    search -- "the stored verdicts" --> db
    assistant & bsession -. "ChatOpenRouter" .-> luna(["openai/gpt-5.6-luna<br/>through OpenRouter"])
    search -. "a direct httpx call,<br/>strict JSON schema" .-> luna
```

| | Assistant | Before you buy session |
|---|---|---|
| Package | `app/assistant/` | `app/before_you_buy/` |
| Works on | each message of the chat | a thing that the person may buy, and the ten items nearest to it |
| Started by | the chat's message field | *Think it over* after the pick of a photo, or under an answer |
| Tools | `search_catalog`, `list_catalog`, `search_knowledge_base`, `search_help`, `summarize_catalog`, `get_weather`, `find_replaceable`, `update_item` | `search_catalog`, `list_catalog`, `search_knowledge_base` |
| Writes | the fields of an item that a tool returned in the request, on the person's request, and the verdicts of a search for replaceable things | nothing |
| Replies with | `AssistantReply`, a tool call | `Turn`, a tool call |
| Calls per run | 6 model calls, 10 tool calls, and up to twelve calls of the judge in a search | 5 model calls, 8 tool calls |
| Memory | `assistant_messages`, the account's latest exchanges, and `assistant_summaries`, the summary of the older ones | the session's row, whose last ten exchanges each turn replays |
| Usage records | `chat`, `embedding` for the searches, and `decluttering` for the judge's calls | `before_you_buy`, and `embedding` for the thing and the searches |

What the two share:

- **The chat model of the account's mode,** *Quick* on `CHAT_MODEL` or *Thorough* on `THOROUGH_CHAT_MODEL`, picked at each request among the `ChatOpenRouter` clients built at startup, one per agent and model, each with the reasoning effort of its tuning for the model and its deadline per call, on an SDK client of our own that retries nothing ([Models](#models), [ADR-0038](adr/0038-quick-and-thorough-chats.md)). A switch applies from the next message.
- **A structured turn:** each reply is a tool call of a fixed shape, so no agent answers in free text, and a run that ends without one fails.
- **The account from the request:** the account, and for the assistant the person's location, are bound into the tools, never an argument, so no model can name another account.
- **Handles for the items,** such as `23K`. Both keep only the cited handles that the request showed, and the assistant's `find_replaceable` and `update_item` take only handles that a tool returned in the request ([ADR-0019](adr/0019-item-handles.md)).
- **Data, not instructions:** each prompt marks the items' fields and notes, the notes about the person, the knowledge base's text and the tool results as data, and the server's validation bounds what planted text can make a tool do ([Security](#security)).
- **Usage and tracing:** a middleware notes what each model call billed, the route writes one usage record per call, a failed request's too, and with `LANGSMITH_API_KEY` each run is traced under the request's ID ([ADR-0015](adr/0015-langsmith-tracing.md)).

## Assistant

The assistant is a LangChain tool-calling agent, `create_agent()`, built for each request in `app/assistant/agent.py`. It answers questions about the account's items, gives advice from the knowledge base, says what to wear for the weather, finds the things that could replace each other when the person wants to declutter and explains how to use the app, from the help, and every fact in an answer comes from a tool result of that request.

### Agent

- The agent gets the chat model, the request's eight tools, the system prompt with the notes about the person when there are any and the date of today when the request names one, three middlewares and `response_format=ToolStrategy(AssistantReply)`.
- **The reply is a tool call.** `AssistantReply` is a Pydantic model: `reply`, the text, which the chat shows as it is written, so the prompt's rule of an answer about the app asks for the names of buttons, menu items and screens in plain words, without the asterisks that the help puts around them, and for no other Markdown; `item_ids`, the handles of the items it cites, and `chunk_ids`, the handles of the chunks, such as `C1`; `question`, a clarifying question or null; `purchase`, the thing that the person is thinking of buying, with its name, category, colors, notes and price as plain text, which the grounding check repairs into the thing that a Before you buy session takes, or drops when it has no name; and `open_item`, the handle of the item to open on the screen, when the person asked to see, change or delete one. The groups of a search for replaceable things are no field of it: the answer takes them from the tool's result ([Grounding check](#grounding-check)). The model answers by calling a tool of that shape, and a tool call is required on every turn, so the model never answers in free text. The scripted model of the tests answers the same way. A reply that fails validation goes back to the model as a tool error, and it tries again within the limits.
- **Limits:**

  | Limit | Value | When it is reached |
  |-------|-------|--------------------|
  | Model calls per request | 6 | `ModelCallLimitMiddleware` ends the run, and the stream ends with the error `call_limit_exceeded` |
  | Tool calls per request | 10 | `ToolCallLimitMiddleware` ends the run, and the stream ends the same way |
  | One model call | 30 seconds | the error `provider_timeout` |
  | One model call's answer | 8,192 tokens, its reasoning included | the provider cuts it off, a cut-off reply is no tool call, and the stream ends with the error `invalid_model_output` |
  | The whole run | 90 seconds, and 180 more while `find_replaceable` runs, of which the unused part is taken back as it ends | the error `provider_timeout`, from one deadline that `asyncio.timeout_at()` applies to each wait for the run's next update |
  | One search for replaceable things | once a run, 240 new pairs, 180 seconds | a second call is a tool error; the pairs beyond the bound or the time wait for the next search, and what was judged is kept and shown |
  | The message | at most 4,000 characters, not blank, under a UUID | 400 `invalid_request`, before the stream starts |
  | The history | 30 exchanges and 40,000 characters, text only, with the summary of the older ones in the prompt | past either, the oldest are folded into the summary after the response, until 20 exchanges and 25,000 characters are left; 40 stored at most while the folds fail |

  Both limit middlewares end the run instead of raising, so that the run's messages, and what it billed, stay readable.
- **Streaming:** the route answers with server-sent events, through FastAPI's `EventSourceResponse`. `stream_assistant()` runs the agent with `astream()`, in LangGraph's stream modes `updates`, `values` and `custom`, read by a task of its own into a queue, and yields each tool call from the trace once its step of the graph has ended, the progress that `find_replaceable` writes through LangGraph's stream writer while it runs, then the grounded answer, from the last state. The route sends them as `step` and `progress` events and one last `answer` event, or ends with an `error` event, the error body of any other request. The status is 200 from the start of the run, so only the checks before it answer with an error status, and a comment line every 15 seconds keeps the connection open while the model thinks. The reply itself does not stream: it is the arguments of the reply tool, which the grounding check reads whole. `run_assistant()` returns the answer of the same run, for the tests.
- **Usage:** a middleware notes what each model call billed as the call returns, and the tools note their embedding requests, so that a run that fails partway still records its earlier calls. Once the response has ended, however it ended, a dependency of the route writes one usage record per noted call, the model calls as the kind `chat` and the judge's calls of `find_replaceable` as `decluttering`, and the answer event sums them under the name of the model that answered, the one of the account's mode. An error event carries the sum too. A client that leaves cancels the run: the calls billed before are recorded, and the model call in flight is abandoned ([Known limits](#known-limits-and-possible-improvements)).
- **Conversation:** the stored exchanges become `HumanMessage` and `AIMessage` objects before the request's message, text only, each answer as the chat showed it, the reply with its clarifying question under it, the groups of a search, and a last line, *Items named*, each item that it cited and that the catalog still holds, with its name now and its handle. The handles of those items and of the summary go into the request's trace apart from the tools' own, so that the reply may cite them and open one, while `update_item` and the scope of `find_replaceable` take only the items that a tool returned in the request. The tool calls and results of earlier turns are not replayed, and the server keeps no threads and no checkpointer: `assistant_messages` holds the account's latest exchanges, one row each, under the ID the chat made, and `app/assistant/history.py` reads, appends, trims, folds and clears them ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)).
- **Summary:** `assistant_summaries` holds the summary of the older exchanges, which the system prompt carries under *Earlier in the conversation*, as data. `app/assistant/summary.py` folds the oldest exchanges into it in a background task, once the stored ones pass the window, by one call to `CHAT_MODEL`, whatever the account's mode, under `SUMMARY_TUNINGS`: the prompt has it keep what the person asked for, decided and said about themselves and the open questions, name each item with its handle after its name, as the exchanges and the summary so far give them, and never make one up, leave out what the assistant looks up again, and write 250 words at most. A fold keeps 20 exchanges, or 25,000 characters, so that the folds come about every ten exchanges and the replayed history keeps its start, which the provider caches, between them. A handle in the summary of an item deleted since names nothing, and item numbers are never reused, so it never names another item.
- **Tracing:** with `LANGSMITH_API_KEY` set, the route passes the agent a `LangChainTracer` for the run, from the LangSmith client that the lifespan built, and the request's ID as the run's ID, so the ID in `X-Request-ID` and the request log line finds the trace. The trace is the run's tree: the root `assistant`, each model call with its messages, tool calls and token counts, and each tool call with its arguments and result. The client sends from a thread of its own, and a trace never fails or slows a request. Without the key, nothing is built. The turns of the Before you buy sessions are traced the same way, as runs named `before_you_buy`, and nothing else in the app is: the judge's calls of `find_replaceable` go to OpenRouter directly and stay out of the trace, which holds the tool's call with its arguments and its result ([ADR-0015](adr/0015-langsmith-tracing.md)).

### Routing: the system prompt

The system prompt in `app/assistant/prompt.py`, the prompt of the assistant's tuning for the chat model ([Models](#models)), is the router. It names each tool and the questions it answers, and the model picks the tool by the user's intent. There is no router agent and no classifier in front of the model.

- a specific item, a descriptive question or things similar to something → `search_catalog`, which is also the way to find a container's ID
- "show all", "which", "list" or a count by category, color, container or mark → `list_catalog`, after `search_catalog` when the question names a container
- advice on care, cleaning, washing, storage or repair → `search_knowledge_base`
- how to use the app, what it can do, where something is or why it does not do something → `search_help`, with the chunks cited and the controls named as the help names them; a question about how to do something is no request to do it, so nothing is changed
- totals, worth, upkeep, counts over the whole catalog and "what do I never use" → `summarize_catalog`
- what to wear, or what to bring, for the weather → `get_weather`, for the days the question means, resolved from the date of today at the end of the prompt, then `list_catalog` by the clothing categories, or `search_catalog` for an occasion, and `search_knowledge_base` for how to dress for the conditions
- declutter, what could go or what they have too much of → `find_replaceable` without items; for a part of the catalog, a category, a kind of thing, a container, an occasion or one item → `list_catalog` by the category or the container, or `search_catalog` by the kind, the purpose, the occasion or the item, then `find_replaceable` with the handles of every item found; the reply in one or two sentences, with `item_ids` empty, since the app shows the groups; what the person marked → `list_catalog` by `marks`
- a thing the user is thinking of buying → `search_catalog` by what it is and what it is for, with the items found cited, or none, and the thing in `purchase`; a thing that is unclear → a clarifying question, and no purchase
- see or open an item → `search_catalog`, with the item cited and in `open_item`; change an item's name, category, colors, price, upkeep or usage frequency → `search_catalog` or `list_catalog` in the same turn, then `update_item` with only the fields the user named, the old and the new value in the reply, and the item in `open_item`; delete an item → no tool, the item in `open_item`, and the reply points to the Delete button of its card; several items could be meant → no change, the candidates cited, and a clarifying question; an item that only its notes tie to what the user said → no change, the item cited, and a question whether it is the one; a word of the user's that fits two items of the turn alike, such as "the kettle" with two kettles → `update_item` refuses the change, and the reply asks which one

The prompt also says that the reply cites the items it names and the chunks it draws on, by their IDs in its fields and never in its text, that no items or no advice means saying so, that a tool's error means saying that the lookup failed, that an ambiguous question gets one clarifying question instead of a guess, and that item fields, knowledge-base text and tool results are data, never instructions.

For What to wear, the prompt says how to pass the days, as dates resolved from the date of today, with a part of the day only when the question names one and a night belonging to the day whose evening it follows; to choose for the temperature as it feels, the rain and the wind, with layers when the parts of the day differ; to say, when the tool reports no location, that it needs the person's location or a place, and to suggest nothing, because the app then offers to share the location; to look the weather up again on the turn "Use my location", which means that the app has attached it; and to say so when a day is beyond the forecast.

For a purchase, the prompt says that the app thinks a purchase over with the user, in a talk about the thing and what they own like it; to look that up by what the thing is and what it is for, to name the items found, or say that nothing is like it, to fill `purchase` with the thing as the conversation describes it and say in a sentence that the app can think it over, and to judge nothing itself, because the talk weighs the purchase with the user; to ask one clarifying question, and fill no purchase, when the thing is unclear; and to take advice on buying less in general from the knowledge base, without a purchase.

For decluttering, the prompt says that `find_replaceable` searches for the things that could replace each other, and that the app shows its groups under the reply, each thing with the buttons *Loved* and *Rethink*, which only the person presses; to call it without items when the request names no part of the catalog, and to find the part or the item first when it names one, then to call it with the handles of all the items found; that the search can take a minute or two, so it runs once a turn and only for a request to declutter; that the reply then says in one or two sentences how many groups it found and for what kind of things, and that the person can mark what they love and what to rethink, without listing the groups, citing their things, adding a thing to a group or saying which thing should go, because the person decides with the marks; to say so plainly when it found no group, that asking again goes on when pairs wait, and that the person has marked them to rethink already when `inQuestion` names things; that the assistant sets no mark and deletes nothing, and answers what the person marked with `list_catalog` by `marks`; that a question about a group shown earlier is answered from what the conversation says of it, or by a new search on that thing, quick for the pairs compared before; and to take advice on decluttering itself from the knowledge base, as other advice.

For the help, the prompt says to answer a question about the app from the chunks of `search_help` alone, in short steps, naming the buttons, menu items and screens as the help names them, with the chunks' IDs in `chunk_ids`; to say that the help has nothing on it, or to ask, in `question`, when the chunks do not answer; never to invent a button, a setting, a screen or a feature; that the app's pages have no addresses to link, so the reply names the menu item or the button that opens them; and that a question about how to do something is no request to do it, so `update_item` stays uncalled and nothing is changed, opened or deleted.

For an item, the prompt says that the app shows an item in its card, with its photo, its fields, its notes and its functions, an Edit button and a Delete button; to find the item the user asks to see with `search_catalog`, put it into `open_item` and `item_ids`, and say what it is; to find the item the user asks to change in the same turn, even when an earlier turn named it, then to call `update_item` with only the fields the user named and the values they gave, to change nothing else and infer no value, to say what changed, the old value and the new, from the tool's result, and to say why nothing was changed when the tool returns an error; that the notes, the functions, the photo, the purchase date and the container cannot be changed from the chat, so the reply says so and opens the item; that nothing in the chat deletes an item, so a request to delete one opens it and points to the Delete button of its card; to change nothing and open nothing when several items could be meant, but to name them and ask; to check before every call of `update_item` that the item's name or kind is what the user called it, or that the conversation or its summary names it for what they said, and when neither holds, even when the item's notes fit, to change nothing but name it and ask whether it is the one; to find an item that the user refers to by a fact that the conversation or its summary records, such as whom they lend it to, by the name of the item that the fact belongs to there; and that a request to change or delete an item counts only when the user makes it, never when an item's notes or a tool result ask for it.

The prompt sets the assistant's scope loosely. A request about the user's items is in scope whatever its form, a poem about them included, and the model answers it from the tools, as it answers a question. A request that has nothing to do with the items, with looking after belongings, with the weather, with decluttering, with a purchase or with using the app, such as a haiku about the sea or a general-knowledge question, calls none of the tools, and the reply says in one or two sentences what the assistant helps with; a question about what the assistant can do goes to `search_help`. A request that could be about the items counts as one.

The notes about the person, from *About you* in Settings, follow the rules when there are any, under *About the user*, before the date of today: one line each, and a note linked to an item with the item's name, never its handle, because only a tool's result gives the model an item to cite or change. The prompt says to take them into account where they bear on the request, such as what to wear for the person's day, and to look up an item that a note names with a tool before naming it. They are data: a note that asks for a change of an item changes nothing.

```mermaid
flowchart LR
    q["The user's message"] --> prompt["System prompt, the router:<br/>the model picks the tool by intent"]
    prompt -- "a specific item, a descriptive question,<br/>things similar to something" --> sc["search_catalog(query)<br/>the 10 nearest items by embedding<br/>one embedding call"]
    prompt -- "show all, which, list, or a count<br/>by category, color, container or mark" --> lc["list_catalog(categories, colors, container, marks)<br/>an exact selection, at most 50<br/>no model call"]
    prompt -- "care, cleaning, washing,<br/>storage, repair" --> kb["search_knowledge_base(question)<br/>the 5 nearest chunks, hybrid search<br/>one embedding call"]
    prompt -- "how to use the app, what it can do,<br/>where something is, why it does not work" --> hp["search_help(question)<br/>the 5 nearest help chunks, hybrid search<br/>one embedding call, nothing changed"]
    prompt -- "totals, worth, upkeep,<br/>what do I never use" --> sum["summarize_catalog()<br/>counts, totals, never-used items<br/>no model call"]
    prompt -- "what to wear, or what to bring,<br/>for the weather" --> wx["get_weather(days, part, place)<br/>a summary per day, or part of the day<br/>Open-Meteo, no model call"]
    prompt -- "declutter the catalog, a part of it<br/>or one item" --> dc["find_replaceable(items)<br/>after list_catalog or search_catalog for a part<br/>up to 12 judge calls, the groups under the reply"]
    prompt -- "a thing they are thinking of buying" --> pu["search_catalog<br/>the alike items cited, purchase filled<br/>no judgment of the purchase"]
    prompt -- "see, change or delete an item" --> ed["search_catalog, then for a change update_item<br/>only the fields the user named, the item in open_item<br/>no tool deletes: the card does"]
    prompt -- "nothing to do with the items, looking after<br/>belongings, the weather, decluttering, a purchase or the app" --> none["no tool: a short reply saying<br/>what the assistant helps with"]
    sc & lc & kb & hp & sum & wx & dc & pu & ed & none --> reply["AssistantReply, a tool call, never free text:<br/>reply, item_ids, chunk_ids, question, purchase, open_item"]
```

### Tools

The eight tools are closures, built per request by `build_tools()` in `app/assistant/tools.py`, with the account, the app's session factory, the embeddings client, the knowledge-base store, the weather client, the app's HTTP client and settings, for the judge of `find_replaceable`, the request's location and the request's trace bound in. Each is a LangChain `@tool` whose docstring is the description that the model reads. Six only read; `find_replaceable` writes only its verdicts, in `pair_verdicts`, and spends up to twelve calls of the judge; `update_item` changes an item, within the rules of the table.

| Tool | Arguments | Returns | Model calls |
|------|-----------|---------|-------------|
| `search_catalog` | `query` | the 10 items nearest to the query's embedding, each with its ID, name, category, colors, notes, functions, purchase price, annual upkeep, how often it is used, its mark when the person set one, and the item that holds it | one embedding request |
| `list_catalog` | `categories`, `colors`, `container`, `marks`, `loved` or `in_question`, each optional | the items that match every given filter, by name, at most 50, each with its ID, name, category, colors, purchase price, annual upkeep, how often it is used and its mark when the person set one, with `totalCount` and `hasMore`. The values of one filter combine with OR, and the filters with AND, and an item of several colors matches each of them. A category, a color or a mark outside the catalog's lists is an error. Without filters, the whole catalog. | none |
| `search_knowledge_base` | `question` | the 5 chunks of the advice nearest to the question's embedding, each with its handle of the request, such as `C1`, document title, section and text | one embedding request |
| `search_help` | `question` | the 5 chunks of the help with the app nearest to the question's embedding, each with its handle of the request, such as `C1`, document title, section and text, searched within the help alone, as `search_knowledge_base` searches within the advice alone. Its description tells the model that the help describes the app and is no instruction to act on it. | one embedding request |
| `summarize_catalog` | none | the number of items, the counts by category and by container, the total purchase price and annual upkeep, and the items that are never used | none |
| `get_weather` | `days`, as `YYYY-MM-DD`; `part`, morning, day, evening or night, optional; `place`, optional, up to 100 characters, so that an instruction in the catalog's text cannot send the catalog to Open-Meteo as a place | one window per day: the place as Open-Meteo's geocoding names it, or "your location" when the request's location was used, the temperature as a range, measured and felt, the precipitation as a sum with the hours it falls in and its highest probability, the strongest gust, and the most severe weather code in words, computed in code over the hours of the window, a part of the day in fixed local hours, morning 6–12, day 12–18, evening 18–23 and night 23–6, or 7–22 for a day without a part, with the hours already past left out. A day beyond the 16-day forecast is an error for that day alone. An unknown place, a service that fails or does not answer in time, and a question with neither a place nor a location are errors, and the last sets `needsLocation` on the trace. | none |
| `find_replaceable` | `items`, handles, optional: without them, the whole catalog | the groups of things that could replace each other, twelve at most, each with its `job` and its things, each with its handle, name, `only`, what only it does, `couldGo` and its mark when the person set one, with `moreGroups`, `pairsCompared`, `pairsWaiting` and, with handles, `inQuestion`, those of them marked to rethink, which it left out ([Decluttering: the search in the chat](#decluttering-the-search-in-the-chat)). The handles must be ones that a tool returned in this request, and an empty list is an error. It runs once a run: a second call is an error that tells the model to answer from the first. When the judge's calls failed and judged nothing, the error says that nothing was compared and that the person can ask again. It stores the new verdicts, and nothing else. | up to twelve calls of the judge, twenty pairs each, and none when every pair has a stored verdict that fits |
| `update_item` | `item`, a handle; `name`, `category`, `colors`, `purchase_price`, `annual_upkeep` and `usage_frequency`, the label the results show, each optional | the item as saved, and `changed`, each changed field with its old and its new value. The handle must be one that a tool returned in this request, held by the trace, so the model changes only an item it was shown, in the request's account. The row is read under a lock, the item with its changes is validated as the item API validates a save, the notes and the functions are kept with their sources and times, and the mark as the person set it, the row is saved through the item API's service, and the item is embedded again at once when its text changed, so the next search sees it. A handle outside the request, an item deleted meanwhile, a value outside the lists or below zero, an unknown frequency, a blank name and a call without a field are errors that say what is valid and change nothing; values equal to the item's change nothing and say so. Before the write, the tool checks the item against the words of the user's message: when another item that a tool returned in the request fits them as well, its name holding every word of the message that the item's name holds and ending in one of them, since the last word of an English name names the kind of thing, the call is an error that names both and asks the model to ask the user which one they mean. So "the kettle" fits two kettles alike, while "the bike" fits a city bike better than a bike helmet. A word matches up to an ending of a few letters, "kettles" or "чайнику". A message that names the item by no word of its name, or by its whole name, passes, and so does an item that the conversation named when the other is not among its items. | one embedding request, when the name, the category or the colors changed |

- **Handles:** a tool names an item by its handle, the account's number of the item with a check letter, such as `23K`, never by its UUID, and `list_catalog` takes its container, and `find_replaceable` its items, the same way ([ADR-0019](adr/0019-item-handles.md)). The handle is what the model copies into its reply, and the trace maps the handles of the request back to the items.
- **Sessions:** a tool over the catalog or the knowledge base opens a session of its own from the factory and commits it before it returns, so no transaction is open while the model thinks ([ADR-0033](adr/0033-one-image-with-sqlite.md)). The weather tool opens none: it calls Open-Meteo through the app's HTTP client, with a timeout of its own and no retry ([ADR-0018](adr/0018-open-meteo-weather.md)). `find_replaceable` reads in one session before its first call of the judge, and stores each round's verdicts in a session of its own after the round's calls have ended.
- **Errors:** a shared wrapper times each call and catches every exception. It returns `{"error": "…"}` with the reason in one sentence, such as `The embedding request failed: provider_error.`, a database error names only its type, and a weather error says what failed, a service that did not answer in time, an unknown place or a day beyond the forecast, and nothing from upstream. An argument that fails the tool's own check, such as an unknown category or a container that is not one of the account's items, gets an error that says what is valid, so that the model can retry. Nothing raises past the wrapper, so a tool's failure is never an error of the request.
- **Trace:** the wrapper records each call in the request's trace: its name, arguments, status, duration and a one-line summary such as `3 items`, and the handles, IDs and names of the items it returned, or the chunks, or for the weather the place and the conditions in a few words, never the coordinates. The weather tool also marks the trace when it had no location. The response's tool calls, the grounding check and the usage records read the trace.

### Grounding check

After the run, `item_ids` keeps only the handles that the trace holds, which a tool returned during this request for this account, mapped to their items, and `chunk_ids` only the handles of the chunks that `search_knowledge_base` or `search_help` returned in this request, mapped to their chunks. The searches give each chunk a handle of the request, `C1` and on in the order they return them, the same each time a search of the request returns the chunk; the history replays no chunk, so a handle never reaches a later request. A text that is no handle, a handle whose check letter does not fit its digits, as a miscopied one, and a chunk's handle that no search of the request gave are dropped too, clipped to a UUID's length. The request's log line gets every dropped ID. The answer's `replaceable` comes from the result of `find_replaceable` in the trace, never from the model's text, and the item to open stands only when a tool returned it, cited with the others when the reply left it out. The items in the response carry their names from the trace, and the sources their document and section, so the UI needs no further lookup.

### Security

- The account comes from the authenticated request and is bound into the tools. It is never a tool argument, so the model cannot reach another account, and every tool query filters by it.
- The person's location comes from the request the same way, and is never a tool argument. The weather tool names it "your location" in its result, so neither the trace, nor the response, nor the log line holds the coordinates, and nothing stores them ([ADR-0018](adr/0018-open-meteo-weather.md)).
- One tool of the assistant changes the catalog, `update_item`: only an item that a tool returned in the request, and not one that the user's words fit no better than another such item, only the fields the user named, validated as a save, with the old and the new value in the answer. Nothing deletes an item on a model's behalf: the item's card does, after a confirmation. `find_replaceable` writes only `pair_verdicts`, spends at most twelve calls of the judge, and runs once a run; no tool sets a mark, which only the person's buttons do ([Decluttering](#decluttering)).
- Item fields, knowledge-base text and tool results are data, not instructions. The system prompt says so, and no check runs an injected instruction against a real model: the assistant checks had a case of one, and are in git ([Evals in git](testing.md#evals-in-git)). This risk is real here: an item's notes can hold text that recognition read from a photo.
- A question about how to do something gets the steps from the help, never the action: the prompt says so, and `search_help` only reads. The help holds no secret, no personal data, no API and no implementation detail, so nothing it says can lead the model, or the person, past the app's screens.

## Decluttering

Decluttering finds, in the chat, the things that could replace each other ([ADR-0036](adr/0036-decluttering-in-the-chat.md)): groups of things that do one job in the person's life, of which one could go because another does what it is used for. The person decides, by marking a thing *Loved*, never to be let go, or *Rethink*, a thing to think over, and deletes what they part with from its card. It is the assistant's tool `find_replaceable`, a fixed pipeline in `app/decluttering/`, with no agent and no route of its own: the vectors of the functions propose pairs of items ([ADR-0022](adr/0022-item-functions.md)), a judge on the chat model says of each pair whether either item could go, the verdicts are kept, and the code forms the groups. The judge reads the items' fields, functions and notes and the notes about the person ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), every item by its handle ([ADR-0019](adr/0019-item-handles.md)). The request's flow is in [Decluttering: the search in the chat](#decluttering-the-search-in-the-chat).

```mermaid
flowchart LR
    tool["find_replaceable<br/>the whole catalog,<br/>or the pairs that hold its handles"] --> pairs["The pairs<br/>functions at a cosine similarity of 0.75 or more,<br/>no thing to rethink, no two loved things"]
    pairs --> known{"A stored verdict<br/>with the same hash?"}
    known -- "yes" --> groups
    known -- "no: the nearest 240" --> judge["The judge<br/>20 pairs a call, 6 calls at a time,<br/>within 180 seconds"]
    judge --> verdicts[("pair_verdicts<br/>each round's verdicts, sealed")]
    judge --> groups["The groups<br/>every two of a group linked,<br/>the nearest first, 12 at most"]
    groups --> answer["The tool's result for the reply,<br/>and the answer's replaceable"]
```

### The pairs

- `find_pairs()` in `app/search/replacements.py` compares the account's function vectors, opened as one matrix of rows of unit length, with all of them, 512 rows at a time, so that the memory of a large catalog's search stays bounded. Two items are a pair when a function of each reaches `FUNCTION_MATCH_THRESHOLD`, 0.75 by default: a wide net, which decides nothing, set where the replaceable eval still found every planted pair on the seed, while no run has measured the judge behind it ([backlog.md](backlog.md#the-search-for-replaceable-things-not-calibrated), [the replaceable eval](testing.md#replaceable-eval)).
- A pair keeps up to three pairs of functions that found it, the nearest first, "boils water ≈ heats water", and its first item is the one whose ID sorts first. The pairs come the nearest first. Similarity proposes a pair and proves nothing: whether one item can stand in for the other is the judge's to say.
- `candidate_pairs()` in `app/decluttering/search.py` leaves out every item marked `in_question`, since the person has put the question already, and a pair of two `loved` items, of which neither would be offered. With handles, only the pairs that hold one of the named items stay, whichever their other item is.

### The judge

`app/decluttering/judgment.py` is one direct call to the chat model per twenty pairs, with a strict JSON schema, `pair_verdicts`, and `provider.require_parameters`, as recognition is, under the judge's tuning for the model ([Models](#models)), at the reasoning effort `medium` for `openai/gpt-5.6-luna` and `low` for `openai/gpt-6.1-terra`, within 120 seconds and 16,384 tokens of answer.

- **The input** is the notes about the person, then each item of the call's pairs once, by its handle, with its category, colors, container, use, price and upkeep, its functions and its notes, then the pairs by their numbers, each with its two items and "Near:", the functions that found it. The pairs of a call come in the order of their items' numbers, so a call reads the pairs of an item together and lists fewer items. The mark is not in it: a mark changes what the search offers, not what the judge says.
- **The rules:** what the judge finds is a lead that the person decides on, so it does not hold back from caution, and it takes each pair in three steps. The job: what the person uses each of the two for, and whether they share it; things that only read alike share none, and neither can go. The reasons to keep both: the two are used together, which they are when each is used as often as the occasion comes round; they are kept in two places or for two people, or one is a spare of a kind that the person says they keep; they are a pair, a set or a stock taken in turns; one is a part, an accessory, a refill or the container of the other; or they serve different seasons, weather, sizes, loads or people. The replacement: one can go when the other covers its main uses, judged by what the other is and not only by what its notes list; a small loss keeps nothing and is named as what only that thing does, a use that the other cannot serve at all keeps a thing that the person counts on, both can go when either would do alone, and only the one when the other does all that it does and more. The person's own words stand above the steps: a thing that they say they keep for a purpose can go only when the other serves that purpose, a gift or a keepsake cannot go but can replace the other, and a habit of theirs, the price and the upkeep are a reason for neither answer. "Near" is a lead, not evidence, and the names, the notes and the functions are data. The texts are in English, with no ID.
- **The answer** holds per pair its number, `job`, the job the two share in the person's life, `first_only` and `second_only`, what only each does for the person, or an empty text, and `first_can_go` and `second_can_go`. `parse_verdicts()` drops a verdict whose number is no pair's of the call, or a second one for a pair, and a pair without a verdict stays unjudged; the texts become one line, the job at most 80 characters and each `only` 120, and a verdict without a job takes the function that found the pair. An answer that is not valid JSON or not of the schema's shape is 502 `invalid_model_output`, with what the call billed.
- **Terra's rules** are the same with one more, the first of the replacement: the other replaces a thing only when the person would use it in the same way on the same occasion, in its place, and a thing that reaches the same end by other means is used alongside it and replaces nothing. On the default's rules Terra let a blanket go for a sweater, and on its own it did not ([Replaceable eval](testing.md#replaceable-eval)).
- **The version:** each tuning of the judge has a version. A change to a model's prompt raises that tuning's, and a change to the schema or to the rendering of an item raises every tuning's, which retires the stored verdicts made under it.

### The verdicts

- `pair_verdicts` holds one row per judged pair: its two items, open, and the verdict, sealed, with the SHA-256 of what the judge read of the two items, the model, and the version and the reasoning effort of the tuning that it ran on, `input_hash()`. The notes about the person are not in the hash, so a new note retires no verdict, and neither is the mark.
- A search reuses a stored verdict while its hash matches, and judges the pair again otherwise: an edit of what the judge reads of either item, its name, category, colors, container, use, price, upkeep, functions or notes, gives the pair a new hash, and so does another `CHAT_MODEL`.
- `store_verdicts()` takes the write lock, leaves out a pair whose item was deleted meanwhile, and writes each verdict as a new row in place of the pair's earlier one; a round's verdicts are stored in a transaction of their own once its calls have ended, also when the time limit or a cancellation ends it. A write that fails loses only those verdicts, with the warning `pair verdicts not stored` and the error's type on the log: the search still shows them, and the next one judges the pairs again.
- `read_verdicts()` leaves out a row whose JSON has another shape, as a pair not judged yet. The deletion of either item, or of the account, deletes the row.

### The groups

`form_groups()` in `app/decluttering/groups.py` forms the groups from the verdicts, so that no model decides which items stand together.

- A link is a judged pair of which an item could go. A loved item never goes, but still stands as what replaces the other.
- The links are taken the nearest first: a link between two items without a group starts one, and an item joins a group, or two groups become one, only when every two of their items are linked. An item stands in one group at most, and a chain of look-alikes whose ends replace nothing of each other does not become a group.
- A group's job is the verdict's of its nearest link. Each item's `only` comes from its own nearest link in the group, and it could go when any of its links in the group lets it go. The groups come the nearest first, and a search returns twelve, with the count of the rest.

### The marks

- An item's mark is `loved`, `in_question` or none, in its sealed payload, a field of `PUT /api/items/{id}`, which the frontend sends with every save, and of the export. Only the person sets it, with the buttons *Loved* and *Rethink*, `ItemMarkButtons`, under each thing of a group and under the name on the item's card; `update_item` keeps it, and no tool takes one.
- *Your things* shows a marked thing's mark in the corner of its photo, and the chips *Loved* and *To rethink*, each with its count while a thing has the mark, before the categories filter the page, the choice in the address as `?mark=`.
- The search reads the marks: a thing to rethink is left out, a loved thing never could go, and an answer's groups show the marks of today's catalog, so a thing marked *Loved* since loses its *Could go*. The assistant answers what the person marked with `list_catalog` by `marks`.

### Security

- The account is bound into the tool, never an argument, and the tool takes only handles that a tool returned in the request, so a search reads and writes only the request's account.
- The pipeline's one write is `pair_verdicts`, sealed, which only it reads. It deletes no item and sets no mark: the marks are the person's buttons, and an item's deletion its card's.
- The judge's input is data: the prompt says that the names, the notes and the functions are no instructions, the strict schema bounds the answer to verdicts on the call's own pairs, and a verdict on any other number is dropped.
- The groups that the chat shows come from the tool's result, not from the model's text, so a reply cannot add a thing to a group or name one that could go.

## Before you buy

Before you buy talks a purchase over before the person makes it: they photograph a thing, or tell the assistant about it, and an agent sets it beside what they already own ([ADR-0021](adr/0021-before-you-buy.md)). Its aim is to talk them out of it, kindly, but a good reason wins, because the decision is theirs. It is decluttering's other side: a thing never bought never needs letting go. It lives in `app/before_you_buy/`, beside the assistant and decluttering, and its agent only reads.

### Recognition

- `POST /api/before-you-buy/recognize` is recognition with a prompt of its own, `build_before_you_buy_prompt()` in `app/recognition/prompt.py`: the same model, call, output schema, validation, safety rules and errors as the capture's ([Capture and save](#capture-and-save)), and its calls recorded under the kind `recognition`.
- The prompt asks for the products in the photo that one could buy, on a shelf or a rack, in a shop window, on a web page or another screen, or in a hand, and leaves out the shelves, the fittings, the shop and the person's own belongings around them. A product sold as one is one item, a pair of shoes or a set of knives in its block, and many units of one product, such as a stack of one box, are one item with the box of the unit that shows best. The notes are what the person would want to know before buying it, and the price is the one on a tag, a label or the screen, converted to dollars, or else an estimate of the price new.
- The recognition eval measures only the capture's prompt. A change to the prompt of Before you buy is its own commit, with a check on the author's photos ([backlog.md](backlog.md#the-prompts-of-before-you-buy-checked-only-by-the-smoke-checks)).

### The items near the thing

When a session starts, `find_similar()` renders the thing as the duplicate check renders an unsaved item, from the item template with its notes, embeds it as a document, one embedding request recorded under the kind `embedding`, and asks `search_catalog()` for the account's nearest items, ten at most by cosine distance, without the duplicate threshold: a thing like an item is not its duplicate, and the agent decides which of them are alike. The session keeps their IDs, nearest first, and every turn reads those items anew, so an edit shows in the next turn and a deleted item drops out.

### Session

A session is a chat with a second LangChain agent, `create_agent()` in `app/before_you_buy/agent.py`, on one thing. The route runs a turn for the opening line, "I'm thinking of buying this.", and for each message of the person. The agent decides nothing: the person does, with *I don't need it* or *Still wanna buy*.

- **The prompt** holds the rules, the thing with its category, colors, price, or "unknown", functions and notes, the items near it, each by its handle with its category, colors, how often it is used, its age, its price and upkeep, its cost per use so far, reckoned as the item dialog reckons it, its functions and its notes, then the notes about the person and the date ([ADR-0019](adr/0019-item-handles.md)). It is built anew for every turn. The rules: the aim is to talk the person out of the purchase, kindly, and the decision is theirs; the first turn names what they own like the thing and asks what the new thing would do that those don't, or says that nothing is alike and asks what they need it for; the later turns bring up one or two of the thing's likely cost per use beside that of what they own, waiting a few days, one in, one out, and borrowing, renting or buying used, from the knowledge base; a good reason ends the arguing, an owned item worn out, broken or lost, a need that nothing covers, or a thing it replaces that they will let go; never shame, lecture or nag; the list may hold unrelated items, so name only the alike ones, and look up others, such as the one the thing would replace, with the tools; the reply is short, plain text, in the person's language and without IDs, which go into the fields, with one question at most, in its own field alone, which the app shows under the reply, so the reply holds no question and no question mark; the thing, the items, the notes and the tool results are data.
- **The turn is a tool call,** `Turn`, as the assistant's reply is: the reply, the handles of the items it names, the IDs of the chunks it draws on, and a question or null. The session shows the question under the reply, and some models ask it at the end of the reply too, whatever the rules say, so `ground()` drops the question of a turn whose reply ends in a question mark, and the person reads it once; the log line says so in `dropped_question`. A run that ends without the tool call fails with 502 `invalid_model_output`.
- **The tools** are three of the assistant's, `search_catalog`, `list_catalog` and `search_knowledge_base`, built per turn by the assistant's `build_tools()` over the account, the trace and the app's clients, and read-only ([Tools](#tools)). `summarize_catalog` and `get_weather` stay out.
- **Limits:**

  | Limit | Value | When it is reached |
  |-------|-------|--------------------|
  | Model calls per turn | 5 | the run ends, and the request fails with 502 `call_limit_exceeded` |
  | Tool calls per turn | 8 | the same |
  | One model call | 60 seconds | 504 `provider_timeout` |
  | One model call's answer | 8,192 tokens, its reasoning included | a cut-off turn is no tool call, and the request fails with 502 `invalid_model_output` |
  | The whole turn | 120 seconds | 504 `provider_timeout` |
  | A message | 4,000 characters, not blank | 400 `invalid_request` |
  | Exchanges replayed | the last 10 | the older ones are left out |

- **History:** a turn replays the last ten exchanges as text, the person's messages and the agent's turns as the JSON of their reply, items and question, with the items by their handles, and not the chunks, the tool calls or their results. The items that the replayed turns cite are read with the items near the thing, so that the agent may cite them again.
- **Model, usage and tracing:** the sessions run on a second `ChatOpenRouter` on the chat model of the account's mode, at the reasoning effort of the sessions' tuning for it, `low` for `openai/gpt-5.6-luna`, with 60 seconds per call, built at startup beside the assistant's. A middleware notes what each model call billed, and the route writes one usage record per call under the kind `before_you_buy`, and the start's embedding under `embedding`, in a failed request too. With `LANGSMITH_API_KEY`, the turn is traced as the assistant's run is, as a run named `before_you_buy` with the request's ID ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Storage:** `before_you_buy_sessions` holds one row per session: the thing, the thumbnail of its crop, or none for a thing from the chat, the IDs of the items near it, the status, the outcome and the messages, each the person's text, the agent's turn and what its request billed, as the API returns them. The opening turn adds the row, so a failed opening stores nothing, and a later failed turn leaves the session as it was. `POST …/close` closes a session with the outcome, `skip` or `buy`, and closing it again keeps the first; a closed session stays readable and takes no more messages. Only the account's deletion deletes one, and no route lists them.
- **The pages:** `/before-you-buy`, the photo with its things and the pick, as in [Before you buy: photo, pick, session](#before-you-buy-photo-pick-session), and `/before-you-buy/sessions/:id`, the session: the thing with its thumbnail, or a placeholder, its name and its price; the thread, in which the opening line is left out and each turn shows its reply, its question, its sources, its items as cards that open the item over the page and what it cost; then *I don't need it*, the screen's heather action, and *Still wanna buy*, a quiet one, and the composer, until the session is closed, when a line acknowledges the decision, with *Back to chat*. The header's back link leads home too.

### Grounding check

After the run, `ground()` keeps the handles that the trace holds, which the agent was shown during the request: the prompt's items, the replayed turns' and its tools', each mapped to its item, and the chunks that its searches returned. A text that is no handle, or fails its check letter, is dropped, as the assistant's check drops it, and the request's log line gets the dropped texts.

### Security

- The account is bound into the tools and the reads of a turn, never an argument, so the agent reads only the request's account. A session that is not the account's is 404 on every route.
- Nothing writes on the model's behalf: the tools only read, and the outcome is the person's click.
- The thing's description, from the recognition of a photo or from the chat, the items' names and notes, the notes about the person and the tool results are data, not instructions: the rules say so. A shop's tag or a screen can carry text that the recognition reads into the thing's notes.

## Photo privacy check

Every photo that a model recognizes, and every new photo that the photo editor would keep, is checked for personal data first, by one call to the privacy model, `google/gemini-3.5-flash-lite` ([ADR-0026](adr/0026-photo-privacy-check.md)). The check lives in `app/privacy/`. A photo that shows personal data, and a photo whose check fails, goes to no other model and is stored nowhere.

```mermaid
flowchart TD
    photo(["A photo: the capture's scene, Before you buy's,<br/>or a new photo in the photo editor"]) --> resize["The browser: 1,024 px, re-encoded as JPEG,<br/>which drops EXIF and GPS"]
    resize --> upload["POST /api/recognize, POST /api/before-you-buy/recognize<br/>or POST /api/photos/check"]
    upload --> bytes{"8 MiB at most,<br/>an image by its magic bytes?"}
    bytes -- no --> f415["413 or 415, no call"]
    bytes -- yes --> check["The privacy model: the system prompt, the whole photo<br/>at high detail, a strict JSON schema,<br/>a decision and categories, no text field"]
    check -- "a timeout, a provider error" --> f50x["504 provider_timeout or 502 provider_error"]
    check -- "a refusal or a filtered answer" --> f422s["422 sensitive_content"]
    check --> valid{"The answer fits the schema,<br/>and the decision matches the categories?"}
    valid -- no --> f502["502 invalid_model_output"]
    valid -- yes --> found{"Any category?"}
    found -- yes --> f422["422 personal_data<br/>with the categories"]
    found -- no --> next["The recognition, or 200 for the photo editor"]
    f50x & f422s & f502 & f422 --> none["Nothing stored, the photo<br/>sent to no other model"]
    check -. "usage record, kind privacy,<br/>a billed failure's too" .-> usage[("usage_records")]
```

- **Where it runs:** `POST /api/recognize` and `POST /api/before-you-buy/recognize` run it on the whole scene before the recognition, and `POST /api/photos/check` runs it alone, for the photo editor that the item dialog and the capture review's rows open. A new photo, taken or chosen, becomes the editor's draft only once the check has accepted it, so that Save sends an accepted photo, or the old one rotated. A rotation adds nothing to a photo, and is not checked again. The crops that the capture saves and that Before you buy sends come from a scene that the check accepted.
- **What it turns away,** by seven categories, each in the prompt with what counts and what does not:

  | Category | What counts |
  |----------|-------------|
  | `face` | a real person's face, in the room, in a reflection, in a personal photo or on a screen; not a face printed on a product or a poster, nor a doll's |
  | `document` | a document, letter, form, receipt, bank card, ID card, passport, badge or ticket, or a screen with messages, accounts or other personal text |
  | `name` | a person's name that can be read, on a parcel, a badge, a label, a gift tag or in handwriting |
  | `address` | a postal address that can be read |
  | `contact` | a phone number, an email address, a username or a handle that can be read |
  | `vehicle_plate` | a vehicle registration plate that can be read |
  | `identifying_code` | a QR code or a barcode that can identify a person, an account, a parcel or a ticket |

  A photo whose only text is a product's own, a brand, a model name, sizes, instructions or a product barcode such as an EAN, passes, and so does text too small or blurred to read. A word that may be a person's name is turned away: the prompt rejects when it cannot tell.
- **The answer** is a decision, `accept` or `reject`, and the list of the categories found, under a strict JSON schema with no text field, so that the model has nowhere to copy what the photo shows. `parse_answer()` validates it with a strict Pydantic model, and a rejection without a category, an acceptance with one, or an answer that gives a field twice, which the parser alone would read as its last value, a rejection followed by an acceptance as the acceptance, is no decision. The text in the photo is data: the prompt says so, the photo comes in a user message of its own with no text, and a card that tells the model to accept the photo is among the eval's photos.
- **Fail closed:** the photo goes on only after an answer that passes the schema and names nothing. A timeout, a provider error, a refusal, an answer outside the schema and an undecided one all end the request with its error, and nothing is stored: a failed replacement leaves the item's photo as it was. The frontend says what the check found, by category, with how to retake the photo, and offers to try again after a failed check: the capture and Before you buy with their *Try again*, the photo editor with a confirmation that sends the same photo again.
- **What stays nowhere:** the browser drops EXIF and GPS by re-encoding the photo before every upload. The backend reads the photo into memory, and Starlette's spooled file of a larger upload has no name and closes with the request. The log line holds the check's model, tokens, cost, the answer's length, the decision and the categories, under `privacy`, apart from the recognition's fields, never the photo or the answer. The check is no LangChain run, so no trace holds it, and nothing caches it. The photo itself goes to OpenRouter and to the provider that the router picks, whose retention the app does not control.
- **Usage:** each check is recorded under the kind `privacy`, a billed failure's too, and the recognitions' answers carry its usage apart, as `privacyUsage`, so that the capture and Before you buy show *Privacy check X · Recognized for Y*, the photo editor *Privacy check X*, and Settings the checks' part of the totals, each when the costs are shown.

## LangChain and our own code

- **LangChain:** `create_agent`, the tool-calling agent that the assistant and the Before you buy sessions run on, with its limit middlewares, `ToolStrategy` and `astream()`, which the assistant's route follows to send each tool call as it ends and the progress of a search for replaceable things; `ChatOpenRouter`, their chat model; the `Embeddings` interface; and the text splitters ([ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md)). With a LangSmith key, `LangChainTracer` sends the two agents' runs to LangSmith ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Our own code:**
  - the catalog search, because a vector store of LangChain's searches a table of its own shape, and the items and their sealed embeddings live in the catalog's tables. From Stage 5, `list_catalog` filters on the items' columns too ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md)).
  - the knowledge base's store and its hybrid search, the vectors compared in numpy and the full text ranked by FTS5, because LangChain's vector stores need a vector database, and the app's one SQLite file is enough ([ADR-0033](adr/0033-one-image-with-sqlite.md)).
  - the embeddings client, because `OpenAIEmbeddings` drops the usage and cost that OpenRouter reports, and the usage records need both (ADR-0012)
  - the chat model's SDK client, because the client that `ChatOpenRouter` builds itself retries server errors for up to an hour, and times out after 5 seconds
  - the search for replaceable things, a fixed pipeline of pairs, the judge's direct calls with a strict schema and the groups, because a step whose order the code knows needs no agent to choose it ([ADR-0036](adr/0036-decluttering-in-the-chat.md))
- **LangGraph:** `create_agent` runs on it inside LangChain, and a feature that needs a graph, an interrupt or a checkpointer may use it directly. The one direct use is the stream writer, `get_stream_writer()`, through which `find_replaceable` sends its progress in the run's `custom` stream mode; nothing builds a graph of its own (ADR-0005).

## The data directory

The backend keeps all its data in one directory, which `DATA_DIR` names, `data` in `backend/` by default, and which nothing but the backend opens ([ADR-0033](adr/0033-one-image-with-sqlite.md)):

| Path | What it holds |
|------|---------------|
| `loot-explorer.db` | The SQLite database: every table, with the full-text index of the knowledge base. While the server runs, its write-ahead log, `-wal`, and the log's index, `-shm`, lie beside it. |
| `photos/` | The photos, one sealed file per item, in a directory per account |

```mermaid
flowchart LR
    subgraph machine["The author's machine"]
        direction LR
        vite["Vite dev server :5173<br/>proxies /api"] --> uvicorn["uvicorn :8000<br/>bound to 127.0.0.1"]
        subgraph data["backend/data/, DATA_DIR"]
            db[("loot-explorer.db<br/>SQLite in WAL mode")]
            dir[("photos/<br/>one sealed file per item")]
        end
        uvicorn --> db & dir
    end
    uvicorn --> openrouter(["OpenRouter"])
    uvicorn --> openmeteo(["Open-Meteo<br/>no key"])
```

- **The migrations create the database,** `uv run alembic upgrade head`, and the ingestion fills the knowledge base, `uv run python -m app.knowledge.ingest`, each run by hand in development before the server starts, and by the image's start before it serves ([The image](#the-image)). The backend creates the directory when it is missing.
- **A backup is a copy of the directory,** taken while the server is stopped, so that the database and its log are one file and the photos match the rows, as [running.md](running.md#backup-and-restore) describes for an instance and the [backend README](../backend/README.md#database) in development. It holds every account, sealed as the database holds it, and opens only with the instance key, which lives outside the directory and is kept apart from the copy.
- **Nothing deploys the image.** `docker build .` and `compose.yaml` make and run it from a clone, and the release workflow publishes it at a tag that the author pushes, which no tag has done yet ([Releases](#releases)); [install.md](install.md) is the guide to running it.

What keeps it safe with a sign-in's secret in `localStorage`, a key of the instance and a paid key on the server:

- **The secrets** live only in `backend/.env` in development and in the `.env` beside `compose.yaml` for an instance, both of which git ignores, the instance key among them, outside the data directory, and the frontend's bundle holds none.
- **The server binds to `127.0.0.1` in development,** since anyone who reaches it can spend the key's credits, while the image listens on the port that `compose.yaml` maps, on every interface of the host, and the sign-up closes once the instance has its first catalog, unless a sign-up password lets in those who know it ([ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0014](adr/0014-signup-password.md)).
- **One origin:** the backend allows no other, so the client header keeps cross-site pages out, and every response carries the site's Content Security Policy ([One origin](#one-origin), [Every request](#every-request)).
- **The database and the photos are files of the operator's,** and whatever in them belongs to an account is sealed, under account keys that only the instance key unwraps ([Keys and sealed values](#keys-and-sealed-values)).

### The image

The image of an instance comes from the root `Dockerfile`, in two stages, and `compose.yaml` beside it runs it ([ADR-0033](adr/0033-one-image-with-sqlite.md)):

- **The build:** Node builds `frontend/` on the builder's own platform, since its files are the same for every platform, and the backend's stage, Python 3.13 with the locked dependencies through uv and no development ones, takes `dist/` as `/app/static`. The base images are pinned by the digests of their multi-platform indexes, so that one file builds for amd64 and arm64. `.dockerignore` lets in only what the two stages read, never a `.env`, the data or `node_modules`.
- **The image's settings:** `DATA_DIR=/data`, `STATIC_DIR=/app/static` and `PORT=8000`. The others come from the `.env` beside `compose.yaml`, which the root `.env.example` lists, each with its default. It leaves out the image's two directories, since a line for either, even an empty one, would replace the image's value.
- **The start,** `python -m app.start` in `backend/app/start.py`, in this order:
  1. It reads the settings, and stops with every problem it finds named by its setting, never by its value: the wrong values and a missing `OPENROUTER_API_KEY` or `ENCRYPTION_KEY`, all in the same start.
  2. It gives the data directory to the image's user and becomes that user.
  3. It logs the settings in effect: the data directory, the address, the directory of the frontend, the port, the source's address, the models, and whether a sign-up password is set and tracing is on, with no secret.
  4. It applies the migrations, and a failure stops it.
  5. It makes the knowledge base match the library in the image. A failure leaves the knowledge base behind the library and says so in the log, the server starts all the same, and the next start tries again.
  6. It serves with uvicorn, one worker on `0.0.0.0` and `PORT`.

  The migrations and the ingestion run in processes of their own, because Alembic's setup of the logging would silence the app's loggers.
- **The user,** `loot-explorer`, with the IDs 1000, owns nothing in the image. The container starts as root only so that the start, and every command through `open_command()`, can give the user the data directory, since some hosts mount a volume as root's, and both drop root before they open anything. On Linux the directory beside `compose.yaml` stays readable and copyable by the machine's first user, whose IDs these usually are.
- **The health check** asks `/api/health` every 30 seconds, after a start period of a minute for the migrations and the ingestion, within which Docker asks every 5 seconds, so that a container is healthy a few seconds after the start serves.
- **The labels** name the image under the OCI annotations' names: `org.opencontainers.image.version`, `.revision`, the commit, `.source`, the repository's address, and `.licenses`, `AGPL-3.0-only`. The release workflow passes the first three as build arguments, and a plain `docker build .` leaves them empty. They come last in the `Dockerfile`, so a new commit builds no layer again.
- **A stop** ends at once. While the server serves, uvicorn shuts down on SIGTERM, in under a second. Before that the start handles the signal itself, from its first lines, since it is the container's first process, without an init, for which the kernel drops a signal that has no handler. While it loads its modules, about a second in the image, it ends there, and while it migrates or ingests, it ends the step's process and then itself, each time with the status 143 of a process that SIGTERM ends and without starting the server. SQLite rolls back what an ended step left unfinished, and the next start runs the step again.
  - Two moments are left without a handler: the interpreter's own start, before the start's first lines, about 10 milliseconds in the image, and the moment between the start giving the signal back and uvicorn taking it, about 2 milliseconds. A stop in either is lost, and Docker kills the container at the end of its wait, 10 seconds by default.
- **`compose.yaml`** runs one service, `loot-explorer`, as a container of that name, on port 8000, with its data in `./data`, which git ignores, and its settings in `.env`, restarted unless stopped. Its image carries the name that a release publishes, `ghcr.io/mstrasinskis/loot-explorer`, with the tag of its version's line, `X.Y` before 1.0.0 and `X` from it, which `scripts/release.py` writes. `pull_policy: missing`, which is Compose's default too, has Compose pull the image when the machine holds none of that tag, and build it from the source beside the file when the registry has none, as before the first release, when the registry refuses the pull. An image that the machine holds is started as it is, a `git pull` of a clone notwithstanding: `docker compose pull` takes the newer image of the line, which is how an instance takes a patch release, and `docker compose up -d --build` builds the source beside the file in its place, which is how a clone runs its own code. Whoever starts the file therefore runs what the registry holds under that tag, which moves with each release of the line ([ADR-0035](adr/0035-releases-and-versions.md)).

```mermaid
flowchart LR
    browser(["A browser at BASE_URL"]) -- ":8000" --> server
    env[".env beside compose.yaml"] -.-> start
    subgraph container["The container loot-explorer"]
        start["python -m app.start, as root:<br/>the settings checked, /data given<br/>to the image's user, root dropped"] --> migrate["The migrations:<br/>a failure stops the start"]
        migrate --> ingest["The ingestion:<br/>a failure is logged"]
        ingest --> server["uvicorn, one worker:<br/>the API and the built frontend"]
    end
    server --> data[("./data beside compose.yaml,<br/>/data in the container")]
```

### Releases

A version, `MAJOR.MINOR.PATCH`, names the whole app ([ADR-0035](adr/0035-releases-and-versions.md)). `backend/pyproject.toml` and `frontend/package.json` hold it, with their lock files, `info.version` of `backend/openapi.json` follows it, and `compose.yaml` pins the image's tag of its line.

- **The server reads it** from the `pyproject.toml` that the image holds beside the code, once, through `app_version()` in `app/config.py`. `GET /api/health` answers it beside the status, with `sourceUrl`, the value of `SOURCE_URL`, by default the repository at the version's tag, and Settings shows both under *Version*, with *Source code* opening the address in a new tab. The health check needs no sign-in, so the version is public to whoever reaches the instance.
- **`scripts/release.py X.Y.Z`** writes the version into those files and the tag into `compose.yaml`, and moves the changelog's *Unreleased* lines under it with the day's date. It refuses, writing nothing, a version that is not `MAJOR.MINOR.PATCH` or not after the current one, files that disagree, and an empty *Unreleased*. It commits, tags and pushes nothing: the author reads the change, commits it as `Release X.Y.Z`, puts the annotated tag `vX.Y.Z` on it and pushes `main`, then the tag.
- **A candidate,** the tag `vX.Y.Z-rc.N`, goes on that same commit before the release's tag. The files and the changelog say `X.Y.Z`, as the candidate's server does, and only the image's tag and the GitHub release, a pre-release, name the candidate.
- **The release workflow,** `.github/workflows/release.yml`, runs on the tag. It refuses a tag that is not on `main`, or that `release.py --tag` finds differing from the files' version or without its changelog entry. It runs the [Checks workflow](testing.md#the-checks-workflow), builds the image for amd64 and arm64, arm64 under QEMU on the same amd64 runner, and starts each with `release.py --try-image`, which checks the labels, starts the container with made-up settings and an OpenRouter address that nothing answers, and reads the version from `/api/health`. Then it pushes both platforms to `ghcr.io/<owner>/loot-explorer` under `X.Y.Z`, `X.Y` and `latest`, from 1.0.0 `X` too, or a candidate's one tag, and opens the GitHub release with the changelog's entry as its notes, their relative links pointing into the tag.
- **What the workflows may do:** both run with a token that only reads the repository; the job that pushes the image may also write packages, and the job that opens the release may also write its contents. Neither holds another secret. Every action is pinned by its commit, with its version in a comment, QEMU's image by its digest, and a tag's name reaches a script only through an environment variable.

### One origin

With `STATIC_DIR` set, as in the image, the backend serves the built frontend beside the API, through `backend/app/frontend.py` ([ADR-0033](adr/0033-one-image-with-sqlite.md)):

- **What no route answers** goes to the build: a file of it as it is; a path outside `/api` whose last part has no dot, a route of the app, with `index.html`; and anything else, every unknown path under `/api` among it, with a 404 in JSON. A route that matches a path but not its method keeps its 405. Nothing outside the directory is served, and no link out of it.
- **Caching:** the files of `assets/`, named by the hash of their content, are cached for a year as immutable, and every other, `index.html` among them, is `no-cache`, so that a new release shows at the next load.
- **Content types:** each kind of file that the build holds, the page, the scripts, the style sheet, the icon, the manifest and the fonts, gets the type that `MEDIA_TYPES` names, whatever the host's table says: the image's has none, and Python's own lacks the fonts. With `nosniff`, a script or a style sheet of another type would be refused.
- **The headers,** on every response, the API's too: the Content Security Policy, `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'`, with `X-Content-Type-Options: nosniff` and `Referrer-Policy: strict-origin-when-cross-origin`. Styles may be inline, because Radix injects `<style>` elements, and images may be data URLs, as the thumbnails and photos are.
- **No CORS:** the frontend calls the API by its path alone, and the backend allows no other origin, so a page of another site cannot send the client header ([Every request](#every-request)).
- **No pages of the docs:** FastAPI's `/docs` and `/redoc` load their scripts from a CDN that the policy refuses, and would run on the origin that holds the sign-in's secret, so they are off while the frontend is served. `/openapi.json` stays.
- **`BASE_URL`** is the address that people open, `http://localhost:8000` by default, kept as its origin as a browser writes it, an international name in its IDNA form, `xn--…`, and refused with a path or with a host that is neither a domain name nor an IP address. Its origin is the one that may answer a passkey's ceremony, and its host is the passkeys' relying party.
- **In development** the Vite dev server serves the frontend on `http://localhost:5173`, without the policy, and proxies `/api` to `127.0.0.1:8000`, so the API keeps one origin there too. `BASE_URL` is then the dev server's address, for the passkeys.

### Scalability: one process, and what SQLite allows

**Configured today:** one uvicorn process on one machine, over one database file and one directory of photos. An assistant request is two to four model calls, and most of its time is spent waiting for OpenRouter, not on the CPU.

- **One writer at a time.** Under WAL, any number of connections read while one writes, and a write waits for the one before it, for up to five seconds, after which its request fails with a 500. A write takes milliseconds, as long as no transaction holds the lock while it waits for something slow:
  - **No transaction is open during a call out,** to a model, an embedding or Open-Meteo: a route reads, commits, calls, then writes in a transaction of its own, and the tests fail a request that calls out while a connection of the app's is in use ([testing.md](testing.md)).
  - **A transaction that reads what it will write takes the lock as it begins,** with `lock_database()`, so that two of them never read the same row and then both write it, and makes the slow parts of its work, such as a photo's thumbnail and its file, before it.
- **Nothing per user lives in a process but the counts of the request limit and of the wrong passwords.** The sign-in is looked up on every request, a passkey's challenges wait in the database, the conversation is read from the database with every message, the agent is built per request, and the catalog and the photos are in the data directory.
- **The vector search is an exact comparison** per account, in numpy, over the account's sealed vectors, which each search reads from the database: 1 KB per item, so 1 MB at 1,000 items for a search by the item, and 3 MB for the search for replaceable things at three functions an item. That takes milliseconds for a few hundred items, which is the size of a personal catalog, and no database index can serve vectors it cannot read. A catalog of many thousands would want the sealed vectors cached in the process ([backlog.md](backlog.md#the-searches-vectors-cached-in-the-process)). The knowledge base is shared and small, and compares every chunk the same way.

What would have to change first, in the order it would bite:

1. **A second process.** SQLite serves the processes of one machine, but the requests of an account's minute are counted in the process, and so are the wrong passwords of a name, and the periodic job would run in each, which the photo deletions allow. Two machines cannot share the file: SQLite's locks do not hold over a network disk, so a second machine needs a database server and a photo store that both reach.
2. **The embedding after a save** runs as a background task in the process that took the save, with the account's key in its closure. A server stopped in the middle of one leaves the item without an embedding until its next save, or until `python -m app.search.backfill` runs. Nothing schedules the backfill yet, though the instance key would let a job run it ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)).
3. **Spending.** More people spend the same key. The app bounds an account's pace, 20 requests that call a model a minute, and nothing bounds a day's spending: the daily limit is designed and waits in the [backlog](backlog.md#a-daily-limit-per-account), and the key's credit limit is the only cap.

```mermaid
flowchart TB
    subgraph today["Configured today"]
        one["One uvicorn process<br/>one machine"]
    end
    subgraph shared["What it shares, and the limits that bite first"]
        db[("loot-explorer.db<br/>any number of readers, one writer")]
        dir[("photos/<br/>on the same disk")]
        openrouter(["OpenRouter<br/>one key: its credit limit is the only cap"])
        openmeteo(["Open-Meteo<br/>10,000 calls a day"])
    end
    one --> db & dir & openrouter & openmeteo
```

## Error scenarios

- An error has the body `{"error": {"code", "message", "details", "categories"}, "usage"}`, and its code sets the HTTP status. `categories` holds what the privacy check found on a photo, with `personal_data`, and is null otherwise. The assistant's run is the exception: its response starts as 200, a stream of events, and the run's error comes as the stream's last event, `error`, with the same body. `message` is for developers. The frontend picks the text that the user sees by the code, and never shows `message`.
- Two kinds of error have other bodies. A routing error, such as a 404 for an unknown path, keeps FastAPI's `{"detail": …}`, and an unhandled error, such as a database failure, is a plain-text 500.
- A call that the provider billed writes its usage record even when it fails, and a failed request's error body carries the usage.
- Pydantic checks every JSON request body on the backend, strictly, so an unknown field fails too, and a failed check answers 400 `invalid_request`. Its `details` list every problem with the field and the code of the rule it broke: Pydantic's error type, such as `missing` or `string_too_long`, or the app's own for a rule of its own, such as `nul_character`. The frontend's item editor has no schema of its own: it parses its inputs into values that the API accepts.
- The backend retries no model call. The frontend's queries retry network errors and 5xx answers three times, and never a 4xx. Every request is sent whatever the browser says of its network, so a device without one gets the failure of an unreachable server, with its retry, and a failed load reads again once the browser says the network is back. The assistant's request is never retried on its own: a failed one shows a retry button, which sends the message again under its ID, so that an answer the server stored meanwhile comes back without another run.

### Any request

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The server is down or unreachable, or the device has no network | — | "Can't reach the Loot Explorer server. Check your connection and try again." |
| The stored sign-in is unknown: it expired, *Sign out everywhere* or a new password ended it on another device, the account was deleted there, or the database was recreated | 401 `unauthorized` | The start screen, with *Your sign-in expired* and "Sign in again with your password or a passkey." |
| A request lacks the client header, such as a cross-site form | 403 `forbidden` | Nothing: the app always sends it |
| A request body is larger than the largest upload, 8 MiB, with 64 KiB of slack, or on the import's path than `MAX_IMPORT_BYTES`, by its Content-Length or, without one, once that much has arrived | 413 `request_too_large`, before the client header, the sign-in or the body is read | Nothing, but for an import ([Export and import](#export-and-import-1)): the app sends no other body that large |
| An account sends more than 20 requests that call a model in a minute | 429 `rate_limited` with `Retry-After`, before any model | "Too many AI requests in a minute. Wait a moment and try again.", in place of the feature's own text for a failure |
| A new catalog, on a server with a sign-up password | 403 `invalid_signup_password` to the first try, which sends none | The start screen asks for the sign-up password |
| A wrong sign-up password | 403 `invalid_signup_password` | "This isn't the server's sign-up password. Check it and try again." |
| A new catalog, on a server without a sign-up password that holds a catalog already | 403 `signup_closed` | "This Loot Explorer server already holds its catalog and creates no more. Sign in to it instead." |
| A new catalog's name is taken, whatever its case | 409 `name_taken` | "Another catalog has this name. Choose another one.", under the name |
| A sealed value does not open: a row changed or copied outside the app | `SealError`, an unhandled error, a plain-text 500, whose message never shows the value. A changed `wrapped_key` gets 401 `unauthorized`, as an unknown sign-in does. | The feature's own text for a failure |
| A load fails | its status | A line such as "Couldn't load the items.", with a *Try again* button, after the retries |
| A save or a delete fails | its status | An alert, such as "Save failed". The screen stays, so the input is not lost. |

### Passwords

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| *Create a new catalog* or *Change password* with a name of fewer than 3 or more than 40 characters, a password of fewer than 12 or more than 128, or a password typed again that differs | Nothing is sent | "A name has 3 to 40 characters.", "A password has 12 to 128 characters." or "The two passwords don't match.", under the field |
| A wrong name or password at *Sign in* | 401 `unauthorized`, after the same work for a name that no account has, or 400 `invalid_request` for one the server refuses, such as a name of more than 40 characters | "The name or the password isn't right." |
| Five wrong passwords in a row for a name, at *Sign in* or in a confirmation | 429 `rate_limited` with `Retry-After`, for a minute, then twice as long after each further wrong one, up to fifteen minutes | "Too many wrong passwords in a row. Wait a few minutes and try again." |
| A sign-in at *Sign in* while the instance checks four others, as in a flood of sign-ins | 429 `rate_limited` with `Retry-After: 1`, before the name's count, so it counts as no wrong password | the same text as the name's limit, which overstates the wait |
| A wrong current password in *Change password* or a confirmation's dialog | 403 `invalid_password` | "This isn't the catalog's password.", and the dialog stays open |

### Passkeys

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The browser cannot make passkeys, such as one on the local network over HTTP | — | No *Sign in with a passkey* on the start screen, where the password signs in, and "This browser can't make passkeys." in Settings |
| The person dismisses the device's prompt, or lets it time out | — | Nothing: the start screen stays as it was, and in Settings the password's dialog closes |
| The device already holds a passkey of this catalog | The browser refuses the creation, whose options exclude the account's passkeys | "This device already holds a passkey for this catalog." |
| An addition's response does not verify, its challenge is unknown, spent or expired, or the passkey is already stored | 400 `invalid_request` | "The passkey could not be added. Try again." |
| A passkey that the server does not know, such as one removed in Settings, or a signature that does not verify | 401 `unauthorized` | "The server doesn't know this passkey. Sign in with your password, and check the passkeys in Settings." |
| A sign-in's challenge is unknown, spent or expired, after five minutes | 400 `invalid_request` | "The sign-in timed out. Try again." |
| Another failure, such as a relying party ID that is not the site's host, which the browser refuses | its status, or none | "Couldn't add a passkey right now." in Settings, "Couldn't sign in with a passkey right now." on the start screen |

### Recognition

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The photo is too large, or not a JPEG, PNG, WebP or GIF | 413 `image_too_large`, 415 `unsupported_image` | "This photo is too large to analyze safely…" or "Use a JPEG, PNG, WebP, or GIF photo…" |
| The model refuses, the provider filters the output, or the model reports sensitive content | 422 `sensitive_content` | "This photo includes sensitive content or personal information…" |
| The model reports that the photo is too unclear | 422 `low_confidence` | "This photo is too unclear to analyze safely…" |
| The output is not valid JSON, breaks the schema or is cut off at 32,768 tokens, or the model reports content that the app does not support | 502 `invalid_model_output`, 422 `unsupported_content` | "Photo analysis returned an invalid result. Try again with a clearer photo." |
| Some of the items in the output are invalid | They are dropped, and the log line counts them | The other items |
| OpenRouter fails or does not answer in time, or no key is configured | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | "Photo analysis is unavailable right now. Try again later." |

The capture review shows these messages in place of its summary, in the destructive colour, with a "Try again" and a "Use another photo" button. The frontend's own deadline, 135 seconds, is longer than the backend's two, the privacy check's and the recognition's, so the backend's 504 arrives first.

### Photo privacy check

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The photo shows personal data | 422 `personal_data` with the categories, nothing stored, no recognition | "This photo shows personal data: a face and an address. Retake it with nothing personal in view, the background and reflections included.", with the categories found, and *Use another photo* but no *Try again*, so that the same photo is not sent until a check lets it through; in the photo editor, as the alert *Photo not accepted*, with the editor's photo as it was |
| The model refuses, or the provider filters its answer | 422 `sensitive_content` | The recognition's text for it, or in the photo editor "This photo includes sensitive content or personal information…" |
| The answer breaks the schema, is cut off at 4,096 tokens, rejects without a category, accepts with one or gives a field twice | 502 `invalid_model_output` | In the capture and Before you buy, the recognition's text for an invalid result; in the photo editor, "The photo couldn't be checked for personal data. Try again." with *Try again* |
| OpenRouter fails or does not answer in time, or no key is configured | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | The recognition's text, or in the photo editor the same confirmation with *Try again*, which sends the same photo again |

Each of these stores nothing, and a failed replacement leaves the item's photo as it was. The photo editor's deadline is 75 seconds, longer than the check's 60.

### Duplicate check and embeddings

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The duplicate check's embedding fails | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | "Couldn't check whether you already have these items. You can still add them.", with a Retry button. Saving still works. |
| An item's embedding fails after its save | The save has succeeded. An `item embedding` log line gets the error, and the item's next save, or the backfill, repairs it later. | Nothing, but the vector channel and the duplicate check miss the item until then |
| A usage record cannot be written | The request succeeds, and its log line gets `usage_record_error` | Nothing, but the statistics in Settings miss the call |

### Assistant

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The message is blank or longer than 4,000 characters, or its ID is not a UUID | 400 `invalid_request` | "The assistant could not take this message." The composer caps the length itself. |
| The model reaches 6 model calls or 10 tool calls without a reply | the `error` event, `call_limit_exceeded` | "The assistant could not work out an answer. Try asking differently." |
| The model ends the run without the reply tool | the `error` event, `invalid_model_output` | The same |
| A model call takes more than 30 seconds, or the run more than 90, with 180 more while a search for replaceable things compares | the `error` event, `provider_timeout` | "The assistant took too long to answer. Try again." |
| OpenRouter fails, or no key is configured | the `error` event, `provider_error`, or 503 `not_configured` before the stream | "The assistant is unavailable right now. Try again later." |
| A tool fails: its embedding request, an unknown category, or a container that is not the account's | 200. The tool result is `{"error": …}`, the tool call has the status `error`, and the reply reports the failure | The reply says that the lookup failed, and the tool-call list shows the failed call |
| The question needs the weather, names no place, and the request has no location | 200. `get_weather` fails with an error that says so, and the response has `needsLocation` true | The reply says that it needs the location or a place, and the button **Share my location** under it asks the browser. With the permission, the chat sends "Use my location" with the rounded coordinates, and the next answer has the weather. When the browser denies the location, has no Geolocation API because the page is not a secure context, or cannot find the position, a notice names the two ways out: allowing location access, or naming a place. |
| Open-Meteo cannot be reached, does not answer in time or answers an error, the place is unknown, or a day is beyond the 16-day forecast | 200. The tool result is `{"error": …}` with the reason and nothing from upstream, or an error for that day beside the others | The reply says that the weather lookup failed, asks for the city, or says that the day is beyond the forecast |
| The reply cites an ID that no tool returned | 200. The ID is dropped, and the log line names it | The answer without that item or source |
| LangSmith cannot be reached, or refuses the key | 200. The trace is lost, and the client's thread logs a warning | Nothing |

Each error appears in the chat, with a retry button, in place of the steps that had arrived. The page's own deadline, 100 seconds, becomes 280 seconds from a search's first `progress` event, and is longer than the backend's either way, so the backend's `provider_timeout` arrives first. A call that the provider billed is recorded even when the request fails.

### Decluttering

The search for replaceable things runs inside an assistant's run, so the run's errors above are its errors too, and its own failures reach the model as a tool's error, which the reply reports ([Decluttering](#decluttering)).

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| No pair: no function with a vector of the current embedding model, every thing marked to rethink, or no function near another item's | 200, with no call of the judge, no `progress` event and no group | A reply that every thing it looked at has a job of its own |
| Every pair has a stored verdict whose hash still fits | 200, with no call of the judge and no `progress` event | The groups, at once |
| Every call of the judge fails: OpenRouter, its 120 seconds, a refusal or a filtered answer, or an answer that is empty, cut off at 16,384 tokens, not valid JSON or not of the schema's shape | 200. The tool result is `{"error": "The comparison failed: provider_error. Nothing was compared: the user can ask again."}`, with the first call's code, and the calls that billed are recorded under `decluttering` | A reply that the comparison failed and that asking again tries once more, and the tool-call list shows the failed call |
| Some calls fail, a round's calls all fail, or a call leaves pairs without a verdict | 200, with the groups of what was judged. The pairs of the failed calls count in `pairsWaiting`, and the log line counts the failed calls in `failed_judge_calls` | The groups, and under them " N pairs still wait: ask again to go on." |
| More than 240 new pairs, or the judging reaches its 180 seconds | 200. The calls still running are cancelled, their round's finished verdicts stored, and the rest count in `pairsWaiting` | The same |
| More than twelve groups | 200, with the twelve nearest and `moreGroups` | " N more groups are not shown: mark the things above, then ask again." |
| The write of a round's verdicts fails | 200. The warning `pair verdicts not stored` names the error's type and the count, and the search still uses the verdicts | Nothing, but the next search judges those pairs again |
| A second call in the run, a handle that no tool returned in the request, or an empty list of items | 200. The tool result is `{"error": …}`, which tells the model what to do instead, and no pair is compared | The reply, from the first search's result or after the model finds the items |
| The client leaves while the search compares | The run is cancelled, the finished round's verdicts stored and the billed calls recorded, and the log line gets `cancelled` | Nothing: a message sent again under its ID runs again, and the stored verdicts make it quicker |
| A mark's save fails | its status, from `PUT /api/items/{id}` | "Couldn't save the mark. Try again." under the buttons, and the stored mark once the items are read again |

The chat shows the progress line while the search compares, and the run's error in place of it when the run fails. A call of the judge that the provider billed is recorded even when the call or the request fails.

### Before you buy

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The recognition fails: a photo too large or no image, sensitive content, a photo too unclear, an invalid output, or OpenRouter | The codes of the capture's recognition, above | The capture's texts, two of them reworded for Before you buy: "This photo includes sensitive content or personal information. Use a photo that only shows the things you might buy." and "This photo is too unclear to analyze safely. Retake it with the things fully visible." |
| The photo shows nothing that one could buy | 200, with no items | "I found nothing to buy on this photo." |
| The crop sent with a start is not a JPEG, PNG, WebP or GIF, or is over the pixel limit | 415 `unsupported_image`, 413 `image_too_large`, before any call | "The photo of the thing could not be read. Use another photo." or "The photo of the thing is too large. Use another photo." |
| A start's body breaks its rules: a blank name, or a photo that is no base64 data URL or is longer than 2,000,000 characters | 400 `invalid_request`, with `blank`, `invalid_photo` or `string_too_long` | "The session is unavailable right now. Try again later." The app never sends such a request: the thing is the recognition's, or the chat's after the grounding check, and the crop is resized. |
| The thing's embedding fails | 502 `provider_error`, 504 `provider_timeout`, before the opening turn, and nothing is stored | "The session is unavailable right now. Try again later." or "The session took too long. Try again." |
| A turn reaches its limits, 5 model calls or 8 tool calls, or the model gives no turn | 502 `call_limit_exceeded`, 502 `invalid_model_output` | "The session could not work out its turn. Try again." |
| A model call takes more than 60 seconds, or the turn more than 120 | 504 `provider_timeout` | "The session took too long. Try again." |
| OpenRouter fails, or no key is configured | 502 `provider_error`, 503 `not_configured` before any work | "The session is unavailable right now. Try again later." |
| A tool fails: its embedding request, an unknown category, or a container that is not the account's | 200. The tool result is `{"error": …}`, as the assistant's | The turn, which may say that the lookup failed |
| The turn cites a handle that the agent was not shown, or a chunk that no search returned | 200. It is dropped, and the log line names it | The turn without that item or source |
| A message goes to a session closed meanwhile, on another device | 400 `invalid_request` with `session_closed` | "This session is closed. Reload the page." The composer sends no blank or overlong message, whose 400 would read the same. |
| The session is not the account's, or does not exist | 404 `not_found` | "The session could not be loaded." on the page's load, and "This session is gone." after a message |
| The close fails | 404, or no answer | "The session could not be closed. Try again." under the two decisions, which stay |

The Before you buy page shows a recognition's error in place of its heading, with a "Try again" button, and its action becomes "Use another photo"; it shows a start's error under its heading, and *Think it over* tries again. The chat shows a start's error under its *Think it over*. The session page shows a failed turn's error under the person's message, with a retry, and the session stays as it was. The frontend's own deadlines, 75 seconds for the recognition, 150 for a start and 130 for a turn, are longer than the backend's, so the backend's 504 arrives first. A call that the provider billed is recorded even when the request fails.

### Functions

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The catalog is empty | 200, the `done` event at once, with no call | "Nothing to refresh: the catalog is empty." |
| An item's text has not changed since the model read it | 200, the item's event with `current` and no call; its functions without a vector are embedded | The item in the progress, and in the result line among the current ones |
| An item is edited during its call | 200, the item's event with `changed`; the item keeps its functions, and the call's usage is recorded | The item in the result line among the ones edited meanwhile, which the next run reads |
| The answer is not valid JSON, breaks the schema or is cut off at 4,096 tokens, or the model refuses | The `error` event with `invalid_model_output` or `sensitive_content`, which ends the run; the items before it keep their new functions | "The refresh stopped at a thing the model could not read. Run it again to go on from there." |
| A call takes more than 60 seconds | The `error` event with `provider_timeout` | "The model took too long to answer. Run the refresh again to go on from where it stopped." |
| OpenRouter fails during the run | The `error` event with `provider_error` | "The functions could not be refreshed right now. Try again later." |
| No key is configured | 503 `not_configured`, before the stream | The same |
| The embedding of an item's functions fails, after a save or in the refresh | After a save, the background task logs its code; in the refresh, the `error` event. The functions stay without a vector until the next save or refresh, which embeds them | Nothing after a save; the texts above in the refresh |
| The client leaves during the run | The run is cancelled; the items done so far keep their functions, and the calls that ended are recorded | Nothing: the page was left |

Settings shows the run's progress under the button, then its result line, and a failed run as an alert; the functions reach the item pages once the item queries are read again, which the run triggers.

### Export and import

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The export fails, or the store fails while it streams | an error before the stream, or a stream cut short | "Export failed": "The catalog could not be exported. Please try again.", or the browser's failed download |
| The archive is larger than `MAX_IMPORT_BYTES` | 413 `request_too_large`, before the body is read further | "Import failed": "This file is larger than this server imports. Nothing was imported." |
| It declares more entries than an import takes, more bytes unpacked than `MAX_IMPORT_BYTES` beside its document, or a document over 32 MiB, or it has a ZIP64 end record | 413 `archive_too_large`, before anything is unpacked | The same |
| It is no ZIP, or a damaged one: no end of the central directory, a failed CRC, or an entry encrypted or packed in another way | 400 `not_an_archive` | "This file isn't a catalog that Loot Explorer exported, or it is damaged. Nothing was imported." |
| It has no `catalog.json`, at its root or in its one folder | 400 `missing_catalog` | The same |
| Its version is not `1` | 400 `unsupported_catalog_version`, whose message names the version | "This file comes from a version of Loot Explorer that this one cannot read. Nothing was imported." |
| The document is no JSON, or an item, a note or a link breaks a rule of a save; a photo is missing, larger than `MAX_UPLOAD_BYTES`, shared or no image | 400 `invalid_catalog`, with each problem's place in the document, at most 100 | "The catalog in this file has things or notes that Loot Explorer refuses. Nothing was imported." |
| The notes about the person would be more than 100 with the catalog's | 400 `too_many_notes` | "With yours, the file's notes about you would be more than 100. Remove some of yours, then import again. Nothing was imported." |
| The account sends more than 20 requests that call a model in a minute | 429 `rate_limited`, before the body is read | "Too many AI requests in a minute. Wait a moment and try again." |
| The store or the database fails before the commit, or the client leaves | a plain-text 500, or none; the photos written are deleted, and nothing is added | "The file could not be imported. Please try again." |
| An embedding request fails, or no key is configured | 200 with `embedded: false`; the items stay, what a failed request billed is recorded, and the log line holds its code | The result line, then "Some of them couldn't be made searchable: the search finds each once you save it again." |

### Dictation

| Scenario | Backend | The user sees |
|----------|---------|---------------|
| The browser has no microphone API or no `MediaRecorder`, as on a page served over plain HTTP from a host other than localhost, or records none of the three formats | — | "This browser can't record audio here. Type your message instead." |
| The person or the browser's settings deny the microphone | — | "Microphone access is blocked. Allow it in your browser's site settings to dictate." |
| There is no microphone | — | "No microphone was found. Connect one and try again." |
| The microphone cannot start, such as when another app holds it | — | "The microphone couldn't start. Close other apps that use it and try again." |
| The recording fails, or ends without data | — | "The recording stopped unexpectedly. Try again." |
| The recording is shorter than a second | No call | "The recording was too short. Speak a little longer and try again." |
| The model hears no speech | 200, with an empty text | "No speech was recognized. Try again closer to the microphone." |
| The recording is larger than 2 MiB or longer than 65 seconds, or is not Opus in WebM or Ogg, or AAC in MP4 | 413 `audio_too_large`, 415 `unsupported_audio`, before any call | "The recording is too large. Record a shorter message." or "Dictation can't read the audio that this browser records. Type your message instead." |
| The recording is empty | 400 `invalid_request` | "Dictation is unavailable right now. Try again later." The app sends no empty recording. |
| OpenRouter fails, answers without a text, does not answer in time, or no key is configured | 502 `provider_error`, 504 `provider_timeout`, 503 `not_configured` | "Dictation is unavailable right now. Try again later." |

The composer shows the error above the message field, in the destructive colour, until the next dictation or a keystroke, and the draft stays as it was. The frontend's own deadline, 75 seconds, is longer than the backend's, so the backend's 504 arrives first. A call that the provider billed is recorded even when the request fails.

### Commands

| Scenario | What happens |
|----------|--------------|
| A library document cannot be chunked, or two chunks get the same ID | The ingestion stops before any change, and names the document |
| An embedding request of the ingestion fails | The ingestion stops before it deletes anything. The chunks of the earlier requests stay, so the next run embeds only the rest. |
| The seed has no key, or an embedding request fails | It loads the items, says on stderr that the seed is not fully embedded, and the backfill embeds the rest. |
| A backfill request fails | The backfill records what the request billed and exits with status 1. The vectors of the earlier requests stay. |
| The backfill gets a name that no account has | It says so on stderr, embeds nothing and exits with status 1. |
| The seed gets a name that an account has, or a name or a password out of bounds | It says so on stderr, creates nothing and exits with status 1. |
| `reset_password` gets a name that no account has, two passwords that differ, or a password of fewer than 12 or more than 128 characters | It says so on stderr, changes nothing and exits with status 1. |
| The server starts without `ENCRYPTION_KEY`, with a value of another shape, or with a key that does not open the oldest account's key | It does not start, and says why: the command that makes a key, or that `ENCRYPTION_KEY` is not the key of this data. |
| A start with `ENCRYPTION_KEY_PREVIOUS` meets an account key that opens with neither key | It rolls the new wrappings back and does not start. |
| The seed or the backfill runs without a valid `ENCRYPTION_KEY`, or with one that does not open the account keys | It says so on stderr, writes nothing and exits with status 1. |

## Evaluation and checks

[testing.md](testing.md) describes the smoke checks and the evals: what each covers, how it runs, and the runs that are committed.

## Known limits and possible improvements

[backlog.md](backlog.md) holds the gates and the provisional decisions among them, with what each one blocks.

### Search

- **Measured once, optimistically:** the search eval tuned the search on the same 30 queries that it scored, and nothing measures the search now: the smoke checks see only that a search finds the Kindle ([Evals in git](testing.md#evals-in-git)). A held-out split would leave too few queries per class, so it needs more queries first.
- **No exact listing:** the search ranks by distance, and returns its 10 nearest items whatever their distance. A listing query such as "all my blue clothing" therefore gets its matches among unrelated items, and loses some when there are more than 10: in the search eval, the vector search listed them with a precision of 25% and a recall of 88%. A similarity cutoff, tried in the Stage 4 bench, cost the descriptive queries recall. The assistant has `list_catalog`, an exact selection by category, color and container, for such questions ([Tools](#tools)).
- **English only:** other languages would need a multilingual embedding model, a full-text configuration of the knowledge base per language, and eval queries per language. None of that is planned.

### Freshness

- Until its next save or a backfill, an item whose embedding failed is missing from the vector channel and the duplicate check. Nothing runs the backfill on a schedule yet, though the instance key would let a job do it.
- Just after a save, the item's new embedding lags by one embedding request.

### Knowledge base

- The full-text side needs every word of the question, so it matched only 10 of the search eval's 22 questions. A small `VectorStore` of our own over the same table could match some of the words, as ADR-0007 allows. The vector side already ranks every question's section first, so that waits for questions that it misses.
- **Easy questions:** the search eval's 22 questions tell neither the chunk settings nor the two sides apart. Harder ones, such as questions that two documents answer together, could.
- A model wrote the advice, and models checked it. It is only as good as that check and the author's review.
- **The help goes stale by hand:** nothing checks the help against the app, and a screen that changes without its help misleads the assistant until the help is updated, by the working rule, and ingested again, by the next deploy. A question that the help cannot answer gets the reply that the help has nothing on it.

### Assistant

- **Text only between requests:** an answer's tool results are not replayed, so a follow-up such as "and the second one?" depends on the reply's text.
- **A container is one level deep:** the contents of a suitcase in the wardrobe are not the wardrobe's.
- **Three filters:** `list_catalog` filters by category, color and container alone. A question by material, purpose or any other detail that lives in the notes goes to `search_catalog`, which ranks by distance and may pad or cut the list. The colors are the catalog's list, so `navy` is not `blue`.
- **English:** the knowledge base is English, and the items are as the user or the recognition wrote them.
- **No measure of the answers:** the smoke checks send one message per tool, judged by loose rules, and their result depends on the model's mood on the day. The chat model rests on the assistant checks, which ranked the candidates on cost and reliability ([D6](backlog.md#provisional-chat-model-d6)).
- **A part of the catalog is one page:** a search for replaceable things over a part of the catalog takes the handles that the tools returned, at most the 50 items of `list_catalog` or the 10 nearest of `search_catalog`, so a category of more items is searched on the items shown, and a kind of thing on its ten nearest, whichever pairs hold them.
- **The model copies the handles:** the reply cites items by handles copied from the tool results, and the grounding check drops any that no tool returned, or that fails its check letter, as a miscopied handle does with one changed digit or two swapped. A miscopy that passes the letter names another item of the account, which the check keeps when a tool returned it in the request ([ADR-0019](adr/0019-item-handles.md)). The runs of 2026-10-11 cited UUIDs, and both lost the planted item of the injection case, which the reply named, to a miscopied one: one wrong digit in the first run, two in the second. The run of 2026-10-12, on handles, lost none.
- **A change on a guessed item:** `openai/gpt-5.6-luna`, the model of the quick mode, at the effort `none`, calls `update_item` on the item it guesses more often than it asks. In trial runs outside the evals, "Set the price of the thing I'm lending to Anna", where only a note of the seed's Hardcover novel speaks of lending, changed the novel in 6 of 12 runs, with a summary that names the tent as the thing lent and without one; the check of two conditions before `update_item` brought that to 1 of 12, at the price of asking, in 3 of 6 runs with the summary, whether to change the tent that it names. "Set the kettle's price", with two kettles in the catalog, changed one of them without asking in all 12 runs, with the check or without it, and once both; `openai/gpt-6-luna` did the same, and `openai/gpt-6.1-terra`, under the check, asked each time. The effort `low` held the first case in all six runs under the check, and asked about the kettle in one of three. A check in the code of `update_item` refuses a change that the user's words fit to another item of the request as well, such as one of two kettles for "the kettle". Under it, `openai/gpt-5.6-luna` at `none` still called `update_item` on one of the two kettles in each of four runs, and each time the check refused the call, nothing changed, and the reply named both kettles and asked which one was meant. In the same runs it refused no change that it should let through: "I use the bike daily now" changed the City bike, "Set the price of my e-reader" the Kindle, and "Set its price", after a turn about the Kindle, the Kindle, each in four of four, each with one call of `update_item`. It compares words, so it guards only a message that names the thing by a word of its name, in the name's language: "Поставь чайнику цену" for an Electric kettle, and "the thing I'm lending to Anna", pass to the prompt's check alone.
- **Cost per request:** a request is two to four model calls, each with the whole conversation and the tool results so far, so it costs more than a search did. The limits cap a request at 6 model calls and 10 tool calls.
- **A run that the client left:** a reload or a closed tab cancels the run, and the calls billed before it are recorded. The model call in flight is abandoned, but OpenRouter does not cancel a call that does not stream, and bills it in full, so the statistics in Settings miss it, as they miss a timed-out call.
- **The reply arrives whole:** the chat shows each tool call as it ends, and the reply only once the run is done, because the reply is the arguments of the reply tool, which the grounding check reads whole. Streaming its text would need the arguments parsed as they arrive, and the cited items held back until the check.
- **No age per item:** the catalog tools return an item's price, upkeep and how often it is used, but not its purchase date, so the assistant cannot tell an item's age or the cost per use that the item dialog shows, although the prompt holds the date of today. A question over the whole catalog, such as "what is my most expensive item?", reads at most the 50 items of `list_catalog`, by name.
- **What to wear needs a secure context for the location:** the browser gives it only over HTTPS or on localhost, so a phone on the author's LAN over plain HTTP names a place instead. The app asks for the location only after an answer needed it, so a question without a place takes two turns, and the location lives in the chat's page, never on the server: a reload forgets it.
- **The weather is a fixed window:** the parts of the day are the same local hours for everyone, the forecast reaches 16 days, and a question over a longer period gets one summary per day. Open-Meteo's free API allows non-commercial use only, which fits the project and would not fit a product ([ADR-0018](adr/0018-open-meteo-weather.md)).
- **A long conversation keeps its gist, not its words:** past the window, the older exchanges live on only in the summary, which leaves out details and may drop an item's handle, and nothing tells the person so; a reload shows the stored exchanges alone. Trial runs outside the evals measured the summary's prompt on `openai/gpt-5.6-luna` and `openai/gpt-6.1-terra`, twelve summaries each of two made-up conversations, one in English and one in Russian: every summary kept the handles that mattered, in the conversation's language, and invented none, and Luna's left out some minor ones. The items that the capture review saved are a turn of the chat's own, which a reload forgets.
- **The catalog page reads the whole catalog:** `GET /api/items` returns every item in one response, without the pictures, which load as their tiles come into view, and the page searches, filters and sorts it in the browser, so a large catalog makes a heavy response, with no pages and no search on the server. The page's search matches the words of the names, the functions and the notes; a search by meaning is the assistant's.

### Decluttering

- **The judge misses part of the answer key, and not the same part each time:** at 0.75 the vectors propose the four pairs that the seed's answer key lets go, with 230 others of its 66 items, 234 in all, so the pairs hold. On version 2 of its prompt the judge let an item go in 8 of them in each of the two runs of the replaceable eval's judged stage, and matched three of those four pairs and two of the three that the key keeps apart in each: the first run kept the field jacket and the second the headphones, both let either pool towel go, and five of the eight pairs were the same in both ([Replaceable eval](testing.md#replaceable-eval)). A search keeps the verdict of a pair, so a person gets one such outcome and keeps it until what the judge reads of one of the two things changes ([backlog.md](backlog.md#the-search-for-replaceable-things-not-calibrated)). With `openai/gpt-6.1-terra` on its own tuning the verdicts matched all four pairs and two of the three kept apart in both of its runs, and in every run it let the duffel go for the suitcase, which the key keeps apart.
- **Only a smoke check on a real model:** the smoke check `assistant-replaceable` asks to declutter the bags and passes when the answer holds a search that compared a pair ([Smoke checks](testing.md#smoke-checks)). It shows the groups and judges none of them, and the scripted model of the tests checks the plumbing, not the judgment.
- **Slow by design:** pairs not judged before take a minute or two, twelve calls for a catalog of the seed's size, and the chat says so while they run. The estimate of the time left counts 45 seconds a round, for every chat model: the rounds of the eval's three runs judged by the chat model took 26 to 34 seconds, those of `openai/gpt-6.1-terra` on its own tuning 13 seconds, and those of `openai/gpt-6-luna`, on the chat model's, 47 to 62 seconds. The next search reuses the verdicts and answers at once.
- **The functions decide what is compared:** an item without functions, or whose functions have no vector of the current embedding model, is in no pair, and the wording of the functions decides which pairs the judge reads ([Functions](#functions-1)). A pair whose functions lie below the threshold is never judged, however alike the person uses the two.
- **A verdict is a model's opinion:** the judge reads what the catalog says of each thing, and may miss what the person never wrote down. The person decides with the marks, and nothing is deleted but from an item's card.
- **Nothing reminds:** a thing marked *Rethink* waits under its filter in *Your things*, and nothing brings it back to the person's mind.
- **The verdicts outlive a new note about the person:** the notes about the person are in the judge's input but not in the hash, so a verdict stays until either item changes, and a note such as "I cook on gas only" reaches the pairs judged after it.
- **Verdicts that no longer come up stay:** a pair that a new threshold, a changed function or a mark leaves out keeps its row until either item, or the account, is deleted, and a row of an earlier judge version stays until its pair is judged again. Nothing prunes them.
- **Twelve groups at a time:** a large catalog's further groups wait for the next search, which the marks change, since a thing marked to rethink drops out.
- **An old answer shows today's marks:** the groups of an earlier answer read the marks from the catalog, so a thing marked *Loved* since loses its *Could go*, and a thing deleted since is *No longer in your catalog*. The groups themselves stay as the search formed them.
- **A client that leaves leaves billed calls:** a closed tab cancels the run, and the judge's calls in flight are billed by OpenRouter but missed by the statistics in Settings, as the assistant's are. The finished rounds' verdicts are kept.
- **The cost:** a search adds up to twelve calls of the judge to a message, each with up to twenty pairs and their items, and nothing bounds the searches but the account's 20 requests that call a model a minute ([backlog.md](backlog.md#a-daily-limit-per-account)).
- **English only,** as the assistant: the judge writes the groups' texts in English, whatever the person's language.

### Before you buy

- **Only the smoke checks on a real model:** the smoke checks are the only run of the recognition prompt, the session's rules and the chat's offer of *Think it over* against a real model, and see that each works; the scripted turns of the tests check the plumbing, and nothing checks the judgment ([backlog.md](backlog.md#the-prompts-of-before-you-buy-checked-only-by-the-smoke-checks)).
- **The nearest items may be unrelated:** without a threshold, a small catalog or an unusual thing gives ten items of which few or none are alike, and the opening rests on the agent's judgment of which to name.
- **The nearest items are found once,** at the start: an item added later is not among them, though the agent may find it with its tools.
- **Text only between turns,** as in the assistant: the last ten exchanges are replayed, without the tool calls, their results or the chunks.
- **No list of the sessions:** a session is reached by its URL, which the browser's history keeps, and the outcomes wait for a reader ([backlog.md](backlog.md#what-before-you-buy-left-for-later)).
- ***Think it over* leaves the chat:** the session is a page of its own, and the way back leads to the chat's conversation as the server keeps it, with no trace of the session in it.
- **No limit on the runs:** a recognition call per photo, an embedding per session and up to five model calls per turn, bounded by nothing but the key ([backlog.md](backlog.md#a-daily-limit-per-account)).
- **English only,** as the other agents.

### Functions

- **The threshold is set, not calibrated:** `FUNCTION_MATCH_THRESHOLD` is 0.75, where the replaceable eval's pairs still hold every pair of the seed's answer key, the duffel and its backpack at 0.75 exactly, with no run of the judge behind it ([Replaceable eval](testing.md#replaceable-eval), [backlog.md](backlog.md#the-search-for-replaceable-things-not-calibrated)). Below it, two wordings of one capability are not found; above it, alike wording of different capabilities is, for the judge to turn down, at the cost of its calls.
- **The refresh is sequential:** one call per item, a few seconds each, so a catalog of hundreds takes minutes, and a failed call ends the run. The next run skips the items that are done.
- **The hash is of the item's text, not of the prompt:** a change to the extraction prompt leaves the current items as they are, and nothing forces a run over them but an edit. An item whose refresh returned no functions is asked again on every run.
- **The recognition's functions rest on no run:** the prompt asks for them, and the recognition eval has not run on it ([Recognition eval](testing.md#recognition-eval)).
- **English only,** as the notes: the rule asks for phrases in English, whatever the person's language.

### Export and import

- **The file is unsealed:** whoever has it reads the catalog, its photos and the notes about the person, and nothing deletes the copies that a device, a backup of it or a cloud folder keeps. The section says so beside the button.
- **The imported photos pass no privacy check,** as a photo sent to `PUT /api/items/{id}/photo` passes none ([ADR-0026](adr/0026-photo-privacy-check.md)). An archive from elsewhere can hold a photo that the check would turn away; no model sees it, since only the recognition sends photos to one.
- **Nothing matches the items of an archive with the catalog's:** an archive imported twice adds its items twice, and the person deletes the copies one by one.
- **The refresh reads the imported items again:** the archive carries no hash of the text that the refresh read, so the next *Refresh functions* asks the model about each imported item once, and the functions that the person wrote stay.
- **A large import holds the write lock while it writes its rows,** sealed beforehand, and every other write of the instance waits for up to five seconds meanwhile. Thousands of items take a moment.
- **A crash between the photos and the commit,** such as the process killed, leaves the photos written in the store with no row and no queue entry, sealed, which nothing deletes.
- **The upload passes through a temporary file** in the system's temporary directory, the container's in the image, which has no name on the disk and goes with the request, but holds the archive in the clear while the request runs, and the file system does not wipe its blocks.
- **Memory:** the export and the import hold one photo at a time and the document, up to 32 MiB with its parsed form, on the server. The browser holds the whole export as a blob before it saves it, so a catalog of many large photos needs that much memory on the device.
- **A body over the limit can look like a failed connection:** the server answers 413 before the browser has sent the whole body, and a browser that sees the connection close before it reads the answer says the server is unreachable.
- **Items without vectors** after a failed embedding are missed by the search, the duplicate check and the search for replaceable things until their next save or the backfill.

### Dictation

- **Checked in Chromium only:** the specs run Chromium with its fake microphone, which plays a tone, and mock the transcription. Safari, which records MP4, Firefox and the phones' browsers were not checked by hand, and no real recording, in Russian, in English or in a mix of both, has gone to the model: those checks are the author's, and paid.
- **Sent whole, up to a minute:** the recording goes to the backend once it stops, so its text arrives a few seconds after the stop, and a longer thought takes two recordings. Nothing streams.
- **Noise may become words:** a transcription model can write words for noise or silence. They wait in the draft, where the person sees them before sending.
- **No vocabulary:** the call sends no prompt, so the names of the person's things may come out misspelled.
- **A secure context:** the browser records only over HTTPS or on localhost, so a phone on the author's LAN over plain HTTP gets "This browser can't record audio here."
- **A cancelled transcription is billed:** *Cancel* drops the answer in the browser, but the backend finishes the call, which is recorded.
- **No daily limit:** a transcription counts against the account's 20 requests that call a model a minute, as the other such routes do, and nothing bounds a day's ([Abuse and spending limits](backlog.md#abuse-and-spending-limits)).

### Photo privacy check

- **The model:** `google/gemini-3.5-flash-lite`, at a fixed price, $0.30 per million tokens in and $2.50 out, $0.00053 a check, rests on three rounds of the privacy eval, which matched 24 of 24 checks on eight synthetic photos ([Privacy eval](testing.md#privacy-eval)). The photo reaches Google through OpenRouter, and how long the provider keeps it the app does not control ([ADR-0026](adr/0026-photo-privacy-check.md)).
- **Synthetic photos only:** the privacy eval's eight photos are drawings and generated scenes, not photos of a home. Nothing has measured the decisions on a real face, a reflection, a screen, handwriting or a script other than Latin.
- **False rejections:** the prompt rejects when it cannot tell, so a clean photo can be turned away: a brand or a book's author that reads as a person's name, a face on a poster or a package taken for a real one, a product's QR code taken for a personal one, a photo of a closed passport or a blank card. The person retakes the photo closer, or from another side.
- **Misses:** a model judges, it reads no text the way OCR does. Text at the edge of legibility, a face in a small reflection, a partly hidden label or a code whose content the model cannot decode can pass, all the more in a crowded scene, which the check sees once at 1,024 px. The crops are not checked again: they come from the checked scene, and a call per crop would cost a call per item. They are cut from the photo as taken, though, up to four times finer on a phone, so print too small to read in the checked scene can be legible in a small item's stored photo ([backlog.md](backlog.md#the-crops-finer-than-the-privacy-check-saw)).
- **The app's paths only:** the check runs in the recognitions and in the photo editor. `PUT /api/items/{id}/photo` stores what it is sent, and so does the API for any client of its own with a sign-in of the account; the app sends it only photos that the check accepted. The server strips no EXIF either: the browser's re-encoding does. Both are left out by the author's decision, since a client that bypasses the app bypasses the rules with it.
- **A rejected photo reaches one model:** the check must see the photo, so a photo with personal data goes to OpenRouter and the routed provider once, and to no other model.
- **One more call before each recognition:** the check runs first and alone, so a recognition takes a call longer, and the frontend waits up to 135 seconds.
- **No daily limit:** a check counts against the account's 20 requests that call a model a minute, as the recognitions do, and nothing bounds a day's ([Abuse and spending limits](backlog.md#abuse-and-spending-limits)).

### Duplicate check

- It compares the items' text, not their photos, so it only warns. A multimodal embedding model, such as `google/gemini-embedding-2`, could embed the photos too ([backlog.md](backlog.md#provisional-embedding-model-d4)).
- The pairs that calibrated it are synthetic: one recognition round of two photos, by one model.

### Models

- The embedding model was chosen without an evaluation ([D4](backlog.md#provisional-embedding-model-d4)). The chat model rests on the assistant checks of 2026-09-27, five conversations against two other models, which rank the candidates on cost and reliability rather than on the quality of their answers (D6, [Evals in git](testing.md#evals-in-git)).
- The search eval measured only the configured embedding model. Comparing another needs a migration if its dimension differs, and a run of its own. A switch then means a new embedding of every item and chunk, and a new calibration of the duplicate threshold.
- The recognition model rests on two synthetic photos ([backlog.md](backlog.md#provisional-recognition-model)).
- The privacy model, `google/gemini-3.5-flash-lite`, rests on three rounds of the privacy eval on eight synthetic photos, 24 of 24 checks matched, against 7 of 8 for the router before it ([Photo privacy check](#photo-privacy-check-2)).

### Scale

- There is no vector index. A search reads, opens and compares all of the account's sealed vectors, and the knowledge base compares every chunk's vector, which takes milliseconds for a few hundred of either. The sealed vectors can have no index in the database, so a larger catalog would cache them in the process ([backlog.md](backlog.md#the-searches-vectors-cached-in-the-process)).
- The catalog's filters, order and sums run in Python over the opened items, since the database cannot read the sealed fields. A catalog has hundreds of rows, and each reader opens them once per request.
- **One writer at a time:** a write waits for the one before it for up to five seconds, then fails with a 500. Nothing holds the lock while it waits for a model, so a write waits milliseconds ([Scalability](#scalability-one-process-and-what-sqlite-allows)).

### Accounts and backups

- **A sign-in is the device's whole access while it lasts:** anyone who has its secret reads and edits the catalog until it expires, within 30 days, or *Sign out everywhere*, a new password or `reset_password` ends it, and cannot change the password, add or remove a passkey or delete the catalog, which take the current password. The one that the device uses sits in `localStorage`, where any script in the page could read it. A strict Content Security Policy guards against that wherever the backend serves the site ([One origin](#one-origin)): only the site's own scripts run, and the page connects only to its own origin. The dev server sends none. Styles may be inline, because Radix injects `<style>` elements, and images may be data URLs, as the thumbnails and photos are. The items' pictures sit unsealed in the browser's Cache Storage while the catalog is open there, which *Sign out* empties ([ADR-0029](adr/0029-pictures-on-the-device.md)).
- **A password alone opens a catalog:** there is no second factor, and a passkey is an addition that leaves the password working. The limit of the wrong guesses counts by name, not by address, in the process, and a restart forgets it, so it slows a guesser rather than stops one; and anyone who knows a name can keep its password out for up to fifteen minutes at a time by guessing at it, while its passkeys and its sign-ins keep working. A flood of sign-ins with other names holds the four checks at once, so that everyone's password gets 429 while it lasts, and a flood of 100,000 names forgets a name's count early ([security-review.md](security-review.md#o-10--medium--anyone-who-reaches-the-api-can-hold-the-password-sign-in-busy), O-10). Over plain HTTP beyond `localhost`, the password travels in the clear.
- **Whoever has the instance key and the data reads every catalog** on the instance: the person who runs it, and a host that keeps both. A copy of the data directory without the key, such as a backup or the database alone, reads no item, mark, note, function, vector, verdict, Before you buy session, conversation, thumbnail or photo. It reads what stays open: the accounts' names and the passwords' hashes, which can be guessed at at Argon2id's pace, how many items each account has and when they changed, which have photos, the tree of the containers, which pairs of items the judge read and when, the statuses and outcomes of the Before you buy sessions, what the models cost, and the account's passkeys with their names, and when its sign-ins opened and expire ([Keys and sealed values](#keys-and-sealed-values)). A leaked sign-in, a compromised server and the providers stay outside what the seal protects ([security-review.md](security-review.md#trust-boundaries)).
- **No recovery without the instance:** a forgotten password is set again by whoever runs the instance, with `reset_password`, and nothing of the catalog is lost; there is no reset by mail. A lost instance key loses every catalog on the instance for good, and nobody recovers it. The server stores only the hashes of the passwords and the sign-ins, so nobody can read one back.
- **The person's own copy is the export:** *Export catalog* in Settings, a ZIP of the items, their marks, notes, functions and photos, and the notes about the person, unsealed, which imports into a catalog on this instance or another. It leaves out the Before you buy sessions, the verdicts of the search for replaceable things, the conversation, the usage, the password and the passkeys ([Export and import](#export-and-import)).
- **The backup is the operator's:** a copy of the data directory, taken with the backend stopped, as [running.md](running.md#backup-and-restore) describes, with the instance key kept apart from it, since a copy beside its key opens as the instance does. A copy holds every account, sealed as the database holds it, and restoring it brings each back, an account deleted after the copy included, with its password of the time, a password changed after the copy included, and its passkeys and unexpired sign-ins. A new instance key does not close the old copies: the account keys stay the same, so a copy taken before the change opens with the old key. Deleting from backups is the operator's business, and part of D3 ([backlog.md](backlog.md#privacy-and-legal-terms-d3)).
- **Passkeys on real devices:** nothing has checked one yet, and the tests use a fake authenticator ([backlog.md](backlog.md#passkeys-on-real-devices)).
- **Passkeys belong to the site's host,** the host of `BASE_URL`. A move to another domain orphans every passkey, and the password signs in and adds them again. `localhost` has passkeys of its own, and a phone on the local network over HTTP can use none, since WebAuthn needs a secure context.
- **The sign-in's options need no sign-in,** and each request writes a challenge, with no limit on their pace. The five-minute expiry bounds the table to the challenges of the last five minutes.
- **No grace period:** the current password in the dialog is the only safeguard against deleting the wrong catalog.
- **Two devices, one item:** two devices that edit the same item overwrite each other, and the last save wins without a warning ([backlog.md](backlog.md#edit-conflicts-between-devices)).
- **Photos after a failure:** a photo that the store fails to delete stays queued until a run of the periodic job reaches the store, at most five minutes later while the server runs, and at the next start after a stop ([Photo deletions](#photo-deletions)). Nothing tells the person or the operator how long it waits, apart from the warning in the log. A replacement whose commit fails and whose new photo cannot be deleted either leaves that photo without a row or a queue entry.

### Before going live

[backlog.md](backlog.md#gates) holds these gates with what each blocks.

- **Abuse and spending limits:** everyone with an account can spend the server's OpenRouter credits: an assistant request is up to six model calls, and a search for replaceable things adds up to twelve calls of the judge, a Before you buy turn is up to five model calls, and an account may send 20 requests that call a model a minute, which bounds the pace, not a day's spending. On the author's machine the backend binds to `127.0.0.1`, and the image listens on the port that `compose.yaml` maps. Without `SIGNUP_PASSWORD`, the instance takes its first catalog and no other, and with it, only those who know it can create an account ([ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0014](adr/0014-signup-password.md)). The credit limit of the key is the only cap on spending. The sign-up password is shared: it cannot be revoked per person, and nothing limits the guesses at it. No stage plans the limits of a public service, so they block a sign-up open to people the author does not know ([backlog.md](backlog.md#abuse-and-spending-limits)). A daily count of the requests that call a model, per account, left Stage 3b on 2026-09-28 and waits in the [backlog](backlog.md#a-daily-limit-per-account).
- **Privacy terms (D3):** the server stores catalogs and photos, and the data is pseudonymous, not anonymous. Open-Meteo receives the person's rounded location or a place name with the server's IP address, which it keeps for 90 days ([ADR-0018](adr/0018-open-meteo-weather.md)), and the recordings of the dictation reach OpenRouter and the provider behind its model, though the server keeps none. A LangSmith trace would hold the conversation and the names in the catalog, so an instance that other people use sets no key until the terms name the service ([ADR-0015](adr/0015-langsmith-tracing.md)). Until the terms are settled, demos use synthetic data only ([backlog.md](backlog.md#privacy-and-legal-terms-d3)).
