# AGENTS.md — Minifull

Instructions for coding agents working in this repository. Agent instructions live in `AGENTS.md` files, as many as the code needs ([ADR-0004](docs/adr/0004-agents-md.md)). This root file holds the rules for the whole repository. Each `AGENTS.md` has a `CLAUDE.md` shim that only imports it, and a local `.gemini/settings.json`, which git ignores, points Gemini CLI to these files. Edit the `AGENTS.md` files, never the shims.

## Project

Minifull is a personal inventory. The user photographs their belongings, AI recognizes them, the user reviews and saves them, and the app tracks ownership cost and usage. It is a non-commercial project, built primarily for its author.

- The app is a React SPA in `frontend/` over a FastAPI app in `backend/`: accounts with a name and a password, created with `POST /api/accounts`, the account with its password and its deletion under `/api/accounts/me`, the sign-ins with the password `POST /api/sign-ins/password` or with a passkey under `/api/sign-ins`, which also ends them, the passkeys under `/api/passkeys`, an item API with photos, the privacy check of a photo `POST /api/photos/check`, which the photo editor calls and both recognitions run first, `POST /api/recognize`, the duplicate check `POST /api/items/duplicates`, the assistant chat under `/api/assistant/messages`, whose conversation the server keeps, the decluttering sessions under `/api/decluttering/sessions` and their trials under `/api/decluttering/trials`, the recognition of Before you buy `POST /api/before-you-buy/recognize` and its sessions under `/api/before-you-buy/sessions`, the refresh of the functions `POST /api/functions/refresh`, the transcription of the chats' dictation `POST /api/transcribe`, the usage statistics and a health check. The catalog lives on the server, in a SQLite database and a directory of photos, sealed by account keys that the instance's key wraps, and the browser keeps the device's sign-in, the settings and the items' pictures, until they change or the catalog closes on the device ([ADR-0029](docs/adr/0029-pictures-on-the-device.md)).
- The assistant, the app's home page, is a LangChain agent with seven tools. Six only read: five over the catalog and the knowledge base, a library in `backend/knowledge/` of advice on belongings and, in `backend/knowledge/help/`, of help with the app, which `search_help` searches alone and from which the assistant explains the app, and `get_weather` over Open-Meteo, for what to wear. The seventh, `update_item`, changes the name, category, colors, price, upkeep or usage frequency of an item that the user asked to change, only on an item that a tool returned in the request; an answer can also name an item to open, and the chat opens its card, where the edit of the other fields and the delete are, so no model deletes an item. A request to declutter a part of the catalog, or one item, gets its items from those tools and the offer of a decluttering run on them, which the chat starts; the decluttering page runs it over the whole catalog. Neither the catalog search nor the knowledge base has an endpoint of its own. The catalog page, *Your things* in the header's menu, shows every item as a photo and searches, filters and sorts the whole catalog in the browser. A decluttering run finds, by the vectors of the items' functions, the items that other items could replace, has the chat model assess a shortlist of them in one call, and opens a session on the item it recommends: a second LangChain agent, on that item with its replacements and the assessment, with two tools that write: a note, and a trial of living without an item. A Before you buy session is a third, on a thing that the person is thinking of buying, with three of the assistant's read-only tools, over the catalog and the knowledge base: it tries to talk them out of the purchase, unless they give a good reason. It starts from a photo of the thing, through *Before you buy* in the header's menu, or from the chat, whose answer offers *Think it over* when the person mentions a purchase.
- The app runs on the author's machine, from its two directories, with its data in one directory, `backend/data/`. Nothing deploys it: the image that a person runs themselves is a step of Stage 9.
- Stages 1 to 7 of the roadmap were done by 2026-09-28, and Stage 8, decluttering, on 2026-10-11. Stage 9, the self-hosted release, is decided and under way, with its first three steps done, the release 0.1.0, SQLite in place of Postgres, and the accounts with a name and a password: one image with SQLite ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)), accounts with a name and a password under a key of the instance ([ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md)) and releases by version ([ADR-0035](docs/adr/0035-releases-and-versions.md)), in the steps of [docs/roadmap.md](docs/roadmap.md#stage-9-the-self-hosted-release). Until a step lands, the code and the `AGENTS.md` files describe the app as the ADRs that these supersede have it, and each step updates what it makes wrong. [docs/backlog.md](docs/backlog.md) holds the other open work. The root [README.md](README.md) is the entry point, a short overview that links to the documents for every detail, [docs/architecture.md](docs/architecture.md) the full description and [docs/demo.md](docs/demo.md) the demo script.

| Document | Purpose |
|----------|---------|
| [docs/roadmap.md](docs/roadmap.md) | Stages, status, open decisions |
| [docs/architecture.md](docs/architecture.md) | How the system works, with the diagrams: components and modules, the API, request flows, search and RAG, the assistant and its tools, the cloud deployment, error scenarios, known limits |
| [docs/testing.md](docs/testing.md) | The tests, the smoke checks and the evals: the layers, what covers each area, what nothing checks, how each runs, and the committed runs |
| [docs/adr/](docs/adr/) | Accepted decisions. They override older notes. |
| [docs/backlog.md](docs/backlog.md) | The open work: the gates of going live, the provisional decisions, the boards that the design canvas lacks, and unscheduled features such as edit conflicts between devices |
| [docs/style-guide.md](docs/style-guide.md) | Heather and Mist, the app's style: tokens, type, radii, components, contrasts, and the renders of the screens |
| [docs/demo.md](docs/demo.md) | The demo script: the setup from a fresh clone, then the demonstration, step by step |
| [docs/product-direction.md](docs/product-direction.md) | The product brief of decluttering: the journey, the knowledge it needs, the validation and the stopping rule |
| [docs/excess-review-proposal.md](docs/excess-review-proposal.md) | The implementation proposal of decluttering, with the decisions taken while building it |
| [docs/security-review.md](docs/security-review.md) | The security review of the whole app: the trust boundaries, the findings fixed and open, the properties verified, the assumptions not verified, and a demo of the protections |

## Layout

- `frontend/`: the React app. [frontend/AGENTS.md](frontend/AGENTS.md) has its commands, code map and rules.
- `backend/`: the FastAPI app. [backend/AGENTS.md](backend/AGENTS.md) has its commands, code map and rules.
- `docs/`: the roadmap, the architecture overview, the tests, the smoke checks and the evals, the ADRs, the backlog, the product brief and the proposal of decluttering, the security review, and the style guide with the renders of its screens in `docs/style-guide/`.
- `demo-stuff/`: AI-generated photos for trying recognition in a demonstration, each a scene of many belongings, next to the prompt that generated it. The recognition eval has two photos of its own, in `backend/evals/recognition/images/`.
- `scripts/loc.py`: counts the lines of the repository's code by package and language, with the tests, the generated files and JSON apart. It needs only Python 3 and git: `python3 scripts/loc.py`.
- `.agents/`, `.claude/` and `.gemini/`: the agent tools' skills and settings, such as the shadcn skill. `.gitignore` ignores all three, so they stay on each machine, and the repository tracks none of them.
- `skills-lock.json`: the lock file that lists the agent skills installed in `.agents/skills/`.
- `LICENSE`: the GNU Affero General Public License, version 3, which the code is under. Both packages name it as `AGPL-3.0-only`.
- `CHANGELOG.md`: what each release changes for the people who run the app and use it, with the changes since the last release under *Unreleased*.

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)). Paths in a nested `AGENTS.md` are relative to its directory.

## Architecture

- Every AI provider call goes through the backend. The frontend never contacts OpenRouter and never sees a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md)).
- An account has a name, 3 to 40 characters and unique whatever its case, and a password of 12 to 128 characters, which the database holds only as an Argon2id hash ([ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md)). Every endpoint requires a sign-in except the creation, `POST /api/accounts`, the three of the sign-in and the health check.
  - A sign-in is a device's credential: a secret sent as `Authorization: Bearer`, which expires after 30 days. The creation opens one, and so do the password, through `POST /api/sign-ins/password`, and a passkey, through `POST /api/sign-ins/options` and `POST /api/sign-ins`. An unknown name and a wrong password get the same 401 after the same work, and after five wrong passwords in a row a name gets 429 `rate_limited`, for a minute at first and twice as long after each further one, up to fifteen minutes. `DELETE /api/sign-ins/current` ends the device's sign-in, and `DELETE /api/sign-ins` all of the account's.
  - A passkey is a quicker way in, without the PRF, added in Settings. The current password confirms what outlives a sign-in, a new password, a passkey's adding and removal and the catalog's deletion, or they get 403 `invalid_password`. A new password ends every other sign-in of the account.
  - Sign-up closes once the instance has a catalog, with 403 `signup_closed`, unless `SIGNUP_PASSWORD` is set, and then a creation needs that password in its body ([ADR-0014](docs/adr/0014-signup-password.md)).
  - A forgotten password has `python -m app.auth.reset_password NAME`, run by whoever runs the instance; there is no administrator and no role.
- The data lives in one directory, which `DATA_DIR` names: the SQLite database, `loot-explorer.db`, and the photos, in `photos/` ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)). Nothing else holds state, and no database server runs beside the app.
  - Only the backend opens the database. The frontend calls only our API, never a provider's SDK or API.
  - SQLite has one writer at a time: a transaction that reads what it will write takes the database's write lock as it begins, and no transaction stays open during a model or embedding call.
  - The knowledge base lives in the same database, each chunk with its vector as bytes and its text in an FTS5 index: a search compares the vectors in numpy, ranks the full text, and fuses the two ([ADR-0005](docs/adr/0005-langchain-for-search-and-the-assistant.md)).
- An account's content is sealed at rest: its items with their fields, functions, thumbnails and vectors, its notes, its trials' substitutes, its sessions, its conversation and its photos, each AES-256-GCM under the account's key ([ADR-0028](docs/adr/0028-encryption-at-rest.md)). The database holds that key only in `accounts.wrapped_key`, sealed by a key that HKDF-SHA256 derives from the instance key, `ENCRYPTION_KEY` ([ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md)). A request opens its account's key once its sign-in found the account, and nothing stores or logs it. The searches open the account's vectors and compare them in numpy, and the queries over the content run in Python. A copy of the data directory without the instance key opens no content; whoever holds both, the person who runs the instance included, can read every catalog on it.
  - The server does not start without `ENCRYPTION_KEY`, with a value that is not 64 hex characters, or with a key that does not open an account's key. A new key goes in `ENCRYPTION_KEY` with the old one in `ENCRYPTION_KEY_PREVIOUS`, and the next start wraps every account key again in one transaction.
- An item's functions, what it can do, live in its sealed payload, each with its source and a vector of its own among the item's sealed vectors. The recognition, the person in the item's editor and the refresh in Settings write them; the refresh asks the chat model once per item whose text it has not read ([ADR-0022](docs/adr/0022-item-functions.md)).
- The assistant's conversation lives on the server: `assistant_messages`, the account's last ten exchanges, each the person's message with the answer as the API returned it, replayed to the agent as its history, text only. A request is one message under an ID that the chat makes, and a message sent again under its ID gets its stored answer and starts no run ([ADR-0024](docs/adr/0024-assistant-conversation-on-the-server.md)).
- The photos go through `PhotoStore`, files in `photos/` of the data directory. A photo that no row names any more goes through a queue, `photo_deletions`, written in the transaction that lets go of it, which the request empties after its response and a periodic job of the backend's process every five minutes ([ADR-0027](docs/adr/0027-periodic-jobs.md)).
- A model names an item by its handle, the account's number of the item with a check letter, such as `23K`, never by its UUID: in the assistant's tool results and citations, in a decluttering session's prompt, turn and tools, and in a Before you buy session's prompt and turn. The API and the frontend keep the UUIDs ([ADR-0019](docs/adr/0019-item-handles.md)).
- There is one recognition model, set by `RECOGNITION_MODEL`. Neither the API nor the UI offers model selection ([ADR-0003](docs/adr/0003-single-recognition-model.md)).
- Every photo that a model recognizes, and every new photo that the photo editor would keep, is checked for personal data first, by one call to the privacy model, set by `PRIVACY_MODEL`. Its answer is a decision and categories under a strict schema, never what the photo shows. The check fails closed: a photo it turns away, or one whose check failed, goes to no other model and is stored nowhere. It runs on the app's paths, and `PUT /api/items/{id}/photo` stores what it is sent ([ADR-0026](docs/adr/0026-photo-privacy-check.md)).
- Dictation records in the browser, and `POST /api/transcribe` has OpenRouter transcribe the recording with one model, set by `TRANSCRIPTION_MODEL`, which the UI does not offer to change. The text joins the chat's message field for the person to edit and send. Nothing stores the recording or its text, and no log holds them; the usage statistics count the transcriptions apart.
- The API contract is `backend/openapi.json`. Frontend API types are generated from it.
- LangSmith traces the assistant's runs and the turns of the decluttering and Before you buy sessions when `LANGSMITH_API_KEY` is set, through `backend/app/llm/tracing.py`. It is the only tracing, and the key follows the rules of the OpenRouter key ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- The weather comes from Open-Meteo, free for non-commercial use, called only by the backend, with the person's location rounded to two decimals, which the browser gives with their permission, or a place name. Nothing stores or logs the location, and the chat credits Open-Meteo ([ADR-0018](docs/adr/0018-open-meteo-weather.md)).
- Adding any new external service requires an ADR.

## Secrets

- The OpenRouter key lives only in `backend/.env`, which is local and gitignored. **Never commit, print, `cat` or log it.** Never copy it into docs, code, tests, fixtures, commit messages or agent memory.
- The instance key (`ENCRYPTION_KEY`, and `ENCRYPTION_KEY_PREVIOUS` while a new one takes over) follows the same rules as the OpenRouter key. It opens every account's key on the instance, and the account keys follow the same rules: no log line, error, response or row holds one unsealed. The scan below cannot find it, because it has no format of its own. The tests' key, in `backend/tests/conftest.py`, is a fixed value that seals nothing outside them.
- A sign-in's secret (`loot_…`) is a credential too. Never put one in a URL, a log line, an error message, a fixture or an export. Tests create theirs at runtime. The scan and the log filter find it by its format.
- A person's password is a credential as well. It travels only in the bodies of the requests that take it, the creation, the sign-in with the password, the change of the password, a passkey's adding and removal and the deletion, and the database holds only its hash. No log line, error or response holds it, and the scan cannot find it.
- The sign-up password (`SIGNUP_PASSWORD`) follows the same rules as the OpenRouter key. It travels only in the body of `POST /api/accounts`. The scan below cannot find it, because it has no format of its own.
- The LangSmith key (`LANGSMITH_API_KEY`) follows the same rules as the OpenRouter key. With it, the assistant's runs and the turns of the decluttering and Before you buy sessions go to LangSmith ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- Commit only `.env.example` files, with empty values. `VITE_*` variables are bundled into the public frontend, so they must never hold secrets.
- Before every commit, stage the changes and run this scan. It must print nothing.

  ```bash
  git grep --cached -nE 'sk-or-v1-[0-9a-f]{16,}|loot_[0-9a-f]{32}|sb_secret_[A-Za-z0-9_-]{20,}|lsv2_(pt|sk)_[A-Za-z0-9_-]{20,}|postgres(ql)?(\+[a-z0-9]+)?://[^/:@[:space:]]+:[^@[:space:]]+@'
  ```

  - It finds OpenRouter keys, sign-in secrets, LangSmith keys, and what a `backend/.env` of the release 0.1.0 may still hold: a Supabase secret key and a database URL that contains a password. `--cached` searches what the commit will contain.
  - Docs therefore write a sign-in's secret as `loot_…`, and never show a database URL with a password, not even with a placeholder.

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
