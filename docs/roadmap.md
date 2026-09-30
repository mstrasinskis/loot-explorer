# Roadmap

Loot Explorer is a personal inventory. It recognizes belongings in photos, lets the user review and save them, and will later add natural-language search and AI-assisted recommendations. The app started as a browser-only SPA. This roadmap moves AI calls, and later the catalog, to a Python FastAPI backend in the same repository.

Loot Explorer is also the author's course project. [course.md](course.md) lists the course requirements and where the plan covers them.

This file replaces the earlier draft `IMPLEMENTATION_PLAN.md`, which was split into this roadmap, the [stage plans](plans/), the [ADRs](adr/) and the [backlog](backlog.md) on 2026-09-23. Stage numbers changed in the split. Recognition evaluation is now Stage 2, so the draft's Stages 2–5 are now Stages 3–6. The draft's LangGraph workflow became a LangChain agent ([ADR-0005](adr/0005-langchain-without-langgraph.md)).

## Principles

- **One repository, two applications.** `frontend/` and `backend/` can each be installed, run and tested from a copy of their own directory. Review works by copying a directory. There is no export tooling and no separate submission architecture ([ADR-0001](adr/0001-monorepo-layout.md)). From Stage 3a, the backend also needs Docker for its database ([ADR-0007](adr/0007-postgres-pgvector.md)).
- **The backend owns every AI call.** OpenRouter is the only AI provider. Its key stays on the server and never reaches the browser or the repository ([ADR-0002](adr/0002-recognition-on-backend.md)).
- **Only the backend touches the database.** The catalog lives in Postgres with pgvector. The browser talks only to our API, never to the database or to a provider's APIs, such as Supabase's ([ADR-0007](adr/0007-postgres-pgvector.md)).
- **Accounts without personal data.** An account is a random token, like a Mullvad account number. The token never appears in a URL or a log ([ADR-0006](adr/0006-token-accounts.md)).
- **One recognition model in production.** The backend configures it. Candidate models are compared only in the evaluation harness ([ADR-0003](adr/0003-single-recognition-model.md)).
- **LangChain for search and the assistant.** Application code never imports LangGraph. LangChain's agents run on LangGraph internally, and that is acceptable. Recognition stays a direct OpenRouter call ([ADR-0005](adr/0005-langchain-without-langgraph.md)).
- **The backend's OpenAPI schema is the API contract.** The frontend generates types from it and commits them.
- **Parity before improvement.** Behavior that is being moved is ported first and changed afterwards, each in its own commit.
- **Synthetic data only.** No personal inventory data or credentials go into the repository.
- **Each new external service needs an ADR.** This covers any AI provider other than OpenRouter, and any data provider, such as a weather service.
- **Small, reviewable commits.** The directory move is a pure rename commit. Behavior changes land separately.

## Stages

| # | Stage | Status | Depends on | Plan |
|---|-------|--------|------------|------|
| 1 | Recognition on FastAPI | Done | — | [stage-1-backend-recognition.md](plans/stage-1-backend-recognition.md) |
| 2 | Recognition evaluation and model choice | Done | 1 | [stage-2-recognition-eval.md](plans/stage-2-recognition-eval.md) |
| 3a | Accounts and catalog storage: token accounts, Postgres, item model, CRUD API, seed data | Done | 1 | [stage-3-catalog-storage.md](plans/stage-3-catalog-storage.md) |
| 3b | Catalog storage: account deletion | Done | 3a | [stage-3-catalog-storage.md](plans/stage-3-catalog-storage.md) |
| 4 | Hybrid search, knowledge base and duplicate check (LangChain) | Done | 3a | [stage-4-search.md](plans/stage-4-search.md) |
| 5 | Assistant chat with tools (LangChain agent) | Done | 4 | [stage-5-assistant.md](plans/stage-5-assistant.md) |
| 6 | Release and demonstration | Done | 1–5 | [stage-6-release.md](plans/stage-6-release.md) |
| 7 | Cloud deployment: Render and Supabase, prepared for the author to go live | Done | 1–6 | [stage-7-cloud-deployment.md](plans/stage-7-cloud-deployment.md) |

After Stage 1, Stages 2 and 3a can run in parallel. Stage 4 needs only 3a, because search is developed against seed data.

**Current sprint:** it ends on 2026-10-01. The course deliverable needs Stages 1, 3a, 4 and 5 ([course.md](course.md)). Stage 2 was not needed for it. It ran in parallel with 3a and was done on 2026-09-24. Stage 6, the release and the demonstration, was done on 2026-09-28. Stage 3b, account deletion, was done the same day, without the daily limit, which waits in the [backlog](backlog.md#a-daily-limit-per-account). So was Stage 7, which prepared the deployment on Render and Supabase: going live is the author's step, after the gates in [debt.md](debt.md), and [deployment.md](deployment.md) is the runbook.

## Open decisions

| ID | Question | Decide before | Recommendation |
|----|----------|---------------|----------------|
| D3 | What are the privacy and legal terms for server-side storage? The PRD kept all data client-side "to avoid legal issues". | Going live on Render and Supabase, which Stage 7 prepared. | Deferred. [debt.md](debt.md) lists what the ADR must cover. Since Stage 3b, deletion is answered for the live data, not for backups. |

## Resolved decisions

| ID | Question | Outcome | Record |
|----|----------|---------|--------|
| D0 | When is the course deliverable due, and which stages must it include? | Due 2026-10-01, with Stages 1, 3a, 4 and 5. The Stage 4 duplicate check stays in this sprint. | [course.md](course.md) |
| D1 | After Stage 3, is the server or IndexedDB the source of truth for the catalog? | The server. IndexedDB goes away, and there are no offline writes. | [ADR-0008](adr/0008-server-catalog.md) |
| D2 | Are confirmed item photos stored on the server or kept only in the browser? | On the server: the confirmed crops and their thumbnails. Original photos are not kept. | [ADR-0008](adr/0008-server-catalog.md) |
| D4 | Which embedding provider and model? | `voyageai/voyage-4-lite` through OpenRouter, provisionally and without an evaluation | [Stage 4](plans/stage-4-search.md), [debt.md](debt.md) |
| D5 | Which weather data provider? | Open-Meteo, decided on 2026-09-24. Retired on 2026-09-27: the weather tool left the Stage 5 plan before any use. | [ADR-0009](adr/0009-open-meteo-weather.md) |
| D6 | Which chat model does the assistant use? | `openai/gpt-5.6-luna` through OpenRouter, chosen provisionally on 2026-09-25 and confirmed on 2026-09-27 by the Stage 5 checks against `google/gemini-3.7-flash` and `google/gemini-3.8-flash`: it passed all five cases at a tenth of the Gemini models' cost. | [Stage 5](plans/stage-5-assistant.md), [debt.md](debt.md) |

## ADRs

- [ADR-0001](adr/0001-monorepo-layout.md): monorepo with `frontend/` and `backend/`
- [ADR-0002](adr/0002-recognition-on-backend.md): recognition runs on the backend with a server-owned OpenRouter key
- [ADR-0003](adr/0003-single-recognition-model.md): a single recognition model, chosen by evaluation
- [ADR-0004](adr/0004-agents-md.md): `AGENTS.md` is the single source of agent instructions (superseded by ADR-0010)
- [ADR-0005](adr/0005-langchain-without-langgraph.md): LangChain for search and the assistant, with LangGraph only inside LangChain
- [ADR-0006](adr/0006-token-accounts.md): accounts are anonymous tokens with no personal data
- [ADR-0007](adr/0007-postgres-pgvector.md): Postgres with pgvector for the catalog and search, reachable only from the backend
- [ADR-0008](adr/0008-server-catalog.md): the server holds the catalog and its photos
- [ADR-0009](adr/0009-open-meteo-weather.md): Open-Meteo for weather (retired on 2026-09-27, before any use)
- [ADR-0010](adr/0010-agents-md-files.md): agent instructions live in `AGENTS.md` files, as many as the code needs
- [ADR-0011](adr/0011-gemini-flash-lite-recognition.md): `google/gemini-3.5-flash-lite` stays the recognition model, chosen by the Stage 2 eval
- [ADR-0012](adr/0012-own-catalog-search-and-embeddings.md): the catalog search query and the embeddings client are our own code
- [ADR-0013](adr/0013-render-and-supabase.md): Render runs the app and Supabase holds the data in the cloud, behind a photo store interface; local development keeps its Docker database
- [ADR-0014](adr/0014-signup-password.md): a shared sign-up password, `SIGNUP_PASSWORD`, closes the sign-up; Render generates it for the cloud
- [ADR-0015](adr/0015-langsmith-tracing.md): LangSmith traces the assistant's runs when `LANGSMITH_API_KEY` is set, on the author's machine; the cloud traces nothing until the privacy decision (D3)
