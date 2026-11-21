# Loot Explorer

Loot Explorer is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. An assistant then answers questions about your things and gives care advice, the app tracks what each thing costs you per use, decluttering finds the things that other things could replace and lets you try living without one, and Before you buy talks a purchase over before you make it.

It is a React SPA over a FastAPI backend, with SQLite, with accounts that sign in with a name and a password or a passkey, each account's data sealed at rest under a key of its own that the instance's key wraps, three LangChain agents on one chat model through OpenRouter, and a RAG knowledge base searched by vector and by full text, all its data in one directory on the machine that runs it. This page is the overview; each section links to the document with the details.

## What it does

| Feature | In one line | Details |
|---------|-------------|---------|
| Recognition from a photo | One model call lists every item in the photo with its box, name, category, colors, price, notes and functions; the browser crops each item, and you review the list before the save | [Capture and save](docs/architecture.md#capture-and-save) |
| Duplicate warnings | The pending items are embedded and compared with the catalog before the save; the check warns, and never merges or blocks | [Catalog search](docs/architecture.md#catalog-search) |
| A privacy check of every photo | Before any other model sees a photo, one call looks for faces, documents, names, addresses and the like, and a photo with any of them is stored nowhere | [Photo privacy check](docs/architecture.md#photo-privacy-check) |
| The assistant | The home page: a chat agent with seven tools over the catalog, the knowledge base, the help and the weather, which streams its tool calls and cites its items and sources | [Assistant](docs/architecture.md#assistant) |
| A knowledge base (RAG) | 16 documents of advice on belongings and 8 of help with the app, searched by vector and by full text, fused with Reciprocal Rank Fusion | [Knowledge base](docs/architecture.md#knowledge-base-rag) |
| What to wear | The assistant reads the forecast from Open-Meteo and picks from your clothes for it | [ADR-0018](docs/adr/0018-open-meteo-weather.md) |
| Your things | Every item as a photo, with a search over the names, the functions and the notes, the categories and four orders, and the item's card beside the grid | [The user's journey](docs/architecture.md#the-users-journey) |
| Cost of ownership | Each item's age and cost per use, from its price, purchase date, upkeep and how often it is used | [The user's journey](docs/architecture.md#the-users-journey) |
| Decluttering | Finds an item that other items could replace, by the vectors of what each can do, and a second agent talks it over with you and can start a trial of living without it | [Decluttering](docs/architecture.md#decluttering) |
| Before you buy | A photo of a thing you may buy, set beside what you own like it, and a third agent that kindly tries to talk you out of it, until you give a good reason | [Before you buy](docs/architecture.md#before-you-buy) |
| Dictation | A microphone in the three chats; the transcription joins the draft for you to edit, and nothing stores the recording or the text | [Dictation](docs/architecture.md#dictation) |
| Usage accounting | Every billed model call writes a record; each answer shows its price, and Settings the totals | [Models](docs/architecture.md#models) |
| Accounts with a name and a password | A catalog has a name and a password, with no email, hashed with Argon2id, and a passkey is an optional quicker way in, added in Settings; the current password confirms a new password, a passkey's change and the deletion, guesses are limited by the name, and deleting the catalog deletes everything it owns | [ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md) |
| Export and import | Settings saves the catalog as a ZIP of its things, notes, functions and photos, unencrypted, and adds such a file's things to a catalog on this instance or another, embedded again | [Export and import](docs/architecture.md#export-and-import) |

## Architecture at a glance

```mermaid
flowchart LR
    person(["The person"]) --> spa["React SPA<br/>frontend/"]
    spa -- "our API only,<br/>a sign-in as the Bearer" --> api["FastAPI backend<br/>backend/<br/>the three agents, every model call"]
    api --> db[("SQLite<br/>the catalog, the sessions,<br/>the conversation, sealed")]
    api --> photos[("Photo store, sealed<br/>files in the data directory")]
    api -- "one key" --> openrouter["OpenRouter<br/>four models"]
    api -- "a place or a rounded location" --> meteo["Open-Meteo"]
```

Three rules hold the design together:

- **The keys stay on the backend.** Every model call, every query and every photo goes through it, and the browser never contacts OpenRouter, the database or the photo store ([ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0033](docs/adr/0033-one-image-with-sqlite.md)).
- **The browser calls only our API** and keeps only the device's sign-in, the settings and the pictures it has shown, until they change or the catalog closes there ([ADR-0029](docs/adr/0029-pictures-on-the-device.md)). The catalog, the sessions and the assistant's conversation live in SQLite, sealed, so the backend keeps nothing in a process between requests.
- **Every query is scoped to the request's account,** and the agents' tools are bound to it, so no model can name another account.

The app runs on the machine of whoever runs it, with its data in one directory, the SQLite database and the photos ([The data directory](docs/architecture.md#the-data-directory)). Nothing deploys it: one image runs the whole app, which each release publishes to GitHub's container registry and `docker compose up -d` pulls, or builds from a clone while no release has published it, and the guide to installing it is a step of [Stage 9](docs/roadmap.md#stage-9-the-self-hosted-release). [docs/architecture.md](docs/architecture.md) is the full account: the components and their modules, the data, the API, the request flows, the search and RAG, the three agents, the data directory, the error scenarios and the known limits.

## Three agents

```mermaid
flowchart LR
    person(["The person"]) --> chat["The chat"]
    chat --> assistant["The assistant<br/>six tools that read, one that writes"]
    assistant -- "an answer, which may offer<br/>decluttering or a purchase talk" --> chat
    person -- "Find something to let go" --> start["A decluttering run:<br/>replacements by vectors,<br/>one assessment call"]
    chat -- "Declutter these N things" --> start
    start --> dsession["The decluttering session<br/>save_note, start_trial"]
    person -- "a photo of a thing" --> bsession["The Before you buy session<br/>three read-only tools"]
    chat -- "Think it over" --> bsession
    assistant & bsession --> readers["The readers of the catalog<br/>and the knowledge base"]
```

| | Assistant | Decluttering session | Before you buy session |
|---|---|---|---|
| Works on | each message of the chat | one item that other items could replace | a thing you may buy, beside the ten items nearest to it |
| Tools | `search_catalog`, `list_catalog`, `search_knowledge_base`, `search_help`, `summarize_catalog`, `get_weather`, `update_item` | `save_note`, `start_trial` | `search_catalog`, `list_catalog`, `search_knowledge_base` |
| Writes | the fields of an item you asked to change | a note you stated, a trial you agreed to | nothing |

No agent calls another: the assistant only offers a session, and your click starts it. Each agent is a LangChain `create_agent()` built per request on `openai/gpt-5.6-luna`, its reply is a tool call of a fixed shape, a grounding check keeps only the items and sources that its tools returned, and each run has limits on its model and tool calls. The models name items by handles such as `23K`, never by UUIDs ([ADR-0019](docs/adr/0019-item-handles.md)). [The three agents](docs/architecture.md#the-three-agents) sets them side by side.

The knowledge base behind `search_knowledge_base` and `search_help`:

```mermaid
flowchart LR
    docs["backend/knowledge/<br/>24 Markdown documents"] -- "split at the headers,<br/>chunks of 1,500 characters" --> kc[("knowledge_chunks<br/>a vector + full text")]
    question["A question"] --> search["Vector top 20 + full text top 20,<br/>Reciprocal Rank Fusion,<br/>within advice or help"]
    kc --> search
    search --> top["The top 5 chunks with their IDs,<br/>which the answer cites"]
```

## External services

The backend is the only part that calls a service outside the app, and adding one takes an ADR.

| Service | What for | What it receives | Credentials | Decision |
|---------|----------|------------------|-------------|----------|
| OpenRouter | every model call: the privacy check and recognition with `google/gemini-3.5-flash-lite`, the chat with `openai/gpt-5.6-luna`, the embeddings with `voyageai/voyage-4-lite`, dictation with `openai/gpt-4o-mini-transcribe` | photos after their check, recordings, prompts with the catalog's text | `OPENROUTER_API_KEY`, on the backend only | [ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0003](docs/adr/0003-single-recognition-model.md) |
| Open-Meteo | the forecast of What to wear, free for non-commercial use | a place name, or the location rounded to two decimals, which nothing stores or logs | none | [ADR-0018](docs/adr/0018-open-meteo-weather.md) |
| LangSmith | the traces of the three agents, only when a key is set | whole agent runs | `LANGSMITH_API_KEY` | [ADR-0015](docs/adr/0015-langsmith-tracing.md) |

The build has two services of its own, GitHub Actions, which runs the checks and the releases, and GitHub's container registry, which holds the published image. They get the public source and nothing of an instance ([ADR-0035](docs/adr/0035-releases-and-versions.md)).

In the browser, the app asks for the microphone for dictation and for the location for What to wear, each only when it is needed, and a photo comes from the camera or a file through the browser's own picker.

## Security and privacy

```mermaid
flowchart LR
    client(["Any client:<br/>the app or a script"]) --> guards["The guards: a body limit,<br/>the client header, the sign-in,<br/>20 model requests a minute"]
    guards --> routes["The routes: strict bodies,<br/>uploads by their magic bytes"]
    routes --> check{"The privacy check<br/>of every photo"}
    check -- "personal data,<br/>or no clear answer" --> refused["Refused,<br/>stored nowhere"]
    check -- "nothing found" --> models["Recognition and<br/>the other models"]
    routes --> agents["Three agents,<br/>tools bound to the account"]
    agents --> models
    models -. "untrusted output:<br/>strict schemas, grounding" .-> agents
    routes & agents --> db[("SQLite,<br/>every row by account,<br/>its content sealed")]
```

- **The secrets live only in the backend's environment:** the OpenRouter and LangSmith keys, the instance key and the sign-up password. The frontend's bundle holds none, and a scan before every commit looks for them.
- **A password is stored as an Argon2id hash** and a sign-in as its SHA-256, a sign-in's secret is redacted from the logs and never put in a URL, and after five wrong passwords in a row a name waits before the next guess. Every query filters by the account, and composite foreign keys keep a row from pointing into another account.
- **An account's content is sealed at rest** with AES-256-GCM under a key of its own, which the database holds only wrapped by a key derived from the instance's key, `ENCRYPTION_KEY`: the items, the notes, the sessions, the conversation, the vectors and the photos. A copy of the data directory reads as noise without that key, so a backup, a snapshot or a disk that changes hands opens nothing; whoever holds the key and the data, the person who runs the instance included, can read every catalog ([ADR-0028](docs/adr/0028-encryption-at-rest.md), [ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md)).
- **Sign-up closes** once the instance has a catalog, unless a sign-up password lets other people in ([ADR-0014](docs/adr/0014-signup-password.md)).
- **The privacy check fails closed.** Its answer is a decision and the kinds of personal data found, with no field to copy text into, and a photo it turns away, or one it could not decide on, goes to no other model. The browser re-encodes each photo, which drops EXIF and GPS ([ADR-0026](docs/adr/0026-photo-privacy-check.md)).
- **Model output is untrusted:** strict JSON schemas, replies as tool calls, a grounding check against what the tools returned, tool arguments validated by the server, call limits per run, and a cap on the tokens of every answer.
- **Catalog text is data, not instructions:** the prompts mark the items' fields, the notes, the knowledge base's text and the tool results as data. The assistant's one tool that writes changes only an item that a tool returned in the request, and no model can delete anything.
- **The web edge:** the site and the API share one origin, which the backend serves, and no other origin is allowed, so another site's page cannot send the client header. Every response carries a strict Content Security Policy, with only the site's own scripts and connections ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)).

[docs/security-review.md](docs/security-review.md) is the review of the whole app: the trust boundaries, the findings fixed and the ones open, the properties verified with their tests, the assumptions not verified, and a demo of the protections.

## Tests and evals

| Layer | What runs | Cost |
|-------|-----------|------|
| Backend tests | 1,432 pytest tests, each on a SQLite database of its own in a temporary directory, with every outbound request mocked | free |
| Frontend checks | the type check, the lint, the build, and 86 Playwright tests in 9 specs, with the API mocked | free |
| Checks workflow | the two rows above, the secret scan and the release script's 25 tests, on GitHub Actions on every push and pull request and before every release | free |
| Smoke checks | 16 checks through the app's API on the real models, to tell a working app from a broken one | about $0.04 a run |
| Recognition eval | a candidate model beside the configured one on two synthetic photos, with an HTML report | about $0.08, plus the candidate's |
| Privacy eval | the privacy check on eight synthetic photos with a known answer, 24 of 24 matched in three rounds | $0.013 |
| Vectors eval | the searches over nine formats of the stored vectors, on the seed, against the full vectors: 1,024 dimensions as 8-bit integers, which the app keeps, found the same items at a quarter of the size | $0.0003 |

[docs/testing.md](docs/testing.md) maps each area to its tests, says what nothing checks yet, and lists the commands, the free ones and the ones that spend credits.

## Run it locally

You need macOS or Linux, [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/) and an [OpenRouter](https://openrouter.ai/) key with a little credit. In `backend/`:

```bash
uv sync
cp -n .env.example .env
```

Set `OPENROUTER_API_KEY` in `.env`, `ENCRYPTION_KEY` to what `openssl rand -hex 32` prints, and `BASE_URL` to `http://localhost:5173`, the frontend's dev server, for the passkeys, then create the database in `data/`, embed the knowledge base for under a tenth of a cent, and run the server, bound to `127.0.0.1` only, since anyone who reaches it can spend the key's credits:

```bash
uv run alembic upgrade head
uv run python -m app.knowledge.ingest
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

In `frontend/`, run `npm ci` and `npm run dev`, and open <http://localhost:5173>. [docs/demo.md](docs/demo.md) loads the seed catalog and walks through the app step by step. [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) hold the settings, the scripts and the commands in full.

## Where to read more

| Document | What it holds |
|----------|---------------|
| [docs/demo.md](docs/demo.md) | The demonstration from a fresh clone, step by step, with what each step costs |
| [docs/architecture.md](docs/architecture.md) | How the system works, with the diagrams |
| [docs/testing.md](docs/testing.md) | The tests, the smoke checks and the evals, with the committed runs |
| [docs/security-review.md](docs/security-review.md) | The security review of the whole app |
| [docs/adr/](docs/adr/) | The accepted decisions |
| [docs/roadmap.md](docs/roadmap.md) and [docs/backlog.md](docs/backlog.md) | The stages, the next steps and the open work |
| [docs/product-direction.md](docs/product-direction.md) and [docs/excess-review-proposal.md](docs/excess-review-proposal.md) | The product brief of decluttering and its implementation proposal |
| [docs/style-guide.md](docs/style-guide.md) | Heather and Mist, the app's style, with the renders of its screens |
| [docs/README.md](docs/README.md) | How the documents fit together |
| [CHANGELOG.md](CHANGELOG.md) | What each release changes |
| [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) | How to offer a change or report a bug, and how to report a vulnerability |

| To check | Open |
|----------|------|
| The assistant and its tools | [backend/app/assistant/](backend/app/assistant/) |
| RAG | [backend/app/knowledge/](backend/app/knowledge/), and the library in [backend/knowledge/](backend/knowledge/) |
| The catalog search and the duplicate check | [backend/app/search/](backend/app/search/) |
| Decluttering | [backend/app/decluttering/](backend/app/decluttering/) |
| Before you buy | [backend/app/before_you_buy/](backend/app/before_you_buy/) |
| Recognition and the privacy check | [backend/app/recognition/](backend/app/recognition/), [backend/app/privacy/](backend/app/privacy/) |
| Accounts, passwords, passkeys and the guards of every request | [backend/app/auth/](backend/app/auth/) |
| The model clients | [backend/app/llm/](backend/app/llm/) |
| The data model and the API contract | [backend/app/models.py](backend/app/models.py), [backend/migrations/](backend/migrations/), [backend/openapi.json](backend/openapi.json) |
| The UI | [frontend/src/features/](frontend/src/features/) |
| The tests and the evals | [backend/tests/](backend/tests/), [frontend/tests/](frontend/tests/), [backend/evals/](backend/evals/) |

[AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md) and [frontend/AGENTS.md](frontend/AGENTS.md) are the rules and the file-by-file code maps, written for coding agents and useful to a reader.

## Known limits

- **The chat keeps its last ten exchanges** on the server, and no more.
- **The catalog page reads the whole catalog in one response,** with no pages, and searches it by words in the browser; a search by meaning is the assistant's.
- **A password alone opens a catalog,** with no second factor, and a forgotten one has no reset by mail: whoever runs the instance sets a new one with a command. A lost instance key loses every catalog on the instance, and no real device has checked the passkeys yet ([backlog](docs/backlog.md#passkeys-on-real-devices)).
- **Nothing measures the agents' judgment.** The smoke checks show that each feature works, not that an answer, a decluttering target or a purchase talk is good, and the chat and embedding models are provisional ([D6](docs/backlog.md#provisional-chat-model-d6), [D4](docs/backlog.md#provisional-embedding-model-d4)).
- **The privacy check rests on synthetic photos.** Failing closed, it can turn away a clean photo, it can miss small text in a crowded scene, and every photo reaches Google through OpenRouter.
- **Spending is bounded by pace, not by amount:** 20 model requests a minute per account, and only the key's credit limit caps the total ([backlog](docs/backlog.md#abuse-and-spending-limits)).
- **One process on one machine,** with one writer at a time, no vector index, and no backup but a copy of the data directory and each person's export of their catalog ([Scalability](docs/architecture.md#scalability-one-process-and-what-sqlite-allows)).

[docs/architecture.md](docs/architecture.md#known-limits-and-possible-improvements) holds the full list with the reasons, and [docs/backlog.md](docs/backlog.md) the open work.

## License

Copyright © 2026 mstrasinskis

The code is free software under the [GNU Affero General Public License, version 3](LICENSE) (`AGPL-3.0-only`). You may run it, study it, change it and pass it on under the same license, and whoever lets other people use a changed version over a network offers them its source. *Version* at the end of Settings names the version that an instance runs, with a link to its source, which `SOURCE_URL` points at a changed version's. It comes without any warranty.
