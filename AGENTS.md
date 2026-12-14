# AGENTS.md — Loot Explorer

Instructions for coding agents working in this repository. Agent instructions live in `AGENTS.md` files, as many as the code needs ([ADR-0004](docs/adr/0004-agents-md.md)). This root file holds the rules for the whole repository. Each `AGENTS.md` has a `CLAUDE.md` shim that only imports it, and a local `.gemini/settings.json`, which git ignores, points Gemini CLI to these files. Edit the `AGENTS.md` files, never the shims.

## Project

Loot Explorer is a personal inventory. The user photographs their belongings, AI recognizes them, the user reviews and saves them, and the app tracks ownership cost and usage. It is a non-commercial project, built primarily for its author.

- The app is a React SPA in `frontend/` over a FastAPI app in `backend/`, whose API under `/api` serves the accounts and sign-ins, the items with their photos and recognition, the background blur of a photo, the notes about the person, the assistant, Before you buy, the export and import of a catalog, and dictation. [docs/architecture.md](docs/architecture.md#api) lists every endpoint, and each backend package's `AGENTS.md` names the routes it serves. The catalog lives on the server, in its data directory. The browser keeps the device's sign-in in an `HttpOnly` cookie, the settings, and the items' pictures in its HTTP cache ([ADR-0040](docs/adr/0040-the-sign-in-in-a-cookie.md)).
- The assistant, the app's home page, is a LangChain agent with eight tools: six that only read, over the catalog, the knowledge base in `backend/knowledge/` and the weather, `find_replaceable` for decluttering ([ADR-0036](docs/adr/0036-decluttering-in-the-chat.md)), and `update_item`, which changes only an item that a tool returned in the same request. No model deletes an item or sets a mark: the person does both, on the item's card. A Before you buy session is a second agent, on a thing the person is thinking of buying. [docs/architecture.md](docs/architecture.md#the-two-agents) holds the detail.
- In development the app runs from its two directories, with its data in `backend/data/`. An instance is one image, which the root `Dockerfile` builds and `compose.yaml` runs, with its data in `data/` and its settings in `.env` beside that file ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)). A tag `vX.Y.Z` publishes the image to `ghcr.io/mstrasinskis/loot-explorer`, and `v0.2.0` published the first on 2026-12-10. [docs/install.md](docs/install.md), [docs/settings.md](docs/settings.md) and [docs/running.md](docs/running.md) are the guides for whoever runs an instance.
- Stages 1 to 7 of the roadmap were done by 2026-09-28, and Stage 8, decluttering, on 2026-10-11. Stage 9, the self-hosted release ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md), [ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md), [ADR-0035](docs/adr/0035-releases-and-versions.md)), is done: its nine steps in [docs/roadmap.md](docs/roadmap.md#stage-9-the-self-hosted-release) ended with the release 0.2.0 on 2026-12-10. Stage 10, accounts with passkeys alone and no password ([ADR-0043](docs/adr/0043-accounts-with-passkeys-alone.md)), is done: its five steps there ended with the release 0.3.0 on 2026-12-13, and the code implements ADR-0043 in place of the password of [ADR-0034](docs/adr/0034-password-accounts-and-an-instance-key.md) and of [ADR-0042](docs/adr/0042-a-passkey-resets-a-forgotten-password.md). The release 0.4.0 of the same day added an item's quantity and the recognition's count of identical things, 0.5.0 on 2026-12-14 the background blur of a photo by a model in the image ([ADR-0044](docs/adr/0044-background-blur-by-a-model-in-the-image.md)), 0.6.0 of the same day a capture of up to ten photos, the phone's choice of the camera or the library, *Ask about it*, the weather's line above an answer and the log's settings, and 0.6.1 the crops that took an iPhone's page past its memory with the photos of its library. [docs/backlog.md](docs/backlog.md) holds the other open work. The root [README.md](README.md) is the entry point, [docs/architecture.md](docs/architecture.md) the full description and [docs/demo.md](docs/demo.md) the demo script.

| Document | Purpose |
|----------|---------|
| [docs/install.md](docs/install.md) | The install guide: the quickest way onto a computer and the phones, from two files to a first catalog with Compose, HTTPS in front, the hosts in the cloud, how to keep the data safe, and what leaves an instance |
| [docs/settings.md](docs/settings.md) | Every setting of an instance, with its default, and when a change applies |
| [docs/running.md](docs/running.md) | Running an instance: upgrades, backups, a recovery code for a person who has no passkey left, the logs and the first errors |
| [docs/roadmap.md](docs/roadmap.md) | Stages, status, open decisions |
| [docs/architecture.md](docs/architecture.md) | How the system works, with the diagrams: components and modules, the API, request flows, search and RAG, the assistant and its tools, the data directory and the image, error scenarios, known limits |
| [docs/testing.md](docs/testing.md) | The tests, the smoke checks and the evals: the layers, what covers each area, what nothing checks, how each runs, and the committed runs |
| [docs/adr/](docs/adr/) | Accepted decisions. They override older notes. |
| [docs/backlog.md](docs/backlog.md) | The open work: the gates of going live, the provisional decisions, the boards that the design canvas lacks, and unscheduled features such as edit conflicts between devices |
| [docs/style-guide.md](docs/style-guide.md) | Heather and Mist, the app's style: tokens, type, radii, components, contrasts, and the renders of the screens |
| [docs/demo.md](docs/demo.md) | The demo script: the setup from a fresh clone, then the demonstration, step by step |
| [docs/security-review.md](docs/security-review.md) | The security review of the whole app: the trust boundaries, the findings fixed and open, the properties verified, the assumptions not verified, and a demo of the protections |
| [docs/simplification-review.md](docs/simplification-review.md) | The review before the first public release: what to simplify, the gaps against current standards, what to keep, and the decisions taken from it |

## Layout

- `frontend/` and `backend/`: the React app and the FastAPI app. [frontend/AGENTS.md](frontend/AGENTS.md) and [backend/AGENTS.md](backend/AGENTS.md) hold each one's commands and rules, and list the `AGENTS.md` beside each of its parts, with that part's code map.
- `frontend/tests-built/` and `frontend/playwright.built.config.ts`: the built app's test, on the real backend with nothing mocked and no provider reachable, which needs `../backend` as `npm run api:types` does.
- `docs/`: the documents above, the style guide's renders in `docs/style-guide/`, and the README's pictures in `docs/screenshots/`. The pictures are the real frontend over hand-written sample API responses, not a model's output, and `npm run screenshots` in `frontend/` takes them again.
- `demo-stuff/`: AI-generated photos of belongings, each beside its prompt, for trying recognition in a demonstration. The recognition eval has its own, in `backend/evals/recognition/images/`.
- `scripts/loc.py`: counts the lines of code by package and language: `python3 scripts/loc.py`.
- `scripts/release.py`: prepares a release and checks one ([ADR-0035](docs/adr/0035-releases-and-versions.md)). `python3 scripts/release.py X.Y.Z` writes the version into the files that hold it and the changelog, and commits, tags and pushes nothing. It needs only Python 3.11, and `python3 -m unittest discover -s scripts` runs its tests.
- `.github/workflows/`: GitHub Actions ([ADR-0035](docs/adr/0035-releases-and-versions.md)). `checks.yml` runs every check, the secret scan below included, on each push and pull request. `release.yml` runs on a tag `v*`: it checks the tag, runs the checks, builds and tries the image for amd64 and arm64, pushes it to `ghcr.io` with its provenance and SBOM, signs the provenance and opens the GitHub release.
  - Neither holds a secret but the run's own token, which is read-only except in the two jobs that publish. Every action is pinned by its commit, with its version in a comment. A tag's name reaches a script only through `env:`.
- `.github/ISSUE_TEMPLATE/`: the forms of a new issue, a bug, which asks for the version that Settings names, and an idea, with no blank issue and a link to the private report of a vulnerability.
- `.github/dependabot.yml`: a weekly pull request of the backend's, the frontend's, the Actions' and the images' updates, each version a week old at least. Nothing merges by itself.
- `.agents/`, `.claude/` and `.gemini/`: the agent tools' skills and settings, which git ignores. `skills-lock.json` lists the skills installed in `.agents/skills/`.
- `Dockerfile`, `.dockerignore`, `compose.yaml` and `.env.example`: the image of an instance, what its build may read, the one service that runs it, and the instance's settings with their defaults ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)). Compose pulls a release's image, or builds one from the source beside it while no release has published one. The build fetches IS-Net's weights by their hash and writes the background blur's model files from them. The image's start, `python -m app.start`, migrates, ingests, embeds what has no current vector and serves; [backend/app/AGENTS.md](backend/app/AGENTS.md) maps its code.
- `LICENSE`: the GNU AGPL, version 3, for the code, the knowledge base's texts and the pictures. Both packages name it as `AGPL-3.0-only`.
- `CHANGELOG.md`: what each release changes for the people who run and use the app, with the changes since the last under *Unreleased*.
- `SECURITY.md`: which release gets fixes, the latest alone, and how to report a vulnerability privately.
- `CONTRIBUTING.md`: the setup, the checks and the rules of a change, for a person outside the project.

Each application can be installed, run and tested from a copy of its own directory ([ADR-0001](docs/adr/0001-monorepo-layout.md)). Links in a nested `AGENTS.md` are relative to its directory. A file named in its text, such as `app/catalog/notes.py` or `src/item/itemApi.ts`, is named from its application's directory, `backend/` or `frontend/`, and a file of the part itself by its name alone.

## Architecture

- Every AI provider call goes through the backend. The frontend never contacts OpenRouter and never sees a key ([ADR-0002](docs/adr/0002-recognition-on-backend.md)).
- An account has a name, unique whatever its case, and passkeys: no password, no email ([ADR-0043](docs/adr/0043-accounts-with-passkeys-alone.md)). Every endpoint requires a sign-in except the creation's options and the creation, `POST /api/accounts/options` and `POST /api/accounts`, the two of a sign-in with a passkey, the two of a sign-in with a one-time code and the health check.
  - The creation takes the name and the sign-up password in its options, then the passkey that the device makes, which is the account's first, under the challenge that holds the name and the account's future ID. A name taken meanwhile gets 409 `name_taken`, and the frontend tells the browser to forget the passkey through the Signal API where it has one.
  - A sign-in is a device's credential: a secret that expires after 30 days, which the browser carries in an `HttpOnly` cookie, `loot_sign_in`, and a script as `Authorization: Bearer`, which wins over the cookie ([ADR-0040](docs/adr/0040-the-sign-in-in-a-cookie.md)). The creation, a passkey and a one-time code each open one and set the cookie. `DELETE /api/sign-ins/current` ends the device's sign-in, and `DELETE /api/sign-ins` all of the account's. Both, and the account's deletion, expire the cookie and answer `Clear-Site-Data: "cache"`, which drops the cached pictures.
  - The cookie is `SameSite=Lax`, `Path=/api`, and `Secure` when `BASE_URL` is `https`. Every route but the health check requires the client header, `X-Requested-With: loot-explorer`, except the three GETs that the browser loads by their URL: the thumbnail, the photo and the export. No GET changes anything.
  - A passkey of the account confirms what outlives a sign-in: a passkey's adding and removal, a code for a new device and the catalog's deletion. The request carries an assertion under a challenge of `POST /api/confirmations/options`, or gets 403 `unconfirmed`. The last passkey stays, with 409 `last_passkey`.
  - Sign-up closes once the instance has a catalog, with 403 `signup_closed`, unless `SIGNUP_PASSWORD` is set and the creation's options send it ([ADR-0014](docs/adr/0014-signup-password.md)).
  - A one-time code has sixteen characters and is stored as its SHA-256. *Add a device* in Settings gives one, `POST /api/one-time-codes`, which lives ten minutes. Whoever runs the instance prints a recovery code with `python -m app.auth.recovery_code NAME`, which lives an hour. There is no administrator and no role.
  - *Use a code* on the start screen takes the name and the code, `POST /api/sign-ins/code/options`, then the passkey that the device makes, `POST /api/sign-ins/code`, which spends the code and opens a sign-in of the device. A recovery code also ends every other sign-in of the account, and a code from Settings ends none. An unknown name and a wrong code get the same 401.
- The data lives in one directory, `DATA_DIR`: the SQLite database, `loot-explorer.db`, and `photos/` ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)). Nothing else holds state, no database server runs beside the app, and only the backend opens the database.
  - SQLite has one writer at a time. A transaction that reads what it will write takes the write lock as it begins, and no transaction stays open during a model or embedding call.
  - The knowledge base lives in the same database, searched by its vectors in numpy and its text in FTS5 ([ADR-0005](docs/adr/0005-langchain-for-search-and-the-assistant.md)).
  - A photo that no row names any more is deleted after the commit that lets go of it, at best effort, and the start deletes, before it serves, what a failure left ([ADR-0041](docs/adr/0041-photos-deleted-after-the-commit.md)).
- An account's content is stored in the clear in `DATA_DIR`: the items with their functions and vectors, the notes, the search verdicts, the Before you buy sessions, the conversation and the photos ([ADR-0039](docs/adr/0039-no-encryption-at-rest.md)). No key of the app seals it, and whoever holds the data directory, the person who runs the instance included, can read every catalog on it. The disk's encryption and an encrypting backup tool protect the directory and its copies. The searches and the queries over the content run in numpy and Python.
- An item's functions, what it can do, live in its payload, each with a vector of its own ([ADR-0022](docs/adr/0022-item-functions.md)).
- The assistant's conversation lives on the server, the older exchanges folded into a summary. A message sent again under its ID, which the chat makes, gets its stored answer and starts no run ([ADR-0024](docs/adr/0024-assistant-conversation-on-the-server.md)).
- A model names an item by its handle, such as `23K`, and a knowledge chunk by a handle of the request, such as `C1`, never by a UUID. The API and the frontend keep the UUIDs ([ADR-0019](docs/adr/0019-item-handles.md)).
- `CHAT_MODEL` runs the judge of the search for replaceable things, the extraction of the functions and the conversation's summary. The assistant and the Before you buy sessions run on it in the *Quick* mode, and on `THOROUGH_CHAT_MODEL` in the *Thorough* mode, a new account's default ([ADR-0038](docs/adr/0038-quick-and-thorough-chats.md)). Each use's prompt and reasoning effort are tuned per OpenRouter model ID, and a model without its own tuning runs on the default chat model's ([ADR-0037](docs/adr/0037-tunings-by-model.md)).
- There is one recognition model, set by `RECOGNITION_MODEL`. Neither the API nor the UI offers model selection ([ADR-0003](docs/adr/0003-single-recognition-model.md)).
- The background blur of a photo runs IS-Net in onnxruntime on the CPU, inside the image, with no provider and no credit, in a worker process that the first photo starts and that exits after a minute without one ([ADR-0044](docs/adr/0044-background-blur-by-a-model-in-the-image.md)). The person starts every run. `BACKGROUND_BLUR_MODEL` picks the model's input, `isnet-768` by default, or turns it `off`, and a blurred photo keeps its original beside it until *Restore original*.
- *Export catalog*, `GET /api/catalog/export`, is the way a catalog leaves the instance: a ZIP built as it streams, never on the disk, with no key, hash, secret or vector in it. `POST /api/catalog/import` adds an archive's items, or with `replace=true` puts them in place of the catalog's, in one transaction. The archive's format has a version: a change that an older release cannot read raises it, and an import reads the versions that `READABLE_VERSIONS` lists, today 1, 2 and 3, and refuses any other ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)).
- Dictation records in the browser, and `POST /api/transcribe` has OpenRouter transcribe the recording with `TRANSCRIPTION_MODEL`. Nothing stores the recording or its text, and no log holds them.
- The app has one origin and no CORS: the frontend calls the API by its path alone ([ADR-0033](docs/adr/0033-one-image-with-sqlite.md)). With `STATIC_DIR` set, as in the image, the backend serves the built frontend, with the site's Content Security Policy on every response. In development the dev server serves it and proxies `/api`.
  - `BASE_URL` is the address that people open. Its origin is the one that may answer a passkey's ceremony, and its host is the passkeys' relying party. The start refuses one whose host is an IP address, or that is plain `http` beyond `localhost`, since no browser makes a passkey there, and development runs on `http://localhost:5173`.
  - The API answers only under the host of `BASE_URL`, `localhost`, a name under `.localhost` or an IP address, so that a page that rebinds its DNS reaches nothing of it; the health check answers any Host. The dev server answers local names alone. Under an `https` `BASE_URL` every response carries HSTS, and the API's JSON says `Cache-Control: no-store`.
- The API contract is `backend/openapi.json`. Frontend API types are generated from it.
- LangSmith is the only tracing, through `backend/app/llm/tracing.py`, of the assistant's runs and the Before you buy turns, and only when `LANGSMITH_API_KEY` is set ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- The weather comes from Open-Meteo, free for non-commercial use, called only by the backend ([ADR-0018](docs/adr/0018-open-meteo-weather.md)). The person's location reaches it rounded to two decimals, nothing stores or logs it, and the chat credits Open-Meteo.
- Adding any new external service requires an ADR.

## Secrets

- The OpenRouter key lives only in `backend/.env`, which is local and gitignored. **Never commit, print, `cat` or log it.** Never copy it into docs, code, tests, fixtures, commit messages or agent memory.
- A sign-in's secret (`loot_…`) is a credential too. Never put one in a URL, a log line, an error message, a fixture, an export or a response's body: the server sends it only in the cookie of the response that opens a sign-in. Tests create theirs at runtime. The scan and the log filter find it by its format.
- A one-time code, a recovery code or a code for a new device, is a credential too. The command prints a recovery code once, and the body of `POST /api/one-time-codes` holds a code for a new device, shown once in its dialog. A code travels back only in the body of `POST /api/sign-ins/code/options`. No log line, error or other response holds it, the database holds only its hash, and the scan cannot find it, because it has no format of its own.
- The sign-up password (`SIGNUP_PASSWORD`) follows the same rules as the OpenRouter key. It travels only in the body of `POST /api/accounts/options`. The scan below cannot find it, because it has no format of its own.
- The LangSmith key (`LANGSMITH_API_KEY`) follows the same rules as the OpenRouter key. With it, the assistant's runs and the turns of the Before you buy sessions go to LangSmith ([ADR-0015](docs/adr/0015-langsmith-tracing.md)).
- Commit only `.env.example` files, with empty values. `VITE_*` variables are bundled into the public frontend, so they must never hold secrets.
- Before every commit, stage the changes and run this scan. It must print nothing.

  ```bash
  git grep --cached -nE 'sk-or-v1-[0-9a-f]{16,}|loot_[0-9a-f]{32}|sb_secret_[A-Za-z0-9_-]{20,}|lsv2_(pt|sk)_[A-Za-z0-9_-]{20,}|postgres(ql)?(\+[a-z0-9]+)?://[^/:@[:space:]]+:[^@[:space:]]+@'
  ```

  - It finds OpenRouter keys, sign-in secrets, LangSmith keys, and what a `backend/.env` of the release 0.1.0 may still hold: a Supabase secret key and a database URL that contains a password. `--cached` searches what the commit will contain.
  - Docs therefore write a sign-in's secret as `loot_…`, and never show a database URL with a password, not even with a placeholder.
  - The Checks workflow, `.github/workflows/checks.yml`, runs the same pattern over the tree with `-l`, so that its log names the files and never shows a secret. A change to the pattern changes both.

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
- Push `main` to `origin` without asking, once a change is committed there and its checks pass. Never push a tag and never force-push without the author's word: a tag `vX.Y.Z` publishes a release.
