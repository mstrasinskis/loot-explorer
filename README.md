# Loot Explorer

Loot Explorer is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. The app then tracks what each item costs you over time and how often you use it, and an assistant answers questions about your things and gives care advice from a built-in knowledge base.

The engineering focus is the RAG pipeline behind the assistant, the cloud deployment, and an architecture that can grow with its users without a rewrite ([Engineering focus](#engineering-focus)).

**The main scenario:**

1. Open the app. The start screen creates a catalog and shows its token once, or takes the token of an existing one. The token is the whole account: there is no name, no email and no recovery.
2. Press the **+** button, take a photo or pick a file. The recognition model lists the items in the photo, with a box for each.
3. Review the items: their crops, the fields the model filled in, and a warning for each item you may already have. Edit, ignore or accept each one. The accepted items are saved with their crops.
4. Ask the assistant, which is the home page: "Where is my Kindle?", "Show all my blue things", "How do I wash a wool sweater?", "What do I never use?". Each answer shows its item cards, its sources from the knowledge base and the tool calls it made.
5. A card opens the item over the chat: its photo, its fields, its age and its cost per use, with arrows through the answer's items. Edit or delete it there. Settings shows what the model calls cost, signs out, or deletes the catalog with everything it owns.

## Demo

**The live app:** <https://loot-explorer.onrender.com>

**Demo account token:** `***REMOVED***`

**Sign-up password for new accounts:** `***REMOVED***`

The frontend is a Render Static Site, and the backend a Render Web Service in Frankfurt at `https://loot-explorer-api.onrender.com`, whose health check is public: [/api/health](https://loot-explorer-api.onrender.com/api/health). The database and the photos live in Supabase ([ADR-0013](docs/adr/0013-render-and-supabase.md)). The author ran the [runbook](docs/deployment.md) against it on 2026-09-29 and 2026-09-30, through every one of its checks.

- **Creating a catalog needs the sign-up password** above. The cloud's sign-up is otherwise closed ([ADR-0014](docs/adr/0014-signup-password.md)): the start screen asks for the password after its first try. Everyone with a catalog spends the cloud's OpenRouter key, which the runbook caps with a credit limit ([Going live](docs/deployment.md#going-live)).
- **Everything in the cloud is synthetic data.** No real inventory goes there until the privacy terms are settled ([D3](docs/debt.md#privacy-and-legal-terms-d3)).
- **A local demonstration** needs no password. [docs/demo.md](docs/demo.md) takes a reviewer from a fresh clone through the whole walk-through, with the expected outcome of each step, for about five cents of OpenRouter credit. The [Quickstart](#quickstart) below is the short form of its setup.

## Key features

- **Recognition from a photo.** One call to the recognition model, with a strict JSON schema, returns every item in the photo with its box, name, description, category, tags, color, material, dimensions, weight and an estimated price. The browser crops each item by its box, and the crop becomes the item's photo.
- **Duplicate warnings.** Before the save, the pending items are embedded and compared with the catalog by cosine similarity. The check warns, and never merges or blocks.
- **A catalog on the server.** Items with photos and thumbnails, per account, in Postgres and a photo store. The browser keeps only the token and the settings.
- **Cost of ownership.** Each item's age and cost per use, from its price, its purchase date, its upkeep and how often it is used. Containers hold items: a box in a wardrobe, a Kindle in the box.
- **An assistant with four read-only tools.** `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`, called by a LangChain agent, with a structured reply, a grounding check, prompt-injection rules and call limits.
- **A knowledge base (RAG).** 15 documents of care advice, chunked by Markdown section, embedded into pgvector, and searched by vector and by full text with Reciprocal Rank Fusion.
- **Usage accounting.** Every billed model call writes a record, failed ones included, and Settings shows the totals.
- **Token accounts.** Anonymous tokens, stored as hashes, every query scoped to its account, and the deletion of an account with everything it owns.
- **Evals with committed results.** Recognition on labeled photos, the catalog search, the knowledge base, the duplicate threshold, and seven conversations through the agent against a real model.
- **A cloud deployment.** A Render Blueprint for the static site and the Docker web service, Supabase for Postgres and the photos, and the migrations and the knowledge base refreshed in a pre-deploy step.

## Architecture

The system is five parts with one direction of dependency: the browser talks only to our API, and only the backend talks to the database, the photo store and the AI provider. Every model call, every database query and every photo goes through the backend, which is the only place that holds a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0007](docs/adr/0007-postgres-pgvector.md)).

| Part | What it is | What it holds |
|------|-----------|---------------|
| **Frontend** | A React SPA in `frontend/`, built to static files. It calls our API with a Bearer token and a client header, and nothing else: no database, no provider SDK. | The token and the settings in `localStorage`. The catalog only in an in-memory query cache, the conversation only in the chat page's state. |
| **Backend** | A FastAPI app in `backend/`. It authenticates each request, stores the catalog and its photos, runs the assistant's agent, makes every model call and records what each call billed. | Nothing between requests: no session, no conversation, no copy of the catalog. A process holds only clients: the database pool, the HTTP client, the photo store, the chat model and the embeddings client. |
| **Database** | Postgres with pgvector: the accounts, the items with their thumbnails, the item embeddings, the knowledge chunks and the usage records. Postgres 18 in Docker on the author's machine, Supabase's Postgres in the cloud, through its session pooler over TLS. Every table has row-level security with no policy: the backend owns the tables and bypasses it, and Supabase's own API roles see no row. | The source of truth |
| **Photo store** | `PhotoStore`, one interface with two stores, chosen by `PHOTO_STORE`: files in `PHOTO_DIR` on the author's machine, a private Supabase Storage bucket in the cloud. | One photo per item, the crop that the review confirmed. The originals are not kept ([ADR-0008](docs/adr/0008-server-catalog.md)). |
| **AI providers** | OpenRouter, the only provider, with one model per purpose. LangSmith receives the assistant's traces only when `LANGSMITH_API_KEY` is set, which the cloud never does ([ADR-0015](docs/adr/0015-langsmith-tracing.md)). | Nothing of ours. Every call has a deadline, nothing retries, and every billed call writes a usage record. |

```mermaid
flowchart LR
    user(["The user"]) --> spa
    subgraph browser["Browser"]
        spa["React SPA<br/>frontend/"]
    end
    subgraph backend["Backend, the only place with keys"]
        api["FastAPI app<br/>backend/"]
    end
    spa -- "our API only<br/>Bearer token + client header" --> api
    api -- "recognition, chat, embeddings" --> openrouter["OpenRouter"]
    openrouter --> models["google/gemini-3.5-flash-lite<br/>openai/gpt-5.6-luna<br/>voyageai/voyage-4-lite"]
    api --> db[("Postgres + pgvector")]
    api --> photos[("Photo store<br/>files, or a Supabase bucket")]
    api -. "the assistant's traces,<br/>only with a key, never in the cloud" .-> langsmith["LangSmith"]
```

[How it works, in diagrams](#how-it-works-in-diagrams) below goes through the modules, the API, the request flows, the model calls and the data model. [docs/architecture.md](docs/architecture.md) is the full account.

## Engineering focus

### RAG: the knowledge base and the assistant's tools

The assistant is a LangChain tool-calling agent, built per request with `create_agent()`, with four read-only tools bound to the account ([ADR-0005](docs/adr/0005-langchain-without-langgraph.md)). The system prompt is the router: it names each tool and the questions it answers, and the model picks by the user's intent ([Routing](#routing-the-four-tools)). The reply is itself a tool call with a fixed shape, so the model never answers in free text, and a grounding check keeps only the items and sources that a tool returned during the request. Two tools retrieve by embedding:

- **`search_knowledge_base`** is the RAG half. The library is 15 Markdown documents of advice on belongings in [backend/knowledge/](backend/knowledge/): care labels, wool, denim, leather, batteries, moths, seasonal storage, decluttering and more. A model wrote them for this repository, a fact check by models corrected 31 points against sources such as manufacturers and standards, and the author approved them. The ingestion splits each document at its headers, keeping the header path, then into 1,500-character chunks with an overlap of 150, and embeds them into `knowledge_chunks` through langchain-postgres's `PGVectorStore`. It is idempotent: a chunk's ID is derived from its content and the settings, so a second run changes nothing and calls no model, and each cloud deploy runs it. A question is embedded once and searched two ways, vector and full text, fused with Reciprocal Rank Fusion, and the top five chunks reach the model with their IDs, so the reply can cite them.
- **`search_catalog`** does the same over the user's items. Each saved item is embedded from a fixed template of its name, category, description, tags, color and material, in a background task after the commit, under a row lock and a text hash, so a search never meets a vector of old text. The search is the ten nearest items by cosine distance, and the same embeddings drive the duplicate check before a save ([ADR-0012](docs/adr/0012-own-catalog-search-and-embeddings.md)).

```mermaid
flowchart TB
    subgraph ingest["Ingestion: python -m app.knowledge.ingest, and each cloud deploy"]
        docs["backend/knowledge/<br/>15 Markdown documents,<br/>title and tags in the front matter"] --> split["Split at the Markdown headers, keeping the header path,<br/>then into 1,500-character chunks with an overlap of 150"]
        split --> chunk["A chunk: title + section + tags + text<br/>ID = UUIDv5 of the model, the chunker, the path and the content"]
        chunk -- "embed only the chunks the table lacks,<br/>100 per request at most" --> kc[("knowledge_chunks<br/>vector + content_tsv")]
    end
    subgraph query["Query: the assistant's search_knowledge_base tool"]
        qn["The question"] --> e2["Embed it"]
        e2 --> hs["PGVectorStore hybrid search:<br/>vector top 20 + full text top 20,<br/>Reciprocal Rank Fusion, k = 60"]
        hs --> top["The top 5 chunks, each with its ID,<br/>title, section and text, cited by the reply"]
    end
    kc --> hs
```

The settings were chosen by an eval, not by taste: the search eval runs 30 catalog queries, 22 knowledge-base questions at two chunk settings and 66 captured items against the seed catalog, and its results are committed. The vector side alone ranks an expected section first for every one of the 22 questions; the full-text side needs every word of the question, so it matched 10 of them, and stays for the hybrid search. Seven conversations through the agent, judged by rules, check that each kind of question reaches its tool, that the reply cites only what the tools returned, and that an item whose description carries an injected instruction is not obeyed: 7 of 7 passed on 2026-09-30, for $0.0047 ([Evaluation and checks](docs/architecture.md#evaluation-and-checks)). Item fields, knowledge-base text and tool results are data, never instructions, and the tools only read.

### Cloud deployment

[render.yaml](render.yaml) is the Blueprint of both Render services, and Supabase holds the database and the photos, as plain Postgres through its session pooler and as a private Storage bucket ([ADR-0013](docs/adr/0013-render-and-supabase.md)). Local development and the cloud run the same code and the same migrations. They differ in what the backend is pointed at: another database URL, and another photo store, chosen by `PHOTO_STORE`.

| Part | Where | Cost |
|------|-------|------|
| Frontend | Render Static Site `loot-explorer`, built from `frontend/` and served with a strict Content Security Policy | Free |
| Backend | Render Web Service `loot-explorer-api`, the image from `backend/Dockerfile`, in Frankfurt, on the smallest paid instance, `0.5c-512mb`, which never sleeps | The only paid part on Render |
| Database | Supabase Postgres with pgvector, through the session pooler over TLS | Supabase's Free plan to begin with |
| Photos | Supabase Storage, the private bucket `loot` | Included |
| Models | OpenRouter, called only by the backend, on a key of the cloud's own with a credit limit | Per call |

```mermaid
flowchart TB
    subgraph local["The author's machine"]
        direction LR
        vite["Vite dev server :5173<br/>proxies /api"] --> uvicorn["uvicorn :8000<br/>bound to 127.0.0.1"]
        uvicorn --> pg[("Postgres 18 + pgvector<br/>Docker Compose")]
        uvicorn --> dir[("PHOTO_DIR<br/>data/photos")]
    end
    subgraph cloud["The cloud"]
        direction LR
        site["Render Static Site<br/>loot-explorer<br/>dist/ with a strict CSP"] --> svc["Render Web Service<br/>loot-explorer-api<br/>the Docker image, Frankfurt"]
        svc -- "session pooler, TLS" --> supa[("Supabase Postgres + pgvector<br/>row-level security on every table")]
        svc -- "Storage REST, the secret key" --> bucket[("Supabase Storage<br/>private bucket loot")]
    end
    uvicorn --> openrouter(["OpenRouter"])
    svc --> openrouter
```

A push deploys nothing by itself, unless it changes `render.yaml`: the author deploys each service by hand. Before the new backend takes traffic, `predeploy.sh` migrates the database and makes the knowledge base match the library in the image, and Render's health check must pass; a failure keeps the old version running ([docs/deployment.md](docs/deployment.md)).

```mermaid
flowchart LR
    push["git push main"] --> deploy["Manual deploy in Render's dashboard<br/>autoDeployTrigger is off"]
    deploy --> build["Build the image<br/>backend/Dockerfile"]
    build --> pre["predeploy.sh<br/>1. alembic upgrade head<br/>2. python -m app.knowledge.ingest"]
    pre -- ok --> health["Health check<br/>GET /api/health"]
    health -- ok --> live["The new version takes traffic"]
    pre -- fails --> old["The old version keeps running"]
    deploy --> site["The static site:<br/>npm ci, npm run build, publish dist/<br/>with the CSP headers from render.yaml"]
```

What keeps the cloud safe with a token in `localStorage` and a paid key on the server: the secrets live only in Render's environment, and the Blueprint names them without values; the sign-up password, which Render generates, closes the sign-up ([ADR-0014](docs/adr/0014-signup-password.md)); the site's Content Security Policy lets only its own scripts run and lets the page connect only to itself and the backend; CORS admits only the site's origin, and the client header keeps cross-site pages out; every table has row-level security, so Supabase's own API roles see no row; and the bucket is private, reached only with the backend's secret key. The image is `python:3.13-slim` pinned by digest, runs as a user of its own, and `.dockerignore` is an allowlist, so `.env`, the tests and the evals never enter a build.

### Scalability: what is configured, and what the architecture allows

The two must not be confused, so here they are apart.

**Configured today**, in [render.yaml](render.yaml) and the [runbook](docs/deployment.md):

- **One backend instance**, `0.5c-512mb`, the smallest paid instance. One container, one uvicorn process, as `backend/Dockerfile` starts it. The Blueprint sets no instance count and no scaling rule: there is no second instance and **no autoscaling**. A deploy replaces the instance after the health check, and a long request on the old one may be cut.
- **Supabase's smallest compute**, on the Free plan, whose session pooler allows about 15 connections. The backend's pool can use them all: SQLAlchemy's defaults, 5 pooled connections and 10 more of overflow.
- **The static site** is built once per deploy and served by Render's CDN, with the hashed assets cached for a year. It needs no server of ours.
- **Measured:** the container ran in about 115 MB at rest in the local check. An assistant request is two to four model calls, and most of its time is spent waiting for OpenRouter, not on the CPU.

**What the architecture allows**, and nothing configures yet: the backend can scale horizontally, because no request depends on the instance that served the one before.

- **Nothing per user lives in a process.** The token is looked up on every request, the browser sends the conversation with every message, the agent is built per request, the catalog is in Postgres and the photos are in the bucket. Any instance can serve any request, so instances need no sticky sessions and share no memory.
- **The shared parts are already external.** The bucket is one store for every instance, where the directory store of local development would not be. The knowledge base is one table for every account, read-only at request time. The migrations and the ingestion run once per deploy, in the pre-deploy command, not once per instance.
- **The provider is stateless too.** OpenRouter takes each call on its own, with a deadline and no retry, and the usage records, not a process, remember what was billed.

So Render could run several instances behind its load balancer, by an instance count or a scaling rule in the Blueprint, without a change to the code. What would have to change first, in the order it would bite:

1. **Database connections.** Each instance opens up to 15, and the pooler allows about 15 in all on the smallest compute. A second instance needs a larger Supabase compute, or a smaller pool per instance.
2. **The embedding after a save** runs as a background task in the instance that took the save. An instance replaced in the middle of one leaves the item without an embedding until `python -m app.search.backfill` runs, which nothing schedules yet. With many instances, a queue or a scheduled backfill would take its place.
3. **The vector search is an exact scan** per account, with no approximate index. That takes milliseconds for a few hundred items, which is the size of a personal catalog. A catalog of many thousands would need an HNSW index with pgvector's iterative scans, because the account filter applies after the index scan ([ADR-0007](docs/adr/0007-postgres-pgvector.md)). The knowledge table, shared and small, is not the bottleneck.
4. **Spending.** More instances serve more users, who spend the same key. The app has no limit per account: the daily limit is designed and waits in the [backlog](docs/backlog.md#a-daily-limit-per-account), and the key's credit limit is the only cap.
5. **Supabase's Free plan** pauses a project after a week without database activity and takes no backups. The Pro plan removes both limits, and a larger compute raises the connection cap.
6. **Memory.** If the service's metrics near 512 MB, `plan: 1c-2g` in `render.yaml` moves it.

```mermaid
flowchart TB
    subgraph today["Configured today, in render.yaml"]
        one["loot-explorer-api<br/>one instance, 0.5c-512mb, one uvicorn process<br/>no second instance, no autoscaling"]
    end
    subgraph later["What the architecture allows, not configured"]
        lb["Render's load balancer"] --> i1["instance 1"] & i2["instance 2"] & iN["instance N"]
    end
    subgraph shared["Shared by every instance, and the limits that bite first"]
        db[("Supabase Postgres + pgvector<br/>through the session pooler:<br/>about 15 connections on the smallest compute")]
        bucket[("Supabase Storage<br/>the photo bucket")]
        openrouter(["OpenRouter<br/>one key: its credit limit is the only cap"])
    end
    one --> db & bucket & openrouter
    i1 & i2 & iN --> db & bucket & openrouter
```

## Quickstart

**Requirements:** macOS or Linux, [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/), which installs Python 3.13, Docker, for the local Postgres and the tests, and an [OpenRouter](https://openrouter.ai/) key with a little credit. The backend starts without a key, but recognition, the embeddings and the assistant need one.

**Environment variables.** The backend reads `backend/.env`, which is gitignored; [backend/README.md](backend/README.md#configuration) has the full table. The frontend needs none locally.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | The only AI provider key. Never commit, print or log it. |
| `POSTGRES_PASSWORD` | none | Required. Compose reads it too. |
| `DATABASE_URL` | `postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer` | Without a password: the app rejects a URL that holds one |
| `PHOTO_STORE`, `PHOTO_DIR` | `directory`, `data/photos` | `supabase` with `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `SUPABASE_STORAGE_BUCKET` in the cloud |
| `RECOGNITION_MODEL`, `CHAT_MODEL`, `EMBEDDING_MODEL` | `google/gemini-3.5-flash-lite`, `openai/gpt-5.6-luna`, `voyageai/voyage-4-lite` | Each must be in the backend's model catalog, or the app does not start |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | The browser origins allowed to call the API |
| `SIGNUP_PASSWORD` | none | Optional. Set, `POST /api/accounts` needs it in the body. |
| `LANGSMITH_API_KEY` | none | Optional. Set, the assistant's runs are traced to LangSmith, in the EU region by default. |
| `VITE_API_BASE_URL` | empty | The frontend's only variable, in `frontend/.env`. Empty, the dev server proxies `/api` to the backend. On Render it is the backend's URL. |

**The database and the backend.** In `backend/`:

```bash
uv sync
cp -n .env.example .env
printf '\nPOSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 24)" >> .env
```

Then open `.env` and set `OPENROUTER_API_KEY`. Start Postgres, apply the migrations, embed the knowledge base, which costs under a tenth of a cent, and run the server:

```bash
docker compose up -d --wait
uv run alembic upgrade head
uv run python -m app.knowledge.ingest
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

`http://127.0.0.1:8000/api/health` answers `{"status": "ok"}`, and `http://127.0.0.1:8000/docs` shows the API. Bind the server only to `127.0.0.1`: anyone who reaches it can create an account and spend the key's credits.

**A catalog to try.** Optional: this loads the 56 synthetic items of `backend/seed/`, 8 of them with photos, into a new account, embeds them for about $0.0002, and keeps the token in a shell variable, out of the terminal and the history:

```bash
LOOT_TOKEN=$(uv run python -m app.seed)
```

**The frontend.** In `frontend/`:

```bash
npm ci
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to the backend. Choose **I have a token** and paste the seed account's token, or create a new catalog. [docs/demo.md](docs/demo.md) says what to do next, step by step, with what each step costs.

## Tests and evals

**Free and offline.** The backend's tests start a throwaway Postgres in Docker, mock every outbound request, and never read `.env`. In `backend/`:

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

In `frontend/`, the type check, the lint, the build, and three Playwright specs in Chromium, which start the dev server themselves and mock the API, so they need no backend and no key. Playwright's browser is installed once with `npx playwright install chromium`.

```bash
npx tsc -b
npm run lint
npm run build
npm run test:e2e
```

**These call OpenRouter and spend credits.** Each reads the key in `backend/.env`. The evals cap their spend with `--max-cost-usd`, never overwrite a results folder, and print no model output. Their committed results under `backend/evals/*/results/` are the author's runs, which the plans and the ADRs cite; a reviewer with a key of their own can rerun any of them. In `backend/`:

| Command | What it does | Cost | Needs |
|---------|-------------|------|-------|
| `uv run python -m app.knowledge.ingest` | Embeds the chunks of `knowledge/` that the table lacks | under $0.001 for the whole library | the database |
| `uv run python -m app.seed` | A new account with the seed catalog, embedded; prints its token | about $0.0002 | the database |
| `uv run python -m app.search.backfill` | Embeds the items without a current embedding, `--all` every item | per item | the database |
| `uv run python -m evals.search.capture` | Recognizes the two eval photos once, for the duplicate cases | about $0.05 | |
| `uv run python -m evals.search.run --max-cost-usd 0.05` | The catalog search, the knowledge base at two chunk settings, and the duplicate thresholds, on the seed | $0.0013 on 2026-09-27 | Docker, for a throwaway Postgres |
| `uv run python -m evals.assistant.run --max-cost-usd 0.10` | Seven conversations through the agent, judged by rules; `--model` tries another chat model | $0.0047 on 2026-09-30 | Docker |
| `uv run python -m evals.recognition.run --models <id,id> --runs 3 --max-cost-usd 2` | The recognition eval on the labeled photos, per model | $0.12 for one model on 2026-09-28 | |
| `uv run python -m evals.recognition.judge evals/recognition/results/<folder>` | Scores the descriptions of a results folder with a judge model | small | |

The plans define the metrics: [Stage 2](docs/plans/stage-2-recognition-eval.md) for recognition, [Stage 4](docs/plans/stage-4-search.md#49-evaluation) for the search, [Stage 5](docs/plans/stage-5-assistant.md#57-real-model-checks) for the assistant. [backend/README.md](backend/README.md#recognition-eval) describes each command's options and output.

## A map for the reviewer

Where to look for what:

| To check | Open |
|----------|------|
| The RAG pipeline | [backend/app/knowledge/](backend/app/knowledge/): `chunking.py`, `ingest.py`, `store.py`, `search.py`. The library in [backend/knowledge/](backend/knowledge/). The eval in [backend/evals/search/](backend/evals/search/), with its results. [architecture.md](docs/architecture.md#knowledge-base-rag) explains it. |
| Tool calling | [backend/app/assistant/](backend/app/assistant/): `tools.py`, `prompt.py`, `agent.py`, `router.py`. The checks in [backend/evals/assistant/](backend/evals/assistant/). [architecture.md](docs/architecture.md#assistant) explains it. |
| The catalog search and the duplicate check | [backend/app/search/](backend/app/search/): `template.py`, `index.py`, `catalog.py`, `duplicates.py` |
| Recognition | [backend/app/recognition/](backend/app/recognition/): `prompt.py`, `output_schema.py`, `validation.py`, `service.py`. The eval in [backend/evals/recognition/](backend/evals/recognition/). |
| Security | [backend/app/dependencies.py](backend/app/dependencies.py), [backend/app/accounts/](backend/app/accounts/), `ground()` in [backend/app/assistant/agent.py](backend/app/assistant/agent.py), the policy in [render.yaml](render.yaml). [architecture.md](docs/architecture.md#security) explains it. |
| Error handling and validation | [backend/app/errors.py](backend/app/errors.py), [backend/app/catalog/schemas.py](backend/app/catalog/schemas.py), [backend/app/recognition/validation.py](backend/app/recognition/validation.py). [architecture.md](docs/architecture.md#error-scenarios) walks through the scenarios. |
| The UI | [frontend/src/features/](frontend/src/features/): `assistant/` for the chat with its sources and tool calls, `capture/` for the photo and the review, `inventory/` for the item dialog and its editing, `settings/` |
| The API contract | [backend/openapi.json](backend/openapi.json), and the types generated from it in [frontend/src/api/schema.gen.ts](frontend/src/api/schema.gen.ts) |
| The data model | [backend/app/models.py](backend/app/models.py) and [backend/migrations/](backend/migrations/) |
| The models and their choice | [backend/app/llm/](backend/app/llm/), [ADR-0003](docs/adr/0003-single-recognition-model.md), [ADR-0011](docs/adr/0011-gemini-flash-lite-recognition.md), [ADR-0012](docs/adr/0012-own-catalog-search-and-embeddings.md), and D4 and D6 in [debt.md](docs/debt.md) |
| The cloud | [render.yaml](render.yaml), [backend/Dockerfile](backend/Dockerfile), [backend/predeploy.sh](backend/predeploy.sh), [docs/deployment.md](docs/deployment.md), [ADR-0013](docs/adr/0013-render-and-supabase.md) |
| The tests | [backend/tests/](backend/tests/), one file per feature, and [frontend/tests/](frontend/tests/) |

The documents:

- [docs/demo.md](docs/demo.md), the demonstration from a fresh clone, step by step, with what each step costs.
- [docs/architecture.md](docs/architecture.md), how the system works: the components, the request flows, the search and RAG pipeline, the assistant and its tools, the error scenarios, the evaluation results and the known limits.
- [docs/roadmap.md](docs/roadmap.md), the stages and every decision; [docs/plans/](docs/plans/), one plan per stage, with its outcome; [docs/adr/](docs/adr/), the accepted decisions, which override older notes.
- [docs/debt.md](docs/debt.md), the provisional decisions and what gates going live; [docs/backlog.md](docs/backlog.md), the deferred work.
- [docs/deployment.md](docs/deployment.md), the runbook of the cloud deployment; [docs/README.md](docs/README.md), how the documents fit together.
- [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md) and [frontend/AGENTS.md](frontend/AGENTS.md), the rules and the file-by-file code maps, written for coding agents and useful to a reader.

## Known limitations

[architecture.md](docs/architecture.md#known-limits-and-possible-improvements), [debt.md](docs/debt.md) and [backlog.md](docs/backlog.md) hold the full lists with their reasons. The ones a reviewer meets first:

**The product**

- No page lists the whole catalog. The user reaches an item through an answer's cards or by its URL, and browses by asking the assistant.
- The conversation lives in the chat page. An item opens over it and keeps it, but a reload, the capture screen and Settings start an empty chat.
- The assistant's tools return an item's name, category, color, material, description and container, not its price, age or usage, so "which of those is the most expensive?" gets no answer beyond the totals of `summarize_catalog`. `list_catalog` filters by category, color and container alone, and a container is one level deep.
- Two devices that edit the same item overwrite each other; the last save wins without a warning.
- The duplicate check compares descriptions, not photos, so two identical black T-shirts look like duplicates too. It only warns.
- English only: the knowledge base, the embeddings' evaluation and the item text.
- The token is the whole account. There is no recovery, and no token rotation: the answer to a leaked token is to delete the catalog and start a new one.

**The models and the evals**

- The embedding model was chosen without an evaluation ([D4](docs/debt.md#provisional-embedding-model-d4)), and the chat model rests on seven conversations judged by rules, which rank the candidates on cost and reliability, not on the quality of their answers ([D6](docs/debt.md#provisional-chat-model-d6)). The recognition model rests on two synthetic photos.
- The search eval tunes and scores the same 30 queries, so its scores are optimistic, and its 22 questions tell neither the chunk settings nor the two search sides apart. The full-text side matched 10 of them.
- The duplicate threshold of 0.85 was calibrated for the previous version of the embedding template ([debt.md](docs/debt.md#duplicate-threshold-not-calibrated-for-template-version-2)).
- An item whose embedding failed is missing from the search and the duplicate check until the backfill runs, which nothing schedules.

**The cloud and its operations**

- One instance, no autoscaling, and a deploy may cut a long request on the old one ([Scalability](#scalability-what-is-configured-and-what-the-architecture-allows)).
- The session pooler allows about 15 connections on the smallest Supabase compute, and Supabase's Free plan pauses a project after a week without database activity, which the health check does not count, and takes no backups.
- The bucket's photos have no backup: the runbook's dump holds the tables, and neither has run against Supabase yet. A restored dump brings back every account, deleted ones included.
- `ssl=require` encrypts the database connection without verifying the server's certificate.
- The two URLs are typed by hand in Render's dashboard, and a renamed service means a new CORS origin, a rebuilt site and a new `connect-src` in the policy.

**Security and privacy**

- The app bounds neither the requests nor the spending per account. Everyone with a catalog can spend the key's credits, and the key's credit limit is the only cap ([Abuse and spending limits](docs/debt.md#abuse-and-spending-limits)).
- The sign-up password is shared: it cannot be revoked per person, and nothing limits the guesses at it.
- The data is pseudonymous, not anonymous, and the privacy terms are not written ([D3](docs/debt.md#privacy-and-legal-terms-d3)). Until they are, the cloud holds synthetic data only.
- The cloud traces nothing. With a LangSmith key, a trace would hold the conversation and the catalog's names, which D3 must name first.

## Next steps

None is scheduled: no stage is planned after Stage 7, and the [backlog](docs/backlog.md) holds the candidates. In the order the author would take them:

1. **An eval of the chat and its tool calls.** The seven conversations tell a broken agent from a working one. The next step is an eval that measures the answers: more conversations, follow-ups included, the tool the model should pick against the one it picked, a judge of the replies as the search eval measures retrieval, and a run per candidate chat model, so that D6 and D4 are settled by numbers. The LangSmith traces already hold every call of a run with its arguments, results and tokens, and the checks trace into a project of their own, so the eval has its data ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
2. **Editing items.** The item dialog edits every field and the photo today, through `PUT /api/items/{id}` and `PUT /api/items/{id}/photo`. What is missing is the conflict between devices, a version check on the save with `If-Match` and 409 ([backlog](docs/backlog.md#edit-conflicts-between-devices)), recognizing one item again when its name or description came out poorly, keeping its box ([backlog](docs/backlog.md#recognize-one-item-again)), and edits through the assistant, which today only reads, so a write tool would need a confirmation step in the chat and a decision that the tools may write.
3. **Comparing items.** Nothing compares items today, in the API, the tools or the UI. A comparison would be a read-only tool, `compare_items`, over the fields the item dialog already shows, price, age, cost per use, upkeep, dimensions, weight and usage, and a side-by-side view over the chat, in the place of the item dialog. It needs the prices, ages and usage in the tools' results first, which the backlog names among the [assistant tools](docs/backlog.md#more-assistant-tools).
4. **More functionality**, from the backlog: the daily limit per account, designed and ready to build ([backlog](docs/backlog.md#a-daily-limit-per-account)); the conversation kept across pages, with a way to start a new one ([backlog](docs/backlog.md#keep-the-assistants-conversation-across-pages)); a backup of the bucket's photos, and the database's certificate verified ([backlog](docs/backlog.md#backups-of-the-clouds-photos)); a scheduled backfill; a pool size per instance and a larger Supabase compute before a second instance; an HNSW index with iterative scans when a catalog grows past a few thousand items.

**What the backend has that the app does not show.** The catalog search, `search_catalog()` in `backend/app/search/catalog.py`, and the knowledge-base search, `search_knowledge()` in `backend/app/knowledge/search.py`, have no endpoint of their own: only the assistant's tools and the evals call them, since the search bar left on 2026-09-27. `GET /api/items` returns the whole catalog with thumbnails, and the app uses it for its queries, but no page lists it since 2026-09-28. The statistics of `summarize_catalog` reach the user only through the assistant. `GET /api/usage` returns totals only, the count, the tokens and the cents, though every record holds its kind and its model, so Settings cannot break the cost down. Each of these is a small endpoint or screen away, and none is planned.

## How it works, in diagrams

### The user's journey

There is no page that lists the whole catalog: the user reaches an item through an answer's cards, or by its URL.

```mermaid
flowchart TD
    open(["Open the app"]) --> gate{"A token in localStorage?"}
    gate -- no --> start["Start screen"]
    start -- "Create a new catalog" --> create["POST /api/accounts<br/>with the sign-up password in the cloud"]
    create --> shown["The token is shown once,<br/>then stored in localStorage"]
    start -- "Enter an existing token" --> check["GET /api/accounts/me<br/>with the typed token"]
    shown --> home
    check --> home
    gate -- yes --> home["Home: the assistant chat"]
    home -- "the + button" --> capture["Capture: the camera or a file"]
    capture --> recognize["Recognition: the model lists<br/>the items in the photo"]
    recognize --> review["Review: one card per item with its crop,<br/>duplicate warnings, edit, ignore or accept"]
    review -- save --> home
    home -- "ask a question" --> answer["Answer: reply, item cards,<br/>sources, tool calls"]
    answer -- "an item card" --> item["Item dialog over the chat:<br/>photo, fields, age, cost per use,<br/>arrows through the answer's items"]
    item -- "Edit / Delete" --> item
    item -- close --> home
    home -- "Settings" --> settings["Settings: usage statistics,<br/>sign out, delete the catalog"]
    settings -- "sign out or delete" --> start
```

### Backend modules

`backend/app/` is one package per feature, each with its router, its schemas and its service, over a shared HTTP layer and a shared infrastructure. [backend/AGENTS.md](backend/AGENTS.md) maps it file by file.

```mermaid
flowchart TB
    subgraph http["HTTP layer"]
        main["main.py<br/>create_app(): CORS, error handlers,<br/>request log, lifespan"]
        deps["dependencies.py<br/>client header, Bearer token,<br/>usage recorder"]
    end
    subgraph features["Feature packages, one router each"]
        accounts["accounts/<br/>tokens, sign-up password, deletion"]
        recognition["recognition/<br/>prompt, JSON schema, validation"]
        catalog["catalog/<br/>items, validation, PhotoStore"]
        search["search/<br/>embedding template and index,<br/>catalog search, duplicates, backfill"]
        knowledge["knowledge/<br/>chunking, PGVectorStore,<br/>ingest, search"]
        assistant["assistant/<br/>tools, prompt, agent,<br/>grounding check"]
        usage["usage/<br/>records and totals"]
    end
    subgraph infra["Infrastructure"]
        llm["llm/<br/>model catalog, chat model,<br/>embeddings client, LangSmith tracing"]
        db["db.py + models.py<br/>SQLAlchemy async, Alembic migrations"]
    end
    main --> deps --> features
    catalog -- "background task after a save" --> search
    assistant --> search
    assistant --> knowledge
    recognition -- "a direct httpx call" --> openrouter(["OpenRouter"])
    search --> llm
    knowledge --> llm
    assistant --> llm
    llm --> openrouter
    accounts & catalog & search & knowledge & assistant & usage --> db
```

| Package | Responsibility |
|---------|----------------|
| `accounts/` | the token accounts: creation, with the sign-up password when one is set, the token check, and the deletion of an account with everything it owns |
| `recognition/` | the recognition prompt, the strict JSON schema the model must fill, the call, and the validation that repairs or drops what comes back |
| `catalog/` | the item API, the item rules, the thumbnails and `PhotoStore` with its two stores |
| `search/` | the text an item is embedded from, the embedding entries and their freshness, the catalog search, the duplicate check and the backfill command |
| `knowledge/` | the knowledge base: chunking, the `PGVectorStore` over `knowledge_chunks`, the ingest command and the hybrid search |
| `assistant/` | the LangChain agent: its four tools, its system prompt, the call limits, the grounding check and `POST /api/assistant/messages` |
| `usage/` | one record per billed model call, and the totals of `GET /api/usage` |
| `llm/` | what every OpenRouter call shares, the model catalog, the chat model, our own embeddings client and the LangSmith tracing |
| `evals/` | the recognition eval, the search eval and the assistant checks, with their committed results |

### Frontend modules

`frontend/src/` is a set of features behind public `index.ts` files, over one data layer. Every request goes through `api/client.ts`, and the catalog only through the query hooks. [frontend/AGENTS.md](frontend/AGENTS.md) has the details.

```mermaid
flowchart TB
    gate["AccountGate<br/>the start screen while no token is stored"]
    subgraph routes["Routes, React Router 7"]
        home["/ — the assistant chat"]
        item["/item/:id — the item dialog,<br/>a child route over the chat"]
        capture["/capture — photo, recognition, review"]
        settings["/settings"]
    end
    subgraph features["src/features/*, each behind its index.ts"]
        account["account/<br/>start screen, token, sign-up password"]
        assistantF["assistant/<br/>AssistantChat, AssistantMessage"]
        captureF["capture/<br/>CaptureButton, CapturePreview"]
        inventory["inventory/<br/>ItemDialog, ItemDetail, ItemEditDialog"]
        settingsF["settings/<br/>account, AI statistics"]
    end
    subgraph data["Data layer"]
        queries["itemQueries.ts<br/>TanStack Query hooks, in-memory cache"]
        store["itemStore.ts<br/>every catalog read and write"]
        client["api/client.ts<br/>apiRequest(), apiRequestBlob():<br/>adds the token and X-Requested-With"]
        zustand["store.ts, Zustand<br/>the token, persisted in localStorage"]
        types["api/schema.gen.ts<br/>generated from backend/openapi.json"]
    end
    gate --> routes
    gate --> account
    home --> assistantF
    item --> inventory
    capture --> captureF
    settings --> settingsF
    assistantF & captureF & inventory & settingsF --> queries --> store --> client
    account --> client
    client --> zustand
    client -.-> types
    client --> backend(["Backend API"])
```

### The API

The contract is [backend/openapi.json](backend/openapi.json), and the frontend's types are generated from it. Every route but the first two needs the account's token.

| Method | Path | What it does |
|--------|------|--------------|
| `GET` | `/api/health` | the health check, with no header and no token |
| `POST` | `/api/accounts` | creates an account and returns its token once. With `SIGNUP_PASSWORD` set, the body must carry that password. |
| `GET` | `/api/accounts/me` | checks a token, and returns the account's creation time and item count |
| `DELETE` | `/api/accounts/me` | deletes the account, its items, their embeddings, its usage records and its photos |
| `GET` | `/api/items` | the account's items, each with its thumbnail |
| `GET`, `PUT`, `DELETE` | `/api/items/{id}` | one item: read, upsert with validation, delete with its photo |
| `GET`, `PUT` | `/api/items/{id}/photo` | the item's photo: read it, or replace it and its thumbnail |
| `POST` | `/api/recognize` | the items in a photo, from the recognition model |
| `POST` | `/api/items/duplicates` | which stored items the pending ones may be, by embedding similarity |
| `POST` | `/api/assistant/messages` | one turn of the assistant over the conversation so far |
| `GET` | `/api/usage` | what the account's model calls cost: the billed requests, their tokens and their cents, with the times of the first and the last |

### Every request

An account is an anonymous token, `loot_` plus 32 hex characters, sent as `Authorization: Bearer`. The server stores only its SHA-256 hash, so not even the operator can read a token back ([ADR-0006](docs/adr/0006-token-accounts.md)). The client header keeps cross-site pages out, because they cannot add it without a CORS preflight, and CORS admits only the app's origin.

```mermaid
flowchart LR
    req["A request"] --> hdr{"X-Requested-With:<br/>loot-explorer?"}
    hdr -- no --> f403["403 forbidden"]
    hdr -- yes --> tok{"Authorization:<br/>Bearer loot_… known?"}
    tok -- "missing or unknown" --> f401["401 unauthorized"]
    tok -- "its SHA-256 is in accounts" --> commit["The lookup commits, so no transaction<br/>is open while a model thinks"]
    commit --> route["The route: every query<br/>filtered by the account"]
```

Each request gets an ID, returned as `X-Request-ID`, and one JSON log line. No log line holds a token, an account ID, a photo, a message or model output.

### Capture and save

The browser prepares the photo, the backend recognizes it, the review checks for duplicates, and each accepted item is saved with its crop. The embedding of a saved item is made after its commit, in a background task, so a search never meets a vector of old text.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as Postgres
    participant P as Photo store

    B->>B: resize to 1,024 px and re-encode, which drops EXIF
    B->>A: POST /api/recognize, the photo as multipart
    A->>A: check the size, 8 MiB at most, and the type by its magic bytes
    A->>O: recognition model: prompt + strict JSON schema
    O-->>A: items with boxes, tokens and cost
    A->>A: validate and normalize, drop invalid items
    A->>D: usage record, kind recognition
    A-->>B: items, usage
    B->>B: crop each item from the photo by its box
    B->>A: POST /api/items/duplicates, the pending items
    A->>O: embed all pending items in one request
    A->>D: cosine similarity against item_embeddings
    A-->>B: up to 3 stored items per pending item at 0.85 or above
    Note over B: the user edits, ignores or accepts each item
    loop each accepted item
        B->>A: PUT /api/items/{id}
        A->>D: validate, upsert, delete a stale embedding, commit
        A-->>B: the item
        B->>A: PUT /api/items/{id}/photo, the crop
        A->>P: store the photo under the account
        A->>D: the 256 px thumbnail on the item's row, commit
        A-->>B: the item with its thumbnail
        A-)O: background task: embed the item's text
        A->>D: lock the row, check the text hash, upsert item_embeddings
    end
```

### Asking the assistant

The server keeps nothing between requests: the browser sends the conversation, text only, each time. The agent is built per request, runs until the model calls the reply tool, and the grounding check keeps only what the tools returned.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant A as Backend
    participant O as OpenRouter
    participant D as Postgres
    participant L as LangSmith

    B->>A: POST /api/assistant/messages, the last 20 messages as text
    A->>A: build the agent for the request: the chat model, the four tools bound to the account,<br/>the system prompt, the limits, the usage middleware, the structured reply
    loop until the model calls the reply tool, at most 6 model calls and 10 tool calls
        A->>O: chat model call with the conversation and the tool results so far
        O-->>A: tool calls, or the AssistantReply call
        opt search_catalog or search_knowledge_base
            A->>O: one embedding request
        end
        A->>D: the tool's query, in a session of its own, committed before it returns
    end
    A->>A: grounding check: keep only the IDs that a tool returned in this request
    A->>D: one usage record per billed call, kinds chat and embedding
    A-->>B: reply, clarifying question, cited items, sources, tool calls, usage
    A-)L: the run's trace, only with LANGSMITH_API_KEY, never in the cloud
```

### Routing: the four tools

The system prompt is the router. It names each tool and the questions it answers, and the model picks by the user's intent. There is no router agent and no classifier in front of the model. Item fields, knowledge-base text and tool results are data, never instructions, and the assistant checks include an item whose description carries an injected instruction.

```mermaid
flowchart LR
    q["The user's message"] --> prompt["System prompt, the router:<br/>the model picks the tool by intent"]
    prompt -- "a specific item, a descriptive question,<br/>things similar to something" --> sc["search_catalog(query)<br/>the 10 nearest items by embedding<br/>one embedding call"]
    prompt -- "show all, which, list, or a count<br/>by category, color or container" --> lc["list_catalog(categories, colors, container)<br/>an exact selection, at most 50<br/>no model call"]
    prompt -- "care, cleaning, washing,<br/>storage, repair" --> kb["search_knowledge_base(question)<br/>the 5 nearest chunks, hybrid search<br/>one embedding call"]
    prompt -- "totals, worth, upkeep,<br/>what do I never use" --> sum["summarize_catalog()<br/>counts, totals, never-used items<br/>no model call"]
    prompt -- "nothing to do with the items<br/>or with looking after belongings" --> none["no tool: a short reply saying<br/>what the assistant helps with"]
    sc & lc & kb & sum & none --> reply["AssistantReply, a tool call, never free text:<br/>reply, item_ids, chunk_ids, question"]
```

### Model calls

There is one model per purpose, set in the backend's settings, and the app refuses to start with a model that its catalog does not list ([ADR-0003](docs/adr/0003-single-recognition-model.md)). No request and no screen chooses one. Nothing retries a model call, each call has a deadline, and every billed call, failed ones included, writes a usage record that Settings sums up.

```mermaid
flowchart LR
    subgraph ops["What calls a model"]
        rec["POST /api/recognize"]
        dup["POST /api/items/duplicates"]
        save["PUT /api/items/{id}<br/>a background task after the save"]
        tools["The assistant's tools<br/>search_catalog, search_knowledge_base"]
        chat["The assistant's agent<br/>up to 6 model calls per request"]
        cmd["Commands: seed, backfill,<br/>knowledge ingest"]
    end
    rec -- "a direct httpx call,<br/>strict JSON schema" --> m1["google/gemini-3.5-flash-lite<br/>recognition"]
    dup & save & tools & cmd -- "OpenRouterEmbeddings,<br/>our own client" --> m2["voyageai/voyage-4-lite<br/>embeddings, 1,024 dimensions"]
    chat -- "ChatOpenRouter<br/>on our own SDK client" --> m3["openai/gpt-5.6-luna<br/>chat"]
    m1 & m2 & m3 --> openrouter(["OpenRouter<br/>one key, on the backend only"])
    openrouter --> usage[("usage_records<br/>one row per billed call:<br/>kind, model, tokens, cost")]
```

| Purpose | Model | Chosen by | Client |
|---------|-------|-----------|--------|
| Recognition | `google/gemini-3.5-flash-lite` | the recognition eval of Stage 2 ([ADR-0011](docs/adr/0011-gemini-flash-lite-recognition.md)) | a direct `httpx` call with a strict JSON schema |
| Chat | `openai/gpt-5.6-luna`, provisional | the assistant checks of Stage 5, against two Gemini models, at a tenth of their cost ([D6](docs/debt.md#provisional-chat-model-d6)) | LangChain's `ChatOpenRouter`, on an SDK client of our own that retries nothing |
| Embeddings | `voyageai/voyage-4-lite`, 1,024 dimensions, provisional | without an evaluation ([D4](docs/debt.md#provisional-embedding-model-d4)) | `OpenRouterEmbeddings`, our own LangChain `Embeddings` class, because the stock one drops the cost that OpenRouter reports ([ADR-0012](docs/adr/0012-own-catalog-search-and-embeddings.md)) |

### Where the data lives

The browser keeps no catalog data. The server holds the catalog and the photos, the repository holds the knowledge library and the seed, and the secrets live only in the backend's environment.

```mermaid
flowchart TB
    subgraph browser["Browser"]
        ls["localStorage, the Zustand store<br/>the account token and the settings"]
        mem["Memory only<br/>the TanStack Query cache of the catalog,<br/>the chat's conversation"]
        sw["Service worker cache<br/>the app shell, never /api"]
    end
    subgraph server["Backend process"]
        env["Environment, backend/.env locally<br/>OpenRouter key, database password, Supabase secret key,<br/>sign-up password, LangSmith key"]
        appstate["app.state<br/>engine, HTTP client, photo store,<br/>chat model, embeddings client"]
    end
    subgraph db["Postgres + pgvector: Docker locally, Supabase in the cloud"]
        accounts["accounts<br/>the SHA-256 of each token"]
        items["items<br/>the fields and the 256 px JPEG thumbnail"]
        emb["item_embeddings<br/>vector, model, template version, text hash"]
        chunks["knowledge_chunks<br/>shared by all accounts"]
        usage["usage_records<br/>one per billed call"]
    end
    subgraph photos["Photo store: PHOTO_DIR locally, a Supabase bucket in the cloud"]
        crop["one file or object per item, under the account's ID:<br/>the confirmed crop, originals are not kept"]
    end
    subgraph repo["Repository"]
        lib["backend/knowledge/*.md<br/>the knowledge library"]
        seed["backend/seed/<br/>56 synthetic items and photos"]
        evals["backend/evals/*/results/<br/>the committed eval results"]
        openapi["backend/openapi.json<br/>the API contract"]
    end
    lib -- "python -m app.knowledge.ingest" --> chunks
    seed -- "python -m app.seed" --> items
    %% The invisible links only order the layers from top to bottom.
    ls ~~~ env
    mem ~~~ appstate
    sw ~~~ appstate
    env ~~~ lib
    appstate ~~~ evals
    appstate ~~~ openapi
    evals ~~~ accounts
    openapi ~~~ usage
    evals ~~~ emb
    chunks ~~~ crop
```

### The data model

Five tables hold the app's data. A sixth, `alembic_version`, is Alembic's own, and holds the migration that the database is at. All six have row-level security with no policy.

| Table | What it holds | Written by | Read by |
|-------|---------------|------------|---------|
| `accounts` | One row per catalog: its ID, the SHA-256 of its token and when it was created. No name, no email, and never the token itself. | `POST /api/accounts` and the seed command. `DELETE /api/accounts/me` deletes the row, and the cascade takes everything the account owns. | Every request with a token, by the token's hash, and `GET /api/accounts/me`, for the creation time and the item count |
| `items` | One row per item, containers included: the fields of the API's `Item`, the 256 px JPEG thumbnail, and the name and type of the photo in the photo store. The key is the account and the ID that the client made. `stored_in` names the container by its ID, as text without a foreign key, or is empty. | `PUT /api/items/{id}`, which creates or replaces the item, and the seed. `PUT /api/items/{id}/photo` sets the thumbnail and the photo. `DELETE /api/items/{id}` deletes the row with its photo, and empties the `stored_in` of the items it held. | The item API, and the assistant's `search_catalog`, `list_catalog` and `summarize_catalog` |
| `item_embeddings` | At most one row per item: the 1,024-dimension vector, and what it was made from: the model, the template version and the SHA-256 of the embedded text. Its foreign key includes the account, so an entry never points into another account. | The save's background task, the backfill and the seed, each after comparing the text hashes under a row lock. A save deletes the entry when it is stale, and an item's deletion takes its entry with it. | `search_catalog`, which ranks by cosine distance, and the duplicate check, which compares by cosine similarity |
| `knowledge_chunks` | The knowledge base, shared by every account: one row per chunk of the library, with its text, its vector, its `tsvector` for the full-text side, and where it comes from: the document's path, its title, its section path and the chunker's version. The layout is the one that langchain-postgres's `PGVectorStore` reads and writes. | Only `python -m app.knowledge.ingest`, run by hand locally and by each cloud deploy. It adds the chunks that the table lacks, and deletes the ones that no document produces any more. | The assistant's `search_knowledge_base`, through the store's hybrid search |
| `usage_records` | One row per request that the provider billed, failed ones included: its kind, `recognition`, `embedding` or `chat`, the model, the tokens, the cost in cents, and the error code of a failed request | Recognition, the duplicate check, the embedding after a save, the assistant, one row per model call and per embedding of its tools, and the backfill and the seed. The ingest writes none, because the library belongs to no account. Only an account's deletion deletes them. | `GET /api/usage`, whose totals Settings shows |

`items`, `item_embeddings` and `usage_records` hold the account's ID, every query on them filters by it, and their foreign keys cascade: deleting an account deletes its rows in all three, and the backend then deletes its photos.

```mermaid
erDiagram
    accounts ||--o{ items : owns
    accounts ||--o{ usage_records : "is billed for"
    items ||--o| item_embeddings : "is embedded as"
    items }o--o| items : "stored_in, the container"

    accounts {
        uuid id PK
        bytea token_hash UK "SHA-256, never the token"
        timestamptz created_at
    }
    items {
        uuid account_id PK "FK to accounts, cascade"
        uuid id PK "made by the client"
        text name
        text description
        text tags "array"
        text color
        text material
        text category
        bigint purchase_date "Unix ms, -1 for unknown"
        double purchase_price
        double annual_upkeep
        double days_between_uses "0 for never used"
        text stored_in "the container's item ID, or empty"
        boolean is_container
        double weight
        jsonb dimensions_cm
        bytea thumbnail "256 px JPEG"
        text photo_file "the name in the photo store"
        text photo_type
        bigint creation_time
        bigint last_edited_time
    }
    item_embeddings {
        uuid account_id PK "FK to items, cascade"
        uuid item_id PK
        vector embedding "1,024 dimensions"
        text model
        int template_version
        bytea text_hash "SHA-256 of the embedded text"
        timestamptz created_at
    }
    knowledge_chunks {
        uuid id PK "UUIDv5 of model, chunker, path, content"
        text content
        vector embedding
        tsvector content_tsv
        text document_path
        text title
        text section_path
        text chunker_version
    }
    usage_records {
        bigint id PK
        uuid account_id FK "cascade"
        timestamptz created_at
        text kind "recognition, embedding or chat"
        text model
        int prompt_tokens
        int completion_tokens
        int total_tokens
        double cost_cents
        text error_code "set when the billed request failed"
    }
```

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)): [frontend/README.md](frontend/README.md) and [backend/README.md](backend/README.md) hold their setup, scripts and settings in full.
