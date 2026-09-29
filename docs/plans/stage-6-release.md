# Stage 6 — Release and demonstration

**Status:** Done · **Depends on:** Stages 1–5 · **Course:** [course.md](../course.md)

## Goal

Deliver a reproducible end-to-end experience: photo upload, review, catalog and the assistant, with the documentation that a reviewer needs to install, run and judge it.

*(Narrowed on 2026-09-27: the deployment left the plan, with its reverse proxy, HTTPS, Content Security Policy and managed database. The course does not require one ([course.md](../course.md)), [debt.md](../debt.md) allows none before D3, and the limits it would need left Stage 3b the same day. The stage keeps the user journey review, the regression checks, the documentation and the review material. In the journey, the search became the assistant, because the search bar left the app that day.)*

*(Detailed on 2026-09-27, for the sprint's deliverable of 2026-10-01. The deliverable is the repository: a reviewer clones it and follows the documentation. Nothing is packaged, and nothing is deployed.)*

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

**Results, 2026-09-27:** the suites passed: Ruff, 630 tests, the build, the lint and the 18 Playwright specs. No check regressed, so nothing was fixed.

| Check | Result | Reference | Cost |
|-------|--------|-----------|-----:|
| Recognition eval, `2026-09-27-298afb3037ed` | Box score 0.94, F1 100%, category accuracy 98%, description score 0.59; 23.0 s median | 2026-09-24: 0.95, 100%, 99%, 0.57; 32.1 s | $0.1354, and $0.0054 for the judge |
| Search eval, `2026-09-27-0ae5830ec49b` | Catalog recall@5 95% and MRR@10 0.83; knowledge base recall@5 100% and MRR@5 1.00; duplicates at 0.85: recall 93%, precision 96% | 2026-09-25: the same catalog and knowledge-base numbers; duplicates 93% and 90% | $0.0013 |
| Assistant checks, `2026-09-27-61252f367f95-2` | 5 of 5 | 2026-09-27: 5 of 5 | $0.0036 |

- **The recognition run is a new baseline,** not a comparison: the prompt hash differs from the 2026-09-24 run's, because the item orientation left, the long description merged into the description, and the wording was fixed. The scores are within a point of the old ones, and the calls got faster, 23.0 s median against 32.1 s, at $0.0226 a call against $0.0257.
- **The search run's hash differs too,** because the catalog is searched by vector alone since 2026-09-27. Its vector numbers equal the 2026-09-25 run's to the digit. The duplicate check's candidates moved a little, because the description merge changed the embedding text: at the threshold the recall is the same 93%, and the precision rose from 90% to 96%. The summary's Failures section now lists the vector search's 29 queries with a missed or an irrelevant item, where the old one listed the hybrid search's 13: the vector search returns ten items with no name filter, so most listing queries carry irrelevant ones. The scores above are what counts.
- **The assistant checks ran on the same hash** as the run of the morning, and passed the same five cases, at $0.0036 against $0.0026.

## 6.2 User journey review

- **Stack:** as in the Stage 5 local check: a copy of `backend/compose.yaml` with a project name, a port and a password of its own; the backend on a port of its own, with `DATABASE_URL`, `POSTGRES_PASSWORD`, `PHOTO_DIR` and `CORS_ALLOWED_ORIGINS` set for it; the frontend with `VITE_API_BASE_URL`; the app on an origin of its own. All of it is removed afterwards.
- **Journey:**
  1. The seed, `uv run python -m app.seed`, and its token into the start screen through "I have a token", so that the duplicate check and the assistant have a catalog. The token is held in memory and never written down.
  2. Capture: `backend/evals/recognition/images/demo-clothing-01.jpg`, the recognition, and in the review: an item renamed, a category changed, the duplicate warnings against the seed, one item discarded, the rest confirmed.
  3. Catalog: the new items in the list, one opened, one field edited, one item deleted.
  4. Assistant: an item question, a listing question, a statistics question and a care question, each with its sources, and a follow-up.
  5. Settings: the usage totals include the recognition and the chat.
  6. Failures on the way: a token that no account has, on the start screen; a file that is not an image; the backend stopped during a chat request, with the retry once it is back.
- Account deletion is not in the journey: it belongs to Stage 3b, in the next sprint. *(Stage 3b was done on 2026-09-28, the same day, with a spec and tests of its own.)*
- **Record:** the Outcome lists what worked, what failed, and each fix or entry.

**Results, 2026-09-27:** the journey ran in the built-in browser at a phone's viewport, on a throwaway stack, for $0.03. Every step worked, and nothing was fixed.

- **Start screen:** the check origin still held the token of the Stage 5 check's account, which the new database did not know. The first request got 401, and the start screen opened with the notice, the token filled in. Opening the catalog with it said that the server does not know the token. "Create a new catalog" showed the new token once, behind the checkbox that unlocks Continue, and opened the empty catalog. The seed then went into that account by a script, so that no token was printed.
- **Capture:** `demo-clothing-01.jpg` gave 37 items in 29 s, for 13,173 tokens and 2.6 ¢. The duplicate check marked 14 of them with the seed items they may be, in 1.2 s. A name that the catalog already had came with a number, "beige trench coat 2". One item was renamed, one's category changed, one ignored, and "Add 36 Items" saved the rest: the catalog showed 92 items.
- **Catalog:** the renamed item opened from the list, its price was edited, and the delete dialog removed it: 91 items.
- **Assistant:** "Where is my Kindle?" cited the Kindle Paperwhite in the Nightstand's drawer. "Show all my blue things" listed seven, the new ones included. "What do I never use, and what is my catalog worth?" gave $8,930 and 40 never-used items, each cited. "How do I wash my wool sweater?" cited two sections of the wool knitwear document, and the follow-up "Can I iron it?" cited the care label symbols. Each answer took 3 to 9 s and showed its tool call.
- **Settings:** 91 items, and the usage of the check: 58 billed requests, 64.6K tokens, 3.2 ¢.
- **Failures:** a text file picked as the photo gets the alert "Photo capture failed", and the list stays. With the backend stopped, a chat request shows "Can't reach the Loot Explorer server" with Retry, and after the restart the retry answered as usual: "Which jackets do I have?", with five cited items.
- **Observations, not fixed:** after the save, the catalog opened scrolled far down, at the review's scroll position, and the "Photo capture failed" alert speaks of the camera when a file was picked. Both are in the [backlog](../backlog.md).

## 6.3 Documentation

- **`docs/demo.md`,** the demo script: what a reviewer does, in order, with the expected outcome of each step. First the setup, from the clone to a running app with the seed catalog and the knowledge base. Then the demo: the recognition of a demo photo, the review, the catalog, the assistant's questions and Settings. It names the demo photos and the questions to ask, says what each answer cites, and says what costs credits and about how much.
- **Root `README.md`:** the entry point for a reviewer: what Loot Explorer is, the layout, running, then the demonstration, the documentation, and where the quality results and the known limits are.
- **`docs/README.md`:** the demo script in the index.
- **`docs/architecture.md`:** the regression results in its Evaluation section, and the introduction's note that Stage 6 completes the document resolved.
- **API contract:** `backend/openapi.json` is the contract, and `backend/README.md` already says how it is regenerated and checked.
- **Known limitations and deferred features:** the architecture's Known limits, [debt.md](../debt.md) and the [backlog](../backlog.md) already hold them. The demo script and the README point at them, and nothing is copied.
- **[course.md](../course.md):** the Assessment section maps each review item to the document that answers it.

**Results, 2026-09-27:** written as listed. The demo script follows the journey of 6.2, with the texts that the app shows and the costs that the journey recorded. The frontend README's first line now mentions the assistant chat.

## 6.4 Review material

- A fresh clone is the review copy. The check: `git clone` into a new directory, then the documentation alone. From the clone, `backend/` installs and its suite passes without a `.env`; with a `.env`, the seed, the ingestion and the server run; `frontend/` builds, and its specs pass.
- No archive is committed. The clone holds no `.env`, because `.gitignore` excludes it, and the secret scan runs before every commit.

**Results, 2026-09-28:** the branch, at the commit of 6.3, was cloned into a new directory and run from the READMEs alone. Without a `.env`, `backend/` installed, and Ruff and the 630 tests passed; `frontend/` installed, built, passed the lint and its 18 specs. With a `.env`, on a throwaway database: the migration, the ingestion, 15 documents in 121 chunks for $0.0005, the seed, 56 items and 8 photos for about $0.0002, and the server, whose health check answered and whose item list returned the 56 items to the seed's token. The clone held no `.env` and no data. Nothing stumbled, so the documentation did not change.

## Paid calls

Only these steps call real models. On 2026-09-27 the author allowed up to $1.50 for the unattended work of this stage. The estimates come from the earlier runs.

| Call | Step | Estimate |
|------|------|----------|
| The recognition eval: one model, 2 photos, 3 runs each | 2 | about $0.16 |
| The description judge | 2 | about $0.02 |
| The search eval | 2 | about $0.01 |
| The assistant checks: one model | 2 | about $0.01 |
| The journey: the seed's embeddings, one recognition, the duplicate check, a few chat requests | 3 | about $0.05 |
| The fresh-clone check: the ingestion and the seed | 5 | under $0.001 |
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

- **Account deletion left the journey.** It is Stage 3b's, in the next sprint. *(Done on 2026-09-28, the same day, with a spec and tests of its own.)*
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

## Outcome

Done on 2026-09-28, in the commit sequence above. Sections 6.1 to 6.4 record each step's results.

- **The regression checks:** nothing regressed. The recognition eval, the search eval and the assistant checks ran on the configured models, and their results are committed. The backend and frontend suites passed. Nothing was fixed.
- **The journey:** every step worked on a throwaway stack, at a phone's viewport. Two observations went to the [backlog](../backlog.md), unfixed: the catalog opens scrolled down after a save, and the alert for a non-image file speaks of the camera.
- **The documentation:** [demo.md](../demo.md), the root README as the reviewer's entry point, the docs index, the regression results in the architecture overview, and the review map in [course.md](../course.md).
- **The fresh clone:** installed and passed every check from the READMEs alone, and ran the seed, the ingestion and the server with a `.env`. The documentation needed no fix.
- **Paid calls:** $0.18 in all, of the $1.50 allowed: the recognition eval $0.135 and its judge $0.005, the search eval $0.001, the assistant checks $0.004, the journey $0.033 with its library's ingestion, and the clone's ingestion and seed $0.001.
- **The acceptance criteria:** met. The clone check covers the first and the third, the journey the second, the documentation the fourth. The code has not changed since the regression checks of 6.1: the later commits hold results and documents, and the clone check ran the suites again on the tree of 6.3.
