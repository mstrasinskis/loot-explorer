# Roadmap

Loot Explorer is a personal inventory. It recognizes belongings in photos, lets the user review and save them, answers questions about them, and helps declutter them: it finds things that cover the same purpose, which the user may try living without. Before a purchase, it shows what the user already owns like the thing, and talks the purchase over. The app started as a browser-only SPA. This roadmap moves AI calls, and later the catalog, to a Python FastAPI backend in the same repository.

Loot Explorer is also the author's course project.

This file replaces the earlier draft `IMPLEMENTATION_PLAN.md`, which was split into this roadmap, one plan per stage, the [ADRs](adr/) and the [backlog](backlog.md) on 2026-09-23. Stage numbers changed in the split. Recognition evaluation is now Stage 2, so the draft's Stages 2–5 are now Stages 3–6. The draft's LangGraph workflow became a LangChain agent ([ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md)). The plans left the repository on 2026-10-03, when every stage was done: `git show 80d35e9:docs/plans/` lists them, each with its stage's design, commit sequence and outcome. The PRD, the original product requirements that the ADRs superseded point by point, left with them: `git show 80d35e9:docs/prd.md`.

## Principles

- **One repository, self-contained applications.** `frontend/` and `backend/` can each be installed, run and tested from a copy of their own directory, and two is not a limit: a part of the code that stands on its own may become a package or an application of its own, under the same rules. Review works by copying a directory. There is no export tooling and no separate submission architecture ([ADR-0001](adr/0001-monorepo-layout.md)).
- **The backend owns every AI call.** OpenRouter is the only AI provider. Its key stays on the server and never reaches the browser or the repository ([ADR-0002](adr/0002-recognition-on-backend.md)).
- **Only the backend touches the database.** The catalog lives in SQLite, one file in the data directory beside the photos. The browser talks only to our API, never to the database or to a provider's APIs ([ADR-0033](adr/0033-one-image-with-sqlite.md)).
- **Accounts with a name and a password, and no other personal data.** The name is one the person picks, the database holds the password only as a hash, and a sign-in's secret never appears in a URL or a log. `ENCRYPTION_KEY`, the instance's key, wraps the key that seals each catalog ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)).
- **One recognition model in production.** The backend configures it. Candidate models are compared only in the evaluation harness ([ADR-0003](adr/0003-single-recognition-model.md)).
- **LangChain for search, the assistant and the decluttering and Before you buy sessions.** LangGraph is part of it, and a feature that needs a graph may use it directly. The privacy check of a photo, recognition, the extraction of the functions, the decluttering assessment and the transcription of the dictation stay direct OpenRouter calls ([ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md)).
- **A tool that writes is explicit.** The tools of a Before you buy session only read, and of the assistant's six, one writes: `update_item`, the fields of an item that the user asked to change, on an item a tool returned in the request. The decluttering agent has two tools that write, a note the person stated and a trial the person agreed to, bound to the request's account. The app shows every write where it can be undone, and no model deletes an item ([ADR-0017](adr/0017-decluttering-with-write-tools.md)).
- **The backend's OpenAPI schema is the API contract.** The frontend generates types from it and commits them.
- **Parity before improvement.** Behavior that is being moved is ported first and changed afterwards, each in its own commit.
- **Synthetic data only.** No personal inventory data or credentials go into the repository.
- **Each new external service needs an ADR.** This covers any AI provider other than OpenRouter, and any data provider, such as a weather service.
- **Small, reviewable commits.** The directory move is a pure rename commit. Behavior changes land separately.

## Stages

| # | Stage | Status | Depends on |
|---|-------|--------|------------|
| 1 | Recognition on FastAPI | Done | — |
| 2 | Recognition evaluation and model choice | Done | 1 |
| 3a | Accounts and catalog storage: token accounts, Postgres, item model, CRUD API, seed data | Done | 1 |
| 3b | Catalog storage: account deletion | Done | 3a |
| 4 | Hybrid search, knowledge base and duplicate check (LangChain) | Done | 3a |
| 5 | Assistant chat with tools (LangChain agent) | Done | 4 |
| 6 | Release and demonstration | Done | 1–5 |
| 7 | Cloud deployment: Render and Supabase, prepared for the author to go live | Done | 1–6 |
| 8 | Decluttering: notes with their provenance, the sessions with two write tools, the trials; since then one item at a time, with its replacements found by the vectors of its functions ([ADR-0023](adr/0023-decluttering-by-item.md)) | Done | 3a, 5 |
| 9 | The self-hosted release: one image with SQLite, accounts with a name and a password under a key of the instance, releases by version ([ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md), [ADR-0035](adr/0035-releases-and-versions.md)) | In progress | 1–8 |

After Stage 1, Stages 2 and 3a can run in parallel. Stage 4 needs only 3a, because search is developed against seed data.

Stages 1 to 7 were done by 2026-09-28, and Stage 8 on 2026-10-11, from the [proposal](excess-review-proposal.md), and the decluttering gate, a pass of the smoke checks, was met by their first run on 2026-10-20 ([testing.md](testing.md#smoke-checks)). The course deliverable, due 2026-10-01, needed Stages 1, 3a, 4 and 5, and Stage 2 ran in parallel with 3a. Stage 3b was done without the daily limit, which waits in the [backlog](backlog.md#a-daily-limit-per-account). Going live waits for the gates in [backlog.md](backlog.md#gates).

## Stage 9: the self-hosted release

The app becomes open source that a person runs for themselves and a household: one image with SQLite and the photos in one data directory ([ADR-0033](adr/0033-one-image-with-sqlite.md)), accounts with a name and a password under a key of the instance ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)), and releases by version ([ADR-0035](adr/0035-releases-and-versions.md)). Of the three, the database, the image, the name and the export of the first, the accounts of the second and the releases of the last are built: the version in the two packages, the changelog and the tag `v0.1.0`, then SQLite and the data directory, then the name and the password under the instance key, then the image with the frontend served on the API's origin, then Loot Explorer as the app's one name, then the export and import of a catalog, then the version in the health check and Settings, the release script and the two workflows. What is left is the guide for the people who run an instance and the author's steps of publishing: until the author pushes the tag `v0.2.0`, no image is published.

The steps, in order. Each is a branch of its own that leaves the tests green and the documents true of what it changed:

1. **The version 0.1.0,** which is done: the license, the changelog and the three ADRs are committed, and the tag `v0.1.0` names the app before the move.
2. **SQLite in place of Postgres,** which is done: one migration, the write lock where the code locked a row, the times in UTC, the knowledge base compared in numpy and ranked with FTS5, and the tests without Docker. The cloud deployment left with the database: `render.yaml`, `SupabasePhotoStore` and the runbook.
3. **Accounts with a name and a password,** which is done: `ENCRYPTION_KEY` wraps the account keys, the password and the passkeys without the PRF sign in, the token left, sign-up closes once the instance has a catalog, and whoever runs the instance has two commands, to list the accounts and to set a new password. The start screen, Settings, the help and the security review followed.
4. **One image,** which is done: the backend serves the built frontend on the API's origin under the site's Content Security Policy, `BASE_URL` replaced the three settings of the address and CORS left, the root has its `Dockerfile`, `compose.yaml` and `.env.example`, and a start migrates, ingests and names the settings in effect.
5. **The name,** which is done: Loot Explorer in the app, the help, the documents and the names in the code, the packages and the pictures' cache among them, with no name of the database's changed. The renders of the style guide keep an earlier wordmark until the canvas draws them again ([backlog](backlog.md#the-boards-with-an-earlier-name)).
6. **Export and import** of a catalog, in Settings, which is done: *Export catalog* downloads a ZIP of `catalog.json` and the photos, unsealed, with a version of its own, and *Import* adds such an archive's items as new ones, with the notes about the person that the catalog lacks, after checking it whole within `MAX_IMPORT_BYTES`, and embeds them again.
7. **Releases,** which is done: `/api/health` answers the version and the source's address, `SOURCE_URL`, by default the repository at the version's tag, and *Version* at the end of Settings shows both; the image's labels name its version, commit, source and license; `scripts/release.py` writes a version into every file that holds it and checks a tag; `compose.yaml` names the image as a release publishes it, pulls it, and builds it from the source while no release has published one; the Checks workflow runs on every push and pull request and the Release workflow on a tag; and the root has `SECURITY.md` and `CONTRIBUTING.md`. The Checks workflow passes on `main`, and the Release workflow waits for its first tag ([backlog](backlog.md#releases-and-versions)).
8. **The install guide and the README.** The guide for the people who run an instance ([backlog](backlog.md#documentation-for-the-people-who-run-it)), and the README as the page that a visitor reads, with screenshots ([backlog](backlog.md#the-readme-as-a-portfolio-page)).
9. **Publishing,** the author's steps: the cloud's secrets ended and the history decided ([backlog](backlog.md#a-history-without-secrets)), the sources of the knowledge base ([backlog](backlog.md#the-sources-of-the-knowledge-base)), the repository made public, and the tag `v0.2.0`, which publishes the first image.

What needs the author on the way: the paid runs, which are the ingestion of the help after it changes and the smoke checks over the knowledge base's new ranking and the new accounts ([testing.md](testing.md#smoke-checks)), a try of the image on a real host, a try of the passkeys on real devices ([backlog](backlog.md#passkeys-on-real-devices)), and the first release ([backlog](backlog.md#releases-and-versions)).

## Next steps

[Stage 9](#stage-9-the-self-hosted-release) comes first. After it the [backlog](backlog.md) holds the candidates, in the order the author would take them:

1. **The quality of decluttering.** The prompts revised where a session goes wrong, the threshold of the function matches calibrated on the seed ([backlog](backlog.md#the-function-match-threshold-not-calibrated)), a check of the quality over the seed's planted targets and traps, by the brief's stopping rule, a review on a real collection, which the privacy gate governs, and an LLM judge over the sessions ([backlog](backlog.md#an-llm-judge-over-the-decluttering-journey)).
2. **An eval of the chat and its tool calls.** The smoke checks tell a broken agent from a working one. The next step is an eval that measures the answers: more conversations, follow-ups included, the tool the model should pick against the one it picked, a judge of the replies as the search eval measured retrieval, and a run per candidate chat model, so that D6 and D4 are settled by numbers. The LangSmith traces already hold every call of a run with its arguments, results and tokens, and the smoke checks trace into a project of their own, so the eval has its data ([ADR-0015](adr/0015-langsmith-tracing.md)).
3. **Editing items.** The item dialog edits every field and the photo today, through `PUT /api/items/{id}` and `PUT /api/items/{id}/photo`. What is missing is the conflict between devices, a version check on the save with `If-Match` and 409 ([backlog](backlog.md#edit-conflicts-between-devices)), recognizing one item again when its name or notes came out poorly, keeping its box ([backlog](backlog.md#recognize-one-item-again)), and the notes, the functions, the photo, the purchase date and the container edited through the assistant, whose `update_item` changes the other fields today and opens the card for these ([ADR-0017](adr/0017-decluttering-with-write-tools.md)).
4. **Comparing items.** Nothing compares items today, in the API, the tools or the UI. A comparison would be a read-only tool, `compare_items`, over the fields the item dialog already shows, price, age, cost per use, upkeep and usage, and a side-by-side view over the chat, in the place of the item dialog. It needs the ages in the tools' results first, which the backlog names among the [assistant tools](backlog.md#more-assistant-tools). The prices and the usage are there already.
5. **More functionality**, from the backlog: the daily limit per account, designed and ready to build, which now has the decluttering and Before you buy routes to cover ([backlog](backlog.md#a-daily-limit-per-account)); a summary of a long conversation, beyond the ten exchanges the server keeps ([backlog](backlog.md#a-summary-of-a-long-conversation)); the searches' vectors cached in the process when a catalog grows to thousands of items ([backlog](backlog.md#the-searches-vectors-cached-in-the-process)).

## Open decisions

The [product direction brief](product-direction.md), drafted on 2026-10-10, set the core journey: discovering functional overlap between belongings and trying life without selected items. The [proposal](excess-review-proposal.md) answered its nine open decisions, and Stage 8 built the journey, whose gate is a pass of the smoke checks.

| ID | Question | Decide before | Recommendation |
|----|----------|---------------|----------------|
| D3 | What are the privacy and legal terms for server-side storage? The PRD kept all data client-side "to avoid legal issues". | Going live, an instance that other people use. | Deferred. [backlog.md](backlog.md#privacy-and-legal-terms-d3) lists what the ADR must cover. Since Stage 3b, deletion is answered for the live data, not for backups. |

## Resolved decisions

| ID | Question | Outcome | Record |
|----|----------|---------|--------|
| D0 | When is the course deliverable due, and which stages must it include? | Due 2026-10-01, with Stages 1, 3a, 4 and 5. The Stage 4 duplicate check stays in this sprint. | This table |
| D1 | After Stage 3, is the server or IndexedDB the source of truth for the catalog? | The server. IndexedDB goes away, and there are no offline writes. | [ADR-0008](adr/0008-server-catalog.md) |
| D2 | Are confirmed item photos stored on the server or kept only in the browser? | On the server: the confirmed crops and their thumbnails. Original photos are not kept. | [ADR-0008](adr/0008-server-catalog.md) |
| D4 | Which embedding provider and model? | `voyageai/voyage-4-lite` through OpenRouter, provisionally and without an evaluation | [backlog.md](backlog.md#provisional-embedding-model-d4) |
| D5 | Which weather data provider? | Open-Meteo, chosen on 2026-09-24, retired on 2026-09-27 before any use, and chosen again on 2026-10-11 for What to wear, the assistant's fifth tool: free for non-commercial use, no key, credited in the chat. | [ADR-0018](adr/0018-open-meteo-weather.md) |
| D6 | Which chat model does the assistant use? | `openai/gpt-5.6-luna` through OpenRouter, chosen provisionally on 2026-09-25 and confirmed on 2026-09-27 by the Stage 5 checks against `google/gemini-3.7-flash` and `google/gemini-3.8-flash`: it passed all five cases at a tenth of the Gemini models' cost. | [backlog.md](backlog.md#provisional-chat-model-d6) |

## ADRs

The numbers are sequential, and a withdrawn ADR leaves a gap.

- [ADR-0001](adr/0001-monorepo-layout.md): monorepo with `frontend/` and `backend/`, open to a finer split
- [ADR-0002](adr/0002-recognition-on-backend.md): recognition runs on the backend with a server-owned OpenRouter key
- [ADR-0003](adr/0003-single-recognition-model.md): a single recognition model, chosen by evaluation
- [ADR-0004](adr/0004-agents-md.md): agent instructions live in `AGENTS.md` files, as many as the code needs
- [ADR-0005](adr/0005-langchain-for-search-and-the-assistant.md): LangChain for search and the assistant; LangGraph may be used directly; the knowledge base's store and its hybrid search are our own
- [ADR-0006](adr/0006-token-accounts.md): accounts are anonymous tokens with no personal data; superseded by [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)
- [ADR-0007](adr/0007-postgres-pgvector.md): Postgres with pgvector for the catalog and search, reachable only from the backend; superseded by [ADR-0033](adr/0033-one-image-with-sqlite.md)
- [ADR-0008](adr/0008-server-catalog.md): the server holds the catalog and its photos
- [ADR-0011](adr/0011-gemini-flash-lite-recognition.md): `google/gemini-3.5-flash-lite` stays the recognition model, chosen by the Stage 2 eval
- [ADR-0012](adr/0012-own-catalog-search-and-embeddings.md): the catalog search query and the embeddings client are our own code
- [ADR-0013](adr/0013-render-and-supabase.md): Render runs the app and Supabase holds the data in the cloud, behind a photo store interface; local development keeps its Docker database; superseded by [ADR-0033](adr/0033-one-image-with-sqlite.md)
- [ADR-0014](adr/0014-signup-password.md): a shared sign-up password, `SIGNUP_PASSWORD`, closes the sign-up
- [ADR-0015](adr/0015-langsmith-tracing.md): LangSmith traces the assistant's runs and the turns of the decluttering and Before you buy sessions when `LANGSMITH_API_KEY` is set; an instance that other people use traces nothing until the privacy decision (D3)
- [ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md): notes with a source replace the description, the tags, the material, the weight and the dimensions of an item, and hold the facts about the person and the links between items
- [ADR-0017](adr/0017-decluttering-with-write-tools.md): decluttering is a package of its own, with a second agent whose two tools write a note and a trial, authorized by the rules, the shape and the visibility; the smoke checks are its gate
- [ADR-0018](adr/0018-open-meteo-weather.md): Open-Meteo is the weather provider of What to wear, called from the backend with the person's rounded location or a place name, free for non-commercial use, credited in the chat
- [ADR-0019](adr/0019-item-handles.md): the models name an item by its handle, the account's number of the item with a check letter, such as `23K`, never by its UUID
- [ADR-0020](adr/0020-heather-and-mist.md): Heather and Mist is the app's style: semantic tokens in a light and a dark theme, Tailwind's default scales with type in even sizes and four radii, Onest self-hosted, Lucide only, WCAG 2.1 AA; the guide's checks keep the code to it
- [ADR-0021](adr/0021-before-you-buy.md): Before you buy talks a purchase over before it is made: a second recognition prompt for the things one could buy, the items nearest to the thing searched before the first turn, and a third agent with three of the assistant's read-only tools, whose sessions the chat can offer
- [ADR-0022](adr/0022-item-functions.md): every item has functions, what it can do, each a row with its source and a vector of its own, from the recognition, the person or the refresh in Settings, which asks the chat model once per item whose text it has not read
- [ADR-0023](adr/0023-decluttering-by-item.md): decluttering looks at one item at a time: its replacements by the vectors of its functions, a shortlist by rules, one structured assessment call, a session on the target, and outcomes that settle an item; the discovery and its groups are gone
- [ADR-0024](adr/0024-assistant-conversation-on-the-server.md): the server keeps the assistant's conversation, its last ten exchanges, in a table of its own, replays them to the agent as text, and answers a message sent again under its ID with its stored answer; the chat shows the conversation after a reload and clears it from the menu
- [ADR-0026](adr/0026-photo-privacy-check.md): every photo that a model recognizes, and every new photo of the photo editor, is checked for personal data first, by one call to a privacy model of its own, which answers with a decision and categories, never what it read; the check fails closed, a rejected photo goes to no other model and is stored nowhere, and its cost is shown apart
- [ADR-0027](adr/0027-periodic-jobs.md): periodic jobs run in the backend's process, at startup and at each interval, and the photos to delete go through a queue written in the transaction that lets go of them, which the request empties for its account and the periodic job for every account
- [ADR-0028](adr/0028-encryption-at-rest.md): the account's data is sealed at rest with AES-256-GCM under a random account key, which the instance key wraps ([ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)); the functions and the vectors live inside the item, the searches run in numpy, and the existing data was deleted
- [ADR-0029](adr/0029-pictures-on-the-device.md): the list of the items carries no picture but each photo's version; a thumbnail loads as it comes into view, and the browser keeps the pictures in Cache Storage by version until they change or the catalog closes on the device
- [ADR-0030](adr/0030-passkey-sign-in.md): a passkey signs in beside the token, through the PRF extension, whose bytes seal the account key once more; a sign-in is a device's credential for 30 days, in the token's format, ended one at a time or everywhere; the token stays the key of last resort, and its holder can replace it; superseded by [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)
- [ADR-0031](adr/0031-passkeys-first.md): a new catalog starts with a passkey and no token, the token is an optional backup key, and a sign-in confirms a change of the keys with a passkey; superseded by [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md)
- [ADR-0033](adr/0033-one-image-with-sqlite.md): one image runs the whole app, with SQLite and the photos in one data directory; the backend serves the frontend, the knowledge base is compared in numpy with FTS5, sign-up closes once an instance has a catalog, and Render and Supabase leave; Stage 9 builds it
- [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md): an account has a name and a password, with passkeys as an addition without the PRF, and `ENCRYPTION_KEY`, a required key of the instance, wraps the account keys; Stage 9 builds it
- [ADR-0035](adr/0035-releases-and-versions.md): a release is a semantic version, a changelog entry and a tag of the author's, which publishes the image through GitHub Actions to GitHub's container registry; the app shows its version and links to its source; Stage 9 builds it
