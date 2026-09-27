# Stage 6 — Release and demonstration

**Status:** Planned · **Depends on:** Stages 1–5 · **Course:** [course.md](../course.md)

## Goal

Deliver a reproducible end-to-end experience: photo upload, review, catalog and the assistant, with the documentation that a reviewer needs to install, run and judge it.

*(Narrowed on 2026-09-27: the deployment left the plan, with its reverse proxy, HTTPS, Content Security Policy and managed database. The course does not require one ([course.md](../course.md)), [debt.md](../debt.md) allows none before D3, and the limits it would need left Stage 3b the same day. The stage keeps the user journey review, the regression checks, the documentation and the review material. In the journey, the search became the assistant, because the search bar left the app that day.)*

*(Detailed on 2026-09-28, for the sprint's deliverable of 2026-10-01. The deliverable is the repository: a reviewer clones it and follows the documentation. Nothing is packaged, and nothing is deployed.)*

## Scope

- **Regression checks** on the tree that the reviewer gets: the backend and frontend suites, then the three paid checks with the configured models, the recognition eval, the search eval and the assistant checks. Their results are committed and compared with the earlier runs.
- **User journey review:** a browser run through the whole stack, on a throwaway stack as in the Stage 5 local check, along the path a reviewer takes: a new catalog, a recognition with its corrections, the duplicate warning, the confirmation, an item's edit and deletion, the assistant's four kinds of questions and the usage in Settings, with failures on the way. What it finds is fixed when small, and recorded otherwise.
- **Documentation:** the demo script, `docs/demo.md`, a reviewer's path from a fresh clone to the demo; the root `README.md` as the entry point; the docs index; the architecture overview completed with the regression results; and [course.md](../course.md) mapping the review to the documents.
- **Review material:** a fresh clone is the review copy. The check that it installs and runs from the documentation alone is the stage's last test.
- **No deployment.** The app runs on the author's machine, with the backend bound to `127.0.0.1`. A deployment, if one is ever wanted, is a plan of its own. It needs at least: one origin, with a reverse proxy that serves `frontend/dist` and routes `/api/*` to FastAPI; HTTPS, and secrets from the host environment; a Content Security Policy whose `connect-src` allows only the app's origin, because the token sits in `localStorage` ([ADR-0006](../adr/0006-token-accounts.md), [ADR-0007](../adr/0007-postgres-pgvector.md)); the limits of a public service; and no entry in [debt.md](../debt.md) that blocks it. The privacy terms (D3) and the abuse and spending limits are such entries.

## 6.1 Regression checks

- **Suites:** in `backend/`, `uv run ruff check`, `uv run ruff format --check` and `uv run pytest`. In `frontend/`, `npm run build`, `npm run lint` and `npm run test:e2e`.
- **Recognition eval:** `uv run python -m evals.recognition.run --models google/gemini-3.5-flash-lite --runs 3 --max-cost-usd 0.50`, then the description judge on its folder. The configured model alone: the Stage 2 choice stands, and this run shows whether today's prompt still scores as on 2026-09-24, a box score of 0.95, an F1 of 100% and a category accuracy of 99%.
- **Search eval:** `uv run python -m evals.search.run --max-cost-usd 0.05`, on the committed captures. The reference is the Stage 4 run of 2026-09-25. Its configuration hash says whether the two are comparable.
- **Assistant checks:** `uv run python -m evals.assistant.run --max-cost-usd 0.10 --model openai/gpt-5.6-luna`. The reference is the run of 2026-09-27, 5 of 5.
- Each run's results folder is committed as it is. A regression is a finding: fixed when it is small and clear, and recorded in Known limits or the [backlog](../backlog.md) otherwise.

## 6.2 User journey review

- **Stack:** as in the Stage 5 local check: a copy of `backend/compose.yaml` with a project name, a port and a password of its own; the backend on a port of its own, with `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_DIR` and `CORS_ALLOWED_ORIGINS` set for it; the frontend with `VITE_API_BASE_URL`; the app on an origin of its own. All of it is removed afterwards.
- **Journey:**
  1. The seed, `uv run python -m app.seed`, and its token into the start screen through "I have a token", so that the duplicate check and the assistant have a catalog. The token is held in memory and never written down.
  2. Capture: `backend/evals/recognition/images/demo-clothing-01.jpg`, the recognition, and in the review: an item renamed, a category changed, the duplicate warnings against the seed, one item discarded, the rest confirmed.
  3. Catalog: the new items in the list, one opened, one field edited, one item deleted.
  4. Assistant: an item question, a listing question, a statistics question and a care question, each with its sources, and a follow-up.
  5. Settings: the usage totals include the recognition and the chat.
  6. Failures on the way: a token that no account has, on the start screen; a file that is not an image; the backend stopped during a chat request, with the retry once it is back.
- Account deletion is not in the journey: it belongs to Stage 3b, in the next sprint.
- **Record:** the Outcome lists what worked, what failed, and each fix or entry.

## 6.3 Documentation

- **`docs/demo.md`,** the demo script: what a reviewer does, in order, with the expected outcome of each step. First the setup, from the clone to a running app with the seed catalog and the knowledge base. Then the demo: the recognition of a demo photo, the review, the catalog, the assistant's questions and Settings. It names the demo photos and the questions to ask, says what each answer cites, and says what costs credits and about how much.
- **Root `README.md`:** the entry point for a reviewer: what Saccus is, the layout, running, then the demonstration, the documentation, and where the quality results and the known limits are.
- **`docs/README.md`:** the demo script in the index.
- **`docs/architecture.md`:** the regression results in its Evaluation section, and the introduction's note that Stage 6 completes the document resolved.
- **API contract:** `backend/openapi.json` is the contract, and `backend/README.md` already says how it is regenerated and checked.
- **Known limitations and deferred features:** the architecture's Known limits, [debt.md](../debt.md) and the [backlog](../backlog.md) already hold them. The demo script and the README point at them, and nothing is copied.
- **[course.md](../course.md):** the Assessment section maps each review item to the document that answers it.

## 6.4 Review material

- A fresh clone is the review copy. The check: `git clone` into a new directory, then the documentation alone. From the clone, `backend/` installs and its suite passes without a `.env`; with a `.env`, the seed, the ingestion and the server run; `frontend/` builds, and its specs pass.
- No archive is committed. The clone holds no `.env`, because `.gitignore` excludes it, and the secret scan runs before every commit.

## Paid calls

Only these steps call real models. On 2026-09-27 the author allowed up to $1.50 for the unattended work of this stage. The estimates come from the earlier runs.

| Call | Step | Estimate |
|------|------|----------|
| The recognition eval: one model, 2 photos, 3 runs each | 2 | about $0.16 |
| The description judge | 2 | about $0.02 |
| The search eval | 2 | about $0.01 |
| The assistant checks: one model | 2 | about $0.01 |
| The journey: the seed's embeddings, one recognition, the duplicate check, a few chat requests | 3 | about $0.05 |
| **Total** | | **about $0.25** |

## Commit sequence

Each step is pushed when it is done.

1. Detail this plan.
2. The regression checks, their results committed, and their fixes, if any.
3. The user journey review on a throwaway stack, with its fixes.
4. The documentation: the demo script, the README, the docs index, the architecture overview and course.md.
5. The fresh-clone check, and what it corrects in the documentation.
6. Mark the stage done: the Outcome, the roadmap and the `AGENTS.md` files.

## Changes from the proposal

- **Account deletion left the journey.** It is Stage 3b's, in the next sprint.
- **The review copy is a fresh clone,** not a copy of `frontend/` or `backend/`. The reviewer runs both, and the clone holds no `.env` by construction.
- **The evals run with the configured models only,** as regression checks. Comparing models was the work of Stages 2 and 5.

## Known limits

- The demo needs an OpenRouter key and credits, and the recognition of a photo takes about half a minute.
- The demo photos are the two synthetic photos of Stage 2, and the seed catalog is synthetic too.
- A regression check compares against results whose configuration may have changed since. A changed hash means a new baseline, not a regression.

## Acceptance criteria

- A new checkout can be installed and run from the documentation alone.
- The main journey works end to end, with clear failure handling.
- The demos are reproducible without personal inventory data or committed credentials.
- Known limitations, quality results and deferred features are documented.
- The regression checks pass on the tree of the stage's last commit, and their results are committed.
