# Stage 6 — Release and demonstration

**Status:** Proposal · **Depends on:** Stages 1–5

## Goal

Deliver a reproducible end-to-end experience: photo upload, review, catalog and the assistant, with the documentation that a reviewer needs to install, run and judge it.

*(Narrowed on 2026-09-27: the deployment left the plan, with its reverse proxy, HTTPS, Content Security Policy and managed database. The course does not require one ([course.md](../course.md)), [debt.md](../debt.md) allows none before D3, and the limits it would need left Stage 3b the same day. The stage keeps the user journey review, the regression checks, the documentation and the review material. In the journey, the search became the assistant, because the search bar left the app that day.)*

## Scope

- **User journey review.** Go through recognition correction, duplicate warnings, confirmation, editing, deletion, account deletion, and the assistant's item, listing, statistics and care questions.
- **Regression checks:**
  - backend `pytest`
  - frontend build and lint, and the Playwright specs the stage plans allow
  - the recognition eval (Stage 2), the search eval (Stage 4) and the real-model checks (Stage 5)
- **Documentation:**
  - setup, including Docker for the database, and environment variables
  - an architecture overview
  - API contracts (the committed OpenAPI)
  - a demo script
  - known limitations and deferred features
  - quality results from the evals
- **Review material:** copy `frontend/` and/or `backend/` from a fresh clone, so no local `.env` travels along, together with their docs and synthetic fixtures.
- **No deployment.** The app runs on the author's machine, with the backend bound to `127.0.0.1`. A deployment, if one is ever wanted, is a plan of its own. It needs at least: one origin, with a reverse proxy that serves `frontend/dist` and routes `/api/*` to FastAPI; HTTPS, and secrets from the host environment; a Content Security Policy whose `connect-src` allows only the app's origin, because the token sits in `localStorage` ([ADR-0006](../adr/0006-token-accounts.md), [ADR-0007](../adr/0007-postgres-pgvector.md)); the limits of a public service; and no entry in [debt.md](../debt.md) that blocks it. The privacy terms (D3) and the abuse and spending limits are such entries.

## Acceptance criteria

- A new checkout can be installed and run from the documentation alone.
- The main journey works end to end, with clear failure handling.
- The demos are reproducible without personal inventory data or committed credentials.
- Known limitations, quality results and deferred features are documented.
