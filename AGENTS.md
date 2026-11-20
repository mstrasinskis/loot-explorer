# AGENTS.md — Minifull

Instructions for coding agents working in this repository. Agent instructions live in `AGENTS.md` files, as many as the code needs ([ADR-0004](docs/adr/0004-agents-md.md)). This root file holds the rules for the whole repository. Each `AGENTS.md` has a `CLAUDE.md` shim that only imports it, and a local `.gemini/settings.json`, which git ignores, points Gemini CLI to these files. Edit the `AGENTS.md` files, never the shims.

## Project

Minifull is a personal inventory. The user photographs their belongings, AI recognizes them, the user reviews and saves them, and the app tracks ownership cost and usage. It is a non-commercial project, built primarily for its author.

- The app is a React SPA in `frontend/` over a FastAPI app in `backend/`: anonymous accounts, created with a passkey under `/api/accounts/with-passkey` or with a token `POST /api/accounts`, with the backup token's making and removal on `/api/accounts/me/token`, the passkeys under `/api/passkeys`, the confirmation of a change of the keys `POST /api/passkeys/confirmations/options` and the sign-in with a passkey under `/api/sign-ins`, an item API with photos, the privacy check of a photo `POST /api/photos/check`, which the photo editor calls and both recognitions run first, `POST /api/recognize`, the duplicate check `POST /api/items/duplicates`, the assistant chat under `/api/assistant/messages`, whose conversation the server keeps, the decluttering sessions under `/api/decluttering/sessions` and their trials under `/api/decluttering/trials`, the recognition of Before you buy `POST /api/before-you-buy/recognize` and its sessions under `/api/before-you-buy/sessions`, the refresh of the functions `POST /api/functions/refresh`, the transcription of the chats' dictation `POST /api/transcribe`, the usage statistics and a health check. The catalog lives on the server, in Postgres and a photo store, sealed by a key that only the account's credentials open, and the browser keeps the token or a passkey's sign-in, the settings and the items' pictures, until they change or the catalog closes on the device ([ADR-0029](docs/adr/0029-pictures-on-the-device.md)).
- The assistant, the app's home page, is a LangChain agent with seven tools. Six only read: five over the catalog and the knowledge base, a library in `backend/knowledge/` of advice on belongings and, in `backend/knowledge/help/`, of help with the app, which `search_help` searches alone and from which the assistant explains the app, and `get_weather` over Open-Meteo, for what to wear. The seventh, `update_item`, changes the name, category, colors, price, upkeep or usage frequency of an item that the user asked to change, only on an item that a tool returned in the request; an answer can also name an item to open, and the chat opens its card, where the edit of the other fields and the delete are, so no model deletes an item. A request to declutter a part of the catalog, or one item, gets its items from those tools and the offer of a decluttering run on them, which the chat starts; the decluttering page runs it over the whole catalog. Neither the catalog search nor the knowledge base has an endpoint of its own. The catalog page, *Your things* in the header's menu, shows every item as a photo and searches, filters and sorts the whole catalog in the browser. A decluttering run finds, by the vectors of the items' functions, the items that other items could replace, has the chat model assess a shortlist of them in one call, and opens a session on the item it recommends: a second LangChain agent, on that item with its replacements and the assessment, with two tools that write: a note, and a trial of living without an item. A Before you buy session is a third, on a thing that the person is thinking of buying, with three of the assistant's read-only tools, over the catalog and the knowledge base: it tries to talk them out of the purchase, unless they give a good reason. It starts from a photo of the thing, through *Before you buy* in the header's menu, or from the chat, whose answer offers *Think it over* when the person mentions a purchase.
- The app runs on the author's machine and in the cloud, on Render and Supabase, from `render.yaml`. Going live is the author's step, after the gates in [docs/backlog.md](docs/backlog.md#gates).
- Stages 1 to 7 of the roadmap were done by 2026-09-28, and Stage 8, decluttering, on 2026-10-11. Stage 9, the self-hosted release, is decided and not built: one image with SQLite ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)), accounts with a name and a password under a key of the instance ([ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md)) and releases by version ([ADR-0035](docs/adr/0035-releases-and-versions.md)), in the steps of [docs/roadmap.md](docs/roadmap.md#stage-9-the-self-hosted-release). Until a step lands, the code and the `AGENTS.md` files describe the app as the ADRs that these supersede have it, and each step updates what it makes wrong. [docs/backlog.md](docs/backlog.md) holds the other open work. The root [README.md](README.md) is the entry point, a short overview that links to the documents for every detail, [docs/architecture.md](docs/architecture.md) the full description, [docs/demo.md](docs/demo.md) the demo script and [docs/deployment.md](docs/deployment.md) the runbook.

| Document | Purpose |
|----------|---------|
| [docs/roadmap.md](docs/roadmap.md) | Stages, status, open decisions |
| [docs/architecture.md](docs/architecture.md) | How the system works, with the diagrams: components and modules, the API, request flows, search and RAG, the assistant and its tools, the cloud deployment, error scenarios, known limits |
| [docs/testing.md](docs/testing.md) | The tests, the smoke checks and the evals: the layers, what covers each area, what nothing checks, how each runs, and the committed runs |
| [docs/adr/](docs/adr/) | Accepted decisions. They override older notes. |
| [docs/backlog.md](docs/backlog.md) | The open work: the gates of going live, the provisional decisions, the boards that the design canvas lacks, and unscheduled features such as edit conflicts between devices |
| [docs/style-guide.md](docs/style-guide.md) | Heather and Mist, the app's style: tokens, type, radii, components, contrasts, and the renders of the screens |
| [docs/demo.md](docs/demo.md) | The demo script: the setup from a fresh clone, then the demonstration, step by step |
| [docs/deployment.md](docs/deployment.md) | The runbook of the cloud deployment: Supabase, Render, the checks, operations, backups and going live |
| [docs/product-direction.md](docs/product-direction.md) | The product brief of decluttering: the journey, the knowledge it needs, the validation and the stopping rule |
| [docs/excess-review-proposal.md](docs/excess-review-proposal.md) | The implementation proposal of decluttering, with the decisions taken while building it |
| [docs/security-review.md](docs/security-review.md) | The security review of the whole app: the trust boundaries, the findings fixed and open, the properties verified, the assumptions not verified, and a demo of the protections |

## Layout

- `frontend/`: the React app. [frontend/AGENTS.md](frontend/AGENTS.md) has its commands, code map and rules.
- `backend/`: the FastAPI app. [backend/AGENTS.md](backend/AGENTS.md) has its commands, code map and rules.
- `docs/`: the roadmap, the architecture overview, the tests, the smoke checks and the evals, the deployment runbook, the ADRs, the backlog, the product brief and the proposal of decluttering, the security review, and the style guide with the renders of its screens in `docs/style-guide/`.
- `demo-stuff/`: AI-generated photos for trying recognition in a demonstration, each a scene of many belongings, next to the prompt that generated it. The recognition eval has two photos of its own, in `backend/evals/recognition/images/`.
- `scripts/loc.py`: counts the lines of the repository's code by package and language, with the tests, the generated files and JSON apart. It needs only Python 3 and git: `python3 scripts/loc.py`.
- `render.yaml`: the Render Blueprint of the cloud deployment, the backend's Docker web service and the frontend's static site ([ADR-0013](docs/adr/0013-render-and-supabase.md)). `backend/Dockerfile` is the backend's image.
- `.agents/`, `.claude/` and `.gemini/`: the agent tools' skills and settings, such as the shadcn skill. `.gitignore` ignores all three, so they stay on each machine, and the repository tracks none of them.
- `skills-lock.json`: the lock file that lists the agent skills installed in `.agents/skills/`.
- `LICENSE`: the GNU Affero General Public License, version 3, which the code is under. Both packages name it as `AGPL-3.0-only`.
- `CHANGELOG.md`: what each release changes for the people who run the app and use it, with the changes since the last release under *Unreleased*.

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)). Paths in a nested `AGENTS.md` are relative to its directory.

## Architecture

- Every AI provider call goes through the backend. The frontend never contacts OpenRouter and never sees a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md)).
- An account is anonymous, opened by a passkey or by a token sent as `Authorization: Bearer`. Every endpoint requires a credential except the three routes of account creation, the two of the sign-in and the health check ([ADR-0006](docs/adr/0006-token-accounts.md)).
  - A passkey signs in through the PRF extension and opens a sign-in: a device's secret, which expires after 30 days and takes the token's place in the header. The two sign-in routes, `POST /api/sign-ins/options` and `POST /api/sign-ins`, need no token ([ADR-0030](docs/adr/0030-passkey-sign-in.md)).
  - A new catalog starts with a passkey and no token, through `POST /api/accounts/with-passkey/options` and `POST /api/accounts/with-passkey`, which need no token either. The token is an optional backup key, made in Settings or chosen at the start, the key of last resort, which its holder can replace, with the same account key. From a sign-in, the five requests that change the keys of the catalog, the token's making and removal, a passkey's adding and removal and the catalog's deletion, carry a confirmation by a passkey of the catalog, or get 403 `confirmation_required`; the token needs none. No catalog loses its last key: the token stays while it is the only key, and so does the last passkey of a catalog without a token ([ADR-0031](docs/adr/0031-passkeys-first.md)).
  - With `SIGNUP_PASSWORD` set, account creation needs that password in its body. The Blueprint has Render generate one, so the cloud's sign-up is closed ([ADR-0014](docs/adr/0014-signup-password.md)).
- The catalog lives in Postgres ([ADR-0007](docs/adr/0007-postgres-pgvector.md)), with pgvector for the knowledge base alone.
  - Only the backend connects to the database. The frontend calls only our API, never a database or a provider's SDK or API, such as `@supabase/supabase-js`.
- An account's content is sealed at rest: its items with their fields, functions, thumbnails and vectors, its notes, its trials' substitutes, its sessions, its conversation and its photos, each AES-256-GCM under the account's key, which the database holds only sealed by a key derived from a credential: each passkey's PRF bytes, each sign-in's secret and the token, when the account has one. A request unwraps it from its token or its sign-in, and nothing stores or logs it. The searches open the account's vectors and compare them in numpy, and the queries over the content run in Python. Nothing reads an account's content without a passkey or its token, the operator included ([ADR-0028](docs/adr/0028-encryption-at-rest.md)).
- An item's functions, what it can do, live in its sealed payload, each with its source and a vector of its own among the item's sealed vectors. The recognition, the person in the item's editor and the refresh in Settings write them; the refresh asks the chat model once per item whose text it has not read ([ADR-0022](docs/adr/0022-item-functions.md)).
- The assistant's conversation lives on the server: `assistant_messages`, the account's last ten exchanges, each the person's message with the answer as the API returned it, replayed to the agent as its history, text only. A request is one message under an ID that the chat makes, and a message sent again under its ID gets its stored answer and starts no run ([ADR-0024](docs/adr/0024-assistant-conversation-on-the-server.md)).
- The photos go through `PhotoStore`: files in `PHOTO_DIR` on the author's machine and in the tests, a private Supabase Storage bucket in the cloud, as `PHOTO_STORE` chooses. A photo that no row names any more goes through a queue, `photo_deletions`, written in the transaction that lets go of it, which the request empties after its response and a periodic job of the backend's process every five minutes ([ADR-0027](docs/adr/0027-periodic-jobs.md)). In the cloud, the database is Supabase's Postgres, reached through its session pooler as plain Postgres ([ADR-0013](docs/adr/0013-render-and-supabase.md)).
- A model names an item by its handle, the account's number of the item with a check letter, such as `23K`, never by its UUID: in the assistant's tool results and citations, in a decluttering session's prompt, turn and tools, and in a Before you buy session's prompt and turn. The API and the frontend keep the UUIDs ([ADR-0019](docs/adr/0019-item-handles.md)).
- There is one recognition model, set by `RECOGNITION_MODEL`. Neither the API nor the UI offers model selection ([ADR-0003](docs/adr/0003-single-recognition-model.md)).
- Every photo that a model recognizes, and every new photo that the photo editor would keep, is checked for personal data first, by one call to the privacy model, set by `PRIVACY_MODEL`. Its answer is a decision and categories under a strict schema, never what the photo shows. The check fails closed: a photo it turns away, or one whose check failed, goes to no other model and is stored nowhere. It runs on the app's paths, and `PUT /api/items/{id}/photo` stores what it is sent ([ADR-0026](docs/adr/0026-photo-privacy-check.md)).
- Dictation records in the browser, and `POST /api/transcribe` has OpenRouter transcribe the recording with one model, set by `TRANSCRIPTION_MODEL`, which the UI does not offer to change. The text joins the chat's message field for the person to edit and send. Nothing stores the recording or its text, and no log holds them; the usage statistics count the transcriptions apart.
- The API contract is `backend/openapi.json`. Frontend API types are generated from it.
- LangSmith traces the assistant's runs and the turns of the decluttering and Before you buy sessions when `LANGSMITH_API_KEY` is set, through `backend/app/llm/tracing.py`. It is the only tracing, nothing enables it in the cloud, and the key follows the rules of the OpenRouter key ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- The weather comes from Open-Meteo, free for non-commercial use, called only by the backend, with the person's location rounded to two decimals, which the browser gives with their permission, or a place name. Nothing stores or logs the location, and the chat credits Open-Meteo ([ADR-0018](docs/adr/0018-open-meteo-weather.md)).
- Adding any new external service requires an ADR.

## Secrets

- The OpenRouter key lives only in `backend/.env`, which is local and gitignored. **Never commit, print, `cat` or log it.** Never copy it into docs, code, tests, fixtures, commit messages or agent memory.
- Account tokens (`loot_…`) are credentials too. Never put one in a URL, a log line, an error message, a fixture or an export. Tests create their tokens at runtime. A token also opens its account's key, which follows the same rules: no log line, error, response or row holds it unsealed.
  - A sign-in's secret has the token's format and follows the token's rules, and the scan and the log filter find it as a token. A passkey's PRF bytes follow them too: they travel only in the bodies of `POST /api/accounts/with-passkey`, `POST /api/passkeys` and `POST /api/sign-ins`, and nothing stores or logs them. The scan cannot find them, because they have no format of their own ([ADR-0030](docs/adr/0030-passkey-sign-in.md)).
- The database password (`POSTGRES_PASSWORD`) follows the same rules as the OpenRouter key. `DATABASE_URL` never holds a password.
- The Supabase secret key (`SUPABASE_SECRET_KEY`) follows the same rules as the OpenRouter key. It reaches the photo bucket past its policies.
- The sign-up password (`SIGNUP_PASSWORD`) follows the same rules as the OpenRouter key. It travels only in the body of `POST /api/accounts`. The scan below cannot find it, because it has no format of its own.
- The LangSmith key (`LANGSMITH_API_KEY`) follows the same rules as the OpenRouter key. With it, the assistant's runs and the turns of the decluttering and Before you buy sessions go to LangSmith ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- Commit only `.env.example` files, with empty values. `VITE_*` variables are bundled into the public frontend, so they must never hold secrets.
- Before every commit, stage the changes and run this scan. It must print nothing.

  ```bash
  git grep --cached -nE 'sk-or-v1-[0-9a-f]{16,}|loot_[0-9a-f]{32}|sb_secret_[A-Za-z0-9_-]{20,}|lsv2_(pt|sk)_[A-Za-z0-9_-]{20,}|postgres(ql)?(\+[a-z0-9]+)?://[^/:@[:space:]]+:[^@[:space:]]+@'
  ```

  - It finds OpenRouter keys, account tokens and sign-in secrets, Supabase secret keys, LangSmith keys, and database URLs that contain a password. `--cached` searches what the commit will contain.
  - Docs therefore write a token as `loot_…`, and never show a database URL with a password, not even with a placeholder.

## Working rules

- Keep changes scoped to the task, with no drive-by refactors. Prefer pragmatic code over abstraction.
- Report failures that existed before your change instead of hiding them or claiming them as yours.
- Write comments only when the *why* is not obvious.
- Write code, comments and docs in English.
- The help with the app, `backend/knowledge/help/`, describes what the person sees, with the buttons, menu items and screens named as the app shows them, and nothing else: no secret, no personal data, no API, no implementation detail. When a change alters a user-facing flow, a screen or a control, update the help in the same change, and the ingestion refreshes the index.
- When a change makes a statement in an `AGENTS.md` file wrong, update that file in the same change. When a change alters the plan, update `docs/` in the same change.
- When a change alters what a person who runs the app or uses it would notice, add a line to *Unreleased* in `CHANGELOG.md` in the same change.
- A new dependency needs a license that lets its code go out under AGPL-3.0: MIT, BSD, Apache-2.0, ISC, MPL-2.0 and LGPL do, and for any other, ask first.

## Git

- A commit message is a summary line plus a description of the work done, and nothing else.
- Keep one coherent change per commit. Moves and renames go in commits separate from behavior changes.
- Never push automatically.
