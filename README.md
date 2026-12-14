# Loot Explorer

[![Checks](https://github.com/mstrasinskis/loot-explorer/actions/workflows/checks.yml/badge.svg)](https://github.com/mstrasinskis/loot-explorer/actions/workflows/checks.yml)
[![Release](https://img.shields.io/github/v/release/mstrasinskis/loot-explorer)](https://github.com/mstrasinskis/loot-explorer/releases/latest)
[![License: AGPL-3.0](https://img.shields.io/github/license/mstrasinskis/loot-explorer)](LICENSE)

A personal inventory that you run yourself: photograph your belongings, let AI list them, and see what each one costs you per use, with an assistant that knows your things, decluttering that finds what you could live without, and a second thought before you buy. Loot Explorer is for personal use: an instance holds your own catalog and those of the people you live with, and is not a service for other people.

<img src="docs/screenshots/assistant-desktop.png" width="800" alt="The assistant on a desktop: asked what to wear tomorrow, a short answer with six cited things as photo cards, the sources, the credit to Open-Meteo, and the line of tool calls and cost">

The pictures on this page are the real frontend over hand-written sample API responses, not model output, taken by `npm run screenshots` in `frontend/`.

## Start it

You need Docker with Compose and an [OpenRouter](https://openrouter.ai/) key with a little credit. In a clone:

```bash
git clone https://github.com/mstrasinskis/loot-explorer.git
cd loot-explorer
cp .env.example .env
```

In `.env`, set `OPENROUTER_API_KEY` to the key. Then:

```bash
docker compose up -d
```

and open <http://localhost:8000>, where *Create a new catalog* makes yours with a passkey of the computer. A passkey belongs to its address, so for your phones, put HTTPS in front first, as below, and create the catalog there. Compose pulls the image that a release publishes, or builds it from the clone while none has. The catalogs live in `data/` beside it, in the clear, so encrypt the disk and the backups ([Keep the data safe](docs/install.md#keep-the-data-safe)).

### Deploy it for your phones

The app is made for the phone, which photographs your things. Another device reaches it through HTTPS in front, which the passkeys, the only way in, the location and the microphone need too. Two ways take the fewest steps ([The quickest way](docs/install.md#the-quickest-way)):

- **On your computer, with Tailscale.** Install [Tailscale](https://tailscale.com/download) on the computer and on each phone, run `tailscale serve --bg 8000`, put the `https://…ts.net` address that it prints in `.env` as `BASE_URL`, and run `docker compose up -d` again. Each phone opens that address wherever it is, while the computer is on, and the data stays on the computer ([Tailscale Serve](docs/install.md#tailscale-serve)).
- **On Railway, in the cloud.** A service from the published image, a volume at `/data`, your key, a sign-up password and `BASE_URL` as its variables, and a domain that Railway makes: no command line, for a monthly bill ([Railway](docs/install.md#railway)).

[docs/install.md](docs/install.md) is the whole guide: Caddy with a domain on a server of your own, [the other hosts in the cloud](docs/install.md#a-host-in-the-cloud), Render, Fly.io and a rented machine, and what leaves an instance. [docs/settings.md](docs/settings.md) lists every setting, and [docs/running.md](docs/running.md) covers upgrades, backups and the first errors.

## What it does

### Photograph your things

One photo of a shelf or a drawer, and one model call lists every thing in it with its box, name, category, colors, price, notes and functions, what it can do. The browser crops each thing, and you review the list, with the price and the use on sliders, before anything is saved. The things about to be saved are compared with the catalog, and a likely duplicate gets a warning, never a merge or a block ([Capture and save](docs/architecture.md#capture-and-save), [Catalog search](docs/architecture.md#catalog-search)).

<p>
  <img src="docs/screenshots/capture-desktop.jpg" width="600" alt="The capture review on a desktop: 23 things found in a photo of outdoor gear, with a marker on each, a card asking for a look at a possible duplicate, and the rows to review">
  <img src="docs/screenshots/capture-phone.jpg" width="190" alt="The capture review on a phone">
</p>

### Ask the assistant

The home page is a chat with an agent of eight tools. It searches and sums up the catalog, answers care questions from a library of 16 documents of advice, and questions about the app from 8 of help, both searched by vector and by full text and fused with Reciprocal Rank Fusion, picks from your clothes for the forecast from Open-Meteo, finds the things that could replace each other when you ask to declutter, and changes a thing's fields when you ask. An answer streams its tool calls, cites the things and the sources it used, opens a thing's card when you ask to see it, and can offer a talk about a purchase ([Assistant](docs/architecture.md#assistant), [Knowledge base](docs/architecture.md#knowledge-base-rag), [ADR-0018](docs/adr/0018-open-meteo-weather.md)).

<img src="docs/screenshots/assistant-phone.png" width="260" alt="The assistant on a phone: the answer about what to wear tomorrow, with the things it cites">

### Your things

Every thing as a photo, with a search over the names, the functions and the notes, the marks, the categories and four orders, and the thing's card beside the grid: its marks, its age and its cost per use, from its price, purchase date, upkeep and how often it is used ([The user's journey](docs/architecture.md#the-users-journey)).

<p>
  <img src="docs/screenshots/things-desktop.jpg" width="600" alt="Your things on a desktop: 33 things as a grid of photos with the search, the marks and the categories, and one thing's card beside it with the buttons Loved and Rethink, its cost per use, price, age, usage and functions">
  <img src="docs/screenshots/things-phone.jpg" width="190" alt="Your things on a phone: the grid of photos">
</p>

### Declutter

Ask the assistant to declutter, your whole catalog or a part of it, such as your bags. A search takes the pairs of things that can do something alike, by the vectors of what each can do, has the chat model judge each pair, whether one of the two could go because the other does its job in your life, and forms groups of the things that could replace each other, which the chat shows under the reply; meanwhile the chat says how far the search is and about how long it still takes. You mark what you love, which no search offers to go, and what to rethink, which waits under its filter in *Your things*: no model sets a mark or deletes a thing. The verdicts are kept, so a later search compares only the pairs that are new ([Decluttering](docs/architecture.md#decluttering), [ADR-0036](docs/adr/0036-decluttering-in-the-chat.md)).

<p>
  <img src="docs/screenshots/decluttering-desktop.png" width="600" alt="The chat on a desktop after a request to declutter: a group of three pans that fry and sear on the hob, each with what only it does and the buttons Loved and Rethink, the wok marked as one that could go, and a group of kettles under it">
  <img src="docs/screenshots/decluttering-phone.png" width="190" alt="The groups of a decluttering search in the chat on a phone">
</p>

### Before you buy

A photo of a thing you may buy, or a purchase you mention in the chat, opens a talk with a second agent. It sets the thing beside the ten things you own nearest to it, and kindly tries to talk you out of it, until you give a good reason ([Before you buy](docs/architecture.md#before-you-buy)).

<p>
  <img src="docs/screenshots/before-you-buy-desktop.png" width="600" alt="Before you buy on a desktop: a drip coffee maker beside three things already owned for coffee, and two turns of the talk about buying it">
  <img src="docs/screenshots/before-you-buy-phone.png" width="190" alt="Before you buy on a phone">
</p>

### And

- **Dictation** in both chats, the assistant's and a Before you buy session's: the transcription joins your draft for you to edit, and nothing stores the recording or the text ([Dictation](docs/architecture.md#dictation)).
- **Accounts with passkeys alone,** with a name, no password and no email. The creation makes the catalog's first passkey, *Add a device* in Settings gives a one-time code with which another device makes its own, a passkey of the catalog confirms a passkey's adding and removal, such a code and the deletion, and deleting the catalog deletes everything it owns ([ADR-0043](docs/adr/0043-accounts-with-passkeys-alone.md)).
- **Export and import:** Settings saves the catalog as a ZIP of its things, notes, functions and photos, unencrypted, and adds such a file's things to a catalog on this instance or another, embedded again ([Export and import](docs/architecture.md#export-and-import)).
- **What the AI costs:** every billed model call writes a record, each answer shows its price, and Settings the totals ([Models](docs/architecture.md#models)).

## What it doesn't do

- **No AI of its own.** Every model runs on OpenRouter, with the key of whoever runs the instance and at their cost; there are no local models and no mode without AI ([backlog](docs/backlog.md#another-provider-or-local-models)).
- **No work offline.** The catalog lives on the server, and the browser keeps only the pictures it has shown.
- **No catalog shared between people.** A household shares one account, each person with a passkey of their own ([backlog](docs/backlog.md#a-catalog-shared-by-a-household)).
- **No mail, no administrator, no password.** A passkey alone opens a catalog, so a browser without passkeys, or on plain HTTP beyond `localhost`, has no way in. A device without a passkey of the catalog comes in with a one-time code, from *Add a device* on a device that is signed in, or from whoever runs the instance, who prints a recovery code with a command ([running.md](docs/running.md#a-lost-passkey)).
- **No public service.** It is for yourself and a few people you trust: one process on one machine, which limits the pace of the AI requests, not what they cost.
- **English only,** in its screens, in the functions of things and in the full-text search, though the assistant answers in the language you write in. Prices are in US dollars ([backlog](docs/backlog.md#prices-in-another-currency)).
- **No import from other apps.** *Import* reads the app's own export alone.

## What leaves an instance

The server calls three services, only for what someone is doing at that moment: OpenRouter, with the instance's key, which passes each request to the provider of its model, gets every photo to recognize, the recordings of dictation, and the text of the chats, of the catalog that the agents read and of each thing to embed for search; Open-Meteo gets a place name or a location rounded to two decimals, only for a question about the weather; and LangSmith gets the chats' runs, only when its key is set. Nothing else: no telemetry, no check for updates, no analytics, and the page loads nothing from another site ([install.md](docs/install.md#what-leaves-an-instance)).

## For readers of the code

It is a React SPA over a FastAPI backend, with SQLite, with accounts that sign in with passkeys alone, two LangChain agents on a quick or a thorough chat model through OpenRouter, and a RAG knowledge base searched by vector and by full text, all its data in one directory on the machine that runs it. Each section below links to the document with the details.

### Architecture at a glance

```mermaid
flowchart LR
    person(["The person"]) --> spa["React SPA<br/>frontend/"]
    spa -- "our API only,<br/>a sign-in in a cookie" --> api["FastAPI backend<br/>backend/<br/>the two agents, every model call"]
    api --> db[("SQLite<br/>the catalog, the sessions,<br/>the conversation")]
    api --> photos[("Photo store<br/>files in the data directory")]
    api -- "one key" --> openrouter["OpenRouter<br/>five models"]
    api -- "a place or a rounded location" --> meteo["Open-Meteo"]
```

Three rules hold the design together:

- **The keys stay on the backend.** Every model call, every query and every photo goes through it, and the browser never contacts OpenRouter, the database or the photo store ([ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0033](docs/adr/0033-one-image-with-sqlite.md)).
- **The browser calls only our API** and keeps only the device's sign-in, in a cookie that no script reads, the settings, and the pictures it has shown, in its own cache until a sign-out there clears it ([ADR-0040](docs/adr/0040-the-sign-in-in-a-cookie.md)). The catalog, the sessions and the assistant's conversation live in SQLite, and the backend's process keeps no content between requests, only the counts of an account's model requests and of a name's wrong passwords, which a restart forgets.
- **Every query is scoped to the request's account,** and the agents' tools are bound to it, so no model can name another account.

The app runs on the machine of whoever runs it, with its data in one directory, the SQLite database and the photos ([The data directory](docs/architecture.md#the-data-directory)). No service hosts it for you: one image runs the whole app, which each release publishes to GitHub's container registry and `docker compose up -d` pulls, or builds from a clone while no release has published it ([The image](docs/architecture.md#the-image), [Releases](docs/architecture.md#releases)). [docs/architecture.md](docs/architecture.md) is the full account: the components and their modules, the data, the API, the request flows, the search and RAG, the two agents, the data directory, the error scenarios and the known limits.

### Two agents

```mermaid
flowchart LR
    person(["The person"]) --> chat["The chat"]
    chat --> assistant["The assistant<br/>six tools that read, the search<br/>for replaceable things, one that writes"]
    assistant -- "an answer, which may carry groups<br/>to mark, or offer a purchase talk" --> chat
    assistant -- "find_replaceable" --> search["The search:<br/>pairs by vectors, the judge's calls,<br/>groups by the code"]
    person -- "a photo of a thing" --> bsession["The Before you buy session<br/>three read-only tools"]
    chat -- "Think it over" --> bsession
    assistant & bsession --> readers["The readers of the catalog<br/>and the knowledge base"]
```

| | Assistant | Before you buy session |
|---|---|---|
| Works on | each message of the chat | a thing you may buy, beside the ten items nearest to it |
| Tools | `search_catalog`, `list_catalog`, `search_knowledge_base`, `search_help`, `summarize_catalog`, `get_weather`, `find_replaceable`, `update_item` | `search_catalog`, `list_catalog`, `search_knowledge_base` |
| Writes | the fields of an item you asked to change, and the verdicts of a search for replaceable things | nothing |

No agent calls another: the assistant only offers a session, and your click starts it. The search for replaceable things is no agent: the assistant's tool runs it, structured calls to `openai/gpt-5.6-luna` over pairs of items, and the code forms the groups, so no model decides which things stand together. Each agent is a LangChain `create_agent()` built per request on the model of the account's *Answers* in Settings, `openai/gpt-6.1-terra` for *Thorough*, a new account's, or `openai/gpt-5.6-luna` for *Quick* ([ADR-0038](docs/adr/0038-quick-and-thorough-chats.md)), its reply is a tool call of a fixed shape, a grounding check keeps only the items and sources that its tools returned, and each run has limits on its model and tool calls. The models name items by handles such as `23K`, never by UUIDs ([ADR-0019](docs/adr/0019-item-handles.md)). [The two agents](docs/architecture.md#the-two-agents) sets them side by side.

The knowledge base behind `search_knowledge_base` and `search_help`:

```mermaid
flowchart LR
    docs["backend/knowledge/<br/>24 Markdown documents"] -- "split at the headers,<br/>chunks of 1,500 characters" --> kc[("knowledge_chunks<br/>a vector + full text")]
    question["A question"] --> search["Vector top 20 + full text top 20,<br/>Reciprocal Rank Fusion,<br/>within advice or help"]
    kc --> search
    search --> top["The top 5 chunks with their IDs,<br/>which the answer cites"]
```

The code of each agent is in `backend/app/`, `assistant/` and `before_you_buy/`, with the search for replaceable things in `decluttering/`, the knowledge base in `knowledge/`, the catalog's searches in `search/`, and the library itself in [backend/knowledge/](backend/knowledge/).

### External services

The backend is the only part that calls a service outside the app, and adding one takes an ADR.

| Service | What for | What it receives | Credentials | Decision |
|---------|----------|------------------|-------------|----------|
| OpenRouter | every model call: recognition with `google/gemini-3.5-flash-lite`, the chats with `openai/gpt-6.1-terra`, or on *Quick* with `openai/gpt-5.6-luna`, which also judges the search for replaceable things, extracts the functions and summarizes the conversation, the embeddings with `voyageai/voyage-4-lite`, dictation with `openai/gpt-4o-mini-transcribe` | photos, recordings, prompts with the catalog's text | `OPENROUTER_API_KEY`, on the backend only | [ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0003](docs/adr/0003-single-recognition-model.md) |
| Open-Meteo | the forecast of What to wear, free for non-commercial use | a place name, or the location rounded to two decimals, which nothing stores or logs | none | [ADR-0018](docs/adr/0018-open-meteo-weather.md) |
| LangSmith | the traces of the two agents, only when a key is set | whole agent runs | `LANGSMITH_API_KEY` | [ADR-0015](docs/adr/0015-langsmith-tracing.md) |

The build has two services of its own, GitHub Actions, which runs the checks and the releases, and GitHub's container registry, which holds the published image. They get the public source and nothing of an instance ([ADR-0035](docs/adr/0035-releases-and-versions.md)).

In the browser, the app asks for the microphone for dictation and for the location for What to wear, each only when it is needed, and a photo comes from the camera or a file through the browser's own picker.

### Security and privacy

```mermaid
flowchart LR
    client(["Any client:<br/>the app or a script"]) --> guards["The guards: a body limit,<br/>the client header, the sign-in,<br/>20 model requests a minute"]
    guards --> routes["The routes: strict bodies,<br/>uploads by their magic bytes"]
    routes --> models["Recognition and<br/>the other models"]
    routes --> agents["Two agents,<br/>tools bound to the account"]
    agents --> models
    models -. "untrusted output:<br/>strict schemas, grounding" .-> agents
    routes & agents --> db[("SQLite,<br/>every row by account")]
```

- **The secrets live only in the backend's environment:** the OpenRouter and LangSmith keys and the sign-up password. The frontend's bundle holds none, and a scan before every commit looks for them.
- **A passkey is the only key:** bound to the site and unlocked on the device, it cannot be phished or guessed, and the server holds only its public key. A sign-in and a one-time code are stored as their SHA-256. The browser keeps a sign-in's secret in an `HttpOnly` cookie, which no script on the page reads, the logs redact it, and no URL holds it. Every query filters by the account, and composite foreign keys keep a row from pointing into another account.
- **The data directory holds the catalogs in the clear:** whoever reads it, or a copy of it, reads every catalog, the person who runs the instance included. The disk's encryption and an encrypting backup tool, such as restic or borg, protect it and its copies, not a key of the app ([ADR-0039](docs/adr/0039-no-encryption-at-rest.md)).
- **Sign-up closes** once the instance has a catalog, unless a sign-up password lets other people in ([ADR-0014](docs/adr/0014-signup-password.md)).
- **The browser re-encodes each photo** before it leaves the device, which drops EXIF and GPS.
- **Model output is untrusted:** strict JSON schemas, replies as tool calls, a grounding check against what the tools returned, tool arguments validated by the server, call limits per run, and a cap on the tokens of every answer.
- **Catalog text is data, not instructions:** the prompts mark the items' fields, the notes, the knowledge base's text and the tool results as data. The assistant's one tool that writes changes only an item that a tool returned in the request, and no model can delete anything.
- **The web edge:** the site and the API share one origin, which the backend serves, and no other origin is allowed, so another site's page cannot send the client header, and the sign-in's cookie is `SameSite=Lax`. Every response carries a strict Content Security Policy, with only the site's own scripts and connections ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)).

[docs/security-review.md](docs/security-review.md) is the review of the whole app: the trust boundaries, the findings fixed and the ones open, the properties verified with their tests, the assumptions not verified, and a demo of the protections.

### Tests and evals

| Layer | What runs | Cost |
|-------|-----------|------|
| Backend tests | 1,577 pytest tests, each on a SQLite database of its own in a temporary directory, with every outbound request mocked | free |
| Frontend checks | the type check, the lint, the build, and 114 Playwright tests in 12 specs, with the API mocked, in Desktop Chrome and in WebKit on a phone | free |
| Built app | one Playwright test of the build on the real backend, with no provider reachable, in Desktop Chrome and in WebKit on a phone: the Content Security Policy, a catalog created and signed in to with a passkey of software, the sign-in's cookie, the pictures and the routes | free |
| Checks workflow | the two rows above, the secret scan and the release script's 25 tests, on GitHub Actions on every push and pull request and before every release | free |
| Smoke checks | 15 checks through the app's API on the real models, to tell a working app from a broken one | about $0.03 a run on `openai/gpt-5.6-luna`, the quick model that it runs on, and $0.06 to $0.08 on `openai/gpt-6.1-terra` |
| Recognition eval | a candidate model beside the configured one on three synthetic photos, with an HTML report | about $0.12, plus the candidate's |
| Vectors eval | the searches over nine formats of the stored vectors, on the seed, against the full vectors: 1,024 dimensions as 8-bit integers, which the app keeps, found the same items at a quarter of the size | $0.0003 |
| Replaceable eval | the search for replaceable things on the seed, against its answer key: the key's pairs among the pairs that the vectors propose, without a request, and with `--judge` the judge's verdicts and the groups, with the calls' cost and time | the first stage free; the judged one spends credits, $0.05 a run |

[docs/testing.md](docs/testing.md) maps each area to its tests, says what nothing checks yet, and lists the commands, the free ones and the ones that spend credits.

### Run it from source

You need macOS or Linux, [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/) and an [OpenRouter](https://openrouter.ai/) key with a little credit. In `backend/`:

```bash
uv sync
cp -n .env.example .env
```

Set `OPENROUTER_API_KEY` in `.env`, and `BASE_URL` to `http://localhost:5173`, the frontend's dev server, under which the passkeys, the only way in, are made, then create the database in `data/`, embed the knowledge base for under a tenth of a cent, and run the server, bound to `127.0.0.1` only, since anyone who reaches it can spend the key's credits:

```bash
uv run alembic upgrade head
uv run python -m app.knowledge.ingest
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log --reload
```

In `frontend/`, run `npm ci` and `npm run dev`, and open <http://localhost:5173>. [docs/demo.md](docs/demo.md) loads the seed catalog and walks through the app step by step. [backend/README.md](backend/README.md) and [frontend/README.md](frontend/README.md) hold the settings, the scripts and the commands in full.

### Where to read more

| Document | What it holds |
|----------|---------------|
| [docs/install.md](docs/install.md), [docs/settings.md](docs/settings.md) and [docs/running.md](docs/running.md) | For whoever runs an instance: the install, every setting, and upgrades, backups and the first errors |
| [docs/demo.md](docs/demo.md) | The demonstration from a fresh clone, step by step, with what each step costs |
| [docs/architecture.md](docs/architecture.md) | How the system works, with the diagrams |
| [docs/testing.md](docs/testing.md) | The tests, the smoke checks and the evals, with the committed runs |
| [docs/security-review.md](docs/security-review.md) | The security review of the whole app |
| [docs/adr/](docs/adr/) | The accepted decisions |
| [docs/roadmap.md](docs/roadmap.md) and [docs/backlog.md](docs/backlog.md) | The stages, the next steps and the open work |
| [docs/style-guide.md](docs/style-guide.md) | Heather and Mist, the app's style, with the renders of its screens |
| [docs/README.md](docs/README.md) | How the documents fit together |
| [CHANGELOG.md](CHANGELOG.md) | What each release changes |
| [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) | How to offer a change or report a bug, and how to report a vulnerability |

[AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md) and [frontend/AGENTS.md](frontend/AGENTS.md) are the rules, written for coding agents and useful to a reader, and the `AGENTS.md` beside each part of the code maps it file by file.

### Known limits

- **A long chat keeps its gist, not its words:** past 30 exchanges, the older ones live on only in a summary that the chat model writes, which the assistant reads with the latest exchanges.
- **The catalog page reads the whole catalog in one response,** with no pages, and searches it by words in the browser; a search by meaning is the assistant's.
- **The catalogs lie in the clear in the data directory,** so its disk and its backups need encryption of their own, and the passkeys, the only way in, have run on the author's Mac and iPhone alone, and in Safari on the iOS Simulator ([backlog](docs/backlog.md#passkeys-on-real-devices)).
- **Nothing measures the agents' judgment.** The smoke checks show that each feature works, not that an answer, the groups of a search or a purchase talk is good, the judge of a search matched three of the four pairs that the replaceable eval's answer key lets go, not the same three in its two runs on its current prompt, and the chat and embedding models are provisional ([D6](docs/backlog.md#provisional-chat-model-d6), [D4](docs/backlog.md#provisional-embedding-model-d4)).
- **Nothing checks what a photo shows.** Every photo reaches Google through OpenRouter for its recognition, and the catalog keeps whatever its crops show: the person decides what goes in.
- **The app bounds the pace of spending, not its amount:** 20 model requests a minute per account, and a credit limit on the key at OpenRouter, with a daily, weekly or monthly reset, caps the total ([install.md](docs/install.md#what-you-need)).
- **One process on one machine,** with one writer at a time, no vector index, and no backup but a copy of the data directory, which a command writes while the app serves, and each person's export of their catalog ([Scalability](docs/architecture.md#scalability-one-process-and-what-sqlite-allows), [running.md](docs/running.md#backup-and-restore)).

[docs/architecture.md](docs/architecture.md#known-limits-and-possible-improvements) holds the full list with the reasons, and [docs/backlog.md](docs/backlog.md) the open work.

## License

Copyright © 2026 mstrasinskis

The code is free software under the [GNU Affero General Public License, version 3](LICENSE) (`AGPL-3.0-only`). You may run it, study it, change it and pass it on under the same license, and whoever lets other people use a changed version over a network offers them its source. The texts of the knowledge base, in `backend/knowledge/`, and the pictures in the repository, the generated photos in `demo-stuff/` among them, go out under the same license. *Version* at the end of Settings names the version that an instance runs, with a link to its source, which `SOURCE_URL` points at a changed version's. It comes without any warranty.
