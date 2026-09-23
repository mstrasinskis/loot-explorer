# Roadmap

Saccus is a personal inventory. It recognizes belongings in photos, lets the user review and save them, and will later add natural-language search and AI-assisted recommendations. The app started as a browser-only SPA. This roadmap moves AI calls, and later the catalog, to a Python FastAPI backend in the same repository.

Saccus is also the author's course project. [course.md](course.md) lists the course requirements and where the plan covers them.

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
- **Each new external service needs an ADR.** This covers embeddings and weather, for example.
- **Small, reviewable commits.** The directory move is a pure rename commit. Behavior changes land separately.

## Stages

| # | Stage | Status | Depends on | Plan |
|---|-------|--------|------------|------|
| 1 | Recognition on FastAPI | Planned | — | [stage-1-backend-recognition.md](plans/stage-1-backend-recognition.md) |
| 2 | Recognition evaluation and model choice | Planned | 1 | [stage-2-recognition-eval.md](plans/stage-2-recognition-eval.md) |
| 3a | Accounts and catalog storage: token accounts, Postgres, item model, CRUD API, seed data | Proposal | 1, D1, D2 | [stage-3-catalog-storage.md](plans/stage-3-catalog-storage.md) |
| 3b | Catalog storage: backup, account management, limits | Proposal | 3a, D3 | [stage-3-catalog-storage.md](plans/stage-3-catalog-storage.md) |
| 4 | Hybrid search, knowledge base and duplicate check (LangChain) | Proposal | 3a, D4 | [stage-4-search.md](plans/stage-4-search.md) |
| 5 | Assistant chat with tools (LangChain agent) | Proposal | 4, D5 | [stage-5-assistant.md](plans/stage-5-assistant.md) |
| 6 | Release and demonstration | Proposal | 1–5 | [stage-6-release.md](plans/stage-6-release.md) |

After Stage 1, Stages 2 and 3a can run in parallel. Stage 4 needs only 3a, because search is developed against seed data.

## Open decisions

| ID | Question | Decide before | Recommendation |
|----|----------|---------------|----------------|
| D0 | When is the course deliverable due, and which stages must it include? | End of Stage 1 | The chat needs Stages 1, 3a, 4 and 5 ([course.md](course.md)). Stage 2, Stage 3b and the duplicate check can move to the next sprint. |
| D1 | After Stage 3, is the server or IndexedDB the source of truth for the catalog? | Start of 3a | The server. No catalogs exist yet, so nothing is migrated, and IndexedDB goes away. No offline writes, because a sync engine is out of scope. |
| D2 | Are confirmed item photos stored on the server or kept only in the browser? | Start of 3a | Store confirmed crops and thumbnails on the server, since search results and the assistant need them. Do not keep original photos by default. |
| D3 | What are the privacy and legal terms for server-side storage? The PRD kept all data client-side "to avoid legal issues". | Before any non-local deployment (3b) | Write an ADR covering what is stored, retention, deletion, the operator and backups. Token accounts hold no names or emails, but the data is pseudonymous rather than anonymous. Public demos use synthetic data only. |
| D4 | Which embedding provider and model? | Start of Stage 4 | Use OpenRouter embeddings if they meet the quality needs, so there is a single provider. Otherwise, record the second provider or local model in an ADR. The model's dimension fixes the pgvector column, and an HNSW index supports at most 2,000 dimensions ([ADR-0007](adr/0007-postgres-pgvector.md)). The catalog and the knowledge base are English only for now. Multi-language support is in the [backlog](backlog.md). |
| D5 | Which weather data provider? | Start of Stage 5 | Open-Meteo: it needs no API key and is free for non-commercial use. Record it in an ADR. |

## Decided

- [ADR-0001](adr/0001-monorepo-layout.md): monorepo with `frontend/` and `backend/`
- [ADR-0002](adr/0002-recognition-on-backend.md): recognition runs on the backend with a server-owned OpenRouter key
- [ADR-0003](adr/0003-single-recognition-model.md): a single recognition model, chosen by evaluation
- [ADR-0004](adr/0004-agents-md.md): `AGENTS.md` is the single source of agent instructions (superseded by ADR-0010)
- [ADR-0005](adr/0005-langchain-without-langgraph.md): LangChain for search and the assistant, with LangGraph only inside LangChain
- [ADR-0006](adr/0006-token-accounts.md): accounts are anonymous tokens with no personal data
- [ADR-0007](adr/0007-postgres-pgvector.md): Postgres with pgvector for the catalog and search, reachable only from the backend
- [ADR-0010](adr/0010-agents-md-files.md): agent instructions live in `AGENTS.md` files, as many as the code needs
