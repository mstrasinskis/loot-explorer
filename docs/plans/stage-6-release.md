# Stage 6 — Release and demonstration

**Status:** Proposal · **Depends on:** Stages 1–5

## Goal

Deliver a reproducible end-to-end experience: photo upload, review, catalog, search and the assistant.

## Scope

- **User journey review.** Go through manual entry (if the [backlog](../backlog.md) item is done by then), recognition correction, duplicate warnings, confirmation, editing, deletion, search and the assistant.
- **Regression checks:**
  - backend `pytest`
  - frontend build and lint, and the Playwright specs the stage plans allow
  - the recognition eval (Stage 2) and the search eval (Stage 4)
- **Deployment**, if one is needed. The course does not require it ([course.md](../course.md)). A deployment includes:
  - One origin: a reverse proxy serves `frontend/dist` and routes `/api/*` to FastAPI.
  - HTTPS, and secrets from the host environment.
  - A Content Security Policy that allows only the app's own scripts, because the account token sits in `localStorage` ([ADR-0006](../adr/0006-token-accounts.md)).
    - Its `connect-src` allows only the app's own origin. This also keeps the browser from calling any other service, such as a database provider ([ADR-0007](../adr/0007-postgres-pgvector.md)).
  - **Database:** Postgres in a container on the same host, backed up with `pg_dump` together with the photo directory. A managed Postgres needs an ADR first; see the [backlog](../backlog.md).
  - Logs, and the Stage 3b limits.
  - Deployment is not allowed until access control and limits exist, and no entry in [debt.md](../debt.md) blocks the release. The privacy terms (D3) and the abuse and spending limits are such entries.
- **Documentation:**
  - setup, including Docker for the database, and environment variables
  - an architecture overview
  - API contracts (the committed OpenAPI)
  - a demo script
  - known limitations and deferred features
  - quality results from the evals
- **Review material:** copy `frontend/` and/or `backend/` from a fresh clone, so no local `.env` travels along, together with their docs and synthetic fixtures.

## Acceptance criteria

- A new checkout can be installed and run from the documentation alone.
- The main journey works end to end, with clear failure handling.
- The demos are reproducible without personal inventory data or committed credentials.
- Known limitations, quality results and deferred features are documented.
- No entry in [debt.md](../debt.md) blocks the release.
