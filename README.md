# Minifull

Minifull is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. The app then tracks what each item costs you over time and how often you use it, an assistant answers questions about your things and gives care advice from a built-in knowledge base, and decluttering finds the things that cover the same purpose, ranks them with you in a chat and lets you try living without one. When you are about to buy something, Before you buy shows what you already own like it and talks the purchase over with you.

The engineering focus is the RAG pipeline behind the assistant, the decluttering agent with its two write tools, a third agent for Before you buy made from the parts the app had, the cloud deployment, and an architecture that can grow with its users without a rewrite ([Engineering focus](#engineering-focus)).

**The main scenario:**

1. Open the app. The start screen creates a catalog and shows its token once, or takes the token of an existing one. The token is the whole account: there is no name, no email and no recovery.
2. Press the camera in the composer, **Add from a photo** on the desktop, and take a photo or pick a file. A privacy check turns away a photo that shows personal data, such as a face or an address label, and says how to retake it; then the recognition model lists the items in the photo, with a box for each.
3. Review the items: a marker on the photo and a row for each, with its crop, name, notes and functions, its price and use on sliders, and **Needs a look** for each item you may already have, where you say whether it is the same one. Edit an item, or switch it off to leave it out. **Keep N things** saves the kept items with their crops, and the chat opens with their photos.
4. Ask the assistant, which is the home page: "Where is my Kindle?", "Show all my blue things", "How do I wash a wool sweater?", "What do I never use?". While the assistant works, each of its tool calls appears as it ends, and each answer shows its item cards, its sources from the knowledge base, the tool calls it made and its price.
5. A card opens the item, over the chat on the phone and beside it on the desktop: its photo, its cost per use, its age and its other figures, its functions and its notes, with arrows through the answer's items. Edit or delete it there. Settings holds the notes about you, which decluttering reads, shows what the model calls cost, hides the price under each answer if you like, refreshes the functions of every thing, signs out, or deletes the catalog with everything it owns.
6. Open **Declutter** from the ⋮ menu in the header and press **Find something to let go**. The app looks at your things one by one for the other things you own that could replace each of them, by what they do, judges in one call what the replacements cover, and opens a session on one thing: its verdict, what the replacements cover and what you would lose, and each replacement with the functions that lie near, "boils water ≈ heats water · 0.87". An agent talks the thing over with you, asks what it needs to know, saves what you tell it as notes, and starts a trial when you agree, which **Live without it** says with the trial's length; **Keep it** and **Skip for now** close the session with your decision. The trial sits above the chat as a row and in the decluttering page's column, where you can say you needed the item, and its end asks for the decision: let the item go, bring it back, or extend the trial.
7. Thinking of buying something? Open **Before you buy** from the ⋮ menu and photograph it, in a shop or on a screen. The recognition lists the things in the photo that one could buy; pick the one you mean and press **Think it over**, or a thing alone on its photo starts at once. In the session, an agent names what you already own like it and asks what the new thing would do that those don't, then brings up its cost per use, waiting a few days, one in, one out, and borrowing or buying used, until you give a good reason. **I don't need it** or **Still wanna buy** closes it. Tell the assistant that you are thinking of buying something, and its answer shows what you own like it and offers **Think it over** too.

## Demo

**The live app:** <https://loot-explorer.onrender.com>

**Demo account token:** `loot_…`

**Sign-up password for new accounts:** `***REMOVED***`

The frontend is a Render Static Site, and the backend a Render Web Service in Frankfurt at `https://loot-explorer-api.onrender.com`, whose health check is public: [/api/health](https://loot-explorer-api.onrender.com/api/health). The database and the photos live in Supabase ([ADR-0013](docs/adr/0013-render-and-supabase.md)). The author ran the [runbook](docs/deployment.md) against it on 2026-09-29 and 2026-09-30, through every one of its checks.

- **Creating a catalog needs the sign-up password** above. The cloud's sign-up is otherwise closed ([ADR-0014](docs/adr/0014-signup-password.md)): the start screen asks for the password after its first try. Everyone with a catalog spends the cloud's OpenRouter key, which the runbook caps with a credit limit ([Going live](docs/deployment.md#going-live)).
- **Everything in the cloud is synthetic data.** No real inventory goes there until the privacy terms are settled ([D3](docs/backlog.md#privacy-and-legal-terms-d3)).
- **A local demonstration** needs no password. [docs/demo.md](docs/demo.md) takes a reviewer from a fresh clone through the whole walk-through, with the expected outcome of each step, for about five cents of OpenRouter credit. The [Quickstart](#quickstart) below is the short form of its setup.

## Key features

- **Recognition from a photo.** One call to the recognition model, with a strict JSON schema, returns every item in the photo with its box, name, category, colors, an estimated price, three to six notes: what it is and what it is made of, its visible details and its purposes, and up to six functions, what it can do, such as "boils water". The browser crops each item by its box, and the crop becomes the item's photo.
- **Duplicate warnings.** Before the save, the pending items are embedded and compared with the catalog by cosine similarity. The check warns, and never merges or blocks.
- **A privacy check of every photo.** Before a model recognizes a photo, and before the photo editor keeps a new one, one call to the privacy model looks at the whole photo, the background and reflections included, and answers with a decision and the kinds of personal data it found, never with what it read: a face, a document, a name, an address, contact details, a vehicle plate or an identifying code. A photo with any of them, or one the check could not decide on, is stored nowhere and goes to no other model, and the app says what it found and how to retake it ([ADR-0026](docs/adr/0026-photo-privacy-check.md)).
- **A catalog on the server.** Items with photos, thumbnails, notes and functions, each with its source, the recognition, the user, decluttering or the refresh, and each function with a vector of its own, per account, in Postgres and a photo store. The browser keeps only the token and the settings.
- **Cost of ownership.** Each item's age and cost per use, from its price, its purchase date, its upkeep and how often it is used. Containers hold items: a box in a wardrobe, a Kindle in the box.
- **An assistant with seven tools, six that read and one that writes.** `search_catalog`, `list_catalog`, `search_knowledge_base`, `search_help`, `summarize_catalog` and `get_weather`, and `update_item`, which changes the fields of an item that the user asked to change, called by a LangChain agent, with a structured reply, a grounding check, prompt-injection rules and call limits. An answer can name an item to open, and the chat opens its card, where the edit and the delete are.
- **What to wear.** "What should I wear tomorrow?", "… to the office on Saturday?", "Will I need an umbrella in Lisbon?": the assistant reads the forecast from Open-Meteo, at the place the question names or at the person's location, which the browser shares with their permission and the app rounds to about a kilometre, and picks from the catalog for the temperature as it feels, the rain and the wind, with the advice of the knowledge base and a credit to Open-Meteo ([ADR-0018](docs/adr/0018-open-meteo-weather.md)).
- **Decluttering with two write tools.** The replacements of an item are found by the vectors of its functions, a shortlist by rules picks the items that other items could replace, one structured call judges what the replacements cover, and a second LangChain agent talks one item over with the user: what the replacements cover and what would be lost, one question per turn, and two tools that write, a note the person stated and a trial the person agreed to, every write shown where it can be undone ([ADR-0017](docs/adr/0017-decluttering-with-write-tools.md), [ADR-0023](docs/adr/0023-decluttering-by-item.md)).
- **Before you buy, a third agent that reads.** A second recognition prompt lists the things in a photo that one could buy, with the price on their tag; the thing is embedded and set beside its ten nearest items, with each one's use, age and cost per use; and a LangChain agent with three of the assistant's read-only tools tries, kindly, to talk the person out of the purchase, until a good reason wins. The chat offers it when the person mentions a purchase ([ADR-0021](docs/adr/0021-before-you-buy.md)).
- **A knowledge base (RAG).** 16 documents of advice on belongings and 8 of help with the app, chunked by Markdown section, embedded into pgvector, and searched by vector and by full text with Reciprocal Rank Fusion, within the kind of document a question is about. The chat's *What can you do?* button is an ordinary question, which the assistant answers from the help.
- **Dictation in the three chats.** A microphone in the message field records up to a minute in the browser, the backend checks the recording by its first bytes and counts its length from its audio, and has the transcription model turn it into text in the language spoken, and the text joins the draft for the person to edit and send. Nothing stores the recording or the text.
- **Usage accounting.** Every billed model call writes a record, failed ones included, and Settings shows the totals, with what dictation and the privacy checks took apart.
- **An MCP server.** The AI assistants outside the app, such as Claude Code, read the catalog over the Model Context Protocol at `/mcp`, with the account's token as their key and a switch in Settings: five read-only tools over the assistant's own readers, the search, the listing, one item in full, the summary and the replacements of an item, every item by its handle, and a search billed as the assistant's is ([ADR-0025](docs/adr/0025-mcp-server.md)).
- **Token accounts.** Anonymous tokens, stored as hashes, every query scoped to its account, and the deletion of an account with everything it owns.
- **Evals with committed results.** Recognition, a candidate model beside the configured one in an HTML report, the catalog search, the knowledge base, the duplicate threshold, and eighteen conversations through the agent against a real model, five of them on recorded weather and two on the help with the app.
- **A cloud deployment.** A Render Blueprint for the static site and the Docker web service, Supabase for Postgres and the photos, and the migrations and the knowledge base refreshed in a pre-deploy step.

## Architecture

The system is five parts with one direction of dependency: the browser talks only to our API, and only the backend talks to the database, the photo store and the AI provider. Every model call, every database query and every photo goes through the backend, which is the only place that holds a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md), [ADR-0007](docs/adr/0007-postgres-pgvector.md)).

- **The frontend** is a React SPA in `frontend/`, built to static files. It calls our API with a Bearer token and a client header, and nothing else: no database, no provider SDK. The browser keeps only the token and the settings.
- **The backend** is a FastAPI app in `backend/`. It authenticates each request, stores the catalog and its photos, runs the three agents, for the assistant, decluttering and Before you buy, makes every model call, records what each call billed, and serves the catalog to the AI assistants outside the app over MCP, read-only, with the account's token as their key. It keeps nothing in a process between requests: the catalog, the sessions and the assistant's conversation, its last ten exchanges, live in the database.
- **The database** is Postgres with pgvector, the source of truth: the accounts, the items with their thumbnails and notes, the item embeddings, the knowledge chunks, the usage records, the assistant's conversations, each account's last ten exchanges, the decluttering sessions and trials, and the Before you buy sessions. Postgres 18 in Docker on the author's machine, Supabase's Postgres in the cloud.
- **The photo store** holds one photo per item, the crop that the review confirmed: files in `PHOTO_DIR` on the author's machine, a private Supabase Storage bucket in the cloud, behind one interface.
- **The AI provider** is OpenRouter, the only one, with one model per purpose: `google/gemini-3.5-flash-lite` recognizes, `openai/gpt-5.6-luna` chats, `voyageai/voyage-4-lite` embeds, `openai/gpt-4o-mini-transcribe` transcribes the dictation, and `typesafe/jev-router`, a router, checks every photo for personal data first. LangSmith receives the traces of the three agents only when a key is set, which the cloud never does.

[docs/architecture.md](docs/architecture.md) is the full account, with the diagrams: the components and their modules, the API, the request flows, the search and RAG pipeline, the assistant and its tools, the cloud deployment, the error scenarios, the evaluation results and the known limits. [docs/security-review.md](docs/security-review.md) is the security review of the whole app: the trust boundaries, what it fixed, what stays open, and what it could not verify.

## Engineering focus

### RAG: the knowledge base and the assistant's tools

The assistant is a LangChain tool-calling agent, built per request with `create_agent()`, with seven tools bound to the account, six that read and `update_item`, which changes the fields of an item on the user's request, only on an item that a tool returned in the request ([ADR-0005](docs/adr/0005-langchain-for-search-and-the-assistant.md), [ADR-0017](docs/adr/0017-decluttering-with-write-tools.md)). The system prompt is the router: it names each tool and the questions it answers, and the model picks by the user's intent ([Routing](docs/architecture.md#routing-the-system-prompt)). The reply is itself a tool call with a fixed shape, so the model never answers in free text, and a grounding check keeps only the items and sources that a tool returned during the request. The route follows the run with `astream()` and sends it as server-sent events, so the chat shows each tool call as it ends, and the answer last. The tools name each item by a handle, the account's number of the item with a check letter, such as `23K`, which a model copies more reliably than a UUID, and which a miscopy fails, so the check drops it instead of citing another item ([ADR-0019](docs/adr/0019-item-handles.md)). Two tools retrieve by embedding:

- **`search_knowledge_base`** is the RAG half ([Knowledge base](docs/architecture.md#knowledge-base-rag)). The library is 16 Markdown documents of advice on belongings in [backend/knowledge/](backend/knowledge/): care labels, wool, denim, leather, batteries, moths, seasonal storage, decluttering, dressing for the weather and more. A model wrote them for this repository, a fact check by models corrected 31 points against sources such as manufacturers and standards, and the author approved them. The ingestion splits each document at its headers into 1,500-character chunks and embeds them into pgvector through langchain-postgres's `PGVectorStore`; it is idempotent, and each cloud deploy runs it. A question is embedded once and searched two ways, vector and full text, fused with Reciprocal Rank Fusion, and the top five chunks reach the model with their IDs, so the reply can cite them. The same library holds the help with the app, 8 documents in [backend/knowledge/help/](backend/knowledge/help/) that describe what the person sees, which **`search_help`** searches alone, by the `kind` of the chunks, so that a question about the app, "What can you do?" or "How do I delete a thing?", is answered from the help and cites it, never from the model's own idea of the app.
- **`search_catalog`** does the same over the user's items ([Catalog search](docs/architecture.md#catalog-search)). Each saved item is embedded from a fixed template of its fields, in a background task after the commit, and the search is the ten nearest items by cosine distance. The same embeddings drive the duplicate check before a save ([ADR-0012](docs/adr/0012-own-catalog-search-and-embeddings.md)).
- **`get_weather`** is the one tool over a service outside the app: Open-Meteo's hourly forecast of 16 days, cut to a fixed window of local hours and summarized in code, the temperature as a range measured and felt, the precipitation with its hours and its highest probability, the strongest gust and the worst weather code, so that the model does no arithmetic on the forecast. The person's location reaches the tool from the request, never from the model's arguments, and nothing stores or logs it ([ADR-0018](docs/adr/0018-open-meteo-weather.md)).

The settings were chosen by an eval, not by taste: the search eval runs 30 catalog queries, 22 knowledge-base questions and 10 help questions at two chunk settings, each within its kind of document, and 66 captured items against the seed catalog, and its results are committed. The vector side alone ranks an expected section first for every one of the 22 questions; the full-text side needs every word of the question, so it matched 10 of them, and stays for the hybrid search. Eighteen conversations through the agent, judged by rules, check that each kind of question reaches its tool, that the reply cites only what the tools returned, that an item whose notes carry an injected instruction is not obeyed, that a request to declutter a part of the catalog gets its items and the offer of a run, that a purchase gets the items alike and the offer to think it over, and that a question about the app is answered from the help: the fifteen before the purchase case passed on 2026-10-12, for $0.0116, and the purchase case and the two help cases have not run yet ([Evaluation and checks](docs/architecture.md#evaluation-and-checks)). Item fields, knowledge-base text and tool results are data, never instructions, and the one tool that writes, `update_item`, changes only what the user asked for; the checks fail a case in which it was called.

### Decluttering: a second agent that writes

Decluttering is the journey of the [product brief](docs/product-direction.md), one item at a time: the app finds an item that other items of the catalog could replace, by what each can do, and a session talks that item over with the user, so that a trial of living without it precedes any decision to part with it ([ADR-0017](docs/adr/0017-decluttering-with-write-tools.md), [ADR-0023](docs/adr/0023-decluttering-by-item.md), [Decluttering](docs/architecture.md#decluttering)). It runs on the functions of the items, what each can do, each with a vector of its own ([ADR-0022](docs/adr/0022-item-functions.md)), and on the notes, free text with a source that replaced the descriptive fields of an item ([ADR-0016](docs/adr/0016-notes-replace-the-descriptive-fields.md)), so that a session can tell the recognition's guess from the person's words.

- **The target** is found without a model reading the catalog: for each item, the other items with a function near one of its own, by the vectors, with the pair and its similarity as the reason; a shortlist of five by rules, the fullest coverage and the rarest use first; then one direct call with a strict JSON schema, as recognition is, which judges for each what the replacements cover, what stays uncovered and what it would ask, and the first item it is confident about is the target, else the first tentative one, else nothing stands out.
- **The session** is a second `create_agent()`, on that item, with the same structured-turn design as the assistant: the turn is a tool call with the reply and one question, over a prompt that holds the target, its replacements with their pairs, the assessment and the whole catalog. Where the assistant only reads, this agent has two tools that write, `save_note` and `start_trial`, bound to the account and to the catalog it was shown, which write at once and tell the model what they wrote. The authorization is the rules, the shape and the visibility: a note is saved only for a fact the person stated, a trial only when the person agreed, and every write shows in the thread and where the data lives, with its source, where the user can undo it. No confirmation step sits in the chat. The person closes the session with keep or skip, and no start targets the item again, until it is edited or for thirty days.
- **The gate** is a set of decluttering checks: the seed catalog's last ten items plant four targets, each with its replacement, and three traps, an answer key was written before any model run, and scripts run the app's own search, shortlist, assessment and agent over them under the brief's stopping rule. The runs are the author's and have not run yet, so the journey is built and its judgment is open ([backlog](docs/backlog.md#the-decluttering-gate)).

### Before you buy: a third agent from the parts the app had

Before you buy talks a purchase over before it is made, and its aim is to talk the person out of it, unless they give a good reason ([ADR-0021](docs/adr/0021-before-you-buy.md), [Before you buy](docs/architecture.md#before-you-buy)). It adds no new kind of part:

- **A second recognition prompt** on the same model, call, schema and validation as the capture's: the products in the photo that one could buy, without the shop around them, with the price on a tag or the screen. The person picks the thing when the photo holds several.
- **The nearest items, searched once:** the thing is embedded as the duplicate check embeds an unsaved item, and the catalog's ten nearest items, without the duplicate threshold, go into every turn's prompt with their use, age, price and cost per use, so the opening needs no tool call.
- **A third `create_agent()`,** with the assistant's structured turn and grounding check and three of its read-only tools. Its rules aim at not buying, kindly, and stop at a good reason, and the decision is the person's click. The assistant offers a session through a field of its answer when the person mentions a purchase, and judges nothing itself.

### Cloud deployment

[render.yaml](render.yaml) is the Blueprint of both Render services, and Supabase holds the database and the photos, as plain Postgres through its session pooler and as a private Storage bucket ([ADR-0013](docs/adr/0013-render-and-supabase.md)). Local development and the cloud run the same code and the same migrations. They differ in what the backend is pointed at: another database URL, and another photo store, chosen by `PHOTO_STORE`. The frontend is a free Render Static Site, the backend a Render Web Service in Frankfurt on the smallest paid instance, which never sleeps, and Supabase runs on its Free plan to begin with ([Cloud deployment](docs/architecture.md#cloud-deployment)).

A push deploys nothing by itself, unless it changes `render.yaml`: the author deploys each service by hand. Before the new backend takes traffic, `predeploy.sh` migrates the database and makes the knowledge base match the library in the image, and Render's health check must pass; a failure keeps the old version running ([docs/deployment.md](docs/deployment.md)).

What keeps the cloud safe with a token in `localStorage` and a paid key on the server: the secrets live only in Render's environment, and the Blueprint names them without values; the sign-up password, which Render generates, closes the sign-up ([ADR-0014](docs/adr/0014-signup-password.md)); the site's Content Security Policy lets only its own scripts run and lets the page connect only to itself and the backend; CORS admits only the site's origin, and the client header keeps cross-site pages out; every table has row-level security, so Supabase's own API roles see no row; and the bucket is private, reached only with the backend's secret key. The image is `python:3.13-slim` pinned by digest, runs as a user of its own, and `.dockerignore` is an allowlist, so `.env`, the tests and the evals never enter a build.

### Scalability: what is configured, and what the architecture allows

The two must not be confused, so here they are apart. [Scalability](docs/architecture.md#scalability-what-is-configured-and-what-the-architecture-allows) in architecture.md goes through each point.

**Configured today**, in [render.yaml](render.yaml) and the [runbook](docs/deployment.md): one backend instance, the smallest paid one, with one uvicorn process, no second instance and no autoscaling, so a deploy replaces the instance after the health check; Supabase's smallest compute, whose session pooler allows about 15 connections, which the backend's pool can use up; and a static site built once per deploy and served by Render's CDN, which needs no server of ours.

**What the architecture allows**, and nothing configures yet: the backend can scale horizontally, because no request depends on the instance that served the one before. Nothing per user lives in a process but the count of the per-minute limit, the shared parts are already external, and the provider is stateless too. So Render could run several instances behind its load balancer without a change to the code. What would have to change first, in the order it would bite: the database connections, with a larger Supabase compute or a smaller pool per instance; the embedding after a save, a background task of the instance that took the save, which a queue or a scheduled backfill would replace; the exact vector scan, which an HNSW index would replace past a few thousand items; the per-minute limit, which each instance would count on its own; the spending, which only the key's credit limit caps until the daily limit per account is built; Supabase's Free plan, which pauses an idle project and takes no backups; and the instance's memory.

## Quickstart

**Requirements:** macOS or Linux, [Node.js](https://nodejs.org/) 20.19 or newer, [uv](https://docs.astral.sh/uv/), which installs Python 3.13, Docker, for the local Postgres and the tests, and an [OpenRouter](https://openrouter.ai/) key with a little credit. The backend starts without a key, but recognition, the embeddings and the assistant need one.

**Environment variables.** The backend reads `backend/.env`, which is gitignored; [backend/README.md](backend/README.md#configuration) has the full table. The frontend needs none locally.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | The only AI provider key. Never commit, print or log it. |
| `POSTGRES_PASSWORD` | none | Required. Compose reads it too. |
| `DATABASE_URL` | `postgresql+asyncpg://loot_explorer@127.0.0.1:5432/loot_explorer` | Without a password: the app rejects a URL that holds one |
| `PHOTO_STORE`, `PHOTO_DIR` | `directory`, `data/photos` | `supabase` with `SUPABASE_URL`, `SUPABASE_SECRET_KEY` and `SUPABASE_STORAGE_BUCKET` in the cloud |
| `RECOGNITION_MODEL`, `CHAT_MODEL`, `EMBEDDING_MODEL`, `TRANSCRIPTION_MODEL`, `PRIVACY_MODEL` | `google/gemini-3.5-flash-lite`, `openai/gpt-5.6-luna`, `voyageai/voyage-4-lite`, `openai/gpt-4o-mini-transcribe`, `typesafe/jev-router` | OpenRouter model IDs. Nothing lists the accepted models: a wrong ID fails on the first request to it |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | The browser origins allowed to call the API |
| `SIGNUP_PASSWORD` | none | Optional. Set, `POST /api/accounts` needs it in the body. |
| `LANGSMITH_API_KEY` | none | Optional. Set, the runs of the assistant and of the decluttering and Before you buy sessions are traced to LangSmith, in the EU region by default. |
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

**A catalog to try.** Optional: this loads the 66 synthetic items of `backend/seed/`, 8 of them with photos and the last 10 planted for decluttering, and the notes about their owner into a new account, embeds them for about $0.0002, and keeps the token in a shell variable, out of the terminal and the history:

```bash
MINIFULL_TOKEN=$(uv run python -m app.seed)
```

**The frontend.** In `frontend/`:

```bash
npm ci
npm run dev
```

Open <http://localhost:5173>. The dev server proxies `/api` to the backend. Choose **I have a token** and paste the seed account's token, or create a new catalog. [docs/demo.md](docs/demo.md) says what to do next, step by step, with what each step costs.

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)): [frontend/README.md](frontend/README.md) and [backend/README.md](backend/README.md) hold their setup, scripts and settings in full.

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

**These call OpenRouter and spend credits.** Each reads the key in `backend/.env`. The evals cap their spend with `--max-cost-usd`, never overwrite a results folder, and print no model output. The decluttering checks make one call per recommendation run, after the seed's embeddings, and one or two per turn of a chat, which prints the model's replies, because the author answers them. Their committed results under `backend/evals/*/results/` are the author's runs; a reviewer with a key of their own can rerun any of them. In `backend/`:

| Command | What it does | Cost | Needs |
|---------|-------------|------|-------|
| `uv run python -m app.knowledge.ingest` | Embeds the chunks of `knowledge/` that the table lacks | under $0.001 for the whole library | the database |
| `uv run python -m app.seed` | A new account with the seed catalog, embedded; prints its token | about $0.0002 | the database |
| `uv run python -m app.search.backfill` | Embeds the items without a current embedding and the functions without one, `--all` every item | per item | the database |
| `uv run python -m evals.smoke.run --max-cost-usd 0.30` | The smoke checks: sixteen checks through the app's API on the seed, a request or two per feature that calls a model, each judged by loose rules, to tell a working app from a broken one | not yet run | Docker |
| `uv run python -m evals.search.capture` | Recognizes the two eval photos once, for the duplicate cases | about $0.05 | |
| `uv run python -m evals.search.run --max-cost-usd 0.05` | The catalog search, the knowledge base at two chunk settings, and the duplicate thresholds, on the seed | $0.0013 on 2026-09-27 | Docker, for a throwaway Postgres |
| `uv run python -m evals.assistant.run --max-cost-usd 0.10` | Eighteen conversations through the agent, judged by rules, five of them on recorded weather, three on decluttering, one on a purchase and two on the help with the app; `--model` tries another chat model | $0.0116 on 2026-10-12, before the purchase case | Docker |
| `uv run python -m evals.decluttering.recommend --today 2026-07-15` | The replacements by the functions' vectors, the shortlist and one assessment call over the seed, compared with the answer key in `backend/seed/README.md` | the seed's embeddings and one model call; not yet run | Docker |
| `uv run python -m evals.decluttering.chat` | A session on the recommended item, or on another of the shortlist with `chat N`, a chat in the terminal in which you answer as the seed's owner | per turn; not yet run | |
| `uv run python -m evals.privacy.run --max-cost-usd 0.25` | The privacy check on five drawings with made-up personal data, a product's box and the two recognition photos: the decisions that matched, the false and missed rejections, and the cost per check; `--model` tries another model | $0.0014 for its eight checks on 2026-10-20, $0.00008 to $0.00025 a check | |
| `uv run python -m evals.recognition.run <model> --max-cost-usd 1` | Compares a candidate recognition model with the configured one on the two eval photos, and writes an HTML report to check by eye | about $0.08 for the configured model's two rounds, plus the candidate's | |

[architecture.md](docs/architecture.md#evaluation-and-checks) defines the metrics and reads the results, and [backend/README.md](backend/README.md#recognition-eval) describes each command's options and output.

## A map for the reviewer

Where to look for what:

| To check | Open |
|----------|------|
| The RAG pipeline | [backend/app/knowledge/](backend/app/knowledge/): `chunking.py`, `ingest.py`, `store.py`, `search.py`. The library in [backend/knowledge/](backend/knowledge/). The eval in [backend/evals/search/](backend/evals/search/), with its results. [architecture.md](docs/architecture.md#knowledge-base-rag) explains it. |
| Tool calling | [backend/app/assistant/](backend/app/assistant/): `tools.py`, `prompt.py`, `agent.py`, `router.py`. The checks in [backend/evals/assistant/](backend/evals/assistant/). [architecture.md](docs/architecture.md#assistant) explains it. |
| The MCP server | [backend/app/mcp/](backend/app/mcp/): `server.py`, `schemas.py`, over the readers in [backend/app/assistant/tools.py](backend/app/assistant/tools.py). The tests in [backend/tests/test_mcp.py](backend/tests/test_mcp.py). [architecture.md](docs/architecture.md#mcp-server) explains it, and the [backend README](backend/README.md#mcp-server) sets a client up. |
| Decluttering: the replacements by the functions' vectors, the shortlist, the assessment, the session agent and its write tools | [backend/app/decluttering/](backend/app/decluttering/): `shortlist.py`, `assessment.py`, `targets.py`, `prompts.py`, `agent.py`, `tools.py`, `sessions.py`, `trials.py`, `router.py`, and `find_replacements()` in [backend/app/search/replacements.py](backend/app/search/replacements.py). The decluttering checks in [backend/evals/decluttering/](backend/evals/decluttering/), with the answer key in [backend/seed/README.md](backend/seed/README.md#the-answer-key). [architecture.md](docs/architecture.md#decluttering) explains it. |
| Before you buy: the second recognition prompt, the nearest items and the third agent | [backend/app/before_you_buy/](backend/app/before_you_buy/): `prompt.py`, `agent.py`, `sessions.py`, `router.py`, and `build_before_you_buy_prompt()` in [backend/app/recognition/prompt.py](backend/app/recognition/prompt.py). [architecture.md](docs/architecture.md#before-you-buy) explains it. |
| The catalog search and the duplicate check | [backend/app/search/](backend/app/search/): `template.py`, `index.py`, `catalog.py`, `duplicates.py` |
| The privacy check of photos | [backend/app/privacy/](backend/app/privacy/): `prompt.py`, `service.py`, `router.py`. The eval in [backend/evals/privacy/](backend/evals/privacy/). [architecture.md](docs/architecture.md#photo-privacy-check) explains it. |
| Recognition | [backend/app/recognition/](backend/app/recognition/): `prompt.py`, `output_schema.py`, `validation.py`, `service.py`. The eval in [backend/evals/recognition/](backend/evals/recognition/). |
| Security | [backend/app/dependencies.py](backend/app/dependencies.py), [backend/app/accounts/](backend/app/accounts/), `ground()` in [backend/app/assistant/agent.py](backend/app/assistant/agent.py), the two write tools in [backend/app/decluttering/tools.py](backend/app/decluttering/tools.py), the token check of the MCP server in [backend/app/mcp/server.py](backend/app/mcp/server.py), the policy in [render.yaml](render.yaml). [architecture.md](docs/architecture.md#security) explains it. |
| Error handling and validation | [backend/app/errors.py](backend/app/errors.py), [backend/app/catalog/fields.py](backend/app/catalog/fields.py), [backend/app/recognition/validation.py](backend/app/recognition/validation.py). [architecture.md](docs/architecture.md#error-scenarios) walks through the scenarios. |
| The UI | [frontend/src/features/](frontend/src/features/): `assistant/` for the chat with its sources and tool calls, `capture/` for the photo and the review, `inventory/` for the item dialog and its editing, `decluttering/` for the sessions, each on one item, and the trials, `beforeYouBuy/` for the photo, the pick and the session, `settings/` |
| The API contract | [backend/openapi.json](backend/openapi.json), and the types generated from it in [frontend/src/api/schema.gen.ts](frontend/src/api/schema.gen.ts) |
| The data model | [backend/app/models.py](backend/app/models.py) and [backend/migrations/](backend/migrations/) |
| The models and their choice | [backend/app/llm/](backend/app/llm/), [ADR-0003](docs/adr/0003-single-recognition-model.md), [ADR-0011](docs/adr/0011-gemini-flash-lite-recognition.md), [ADR-0012](docs/adr/0012-own-catalog-search-and-embeddings.md), and D4 and D6 in [backlog.md](docs/backlog.md#provisional-decisions) |
| The cloud | [render.yaml](render.yaml), [backend/Dockerfile](backend/Dockerfile), [backend/predeploy.sh](backend/predeploy.sh), [docs/deployment.md](docs/deployment.md), [ADR-0013](docs/adr/0013-render-and-supabase.md) |
| The tests | [backend/tests/](backend/tests/), one file per feature, and [frontend/tests/](frontend/tests/) |

The documents:

- [docs/demo.md](docs/demo.md), the demonstration from a fresh clone, step by step, with what each step costs.
- [docs/product-direction.md](docs/product-direction.md), the product brief of decluttering, and [docs/excess-review-proposal.md](docs/excess-review-proposal.md), its implementation proposal, with the decisions taken while building.
- [docs/architecture.md](docs/architecture.md), how the system works, with the diagrams: the components and their modules, the API, the request flows, the search and RAG pipeline, the assistant and its tools, the cloud deployment, the error scenarios, the evaluation results and the known limits.
- [docs/roadmap.md](docs/roadmap.md), the stages and every decision; [docs/adr/](docs/adr/), the accepted decisions, which override older notes.
- [docs/backlog.md](docs/backlog.md), the open work: what gates going live, the provisional decisions and the deferred work.
- [docs/style-guide.md](docs/style-guide.md), Heather and Mist, the app's style, with the renders of its screens in both themes.
- [docs/deployment.md](docs/deployment.md), the runbook of the cloud deployment; [docs/README.md](docs/README.md), how the documents fit together.
- [AGENTS.md](AGENTS.md), [backend/AGENTS.md](backend/AGENTS.md) and [frontend/AGENTS.md](frontend/AGENTS.md), the rules and the file-by-file code maps, written for coding agents and useful to a reader.

## Known limitations

[architecture.md](docs/architecture.md#known-limits-and-possible-improvements) and [backlog.md](docs/backlog.md) hold the full lists with their reasons. The ones a reviewer meets first:

**The product**

- No page lists the whole catalog. The user reaches an item through an answer's cards or by its URL, and browses by asking the assistant.
- The server keeps the conversation's last ten exchanges, so a long talk loses its first turns, and nothing says so. *Clear chat* in the menu starts a new one.
- The assistant's tools return an item's price, upkeep and how often it is used, but not its purchase date, so the assistant cannot tell an item's age or its cost per use. `list_catalog` filters by category, color and container alone, and a container is one level deep.
- Two devices that edit the same item overwrite each other; the last save wins without a warning.
- The duplicate check compares names and notes, not photos, so two identical black T-shirts look like duplicates too. It only warns.
- English only: the knowledge base, the embeddings' evaluation and the item text.
- The token is the whole account. There is no recovery, and no token rotation: the answer to a leaked token is to delete the catalog and start a new one. An AI assistant that reads the catalog over MCP holds the token in its settings, and the switch in Settings shuts it out without a new token.
- The decluttering agent writes: a note it took for your statement is in the catalog at once, with its source and deletable, with no confirmation before the write. A trial ends only by hand, nothing notifies when its last day passes, and where an item went after a trial is not recorded.
- Before you buy keeps no list of its sessions: a session is reached by its URL, and *Think it over* leaves the chat, whose conversation is as it was on the way back.

**The models and the evals**

- The embedding model was chosen without an evaluation ([D4](docs/backlog.md#provisional-embedding-model-d4)), and the chat model rests on the assistant checks, conversations judged by rules, which rank the candidates on cost and reliability, not on the quality of their answers ([D6](docs/backlog.md#provisional-chat-model-d6)). The recognition model rests on two synthetic photos.
- The privacy model is a router with a variable price, chosen to measure what a check costs, and its eval has run one round: 7 of 8 checks matched, and the eighth answer did not fit the schema, so the app would have asked to try again. Its photos are drawings, so nothing has measured a real face, a reflection or handwriting. Failing closed, it can turn away a clean photo, such as a brand that reads as a name, and miss small or partly hidden text in a crowded scene ([backlog.md](docs/backlog.md#provisional-privacy-model)).
- The search eval tunes and scores the same 30 queries, so its scores are optimistic, and its 22 questions tell neither the chunk settings nor the two search sides apart. The full-text side matched 10 of them.
- The duplicate threshold of 0.85 was calibrated for an earlier version of the embedding template ([backlog.md](docs/backlog.md#duplicate-threshold-not-calibrated-for-template-version-3)).
- An item whose embedding failed is missing from the search and the duplicate check until the backfill runs, which nothing schedules.
- The decluttering gate has not run: the decluttering checks that the brief set as its stopping rule are the author's paid runs, and none is recorded, so its prompts rest on no measured run ([backlog.md](docs/backlog.md#the-decluttering-gate)).
- Before you buy has not run against a real model: its recognition prompt, the session's rules and the chat's offer rest on the tests' scripted turns ([backlog.md](docs/backlog.md#the-prompts-of-before-you-buy-not-checked-against-a-real-model)).

**The cloud and its operations**

- One instance, no autoscaling, and a deploy may cut a long request on the old one ([Scalability](#scalability-what-is-configured-and-what-the-architecture-allows)).
- The session pooler allows about 15 connections on the smallest Supabase compute, and Supabase's Free plan pauses a project after a week without database activity, which the health check does not count, and takes no backups.
- The bucket's photos have no backup: the runbook's dump holds the tables, and neither has run against Supabase yet. A restored dump brings back every account, deleted ones included.
- `ssl=require` encrypts the database connection without verifying the server's certificate.
- The two URLs are typed by hand in Render's dashboard, and a renamed service means a new CORS origin, a rebuilt site and a new `connect-src` in the policy.

**Security and privacy**

- The app bounds the pace of an account, 20 requests that call a model a minute, but not its spending. Everyone with a catalog can spend the key's credits, and the key's credit limit is the only cap; a decluttering start is one assessment call and an opening turn, a Before you buy turn is up to five model calls, and a script that keeps to the limit sends 28,800 requests a day ([Abuse and spending limits](docs/backlog.md#abuse-and-spending-limits)).
- The sign-up password is shared: it cannot be revoked per person, and nothing limits the guesses at it.
- The data is pseudonymous, not anonymous, and the privacy terms are not written ([D3](docs/backlog.md#privacy-and-legal-terms-d3)). Until they are, the cloud holds synthetic data only.
- The privacy check runs on the app's paths only. `PUT /api/items/{id}/photo`, called with the token by a client of one's own, stores what it is sent, and the server strips no EXIF, which the browser's re-encoding does ([ADR-0026](docs/adr/0026-photo-privacy-check.md)). Every photo reaches the provider that the router picks, one with personal data included.
- The cloud traces nothing. With a LangSmith key, a trace would hold the conversation and the catalog's names, which D3 must name first.

## Next steps

None is scheduled: no stage is planned after Stage 8, and the [backlog](docs/backlog.md) holds the candidates. In the order the author would take them:

1. **The decluttering gate.** The decluttering checks over the seed's planted targets and traps, judged by the brief's stopping rule, then the prompts revised or the journey rethought; later a review on a real collection, which the privacy gate governs, and an LLM judge over the sessions ([backlog](docs/backlog.md#the-decluttering-gate)).
2. **An eval of the chat and its tool calls.** The eighteen conversations tell a broken agent from a working one. The next step is an eval that measures the answers: more conversations, follow-ups included, the tool the model should pick against the one it picked, a judge of the replies as the search eval measures retrieval, and a run per candidate chat model, so that D6 and D4 are settled by numbers. The LangSmith traces already hold every call of a run with its arguments, results and tokens, and the checks trace into a project of their own, so the eval has its data ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
3. **Editing items.** The item dialog edits every field and the photo today, through `PUT /api/items/{id}` and `PUT /api/items/{id}/photo`. What is missing is the conflict between devices, a version check on the save with `If-Match` and 409 ([backlog](docs/backlog.md#edit-conflicts-between-devices)), recognizing one item again when its name or notes came out poorly, keeping its box ([backlog](docs/backlog.md#recognize-one-item-again)), and the notes, the functions, the photo, the purchase date and the container edited through the assistant, whose `update_item` changes the other fields today and opens the card for these ([ADR-0017](docs/adr/0017-decluttering-with-write-tools.md)).
4. **Comparing items.** Nothing compares items today, in the API, the tools or the UI. A comparison would be a read-only tool, `compare_items`, over the fields the item dialog already shows, price, age, cost per use, upkeep and usage, and a side-by-side view over the chat, in the place of the item dialog. It needs the ages in the tools' results first, which the backlog names among the [assistant tools](docs/backlog.md#more-assistant-tools). The prices and the usage are there since 2026-09-30.
5. **More functionality**, from the backlog: the daily limit per account, designed and ready to build, which now has the decluttering and Before you buy routes to cover ([backlog](docs/backlog.md#a-daily-limit-per-account)); a summary of a long conversation, beyond the ten exchanges the server keeps ([backlog](docs/backlog.md#a-summary-of-a-long-conversation)); a backup of the bucket's photos, and the database's certificate verified ([backlog](docs/backlog.md#backups-of-the-clouds-photos)); a scheduled backfill; a pool size per instance and a larger Supabase compute before a second instance; an HNSW index with iterative scans when a catalog grows past a few thousand items.

**What the backend has that the app does not show.** The catalog search, `search_catalog()` in `backend/app/search/catalog.py`, and the knowledge-base search, `search_knowledge()` in `backend/app/knowledge/search.py`, have no endpoint of their own in the HTTP API: the assistant's tools and the evals call them, since the search bar left on 2026-09-27, and the MCP server's `search_items` the first. `GET /api/items` returns the whole catalog with thumbnails, and the app uses it for its queries, but no page lists it since 2026-09-28. The statistics of `summarize_catalog` reach the user only through the assistant, and the assistants over MCP. `GET /api/usage` returns totals, the count, the tokens and the cents, with only the transcriptions' and the privacy checks' parts apart, though every record holds its kind and its model, so Settings cannot break the rest of the cost down. Each of these is a small endpoint or screen away, and none is planned.
