# AGENTS.md — Loot Explorer

Instructions for coding agents working in this repository. Agent instructions live in `AGENTS.md` files, as many as the code needs ([ADR-0010](docs/adr/0010-agents-md-files.md)). This root file holds the rules for the whole repository. Each `AGENTS.md` has a `CLAUDE.md` shim that only imports it, and a local `.gemini/settings.json`, which git ignores, points Gemini CLI to these files. Edit the `AGENTS.md` files, never the shims.

## Project

Loot Explorer is a personal inventory. The user photographs their belongings, AI recognizes them, the user reviews and saves them, and the app tracks ownership cost and usage. It is a non-commercial project, built primarily for its author.

- **Today:**
  - The app is a React SPA in `frontend/`. The FastAPI app in `backend/` serves a health check, token accounts, an item API with photos, `POST /api/recognize`, the duplicate check `POST /api/items/duplicates`, the assistant chat `POST /api/assistant/messages`, and the usage statistics.
  - The app starts with an account: it creates one, or takes the token of an existing one. A server with a sign-up password creates one only with it, and the start screen asks for it. The token and the settings live in `localStorage`. Settings signs out or deletes the account with everything it owns.
  - The catalog lives on the server, with the items in Postgres and the photos behind a store: files on the author's machine, a Supabase Storage bucket in the cloud. The app reads and writes it through the API, and the browser keeps no catalog data.
  - Recognition, the embeddings and the assistant's model calls go through the backend, which holds the OpenRouter key. The browser never contacts OpenRouter.
  - The assistant is a LangChain agent with four read-only tools: it searches and lists the catalog, searches the knowledge base and sums the catalog up. The chat is the app's home page. It shows each answer's tool calls and sources, and a cited item opens over the chat, with arrows through the answer's items. No page lists the whole catalog.
  - The catalog search and the knowledge base, a library of advice in `backend/knowledge/` that a command ingests, have no endpoint of their own. The assistant's tools call both.
  - From Stage 7 the app can run in the cloud: `render.yaml` describes the frontend's Render Static Site and the backend's Render Web Service, and Supabase holds the database and the photos. [docs/deployment.md](docs/deployment.md) is the runbook. Going live is the author's step, after the gates in [docs/debt.md](docs/debt.md).
- **Next:** no stage is planned. [docs/backlog.md](docs/backlog.md) and [docs/debt.md](docs/debt.md) hold the open work, the daily limit per account and the gates of going live among it. [Stage 6](docs/plans/stage-6-release.md), the release and the demonstration, [Stage 3b](docs/plans/stage-3-catalog-storage.md), account deletion, and [Stage 7](docs/plans/stage-7-cloud-deployment.md), the preparation of the cloud deployment, were done on 2026-09-28: the root [README.md](README.md) is the reviewer's entry point, [docs/demo.md](docs/demo.md) the demo script, and [docs/deployment.md](docs/deployment.md) the runbook.

| Document | Purpose |
|----------|---------|
| [docs/roadmap.md](docs/roadmap.md) | Stages, status, open decisions |
| [docs/architecture.md](docs/architecture.md) | How the system works: components, request flows, search and RAG, the assistant and its tools, error scenarios, known limits |
| [docs/plans/](docs/plans/) | One plan per stage. Work on a stage follows its plan. |
| [docs/adr/](docs/adr/) | Accepted decisions. They override `docs/prd.md` and older notes. |
| [docs/backlog.md](docs/backlog.md) | Unscheduled work, such as edit conflicts between devices |
| [docs/debt.md](docs/debt.md) | Provisional decisions, and what blocks going live |
| [docs/demo.md](docs/demo.md) | The demo script: the setup from a fresh clone, then the demonstration, step by step |
| [docs/deployment.md](docs/deployment.md) | The runbook of the cloud deployment: Supabase, Render, the checks, operations, backups and going live |

## Layout

- `frontend/`: the React app. [frontend/AGENTS.md](frontend/AGENTS.md) has its commands, code map and rules.
- `backend/`: the FastAPI app. [backend/AGENTS.md](backend/AGENTS.md) has its commands, code map and rules.
- `docs/`: the roadmap, the architecture overview, the deployment runbook, stage plans, ADRs, backlog and debt register.
- `demo-stuff/`: AI-generated photos for trying recognition in a demonstration, each a scene of many belongings, next to the prompt that generated it. They have no ground truth, so the recognition eval does not use them.
- `render.yaml`: the Render Blueprint of the cloud deployment, the backend's Docker web service and the frontend's static site ([Stage 7](docs/plans/stage-7-cloud-deployment.md)). `backend/Dockerfile` is the backend's image.
- `.agents/`, `.claude/` and `.gemini/`: the agent tools' skills and settings, such as the shadcn skill. `.gitignore` ignores all three, so they stay on each machine, and the repository tracks none of them.
- `skills-lock.json`: the lock file that lists the agent skills installed in `.agents/skills/`.

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)). Paths in a nested `AGENTS.md` are relative to its directory.

## Architecture

- Every AI provider call goes through the backend. The frontend never contacts OpenRouter and never sees a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md)).
- From Stage 3a, an account is an anonymous token sent as `Authorization: Bearer`. Every endpoint requires it except account creation and the health check ([ADR-0006](docs/adr/0006-token-accounts.md)).
  - With `SIGNUP_PASSWORD` set, account creation needs that password in its body. The Blueprint has Render generate one, so the cloud's sign-up is closed ([ADR-0014](docs/adr/0014-signup-password.md)).
- From Stage 3a, the catalog lives in Postgres with pgvector ([ADR-0007](docs/adr/0007-postgres-pgvector.md)).
  - Only the backend connects to the database. The frontend calls only our API, never a database or a provider's SDK or API, such as `@supabase/supabase-js`.
- From Stage 7, the photos go through `PhotoStore`: files in `PHOTO_DIR` on the author's machine and in the tests, a private Supabase Storage bucket in the cloud, as `PHOTO_STORE` chooses. In the cloud, the database is Supabase's Postgres, reached through its session pooler as plain Postgres ([ADR-0013](docs/adr/0013-render-and-supabase.md)).
- There is one recognition model, set by `RECOGNITION_MODEL`. Neither the API nor the UI offers model selection ([ADR-0003](docs/adr/0003-single-recognition-model.md)).
- The API contract is `backend/openapi.json`. Frontend API types are generated from it.
- From 2026-09-30, LangSmith traces the assistant's runs when `LANGSMITH_API_KEY` is set, through `backend/app/llm/tracing.py`. It is the only tracing, nothing enables it in the cloud, and the key follows the rules of the OpenRouter key ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- Adding any new external service requires an ADR.

## Secrets

- The OpenRouter key lives only in `backend/.env`, which is local and gitignored. **Never commit, print, `cat` or log it.** Never copy it into docs, code, tests, fixtures, commit messages or agent memory.
- Account tokens (`loot_…`, from Stage 3a) are credentials too. Never put one in a URL, a log line, an error message, a fixture or an export. Tests create their tokens at runtime.
- The database password (`POSTGRES_PASSWORD`, from Stage 3a) follows the same rules as the OpenRouter key. `DATABASE_URL` never holds a password.
- The Supabase secret key (`SUPABASE_SECRET_KEY`, from Stage 7) follows the same rules as the OpenRouter key. It reaches the photo bucket past its policies.
- The sign-up password (`SIGNUP_PASSWORD`, from 2026-09-29) follows the same rules as the OpenRouter key. It travels only in the body of `POST /api/accounts`. The scan below cannot find it, because it has no format of its own.
- The LangSmith key (`LANGSMITH_API_KEY`, from 2026-09-30) follows the same rules as the OpenRouter key. With it, the assistant's runs go to LangSmith ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- Commit only `.env.example` files, with empty values. `VITE_*` variables are bundled into the public frontend, so they must never hold secrets.
- Before every commit, stage the changes and run this scan. It must print nothing.

  ```bash
  git grep --cached -nE 'sk-or-v1-[0-9a-f]{16,}|loot_[0-9a-f]{32}|sb_secret_[A-Za-z0-9_-]{20,}|lsv2_(pt|sk)_[A-Za-z0-9_-]{20,}|postgres(ql)?(\+[a-z0-9]+)?://[^/:@[:space:]]+:[^@[:space:]]+@'
  ```

  - It finds OpenRouter keys, account tokens, Supabase secret keys, LangSmith keys, and database URLs that contain a password. `--cached` searches what the commit will contain.
  - Docs therefore write a token as `loot_…`, and never show a database URL with a password, not even with a placeholder.

## Working rules

- Keep changes scoped to the task, with no drive-by refactors. Prefer pragmatic code over abstraction.
- Report failures that existed before your change instead of hiding them or claiming them as yours.
- Write comments only when the *why* is not obvious.
- Write code, comments and docs in English.
- When a change makes a statement in an `AGENTS.md` file wrong, update that file in the same change. When a change alters the plan, update `docs/` in the same change.

## Git

- A commit message is a summary line plus a description of the work done, and nothing else.
- Keep one coherent change per commit. Moves and renames go in commits separate from behavior changes.
- Never push automatically.
