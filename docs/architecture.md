# Architecture

This document shows how Loot Explorer fits together, for a reader who opens it before the code. The detail lives elsewhere: each decision in the [ADRs](adr/), each part's code map and rules in the `AGENTS.md` beside it, listed in [backend/AGENTS.md](../backend/AGENTS.md) and [frontend/AGENTS.md](../frontend/AGENTS.md), the operator's guides in [install.md](install.md), [settings.md](settings.md) and [running.md](running.md), the tests in [testing.md](testing.md), the open work in [backlog.md](backlog.md), and the security analysis in [security-review.md](security-review.md).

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
    spa -- "our API only<br/>the sign-in's cookie + client header" --> api
    api -- "recognition, chat,<br/>embeddings, transcription" --> openrouter["OpenRouter"]
    api --> db[("SQLite<br/>data/loot-explorer.db")]
    api --> photos[("Photo store<br/>files in data/photos")]
    api -- "a photo to blur,<br/>on demand" --> blur["Background blur<br/>IS-Net, a process of its own"]
    api -- "the weather of What to wear:<br/>a rounded location or a place name" --> openmeteo["Open-Meteo"]
    api -. "the agents' traces,<br/>only with a key" .-> langsmith["LangSmith"]
```

| Part | What it is | What it holds or receives |
|------|-----------|---------------------------|
| **Frontend** | A React SPA in `frontend/`, the assistant chat as its home page. It calls our API by its path alone. | The sign-in in an `HttpOnly` cookie, the settings, and the pictures in the HTTP cache until *Sign out* ([ADR-0040](adr/0040-the-sign-in-in-a-cookie.md)) |
| **Backend** | A FastAPI app in `backend/`, one process: the sign-ins, the catalog, the agents, every model call, the usage, and in an instance the frontend's files ([One origin](#one-origin)) | Nothing between requests but the counts of its limits |
| **Database** | SQLite, through async SQLAlchemy and Alembic ([ADR-0033](adr/0033-one-image-with-sqlite.md)) | The source of truth, in the clear ([Data](#data)) |
| **Photo store** | Files in the data directory | One photo per item, the confirmed crop ([ADR-0008](adr/0008-server-catalog.md)), and beside a blurred photo its original until it is restored ([ADR-0044](adr/0044-background-blur-by-a-model-in-the-image.md)) |
| **Background blur** | IS-Net in onnxruntime on the CPU, inside the image, in a worker process that the backend starts at the first photo and that exits after a minute without one; `BACKGROUND_BLUR_MODEL` picks its input or turns it off ([ADR-0044](adr/0044-background-blur-by-a-model-in-the-image.md)) | A photo at a time, with the item's box when the review knows it, over a pipe; nothing outlives a photo |
| **OpenRouter** | The only AI provider; only the backend holds its key ([ADR-0002](adr/0002-recognition-on-backend.md)) | The photos, the recordings, the chats with what the tools read, the texts to embed |
| **Open-Meteo** | The weather, without a key ([ADR-0018](adr/0018-open-meteo-weather.md)) | A place, or the location rounded to two decimals, with the server's IP address, kept 90 days |
| **LangSmith** | Traces, only with `LANGSMITH_API_KEY` ([ADR-0015](adr/0015-langsmith-tracing.md)) | The agents' runs, never a key, a secret or an account ID |

### Models

| Purpose | Default model | Chosen by | Called through |
|---------|---------------|-----------|----------------|
| Recognition | `google/gemini-3.5-flash-lite` | its eval ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)) | `httpx`, a strict JSON schema |
| Chat | `openai/gpt-5.6-luna`, and `openai/gpt-6.1-terra` when *Thorough* | a few checks ([D6](backlog.md#provisional-chat-model-d6)) | `ChatOpenRouter` for the agents, `httpx` for the judge, the functions and the summary |
| Embeddings | `voyageai/voyage-4-lite`, 1,024 dimensions | no eval ([D4](backlog.md#provisional-embedding-model-d4)) | a client of ours, which keeps the cost ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md)) |
| Transcription | `openai/gpt-4o-mini-transcribe` | the author, without an eval | `httpx`, with no language, so the text keeps the one spoken |

Each purpose has one model, set in [settings.md](settings.md#models) ([ADR-0003](adr/0003-single-recognition-model.md)), but the chats' mode: *Quick* runs the agents on `CHAT_MODEL`, and *Thorough*, a new account's, on `THOROUGH_CHAT_MODEL` ([ADR-0038](adr/0038-quick-and-thorough-chats.md)). Each use keeps its prompt per model ID ([ADR-0037](adr/0037-tunings-by-model.md)). Every call has a deadline and none retries, each chat call caps its answer's tokens, and every billed call writes a usage record.

```mermaid
flowchart LR
    subgraph ops["What calls a model"]
        rec["POST /api/recognize,<br/>POST /api/before-you-buy/recognize"]
        embed["The saves, the searches, the duplicate check,<br/>the import and the commands"]
        agents["The assistant and<br/>the Before you buy sessions"]
        direct["The judge of find_replaceable,<br/>the refresh of the functions,<br/>the conversation's summary"]
        transcribe["POST /api/transcribe"]
    end
    rec -- "a direct httpx call,<br/>strict JSON schema" --> m1["Recognition model"]
    embed -- "OpenRouterEmbeddings" --> m2["Embedding model"]
    agents -- "ChatOpenRouter" --> m3["Chat model of the account's mode"]
    direct -- "a direct httpx call" --> m4["CHAT_MODEL"]
    transcribe -- "a direct httpx call" --> m5["Transcription model"]
    m1 & m2 & m3 & m4 & m5 --> openrouter(["OpenRouter<br/>one key, on the backend only"])
    openrouter --> usage[("usage_records<br/>one row per billed call")]
```

### Data

```mermaid
flowchart TB
    subgraph browser["Browser"]
        cookie["The cookie loot_sign_in, HttpOnly:<br/>the device's sign-in"]
        ls["localStorage: the settings,<br/>and whether the device is signed in"]
        mem["Memory: the query cache<br/>of the catalog and the conversation"]
        pictures["The HTTP cache: the items' pictures<br/>by version, until Sign out"]
    end
    subgraph server["Backend process"]
        env["Environment, .env:<br/>the OpenRouter key, the sign-up<br/>password, the LangSmith key"]
    end
    subgraph datadir["The data directory"]
        db[("loot-explorer.db")]
        dir[("photos/<br/>one file per item,<br/>two for a blurred photo")]
    end
    subgraph repo["Repository"]
        lib["backend/knowledge/<br/>the advice, and the help in help/"]
        seed["backend/seed/<br/>66 synthetic items"]
    end
    lib -- "python -m app.knowledge.ingest" --> db
    seed -- "python -m app.seed" --> db
    %% The invisible links only order the layers from top to bottom.
    ls ~~~ env
    env ~~~ lib
```

Each table of an account's content holds the account's ID, every query filters by it, and the foreign keys between an account's rows include it, so a deletion cascades through them all ([backend/app/AGENTS.md](../backend/app/AGENTS.md)). `background_blur_workers` belongs to the instance and holds no content: a row for each worker of the background blur that runs or that stopped unexpectedly. The content is stored in the clear, and only the sign-ins' secrets and the one-time codes are hashed ([ADR-0039](adr/0039-no-encryption-at-rest.md)). Whoever holds the data directory, or a copy, reads every catalog, so the disk's encryption guards it ([install.md](install.md#keep-the-data-safe)).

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
    accounts |o--o{ passkey_challenges : "confirms or adds a passkey with"
    items ||--o{ pair_verdicts : "is judged in"
    items ||--o{ notes : "is described by"
    items ||--o{ notes : "is linked by related_item_id"
    items }o--o| items : "stored_in, the container"

    accounts {
        uuid id PK
        text name_key UK "the name, whatever its case"
        text chat_mode "quick or thorough"
    }
    sign_ins {
        blob secret_hash UK "SHA-256, never the secret"
        datetime expires_at "30 days later"
    }
    items {
        uuid id PK "made by the client"
        int number "the handle's, never reused"
        json payload "the fields, the functions, the mark"
        text photo_file "a file in photos/"
        text original_photo_file "the photo before its blur, until it is restored"
        blob embedding "int8, with the text's hash"
        blob function_embeddings "int8, one per function"
    }
    notes {
        uuid item_id "null for a note about the person"
        text source "recognition, user or decluttering"
    }
    knowledge_chunks {
        text kind "advice or help"
        blob embedding "1,024 32-bit floats"
    }
    usage_records {
        text kind
        float cost_cents
    }
    background_blur_workers {
        text model "the BACKGROUND_BLUR_MODEL that it ran"
        datetime stopped_at "null while it runs"
        int exit_status "-9 for SIGKILL, null when the server stopped"
    }
```

### Code

`backend/app/` is one package per feature over a shared HTTP layer and infrastructure. Each package's `AGENTS.md` holds its code map and routes: [auth](../backend/app/auth/AGENTS.md), [catalog](../backend/app/catalog/AGENTS.md), [recognition](../backend/app/recognition/AGENTS.md), [functions](../backend/app/functions/AGENTS.md), [search](../backend/app/search/AGENTS.md), [knowledge](../backend/app/knowledge/AGENTS.md), [assistant](../backend/app/assistant/AGENTS.md), [decluttering](../backend/app/decluttering/AGENTS.md), [before_you_buy](../backend/app/before_you_buy/AGENTS.md), [archive](../backend/app/archive/AGENTS.md), [transcription](../backend/app/transcription/AGENTS.md), [background_blur](../backend/app/background_blur/AGENTS.md) and [llm](../backend/app/llm/AGENTS.md), and [app/AGENTS.md](../backend/app/AGENTS.md) the rest.

```mermaid
flowchart TB
    subgraph http["HTTP layer"]
        main["main.py: the app factory,<br/>error handlers, request log, lifespan"]
        frontend["frontend.py<br/>the built frontend, the security headers"]
        deps["auth/dependencies.py<br/>the client header, the sign-in"]
    end
    subgraph features["Feature packages, one router each"]
        auth["auth/"]
        recognition["recognition/"]
        catalog["catalog/<br/>items, notes, photos"]
        profile["profile/"]
        archive["archive/<br/>export and import"]
        search["search/<br/>vectors, catalog search,<br/>duplicates, pairs"]
        knowledge["knowledge/"]
        assistant["assistant/"]
        decluttering["decluttering/<br/>no router of its own"]
        beforeYouBuy["before_you_buy/"]
        functions["functions/"]
        transcription["transcription/"]
        usage["usage/"]
        backgroundBlur["background_blur/<br/>the model's worker"]
    end
    subgraph infra["Infrastructure"]
        llm["llm/<br/>chat models, tunings,<br/>embeddings, tracing"]
        db["db.py + models.py<br/>SQLAlchemy async, Alembic"]
    end
    main --> deps --> features
    main --> frontend
    profile & archive & functions & backgroundBlur --> catalog
    catalog & archive -- "the embeddings after the commit" --> search
    assistant --> search & knowledge
    assistant -- "find_replaceable" --> decluttering
    decluttering --> catalog & search
    beforeYouBuy -- "three read-only tools" --> assistant
    beforeYouBuy --> recognition & search
    recognition -- "the rule of the functions" --> functions
    search & knowledge & assistant & beforeYouBuy --> llm
    recognition & functions & transcription & decluttering -- "a direct httpx call" --> openrouter(["OpenRouter"])
    llm --> openrouter
    features --> db
```

`frontend/src/` is a set of features over one data layer: every request goes through `api/client.ts`, and the catalog through the query hooks of `item/`. Each feature's `AGENTS.md` holds its code map: [assistant](../frontend/src/features/assistant/AGENTS.md), [auth](../frontend/src/features/auth/AGENTS.md), [beforeYouBuy](../frontend/src/features/beforeYouBuy/AGENTS.md), [capture](../frontend/src/features/capture/AGENTS.md), [catalog](../frontend/src/features/catalog/AGENTS.md), [dictation](../frontend/src/features/dictation/AGENTS.md), [inventory](../frontend/src/features/inventory/AGENTS.md) and [settings](../frontend/src/features/settings/AGENTS.md), beside [api](../frontend/src/api/AGENTS.md), [item](../frontend/src/item/AGENTS.md) and [components](../frontend/src/components/AGENTS.md).

```mermaid
flowchart TB
    gate["AccountGate<br/>the start screen while the device is not signed in"]
    subgraph routes["Routes, React Router 7"]
        home["/ — the assistant chat"]
        item["/item/:id and /things/:id — the item,<br/>over the page or beside it"]
        catalog["/things — every item as a photo"]
        capture["/capture — photo, recognition, review"]
        settings["/settings"]
        beforeYouBuy["/before-you-buy and<br/>/before-you-buy/sessions/:id"]
    end
    subgraph features["src/features/*"]
        authF["auth/"]
        assistantF["assistant/"]
        captureF["capture/"]
        catalogF["catalog/"]
        inventory["inventory/<br/>the item's card and its editors"]
        settingsF["settings/"]
        beforeYouBuyF["beforeYouBuy/"]
        dictation["dictation/"]
    end
    subgraph data["Data layer"]
        queries["item/: TanStack Query hooks,<br/>every catalog read and write"]
        client["api/client.ts: every request,<br/>with the client header"]
        zustand["store.ts, Zustand: the settings,<br/>persisted in localStorage, no secret"]
        types["api/schema.gen.ts<br/>generated from backend/openapi.json"]
    end
    gate --> routes
    gate --> authF
    home --> assistantF
    item --> inventory
    catalog --> catalogF
    capture --> captureF
    settings --> settingsF
    beforeYouBuy --> beforeYouBuyF
    assistantF & beforeYouBuyF --> dictation
    assistantF & captureF & catalogF & inventory & settingsF & beforeYouBuyF --> queries --> client
    settingsF --> authF
    authF & dictation --> client
    client --> zustand
    client -.-> types
    client --> backend(["Backend API"])
```

### API

The contract, with each route's error codes, is [backend/openapi.json](../backend/openapi.json), and the frontend's types are generated from it. Every route needs a sign-in but the health check, the creation with its options, the passkey's sign-in with its options, and the two of a sign-in with a one-time code ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)). The searches have no endpoint: the assistant's tools run them.

| Method | Path | What it does |
|--------|------|--------------|
| `GET` | `/api/health` | the status, the version, whether the background blur is offered, and how many times its model stopped unexpectedly, with the last |
| `POST` | `/api/accounts/options` | the options of a new catalog's first passkey, with the name and the sign-up password |
| `POST` | `/api/accounts` | creates the catalog with that passkey, and signs the device in |
| `GET`, `DELETE` | `/api/accounts/me` | the account; deletes the catalog, confirmed by a passkey |
| `PUT` | `/api/accounts/me/chat-mode` | sets *Quick* or *Thorough* |
| `POST` | `/api/confirmations/options` | the options of a confirmation by a passkey of the account |
| `POST` | `/api/one-time-codes` | a code for a new device, confirmed by a passkey |
| `POST` | `/api/passkeys/options` | the options of adding a passkey |
| `GET`, `POST` | `/api/passkeys` | the passkeys; adds one, confirmed by a passkey |
| `DELETE` | `/api/passkeys/{passkey_id}` | removes one but the last, confirmed by a passkey |
| `POST` | `/api/sign-ins/options` | the options of a passkey's sign-in |
| `POST`, `DELETE` | `/api/sign-ins` | signs in with a passkey; ends every sign-in |
| `DELETE` | `/api/sign-ins/current` | ends this device's sign-in |
| `POST` | `/api/sign-ins/code/options` | the options of the passkey that a one-time code makes, with the name and the code |
| `POST` | `/api/sign-ins/code` | makes the passkey, spends the code, and signs this device in; a recovery code ends the other sign-ins |
| `GET` | `/api/items` | the whole catalog, without the pictures |
| `GET`, `PUT`, `DELETE` | `/api/items/{id}` | one item: read, create or replace, delete |
| `GET`, `PUT` | `/api/items/{id}/photo` | the photo, loaded by its URL; replaces it, with the original beside a blurred one |
| `GET` | `/api/items/{id}/thumbnail` | the thumbnail, loaded by its URL |
| `POST`, `DELETE` | `/api/items/{id}/photo/background-blur` | blurs the photo's background and keeps the original; puts the original back |
| `GET` | `/api/items/{id}/original-photo` | the original of a blurred photo, for the photo's editor |
| `POST` | `/api/background-blur` | a photo with its background blurred, within the item's box if given, stored nowhere |
| `POST` | `/api/items/duplicates` | the stored items that pending ones may be |
| `POST` | `/api/recognize` | the items in a photo |
| `POST` | `/api/functions/refresh` | every item's functions, as server-sent events |
| `GET`, `PUT` | `/api/profile` | the notes about the person |
| `GET`, `POST`, `DELETE` | `/api/assistant/messages` | the conversation; a message, answered as server-sent events; clears it |
| `POST` | `/api/before-you-buy/recognize` | the things in a photo that one could buy |
| `POST` | `/api/before-you-buy/sessions` | a session on a thing, with its opening turn |
| `GET` | `/api/before-you-buy/sessions/{session_id}` | one session |
| `POST` | `/api/before-you-buy/sessions/{session_id}/messages` | one turn |
| `POST` | `/api/before-you-buy/sessions/{session_id}/close` | closes it with `skip` or `buy` |
| `GET` | `/api/catalog/export` | the catalog as a streamed ZIP, loaded by its URL |
| `POST` | `/api/catalog/import` | adds a ZIP's items, or with `replace=true` replaces the catalog |
| `GET` | `/api/usage` | what the model calls cost |
| `POST` | `/api/transcribe` | the text of a dictation |

## Request flows

### The user's journey

[demo.md](demo.md) walks through it step by step.

```mermaid
flowchart TD
    open(["Open the app"]) --> gate{"Signed in<br/>on this device?"}
    gate -- no --> start["Start screen: Sign in with a passkey,<br/>Use a code, or Create a new catalog"]
    start -- "a sign-in for 30 days" --> home
    gate -- yes --> home["Home: the assistant chat"]
    home -- "the camera" --> capture["Capture: the recognition, then the review"]
    capture -- "save" --> home
    home -- "a question" --> answer["Answer: reply, item cards, sources, price"]
    answer -- "an item card" --> item["The item's card:<br/>Loved, Rethink, Edit, Delete"]
    home -- "Help me declutter" --> groups["The groups under the answer"]
    groups -- "a thing's name" --> item
    home -- "Your things" --> catalogPage["Your things: every item as a photo"]
    catalogPage -- "a photo" --> item
    home -- "Before you buy" --> buyPick["A photo of things to buy: pick one"]
    buyPick -- "Think it over" --> buySession["The session:<br/>I don't need it or Still wanna buy"]
    answer -- "Think it over" --> buySession
    buySession --> home
    home -- "Settings" --> settings["Settings: the account,<br/>export and import"]
    settings -- "sign out or delete" --> start
```

### Every request

```mermaid
flowchart LR
    req["A request"] --> hdr{"X-Requested-With:<br/>loot-explorer?"}
    hdr -- no --> f403["403 forbidden"]
    hdr -- yes --> tok{"Bearer loot_…, or else<br/>the cookie loot_sign_in, known?"}
    req -- "the thumbnail, the photo<br/>or the export, a GET" --> tok
    tok -- "missing or unknown" --> f401["401 unauthorized"]
    tok -- "its SHA-256 is in sign_ins,<br/>unexpired" --> commit["The lookup commits, so no transaction<br/>is open while a model thinks"]
    commit --> limit{"A route that calls a model:<br/>20 already in the minute?"}
    limit -- yes --> f429["429 rate_limited<br/>with Retry-After"]
    limit -- "no, or another route" --> route["The route: every query<br/>filtered by the account"]
```

- **The sign-in** is the cookie `loot_sign_in`, `HttpOnly` and `SameSite=Lax`, or a script's `Authorization: Bearer` ([ADR-0040](adr/0040-the-sign-in-in-a-cookie.md)). A cross-site page cannot add the client header, and no GET changes anything, so the pictures and the export load by their URL without it.
- **The request limit** counts the routes that call a model, per account, in the process ([settings.md](settings.md#limits)).
- **The log** has one line per request but a health check that answered 200, with no secret or content in it ([backend/AGENTS.md](../backend/AGENTS.md#rules)).

### Capture and save

The backend recognizes the photo in one call, which counts identical items, such as six matching glasses, as one item with its quantity. The review shows each row's quantity on its photo, so that a wrong count is seen before the save, checks the pending items for duplicates ([Duplicate check](#duplicate-check)), and saves each accepted item with its crop, its quantity and the notes and functions that the recognition read. Its embeddings follow the commit, so a search never meets a vector of old text ([Item embeddings](#item-embeddings)). A capture takes up to ten photos and reviews them in turn, in the browser alone: while one is reviewed, the next is resized and recognized, one photo ahead, so that the requests keep within the minute's limit, and the photos wait in the page's memory, so that a reload keeps only the one under review.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite
    participant P as Photo store

    B->>B: resize to 1,024 px and re-encode, which drops EXIF
    B->>A: POST /api/recognize, the photo
    A->>O: recognition model: prompt + strict JSON schema
    O-->>A: items with boxes
    A->>A: repair what it can, drop the unusable items
    A-->>B: items, usage
    B->>B: crop each item by its box
    B->>A: POST /api/items/duplicates, the pending items
    A->>O: embed them in one request
    A-->>B: up to 3 stored items per pending item
    Note over B: the user edits, skips or accepts each item
    loop each accepted item
        B->>A: PUT /api/items/{id}, then its photo
        A->>D: validate, save, drop the stale vectors, commit
        A->>P: store the crop, encoded again without its metadata
        A-)O: background tasks: embed the text and the functions
        A->>D: the vectors into the row
    end
```

### Background blur

A person blurs a photo's background by hand, a stored item's on its card or in its editor, and a pending item's in the capture review, one at a time or every kept row in turn ([ADR-0044](adr/0044-background-blur-by-a-model-in-the-image.md)). The model runs in a worker process that the first photo starts: one photo at a time, the others waiting their turn, with no transaction open meanwhile, and it exits after a minute without one, which gives its memory back. The review sends the item's box within its crop, `POST /api/background-blur`, which stores nothing, and the save sends the blurred photo with its original. A stored item has no box, so the whole photo counts.

Each worker has a row in `background_blur_workers` from its start, deleted when it ends as it should. What stays is a stop, which says that the instance may have too little memory for its model: a worker that the system stopped, with its exit status, -9 when Linux stopped it for want of memory, which it does to the worker before the server, and one that still ran when the whole server stopped, which the next start finds, since a host stops an instance beyond its memory that way. The log says each with what to change, and `GET /api/health` gives their count and the last, after a restart too ([running.md](running.md#the-background-blur)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant W as Blur worker
    participant D as SQLite
    participant P as Photo store

    B->>A: POST /api/items/{id}/photo/background-blur
    A->>D: read the item's photo file, commit
    A->>P: read the photo
    A->>W: the photo, once the one before it is done
    Note over W: started with the first photo, the model loaded
    W-->>A: the pixels, or nothing found: 422 nothing_found
    A->>P: write the blurred photo
    A->>D: lock, the blurred file as the photo and the old one as its original, the thumbnail, commit
    A-->>B: the item, with its new photo's version
    Note over W: exits after a minute without a photo
```

*Restore original*, `DELETE` on the same route, puts the original back and deletes the blurred file after the commit. A new photo replaces both. The photo's editor rotates the original, which `GET /api/items/{id}/original-photo` gives it, so a saved rotation drops the blur.

### Assistant chat

The server keeps the conversation, and the chat sends one message at a time under an ID of its own, with the date and, once shared, the location ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)). The response streams each tool call as it ends, a search's progress, then the grounded answer, stored before it goes out. A message sent again under its ID gets its stored answer and starts no run, and one sent again while its run goes on waits for that run's answer.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite
    participant W as Open-Meteo

    B->>A: POST /api/assistant/messages, one message under its ID
    A-->>B: 200, a stream of server-sent events
    A->>D: the exchanges, the summary, the notes about the person, committed
    A->>A: build the agent on the chat model of the account's mode
    loop until the reply tool, at most 6 model calls and 10 tool calls
        A->>O: chat model call
        O-->>A: tool calls, or the AssistantReply call
        opt a search tool
            A->>O: one embedding request
            A->>D: the tool's query, committed
        end
        opt get_weather
            A->>W: the forecast
        end
        opt find_replaceable
            A->>O: the judge's calls
            A-->>B: progress events
        end
        A-->>B: a step event per tool call
    end
    A->>A: grounding check
    A->>D: the exchange
    A-->>B: the answer event
    A->>D: one usage record per billed call
    opt past 30 exchanges or 40,000 characters
        A->>O: the oldest exchanges folded into the summary
    end
```

### Before you buy: photo, pick, session

A photo's recognition lists the things on it that one could buy, and *Think it over*, there or under an assistant's answer, starts a session on one with the second agent ([Before you buy](#before-you-buy)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as SQLite

    B->>A: POST /api/before-you-buy/sessions, the thing, its crop or no photo
    A->>O: one embedding request, the thing as an unsaved item
    A->>D: the 10 nearest items, their notes, the notes about the person, committed
    A->>A: build the agent: the thing, the items, three read-only tools, the Turn tool
    loop until the Turn tool, at most 5 model calls and 8 tool calls
        A->>O: chat model call
        O-->>A: tool calls, or the Turn call
    end
    A->>A: grounding check
    A->>D: the new session with its opening turn, the usage records
    A-->>B: 201, the session
```

### Dictation

The chats' microphone records in the browser, and the text joins the message for the person to edit. Nothing stores the recording or its text. The backend counts the length from the audio, never a header, because the provider bills every packet ([transcription](../backend/app/transcription/AGENTS.md), [dictation](../frontend/src/features/dictation/AGENTS.md), [backlog](backlog.md#dictation-on-real-devices)).

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter

    B->>B: MediaRecorder, with the person's permission: WebM, Ogg or MP4
    B->>A: POST /api/transcribe, the recording
    A->>A: at most 2 MiB and 65 seconds, counted from the audio
    A->>O: the recording as base64, no language
    O-->>A: the text, tokens and cost
    A-->>B: the text, usage
```

### Passkeys and sign-ins

A passkey is an account's only key ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)). The creation makes the catalog's first, a passkey signs in, and either opens a sign-in, a device's credential, for 30 days. A passkey of the account confirms each change that outlives a sign-in: a passkey's adding and removal, a code for a new device and the catalog's deletion. The last passkey stays, and Settings marks a passkey that does not sync. Sign-up closes with the first catalog, unless `SIGNUP_PASSWORD` is set ([ADR-0014](adr/0014-signup-password.md)). A device without a passkey of the account comes in with a one-time code: *Add a device* in Settings gives one for ten minutes, or the operator prints a recovery code for an hour, and *Use a code* makes a passkey of the device and signs it in ([running.md](running.md#a-lost-passkey)). The app opens over HTTPS or on `localhost` alone, where browsers make passkeys. [auth](../backend/app/auth/AGENTS.md) holds the detail.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant D as SQLite

    Note over B,D: Creating a catalog
    B->>A: POST /api/accounts/options: name, sign-up password
    A->>D: the rules of sign-up and the name, then a challenge that holds them
    B->>B: navigator.credentials.create()
    B->>A: POST /api/accounts: the passkey's response, its label
    A->>A: verify the response, outside the write lock
    A->>D: under the write lock, the rules again, the account, its passkey and a sign-in
    A-->>B: 201, and the sign-in's cookie
    Note over B,D: Signing in with a passkey
    B->>A: POST /api/sign-ins/options
    A->>D: a challenge that names no account
    B->>B: navigator.credentials.get()
    B->>A: POST /api/sign-ins: the assertion
    A->>D: spend the challenge, find the passkey
    A-->>B: 201, and the sign-in's cookie
```

### Export and import

A catalog leaves the app as a ZIP of `catalog.json` and the photos, with no vector, hash or secret, and enters a catalog from one ([ADR-0033](adr/0033-one-image-with-sqlite.md), [archive](../backend/app/archive/AGENTS.md)). The format has a version, 3 since a blurred photo's original travels beside it as `originalPhoto`: an import reads versions 1, 2 and 3, a document of version 1 with one of each thing, and refuses any other.

- **The export** streams the ZIP as it is built, never on the disk.
- **The import** reads the body only after the client header, the sign-in and the request limit, into a temporary file with no name. It checks the whole archive as a save checks an item, writes the photos, then the rows in one transaction under the write lock, each item as a new one, or with `replace=true` in place of the catalog's. The embeddings follow the commit. A refused or failed import changes nothing.

## Catalog search

`search_catalog()` ranks the account's items by the cosine distance between the query's embedding and each item's, in numpy, and returns ten at most ([ADR-0012](adr/0012-own-catalog-search-and-embeddings.md), [search](../backend/app/search/AGENTS.md)).

- **No index:** each search reads all of the account's vectors, about 1 KB per item, which takes milliseconds for a personal catalog ([Scalability](#scalability-one-process-and-what-sqlite-allows)).
- **8-bit vectors,** a quarter of the provider's floats, changed no search's items on the seed ([vectors eval](testing.md#vectors-eval)).
- **One channel:** in the search eval, full text beside the vectors changed no score. An exact selection is the assistant's `list_catalog` ([Tools](#tools)).

### Item embeddings

An item's embedding is made from a template, version 3, a line per field and per note. The row keeps the vector with the template's version, the text's SHA-256 and the model, so a stale vector shows without reading it.

```text
Name: Canvas tote bag
Category: Bags & Luggage
Color: beige
Note: Goes to the market on Saturdays
```

- **A save** drops a stale vector. A background task embeds the text after the commit, never inside a transaction, and writes the vector only if the text is unchanged.
- **Each function** has a vector of its own, outside the template ([ADR-0022](adr/0022-item-functions.md), [backlog](backlog.md#the-functions-in-the-embedding-template)).
- **The backfill** embeds what is missing or stale, over every account at each start of the image, after the ingestion, and on its own as a command. A failure is logged, and the server starts all the same.

### Duplicate check

`POST /api/items/duplicates` embeds each pending item from the same template and returns up to three stored items at a cosine similarity of 0.85 or more. The search eval set 0.85 for version 1 of the template, and versions 2 and 3 took it over ([backlog](backlog.md#duplicate-threshold-not-calibrated-for-template-version-3)). The check compares text, not photos, so it only warns, and the user decides.

## Knowledge base (RAG)

The assistant's `search_knowledge_base` answers care questions from a library of advice, and `search_help` questions about the app from its help. The store is ours, in the app's database ([ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md), [knowledge](../backend/app/knowledge/AGENTS.md)).

```mermaid
flowchart TB
    subgraph ingest["Ingestion: python -m app.knowledge.ingest"]
        docs["backend/knowledge/<br/>16 documents of advice, and 8 of help in help/"] --> split["Split at the Markdown headings, then a section<br/>longer than 1,500 characters between its paragraphs"]
        split --> chunk["A chunk: title + section + tags + text, and its kind<br/>ID = UUIDv5 of the model, the chunker, the path and the content"]
        chunk -- "embed only the chunks the table lacks" --> kc[("knowledge_chunks<br/>the vector as bytes,<br/>the text in the FTS5 index")]
    end
    subgraph query["Query: search_knowledge_base and search_help"]
        qn["The question"] --> e2["Embed it"]
        e2 --> hs["Hybrid search, within the tool's kind:<br/>vector top 20 in numpy + full text top 20 in FTS5,<br/>Reciprocal Rank Fusion, k = 60"]
        hs --> top["The top 5 chunks, cited by the reply"]
    end
    kc --> hs
```

- **1,500 characters:** chunks of 500 scored the same in the search eval, but at 1,500 almost every section stays whole, its warnings beside its advice.
- **The full text** needs every word of the question, and matched 10 of the eval's 22, where the vectors ranked each right ([backlog](backlog.md#the-knowledge-bases-full-text-side)).

### Library

- **16 documents of advice,** such as wool care and lithium-ion batteries. A model wrote them, models checked them against sources, and the author approved them, all but the newest, on dressing for the weather ([backlog](backlog.md#the-advice-that-nobody-checked)).
- **8 documents of help** describe what the person sees. Nothing checks them against the app: the [working rule](../AGENTS.md#working-rules) updates them with each change the person would see.

## The two agents

The [assistant](#assistant) and the [Before you buy session](#before-you-buy) are LangChain agents, built per request on the chat model of the account's mode ([ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md)). No agent calls another: the assistant offers a session, and the person's click starts it. Decluttering is a pipeline that a tool runs, not an agent.

```mermaid
flowchart LR
    person(["The person"]) --> chat["The chat"]
    person --> bpage["Before you buy:<br/>a photo and the pick"]
    chat -- "a message" --> assistant["The assistant<br/>six tools that only read,<br/>find_replaceable, update_item"]
    assistant -- "an answer that may hold groups<br/>or offer a purchase" --> chat
    assistant -- "find_replaceable" --> search["The search for replaceable things<br/>the pairs, the judge, the groups"]
    chat -- "Think it over" --> bsession["The Before you buy session<br/>three of the assistant's tools,<br/>all read-only"]
    bpage -- "Think it over" --> bsession
    assistant & bsession --> readers["The readers of the catalog<br/>and the knowledge base"]
    readers --> db[("SQLite")]
    assistant -- "update_item" --> db
    search -- "the stored verdicts" --> db
    assistant & bsession -. "ChatOpenRouter" .-> chatmodel(["The chat model of the account's mode"])
    search -. "a direct httpx call,<br/>strict JSON schema" .-> judgemodel(["CHAT_MODEL"])
```

| | Assistant | Before you buy session |
|---|---|---|
| Works on | each message of the chat | one thing, and the ten items nearest to it |
| Writes | an item's fields when asked, the judge's verdicts | nothing |
| Replies with | `AssistantReply`, a tool call | `Turn`, a tool call |
| Limits | 6 model calls, 10 tool calls, 90 seconds, and 180 more for a search | 5 model calls, 8 tool calls, 120 seconds |
| Memory | the latest exchanges and a summary | the session's last ten exchanges |

Both reply only through a tool of a fixed shape, never in free text. The account is bound into the tools, never an argument, so no model can name another account. A model names an item by its handle, such as `23K`, never its UUID ([ADR-0019](adr/0019-item-handles.md)). The prompts mark the catalog's text and the tool results as data, and the server's checks bound what planted text can do ([security-review.md](security-review.md#trust-boundaries)).

## Assistant

The assistant answers about the catalog, gives advice, says what to wear, finds things that could replace each other, explains the app, and changes an item's fields when asked ([assistant](../backend/app/assistant/AGENTS.md), [the chat](../frontend/src/features/assistant/AGENTS.md)). Its system prompt is the router, by intent ([ADR-0037](adr/0037-tunings-by-model.md)). The conversation replays as text, and past 30 exchanges or 40,000 characters the oldest fold into a summary ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)).

```mermaid
flowchart LR
    q["The user's message"] --> prompt["System prompt, the router:<br/>the model picks the tool by intent"]
    prompt -- "a specific item" --> sc["search_catalog"]
    prompt -- "show all, list, count" --> lc["list_catalog"]
    prompt -- "care, cleaning, repair" --> kb["search_knowledge_base"]
    prompt -- "how to use the app" --> hp["search_help"]
    prompt -- "totals, never used" --> sum["summarize_catalog"]
    prompt -- "what to wear" --> wx["get_weather, then list_catalog"]
    prompt -- "declutter" --> dc["find_replaceable"]
    prompt -- "a thing to buy" --> pu["search_catalog, and a purchase<br/>to think over"]
    prompt -- "change an item" --> ed["search_catalog, then update_item"]
    prompt -- "anything else" --> none["no tool"]
    sc & lc & kb & hp & sum & wx & dc & pu & ed & none --> reply["AssistantReply: reply, item_ids,<br/>chunk_ids, question, purchase, open_item"]
```

### Tools

| Tool | What it does | Model calls |
|------|--------------|-------------|
| `search_catalog` | the 10 items nearest to the query | an embedding |
| `list_catalog` | the items of a category, color, container or mark, 50 at most | none |
| `search_knowledge_base` | the 5 nearest chunks of advice | an embedding |
| `search_help` | the 5 nearest chunks of help | an embedding |
| `summarize_catalog` | counts, totals, the items never used | none |
| `get_weather` | a summary per day, for a place or the location | none |
| `find_replaceable` | the [groups](#decluttering), once a run | up to 12 |
| `update_item` | changes the fields of an item that a tool returned, validated as a save | an embedding |

Each tool commits before it returns, so no transaction is open while the model thinks, and a failure becomes `{"error": …}` for the model to report. No model deletes an item or sets a mark: the person does both, on the item's card.

### Grounding check

After the run, the answer keeps only the item handles that a tool returned in the request or that the conversation named, and the chunk handles, such as `C1`, that a search returned; the log counts what it dropped. The groups and the item to open come from the request's trace, never from the model's text. A Before you buy turn keeps only the items that its agent was shown.

## Decluttering

Decluttering finds, in the chat, groups of things that do one job, of which one could go ([ADR-0036](adr/0036-decluttering-in-the-chat.md), [decluttering](../backend/app/decluttering/AGENTS.md)). The person decides, marking a thing *Loved* or *Rethink*, and deletes what they part with from its card.

```mermaid
flowchart LR
    tool["find_replaceable<br/>the whole catalog,<br/>or the pairs that hold its handles"] --> pairs["The pairs<br/>functions at a cosine similarity of 0.75 or more,<br/>no thing to rethink, no two loved things"]
    pairs --> known{"A stored verdict<br/>with the same hash?"}
    known -- "yes" --> groups
    known -- "no: the nearest 240" --> judge["The judge<br/>20 pairs a call, 6 calls at a time,<br/>within 180 seconds"]
    judge --> verdicts[("pair_verdicts<br/>each round's verdicts")]
    judge --> groups["The groups<br/>every two of a group linked,<br/>the nearest first, 12 at most"]
    groups --> answer["The tool's result for the reply,<br/>and the answer's replaceable"]
```

The functions' vectors propose the pairs and prove nothing ([ADR-0022](adr/0022-item-functions.md)). The judge reads each pair's items and the notes about the person, and its verdict is kept until either item changes. The code forms the groups. The threshold and the prompts are set, not measured ([backlog](backlog.md#the-search-for-replaceable-things-not-calibrated)).

## Before you buy

Before you buy talks a purchase over, setting the thing beside what the person owns ([ADR-0021](adr/0021-before-you-buy.md), [before_you_buy](../backend/app/before_you_buy/AGENTS.md)). Its agent tries, kindly, to talk them out of it, and yields to a good reason.

- **The recognition** is the capture's, with a prompt of its own for products and their prices and an output schema without the capture's quantity, which only the smoke checks run ([backlog](backlog.md#the-prompts-of-before-you-buy-checked-only-by-the-smoke-checks)).
- **The items near the thing** are the ten nearest, with no threshold, since a thing like an item is not its duplicate.
- **A session** is one row with the thing and its turns, and a failed turn stores nothing. A turn is added under the write lock to the turns as they are then, so two turns at once are both kept, and a client that leaves ends the turn before its next model call, with nothing stored.

## The data directory

The backend keeps all its data in `DATA_DIR`, which only it opens: the database, `loot-explorer.db`, and `photos/`, with a folder per account ([ADR-0033](adr/0033-one-image-with-sqlite.md)).

```mermaid
flowchart LR
    subgraph machine["The author's machine"]
        direction LR
        vite["Vite dev server :5173<br/>proxies /api"] --> uvicorn["uvicorn :8000<br/>bound to 127.0.0.1"]
        subgraph data["backend/data/, DATA_DIR"]
            db[("loot-explorer.db<br/>SQLite in WAL mode")]
            dir[("photos/<br/>one file per item,<br/>two for a blurred photo")]
        end
        uvicorn --> db & dir
    end
    uvicorn --> openrouter(["OpenRouter"])
    uvicorn --> openmeteo(["Open-Meteo<br/>no key"])
```

The migrations, the ingestion and the backfill run by hand in development and in the image's start, and the commands over the same directory ([backend/AGENTS.md](../backend/AGENTS.md#commands)). A photo that no row names is deleted after the commit, and the start deletes what a failure left ([ADR-0041](adr/0041-photos-deleted-after-the-commit.md)). A backup is a copy of the directory, which `python -m app.backup` writes into its `backup/` while the server runs ([running.md](running.md#backup-and-restore)). It links the photos, which are never changed in place, then holds the write lock for milliseconds while it links those written since and begins a read, whose snapshot it copies with SQLite's online backup once the app writes again. The start's sweep deletes a photo of the copy that no row of it names. The secrets live in a `.env` outside it.

### The image

The root `Dockerfile` builds the frontend with Node and the backend with Python and uv, for amd64 and arm64, and `compose.yaml` runs it as one service: the image of its release's line, or one built from the source beside it ([ADR-0033](adr/0033-one-image-with-sqlite.md), [install.md](install.md), [running.md](running.md#upgrading)). [backend/app/AGENTS.md](../backend/app/AGENTS.md) maps the start.

```mermaid
flowchart LR
    browser(["A browser at BASE_URL"]) -- ":8000" --> server
    env[".env beside compose.yaml"] -.-> start
    subgraph container["The container loot-explorer"]
        start["python -m app.start, as root:<br/>the settings checked, /data given<br/>to the image's user, root dropped"] --> migrate["The migrations:<br/>a failure stops the start"]
        migrate --> ingest["The ingestion:<br/>a failure is logged"]
        ingest --> backfill["The backfill:<br/>a failure is logged"]
        backfill --> server["uvicorn, one worker:<br/>the API and the built frontend"]
    end
    server --> data[("./data beside compose.yaml,<br/>/data in the container")]
```

### Releases

A version, `MAJOR.MINOR.PATCH`, names the whole app, and `GET /api/health` and Settings show it ([ADR-0035](adr/0035-releases-and-versions.md)). `scripts/release.py X.Y.Z` writes it into the files that hold it and the changelog. A tag `vX.Y.Z` on `main` starts the workflow that checks, builds and tries the image, pushes it to `ghcr.io` with its provenance and SBOM, signs the provenance and opens the GitHub release. The first image is `0.2.0`.

### One origin

With `STATIC_DIR` set, as in the image, the backend serves the built frontend beside the API, every response with a Content Security Policy that lets the page run only its own scripts and reach only its own origin ([ADR-0033](adr/0033-one-image-with-sqlite.md)). There is no CORS. `BASE_URL`, the address that people open, names the passkeys' relying party, and `https` there makes the cookie `Secure` and adds HSTS to every response. The start refuses one under which no browser makes a passkey: an IP address, or plain `http` on a host other than `localhost`. The API answers only under the host of `BASE_URL`, `localhost`, a name under `.localhost` or an IP address, since a page that rebinds its DNS to the instance's address sends its own name, and its responses but the pictures' and the export's say `Cache-Control: no-store`; the health check and the build's files answer any Host. The backend gzips an answer of 500 bytes or more for a client that accepts it, the API's JSON and the build's text files, and leaves the pictures, the export's ZIP and the event streams as they are. BREACH finds nothing there: the sign-in's secret is in no body, and every route that answers JSON requires the client header, which no other site can send. In development the Vite dev server proxies `/api`.

### Scalability: one process, and what SQLite allows

One process on one machine serves an instance, and a request spends most of its time waiting for OpenRouter.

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

- **One writer at a time:** a write waits up to five seconds for the one before it, then fails. A write takes milliseconds, because no transaction stays open during a call out ([backend/AGENTS.md](../backend/AGENTS.md#rules)).
- **Exact vector searches** read all of an account's vectors: 1 MB at 1,000 items ([backlog](backlog.md#the-searches-vectors-cached-in-the-process)).
- **A second process** would split the counts of the limits, and its photo sweep could delete another's uncommitted photo. A second machine cannot share the file, since SQLite's locks fail over a network disk.

## Error scenarios

An error has the body `{"error": {"code", "message", "details"}, "usage"}`. Its code, from `ErrorCode` in `app/errors.py`, sets the status, and `backend/openapi.json` lists every route's codes. `message` holds no secret, and the frontend picks the user's text by the code. A billed call records its usage even when the request fails. The two streaming routes end with an `error` event of the same body. [running.md](running.md#first-errors) covers an operator's first errors.

| Scenario | How it is handled |
|----------|-------------------|
| A model call times out | Every call has a deadline, and none retries: 504 `provider_timeout`. The frontend waits longer than the backend. |
| The key's credit is spent | OpenRouter's 402, or its 403 that names a spent limit, is 503 `out_of_credit`, and every feature shows the app's one text for it. Any other refusal is 502 `provider_error`. |
| A model refuses, or answers wrong | A refused recognition is 422 `sensitive_content`, an answer that breaks the schema 502 `invalid_model_output`, and the validation drops only an unusable item. A run without its reply tool, or past its limits, fails. |
| A part of a run fails | A failed tool returns `{"error": …}` for the reply to report, and the search for replaceable things keeps what the judge finished. |
| An embedding fails | The save stands, and the item waits for its next save or the next start's backfill. |
| The server cannot be reached | The frontend retries network errors and 5xx answers three times, never a 4xx. A message to the assistant goes again only by its retry button, under its ID, so it never runs twice. |
| An upload is refused | A body over the limit gets 413 before the sign-in is read, and a photo or a recording is checked by its bytes, not its name. |
| An import is refused | The whole archive is checked before anything is written, with a code per kind of problem. |
| The background blur fails | A photo of nothing that the model finds is 422 `nothing_found`, and the photo stays. A worker that the system stops ends that request with 503 `out_of_memory`, whose text tells the person that the server ran out of memory, and one that takes longer than a minute with 500; the next photo starts another. A stop by the system, or of the whole server while the worker ran, stays in the database, and the log and the health check say it ([running.md](running.md#the-background-blur)). |
| The migration refuses | A database that an earlier build sealed stays as it is, and the server does not start ([running.md](running.md#the-server-does-not-start)). |

## Known limits and possible improvements

[backlog.md](backlog.md) holds the open work, with the [gates](backlog.md#gates) of going live, and [testing.md](testing.md#what-nothing-checks) what nothing checks. The limits that shape the architecture:

- **One process and SQLite's one writer** ([Scalability](#scalability-one-process-and-what-sqlite-allows)).
- **Searches over all of an account's vectors** with no index ([backlog](backlog.md#the-searches-vectors-cached-in-the-process)), and the whole catalog in each read of it ([backlog](backlog.md#the-catalog-read-whole)).
- **The judge is not calibrated** ([backlog](backlog.md#the-search-for-replaceable-things-not-calibrated)), and a part of the catalog is searched on the 50 items that one tool returned at most ([backlog](backlog.md#decluttering-a-large-part-of-the-catalog)).
- **Provisional models** ([backlog](backlog.md#provisional-decisions)), and the texts of the knowledge base, the judge and the functions in English ([backlog](backlog.md#other-languages)).
- **The app bounds the pace of the AI requests, not a day's spending:** a credit limit on the key at OpenRouter, with a daily, weekly or monthly reset, caps it ([install.md](install.md#what-you-need)).
- **Failed embeddings** wait for the item's next save or the next start's backfill, and nothing tells the person meanwhile.
- **Text only between requests:** the agents replay the replies, not the tool results, and the reply arrives whole, after the run ([backlog](backlog.md#the-reply-streamed-as-it-is-written)).

### Accounts and backups

- **A sign-in is the device's whole access** for up to 30 days, short of the passkeys, a code for a new device and the deletion.
- **A device that makes no passkeys has no way in,** and neither has a browser on plain HTTP beyond `localhost` ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)).
- **A restored backup** brings each account back as it was, a deleted one too ([backlog](backlog.md#privacy-and-legal-terms-d3)).
- **Passkeys have run on the author's Mac and iPhone and in Safari on the iOS Simulator alone** ([backlog](backlog.md#passkeys-on-real-devices)).
- **Safari may keep the pictures** after a sign-out ([backlog](backlog.md#the-pictures-after-a-sign-out-in-safari)).
- **Two devices that edit one item** overwrite each other ([backlog](backlog.md#edit-conflicts-between-devices)).
