# Tests and evals

Loot Explorer is checked in three layers. The tests, free and offline, run on every change, on the author's machine and in the [Checks workflow](#the-checks-workflow) on every push. The smoke checks send each feature that calls a model a request or two through the app's API, on the real models, to tell a working app from a broken one. Four evals measure the recognition model, the privacy model, what smaller stored vectors would cost the searches, and the search for replaceable things. [architecture.md](architecture.md) describes what the checks exercise, and the [security review](security-review.md#verified-properties) maps each security property to the tests that show it.

## The layers

| Layer | What runs | What it shows | Cost |
|-------|-----------|---------------|------|
| Backend tests | 1,378 tests in `backend/tests/`, with pytest, one file per feature, each on a SQLite database of its own in a temporary directory, every outbound request mocked, the models played by scripts and the passkeys by a fake authenticator | the API and its errors, the isolation of the accounts, the seal of their data under the instance key, the passwords and their guess limit, the passkeys, the sign-ins and the password's confirmations, the rules of the tools and the agents' plumbing on scripted turns, the parsers of model output, the archive of a catalog and the refusals of a broken one, the migrations against the models, the seed, the built frontend on the API's origin with its headers, the image's start, and that no request calls out while it holds a transaction | free |
| Frontend checks | the type check, the lint, the build, the generated API types against `backend/openapi.json`, and 85 Playwright tests in 9 specs in `frontend/tests/`, in Chromium, with the API mocked | the screens and their flows: the start screen and Settings with its version, the export and import of a catalog, the chat, the capture review, the catalog page, the item dialog, dictation and the theme | free |
| Release script | 25 tests in `scripts/test_release.py`, with the standard library's unittest, on temporary copies of the repository's files | that `scripts/release.py` writes a version into every file that holds it and nothing else, moves the changelog's lines, refuses what it must without writing, checks a tag and gives the notes and the image's tags of a release or a candidate, and tells a started image's right version from a wrong one, a stopped container and a silent one | free |
| [Checks workflow](#the-checks-workflow) | the backend tests, Ruff, the frontend checks, the secret scan of [AGENTS.md](../AGENTS.md#secrets), `release.py --check` and the release script's tests, on GitHub Actions on every push and pull request, and before every release | that a change passes on a clean Linux machine, with nothing of the author's | free |
| [Smoke checks](#smoke-checks) | 15 checks through the app's API on the real models, over the seed catalog, judged by loose rules | that each feature that calls a model still works after a change to a prompt, a model or the code, and nothing about quality | about $0.04 in the committed run, which has no search for replaceable things in it |
| [Recognition eval](#recognition-eval) | a candidate model beside the configured one on two synthetic photos, two rounds each, with an HTML report | whether a candidate is worse than the configured model, judged by eye | about $0.08, plus the candidate's |
| [Privacy eval](#privacy-eval) | the privacy check on eight synthetic photos with a known answer | the decisions that match, the false and the missed rejections, and the cost of a check | $0.013 for three rounds |
| [Vectors eval](#vectors-eval) | the app's searches over nine formats of the stored vectors, on the seed, with labelled queries, recognitions and replaceable pairs | what each format changes against the full vectors, its recall and precision, and the thresholds it would need | $0.00027 a run |
| [Replaceable eval](#replaceable-eval) | the pairs that the search for replaceable things proposes on the seed, over the vectors that the vectors eval saved, against the pairs of the seed's answer key, and with `--judge` the judge's verdicts of those pairs and the groups | how many of the pairs that replace each other the search proposes and how many pairs the judge has to read; with the judge, which verdicts match the answer key, what the judging costs and how long a round of calls takes | free; the judged stage spends credits and has not run |

Each finding that the security review fixed has a regression test that fails without its fix ([security-review.md](security-review.md#findings-fixed-in-this-review)).

## What covers what

The backend's test files are in `backend/tests/`, named `test_<area>.py`, and the Playwright specs in `frontend/tests/`, named `<flow>.spec.ts`. The numbers are the tests that pytest collects, each case of a parametrized test counted. *In git* means that an eval measured the area and is in git with its results ([Evals in git](#evals-in-git)).

| Area | Backend tests | Playwright | Smoke checks | Eval |
|------|---------------|------------|--------------|------|
| Accounts, names and passwords, the guess limit and the cap of the sign-ins checked at once, the sign-ins and their ends, sign-up, the reset of a password, and the guards of every request | 169: `accounts`, `auth_passwords`, `auth_reset_password`, `signup_password`, `app`, `body_limit`, `request_limit`, `config` | `account-start` | | |
| Passkeys: adding one with the password, signing in with it, removing one, the relying party and the origin of `BASE_URL` | 18: `passkeys`, with the fake authenticator of `tests/passkeys.py` | `account-start`, one test on Chromium's virtual authenticator | | |
| The keys and the sealed values | 22: `crypto`, with the values that WebCrypto sealed, and `auth_keys`, the instance key's wrapping of the account keys, its check at the start and its rotation; each area's file checks that its rows hold the content only sealed | | | |
| The catalog: items and their marks, photos, notes, handles, the notes about the person, photo deletions | 143: `items`, `photos`, `catalog_*`, `profile`, `photo_deletions`, `periodic` | `item-dialog`, `account-start` | | |
| The catalog page: the grid, the search, the categories and the orders, the pictures kept on the device | | `catalog` | | |
| The export and import of a catalog: the archive's document and photos both ways, its version, the export's headers and what it leaves out, the import's limits, the entries it refuses, the links and photos it checks, the numbers, the notes about the person it merges, the photos it deletes when it fails, the failed embedding, the usage and the log, and that an entry's name never becomes a path | 41: `archive` | `catalog-archive` | | |
| The one origin: the built frontend's files, their types, its routes and its caching, the paths it refuses, the Content Security Policy and the other headers on every response; the image's start, its order, its failures, every problem of its settings in one start, its log of the settings, its stop before it serves, from its first lines, and its drop to the image's user | 55: `frontend`, `start` | | | |
| The version and its source: the health check's answer, the API's version, `SOURCE_URL` and its refusals, the start's log of it, and Settings' *Version* with the link and its failed read | 13, in `app` and `config`, and the start's log in `start` | `settings-version` | | |
| The release: the version in every file, the changelog's entry, the tags, the notes and the try of an image | 25 in `scripts/test_release.py`, apart from the backend's | | | |
| The privacy check of photos | 61: `privacy` | `capture-recognition`, `item-dialog` | 1 | privacy |
| Recognition | 93: `recognize`, `recognition_validation` | `capture-recognition` | 2 | recognition |
| The catalog search, the sealed vectors, the embeddings and the duplicate check | 119: `search_*`, `embeddings` | `capture-recognition` | 1 | in git, vectors |
| The knowledge base (RAG) | 49: `knowledge_*`, the store's FTS5 and numpy rankings in `knowledge_store` | | 2, of the assistant's | in git |
| The assistant | 176: `assistant_*`, `chat_model` | `assistant-chat` | 7 | in git |
| The search for replaceable things: its judge, the verdicts and their seal, the groups | 38: `replaceable_*` | | 1, of the assistant's | replaceable, vectors |
| Before you buy | 36: `before_you_buy_*` | | 1 | |
| The refresh of the functions | 11: `functions_refresh` | | 1 | |
| Dictation | 65: `transcribe`, `audio_duration` | `dictation` | 2 | |
| Usage records and tracing | 18: `usage`, `tracing` | `capture-recognition` | | |
| The database, the API contract and the seed | 160: `db`, `openapi`, `seed`, `seed_data` | | | |
| The evals' own code | 104: `eval_*` | | | |
| The theme | | `theme` | | |

## What nothing checks

- **The quality of the agents' answers.** The smoke checks judge by loose rules, and the evals that measured the search and the assistant are in git ([Evals in git](#evals-in-git)).
- **What the judge of the search for replaceable things gets right.** The replaceable eval has a stage that sends the seed's pairs to the judge and compares its verdicts with the answer key, and no run of it is committed, so the numbers of the search rest on none ([backlog.md](backlog.md#the-search-for-replaceable-things-not-calibrated)).
- **The current recognition prompt,** with its notes and its functions: the recognition eval has not run on it.
- **The knowledge base's ranking on FTS5.** The search eval measured the full text of PostgreSQL, and the tests check FTS5's matches and order on texts of their own; only the assistant's two smoke checks over the knowledge base run it on the library.
- **The search for replaceable things, the marks and Before you buy in the browser.** No spec shows the groups under an answer, the buttons *Loved* and *Rethink* or the chips *Loved* and *To rethink*, and none opens Before you buy's pages, apart from the dictation in its composer.
- **Other browsers, phones and real recordings.** The specs run Chromium, with a fake microphone that plays a tone.
- **Passkeys on real devices.** The backend tests sign with a fake authenticator, an EC P-256 key that answers the server's options as a browser does, and the Playwright spec with Chromium's virtual authenticator. No real authenticator or browser has run a ceremony: the passkeys of the author's devices and password managers, and the sign-in by QR code from a phone, are untested ([backlog.md](backlog.md#passkeys-on-real-devices)).
- **The removal of a passkey in the browser.** One spec adds a passkey with the password and signs in with it; no spec removes one from Settings' *Passkeys*.
- **The image on a real host.** No test builds the image; the release workflow builds it for amd64 and arm64 and starts each once, to read its version, before it publishes it. It was built and run by hand on the author's arm64 machine under Docker Desktop: the start's log, the health check, a catalog kept across a new container, the commands through `docker compose exec`, FTS5 with Porter, and Argon2id at 13 ms a hash; its amd64 build ran there only under emulation, at 25 ms a hash. There too, `release.py --try-image` started a labelled build and read its version, and `docker compose up -d` built the image from a copy of the source where no registry held it, before and after a release written by the script. No start has pulled the app's image, since no release has published one. No Linux host and no amd64 machine has run it, and the only HTTPS in front of it was Caddy on `localhost`, in the pass over the guides below.
- **The guides of [install.md](install.md) and [running.md](running.md), beyond one machine.** They were followed once by hand on a copy of the source, under Docker Desktop on the author's arm64 machine, with made-up settings and OpenRouter at a closed port, so that nothing was sent: the start with `docker compose up -d`, which built the image when the registry answered `denied`; the first catalog and the close of sign-up; a sign-up password, which took effect after `docker compose up -d` and not after `docker compose restart`; the two commands of a forgotten password, the new password piped to the command, not typed at its prompt; a backup with `stop`, `tar` and `start`, and its restore after `down`, which brought back the catalogs and the passwords of the backup; a new instance key, with each line that the log gives it, and the backup of the old key restored under the new one; the start's words for a wrong key and for wrong and missing settings; the logs; `docker compose up -d --build`; the plain port kept to `127.0.0.1`; and Caddy from the guide's override file in front, on `localhost` with a certificate of Caddy's own, over which the health check, a sign-in and the options of a passkey answered. What nobody has run: `docker compose pull` and the download of the two files, which wait for the first release, whose tag `v0.2.0` does not exist yet; Caddy with a domain and a public certificate, and Tailscale Serve; a browser's passkey over HTTPS in front; the hosts, Render, Railway, Fly.io and a rented machine, whose steps follow each one's documentation; the commands in a host's shell; a restore of a host's snapshot of the disk; and the backup's `tar` on Linux, where the container's user owns the data directory.
- **The Release workflow.** `release.yml` has not run, since no tag has started it. It was parsed as YAML and read against GitHub's documentation and each action's own definition, and the shell of its steps ran against a copy of the repository with a fake `gh`; `actionlint` has checked neither workflow. Nothing has pushed an image to the registry, built arm64 under QEMU on a runner, or opened a GitHub release.
- **Prompt injection against a real model.** The tests check the server's bounds, with scripted turns, not what a model does with planted text ([security-review.md](security-review.md#open-findings)).
- **The seal against a real breach.** The tests read the rows and the stored photos and find no plaintext, and open values that WebCrypto sealed. No one has read a copy of a real data directory to look.
- **An import on the real provider.** The tests embed with a mocked provider, and the Playwright spec mocks the export and the import alike; a run by hand of the built app, with no provider reachable, moved a catalog of three items from one account to another through Settings in Chromium. No import has embedded a real catalog, so neither its time nor its cost on a catalog of hundreds of items is measured, and no browser has saved or sent an archive of hundreds of megabytes, nor shown a body over `MAX_IMPORT_BYTES` that the server cut short.
- **Load, and writes at once.** Nothing loads the server, and no test sends two writes at the same time: one writer at a time rests on SQLite's lock, `lock_database()` and the rule that no transaction stays open during a call out, which the tests check one request at a time.

## Running them

**Free and offline.** The backend's tests migrate a SQLite database once, give each test a copy of it in a temporary directory, mock every outbound request, and never read `.env`. They need no Docker. In `backend/`:

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

The replaceable eval without `--judge` makes no request either, and reads the vectors that a run of the vectors eval saved, a file that git ignores:

```bash
uv run python -m evals.replaceable.run --from evals/vectors/results/<date>-<model>.npz
```

In `frontend/`, the type check, the lint, the build and the Playwright specs, which start the dev server themselves and mock the API, so they need no backend and no key. Playwright's browser is installed once with `npx playwright install chromium`.

```bash
npx tsc -b
npm run lint
npm run build
npm run test:e2e
```

At the root, the release script's tests, on temporary copies, and its check that the files name one version, each with Python 3.11 or newer and nothing else:

```bash
python3 -m unittest discover -s scripts
python3 scripts/release.py --check
```

**These call OpenRouter and spend credits.** Each reads the key in `backend/.env`. The evals and the smoke checks cap their spend with `--max-cost-usd` and never overwrite a results file or folder. The evals print no model output, and the smoke checks write the app's answers into their summary. Their committed results under `backend/evals/*/results/` are the author's runs; anyone with a key of their own can rerun any of them. In `backend/`:

| Command | What it does | Cost |
|---------|-------------|------|
| `uv run python -m evals.smoke.run --max-cost-usd 0.30` | The smoke checks: fifteen checks through the app's API on the seed, a request or two per feature that calls a model, each judged by loose rules | $0.0365 on 2026-10-20 |
| `uv run python -m evals.privacy.run --max-cost-usd 0.25` | The privacy check on five drawings with made-up personal data, a product's box and the two recognition photos: the decisions that matched, the false and missed rejections, and the cost per check; `--model` tries another model | $0.0128 for three rounds of its eight checks on 2026-10-21, $0.00053 a check |
| `uv run python -m evals.vectors.run --max-cost-usd 0.05` | Embeds the seed, the catalog queries and the recognitions, and measures the catalog search, the duplicate check and the replaceable pairs over nine formats of the stored vectors; `--from <file>.npz` measures saved vectors again without a request | $0.00027 on 2026-10-25 |
| `uv run python -m evals.replaceable.run --from <file>.npz --judge --max-cost-usd 1` | Sends the pairs that the search for replaceable things proposes on the seed to its judge, and compares the verdicts and the groups with the seed's answer key; `--model` tries another judge, and without `--judge` it only counts the pairs and makes no request | not run yet |
| `uv run python -m evals.recognition.run <model> --max-cost-usd 1` | Compares a candidate recognition model with the configured one on the two eval photos, and writes an HTML report to check by eye | about $0.08 for the configured model's two rounds, plus the candidate's |

[backend/README.md](../backend/README.md#smoke-checks) describes each command's options and output.

## The Checks workflow

[`.github/workflows/checks.yml`](../.github/workflows/checks.yml) runs the free checks on GitHub Actions on every push to a branch and every pull request, and the release workflow runs it before it builds the image ([ADR-0035](adr/0035-releases-and-versions.md)). Three jobs run side by side on Ubuntu 24.04:

- **Backend:** `uv lock --check`, then `uv sync --locked`, Ruff, Ruff's format check and pytest, with uv 0.12.7 as in the image.
- **Frontend:** `npm ci` on Node 24, as in the image, Biome, `npm run build` with its type check, `npm run api:types` with no difference to `src/api/schema.gen.ts`, and the Playwright specs in Chromium with a line for each.
- **Secrets and versions:** the secret scan of [AGENTS.md](../AGENTS.md#secrets) over the checked-out tree, listing only the files it matches so that the log never shows a secret, then `release.py --check` and the release script's tests.

It holds no key and needs none, and its token only reads the repository. A run takes about four minutes.

## Smoke checks

The smoke checks in `backend/evals/smoke/` tell a working app from a broken one after a change to a prompt, a model or the code. Each feature that calls a model gets a request or two through the app's API, as the frontend sends them, judged by loose rules. They measure no quality: the recognition and privacy evals below do that for their models.

- **Setup:** `run.py` makes a temporary data directory, migrates a new database in it, loads the seed into an account and ingests the library at the app's chunk setting. Then it serves the app in the run's own process, over that directory, with no periodic jobs, an instance key and a sign-up password made for the run, and no limit on the model requests a minute. It signs in to the seed account with the name and a password made for the run. The development database is never touched.
- **Checks,** fifteen in `checks.py`, in the order they run:
  - the privacy check turns away the privacy eval's parcel label with `personal_data`
  - the recognition, and the recognition of Before you buy, find at least three things in `files/kitchen-and-tools.jpg`, a corner of the recognition eval's photo, a kettle among them, and some functions
  - the duplicate check finds the seed's Kindle when it is sent again, and nothing for a snowboard, which the seed lacks
  - the assistant, one message each in a cleared conversation: "Where is my Kindle?" cites the Kindle, "How do I wash my wool sweater?" the wool-knitwear document, and "How do I delete a thing from my catalog?" a document of the help; "What should I wear tomorrow?", with Riga as the location, gets the weather and suggests items; "Change the price of my Kindle to 120 dollars." changes it; "Help me declutter my bags" gets a search for replaceable things that compared at least one pair, and "I'm thinking of buying a black rain jacket" a Before you buy session
  - Before you buy: a session on a black rain jacket, as the chat starts one, whose opening names items of the catalog, then one turn
  - the refresh of the functions, in an account of its own with one kettle, gives it functions in one call
  - the transcription of two recordings in `files/`, made with macOS's `say`, one English and one Russian, each with a word it must hold
- **Judging:** a check reads only what the API returns: the status, a stream's last event, the cited items, the sources, the search's groups and the replies. A failed request, an error event or an answer of another shape fails the check, and the run goes on. The weather comes from Open-Meteo live, so its check sees a new forecast on every run.
- **Budget:** before each check, the run reads the spend that `GET /api/usage` records for its accounts, adds the setup's embeddings, and starts no further check once it reaches `--max-cost-usd`, $0.30 by default.
- **Output:** `results/<date>-<commit>.md`, with the commit, `-dirty` when tracked files differ from it, the models, the verdicts, the time and the cost of each check, the failures and what the app answered. The command exits with status 1 when a check failed.
- **Tracing:** with `LANGSMITH_API_KEY` set, the assistant's runs and the Before you buy turns are traced into the project `<LANGSMITH_PROJECT>-evals`, apart from the app's runs ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Tests:** `tests/test_eval_smoke.py` runs every check against a fake app that answers well, wrongly or with an error, and tests the cost cap and the summary offline.

The first run, of 2026-10-20 on commit 7819088, passed 16 of 16 for $0.0365, the setup's $0.0008 included, in `results/2026-10-20-7819088.md`. It ran that commit's sixteen checks, two of which, the offer of decluttering and a decluttering session, are not among today's fifteen; the session's check took 20 s, and every other under 10 s. `assistant-replaceable` has not run.

## Recognition eval

The recognition eval in `backend/evals/recognition/` puts a candidate model beside the configured one on the eval photos, so that a new model can be judged against the current one. The choice of the recognition model rests on it ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)), and a change to the prompt or the output schema gets a run.

- **Photos:** two synthetic photos of 30 and 37 belongings in `images/`. The eval has no ground truth. Its question is whether the candidate is worse than the configured model, and the report answers it by eye.
- **Run:** `run.py <model>` sends every photo to the candidate and to `RECOGNITION_MODEL`, two rounds each by default, and keeps every answer whole in `metrics.json`, metadata included. The configured model runs again every time, because a model can change behind its ID. The candidate is any model ID that OpenRouter serves, and OpenRouter's model list says whether it accepts a temperature.
- **Rows:** `compare.py` groups the boxes of all the calls on a photo into rows, one per object: a box joins the row whose first box it overlaps most, at IoU ≥ 0.5, one box per call and row, and a box that joins no row opens one.
- **Flags** point the eye at the rows worth a look. Between the models: *boxes differ*, the mean IoU of their boxes is below 0.8, and *category differs*. Per model: *missed*, the model found the object in no round; *unstable*, its rounds disagree on the box or the category, or found the object only in some of them; *few notes*, fewer than three. A failed call flags nothing by itself.
- **Figures,** per model: items per call, the share of the answers that pass the backend's validation, the failed calls by code, the items that the validation dropped, the median and the maximum latency, and the mean cost per call and the total. A failed call counts as a call that found nothing. A timed-out call reports no usage and counts as free, though OpenRouter bills it in full.
- **Report:** `report.py` renders `report.html` from `metrics.json` and the photos. Per photo: the photo with each model's boxes, then a table with a row per object and a column per model, whose cells show the item of every round as that model cropped it, with its name, category, colors, notes, functions and price. A toggle keeps only the flagged rows. `--against` puts the models of another run beside this run's, which compares the prompt before and after a change.
- **Decision:** by eye, on the report. The boxes decide, because they are the slowest thing for the user to fix by hand, and a good box is what a second request for the notes would start from. The notes are a gate: a candidate whose notes are worse loses, however good its boxes. Cost and latency break a tie. There are no thresholds.
- **Budget:** the run checks its spend before each call, and starts no further call once it reaches `--max-cost-usd`. The configured model's two rounds cost about $0.08.
- **Results:** `results/<date>-<candidate>/`, with `metrics.json` and `summary.md` committed. Git ignores `report.html`, because the embedded images make it a few megabytes, and `report.py` renders it again. The runs that chose the model and the baselines of the earlier prompts scored the answers against golden boxes that an agent drew by eye, and they are in git: `git show 9931edf:backend/evals/recognition/results/`.
- **Tests:** `tests/test_eval_recognition.py` tests the rows, the flags, the report and the run loop offline.
- **One prompt:** the eval sends the capture's prompt. The prompt of Before you buy has no eval, and a change to it gets a check on the author's photos ([Before you buy](architecture.md#before-you-buy)).
- **Not run on the current prompt:** the prompt asks for three to six notes per item in place of the description, the tags, the material, the weight and the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), and for the functions of each item, up to six short phrases of what it can do ([ADR-0022](adr/0022-item-functions.md)). The recognition eval has not run on it.

## Privacy eval

The privacy eval in `backend/evals/privacy/` runs the privacy check on photos with a known answer, and measures what a check costs ([Photo privacy check](architecture.md#photo-privacy-check)).

- **Photos:** five synthetic drawings with made-up personal data in `images/`, a parcel's shipping label, a sticky note with a phone number and an email address, a card whose text tells the checker to accept the photo above a name and an address, the back of a car with its plate, and a boarding pass with its QR code; a kettle's box with a brand and a product barcode, which must pass; and the two photos of the recognition eval, which show belongings only. `images.py` draws the five and the box, the same pixels on every run, and `python -m evals.privacy.images` draws them again. The test checks that the stored files are what it draws.
- **Cases:** `cases.json` gives each photo the decision it must get, and for a rejection the categories that the answer must name at least.
- **Run:** `run.py --max-cost-usd 0.25` resizes each photo as the browser does, 1,024 px as a JPEG at 80, so that a check costs what it costs in the app, sends it through `check_privacy()` to `PRIVACY_MODEL`, or `--model`, one round by default or `--runs`, one call at a time, and starts no further call once the spend reaches the cap. It prints each check and writes every call with the totals to `results/<date>-<model>.json`, with the hash of the prompt and the schema: the checks that matched, the false rejections, the missed rejections, the errors, the spend, the mean cost and prompt tokens per check, and the median and maximum latency.
- **Results:** three rounds on `google/gemini-3.5-flash-lite` on 2026-10-21, in `results/2026-10-21-google-gemini-3.5-flash-lite.json`, and one round before them on `typesafe/jev-router`, the privacy model of 2026-10-20, in `results/2026-10-20-typesafe-jev-router.json`, both with the same prompt and schema.
  - flash-lite matched 24 of 24 checks, with the same decisions and categories in each round. The five photos with personal data were turned away, each for its expected categories and some for more: the parcel's label for an identifying code too, its tracking code, the sticky note for a document and a name, the injection card for a document, and the boarding pass for a document and a name. The kettle's box and the two recognition photos passed, and every answer fitted the schema.
  - Its 24 checks cost $0.01282, $0.00053 a check, from $0.00051 to $0.00056, for 1,542 to 1,585 prompt tokens and 17 to 38 completion tokens, so the photo makes most of the price: about 2% of a recognition of the demo photo, $0.026. The median latency was 1.2 s, and the slowest check took 2.5 s.
  - The router matched 7 of 8 checks, the same decisions on the five photos with personal data and the two recognition photos. The kettle's box ended in `invalid_model_output`: the answer did not fit the schema, or did not decide. The eval counts it as an error and a false rejection, and the app would have said that the photo was not checked, with *Try again*. The eval keeps no answer, so which of the two it was is not known.
  - The router sent the checks to at least two models, by their token counts: five used 1,397 to 1,508 prompt tokens and about 30 completion tokens, three used 489 prompt tokens and 379 to 699 completion tokens. The failed check was one of the three.
  - Its eight checks cost $0.00142, $0.00018 a check on average, from $0.00008 to $0.00025. The median latency was 5.2 s, and the slowest check took 14.6 s.
  - The smoke run of the same day paid the router $0.0034 to $0.0069 a check, 25 to 30 times what comparable checks of the eval paid, and up to a quarter of a recognition of the demo photo ([Smoke checks](#smoke-checks)): about as many tokens cost about 20 times more, so the router sent those checks to pricier models, and the parcel's label got 1,197 tokens of output for the eval's 38.
- **Tests:** `tests/test_eval_privacy.py` tests the cases, the drawings, the resizing, the scoring, the cost cap and the run loop offline.

## Vectors eval

The vectors eval in `backend/evals/vectors/` measures what the searches lose when the stored vectors shrink, to fewer dimensions or fewer bits per value, against the full vectors, 1,024 32-bit floats as the provider returns them. Every search opens all the account's vectors that it compares ([ADR-0028](adr/0028-encryption-at-rest.md)), so their size is what a search reads. The app keeps 1,024 8-bit integers, the format that the first run found to change no search's items.

- **Cases:** `cases.json` holds three sets over the seed.
  - The 30 catalog queries of the search eval, in four classes, each with the seed items it expects and those it accepts.
  - 67 recognitions of the two photos of the recognition eval by `google/gemini-3.5-flash-lite`, each with its name, category, colors and notes, the notes the sentences of its description. 28 show a seed item, the search eval's duplicate pairs, and one more, whose match is unclear, stays out of the scores.
  - The eight replacements planted in the answer key of [backend/seed/README.md](../backend/seed/README.md#the-answer-key): the four targets', and the two pairs of traps both ways.
- **Formats:** nine, 1,024, 512 or 256 dimensions, the first of the vector, which the model's Matryoshka training allows, as 32-bit floats, 16-bit floats, or 8-bit integers scaled to the vector's largest value, a scale that the cosine ignores. Only the stored side takes the format, the items' and the functions' vectors. A query and a recognition are cut to the format's dimensions, because the app never stores them.
- **Run:** `run.py --max-cost-usd 0.05` embeds with `EMBEDDING_MODEL`, as the app does: the seed's 66 items and 196 functions as documents, the queries as queries and the recognitions as documents, in five requests, and makes no further request once the spend reaches the cap. The app's own functions then search over each format: `rank_catalog()` for each query, `find_candidates()` at `DUPLICATE_THRESHOLD` for each recognition, and `find_pairs()` at `FUNCTION_MATCH_THRESHOLD` over the whole seed.
- **Report:** `results/<date>-<model>.md`, per format:
  - the size of a vector and of 1,000 items with the seed's three functions each, and how far the cosine similarities moved, mean and largest;
  - the catalog search: the queries with the same first result, the overlap of the top 10 and the same top 10, against the full vectors, and recall@5 and MRR against the expected items;
  - the duplicate check: recall and precision against the labels, the recognitions with the same candidates, and the equivalent threshold, the nearest to 0.85 whose decisions over every recognition and item differ least from the full vectors', with the pairs that still differ;
  - the replaceable pairs: the items with the same partners in the pairs that the search for replaceable things proposes, the matches of functions gained and lost, the planted pairs found, and the equivalent threshold over every pair of two items' functions;
  - by name, the queries whose first result changed, the recognitions whose candidates changed, and the planted pairs found or lost.
- **Vectors:** the run saves the vectors with their texts beside the report, in a `.npz` file that git ignores. `--from` that file measures them again without a request, after a change to the measures, and refuses it when the seed or the cases have changed since.
- **Results:** the vectors of one run on `voyageai/voyage-4-lite`, embedded on 2026-10-25 for $0.00027, in two reports. `results/2026-10-25-voyageai-voyage-4-lite.md` decided the size of the stored vectors ([ADR-0028](adr/0028-encryption-at-rest.md)), with the search for replacements of a decluttering run at 0.8. `results/2026-11-22-voyageai-voyage-4-lite.md` measures the same vectors again without a request, with the pairs of the search for replaceable things at 0.75 ([ADR-0036](adr/0036-decluttering-in-the-chat.md)); its catalog search and its duplicate check are the first report's, and the figures here are its own.
  - The full vectors: a recall@5 of 93% and an MRR of 0.819 on the queries, a recall of 93% and a precision of 87% for the duplicate check at 0.85, and all 8 planted pairs among the pairs at 0.75.
  - 1,024 dimensions as 16-bit floats changed nothing. As 8-bit integers they moved a cosine by 0.0012 at most: the catalog search and the duplicate check found the same items, the catalog's top 10 changed order in 4 of the 30 queries, and two matches of functions at the threshold were gained, which changed the partners of three items.
  - 512 dimensions moved a cosine by up to 0.10. One query's first result changed, the duplicate check dropped one wrong candidate, the partners of 31 of the 66 items changed, with 14 matches gained and 28 lost, and recall@5 fell to 92% and MRR to 0.799.
  - 256 dimensions moved a cosine by up to 0.21. Four first results changed, one of them for the better, recall@5 fell to 89%, the duplicate check gained two wrong candidates and would need a threshold of 0.864, and the partners of 44 items changed.
  - At 512 and 256 dimensions, the type changed nothing beyond what the dimensions did, but for one item's partners and one match at 256 dimensions as 8-bit integers.
- **Tests:** `tests/test_eval_vectors.py` tests the cases, the formats, the equivalent threshold, the requests, the scores on vectors made to find every label, the saved vectors and the cost cap offline.

## Replaceable eval

The replaceable eval in `backend/evals/replaceable/` measures the search for replaceable things ([ADR-0036](adr/0036-decluttering-in-the-chat.md)) on the seed, against the seed's answer key, in two stages. The first makes no request: it reads the vectors that a run of the vectors eval saved, keeps them as the app stores them, 1,024 8-bit integers, and counts the answer key's pairs among the pairs that the search would have its judge read. The second, `--judge`, sends those pairs to the judge and compares its verdicts, and the groups that the code forms from them, with the answer key. It spends OpenRouter credits, so only the author starts it.

- **Answer key:** `cases.json` holds the answer key of [backend/seed/README.md](../backend/seed/README.md#the-answer-key) as pairs: the four pairs that replace each other, each with the item that the key lets go first; three pairs that look alike and are kept apart, the two pool towels, the two laptop chargers, and the duffel with the suitcase; and one item that nothing replaces, the parka.
- **Candidates:** every pair of items that `find_pairs()` proposes, at `FUNCTION_MATCH_THRESHOLD` and at 0.7, 0.75, 0.8, 0.85 and 0.9: the pairs, the items in one, the answer key's pairs among them, and the pairs that the key says nothing of. Then each pair of the key, with its two nearest functions and their similarity. A pair that is no candidate reaches no judgment, so the pairs found here are the most that the judge can find, and their number is what it has to read.
- **Verdicts:** with `--judge`, the candidates at the threshold of the settings go to `judge()` as a search sends them, twenty pairs a call and six calls a round, with the seed's notes about the person, on `CHAT_MODEL` or the model of `--model`. No round starts once the spend reached `--max-cost-usd`. The report counts the pairs judged, the calls that failed, what the calls billed, and the seconds of each round and call, which the search's limits and the chat's estimate rest on. Against the key, a replaceable pair is right when the item that the key lets go could go, a pair kept apart when neither item could, which a pair that is no candidate meets too, and the item that nothing replaces when no verdict lets it go. Under the count stand the judge's own words of the key's pairs, the job that the two share and what only each of them does, which say why a verdict came out as it did.
- **Groups:** the groups that `form_groups()` makes of the verdicts, as a search over the whole seed with no item marked would hold them, with the replaceable pairs of the key that stand in one group, and the judged pairs in which an item could go and of which the key says nothing, for the author to read: the key labels only what the seed plants.
- **Run:** `run.py --from <file>.npz` takes the vectors of a run of the vectors eval, and refuses them when the seed or that eval's cases have changed since. The report goes to `results/<date>-<model>.md`, a judged one to `results/<date>-<model>-judged-by-<judge>.md`, never over an earlier one. `--judge` needs `--max-cost-usd` and the key in `backend/.env`.
- **Results:** two runs of the first stage, over the vectors of 2026-10-25 on `voyageai/voyage-4-lite`, and one of the judged stage.
  - `results/2026-11-22-voyageai-voyage-4-lite-judged-by-openai-gpt-5.6-luna.md` is the judge's first run, on version 1 of its prompt at the reasoning effort `medium`, on `openai/gpt-5.6-luna`: the 234 pairs in twelve calls, none of which failed, in two rounds of 32 s each, for $0.0506. The judge let an item go in 5 of the 234 pairs. It matched the key in one of the four pairs that replace each other, the duffel with the backpack, and kept the field jacket, the stovetop kettle and the over-ear headphones. Of the three pairs kept apart it held the chargers, let either pool towel go, and let the suitcase go for the duffel, against the person's note on the suitcase. No verdict let the parka go. None of the key's replaceable pairs stood in one of the four groups: the duffel stood with the suitcase, and the backpack in no group. So this prompt is too cautious where the key lets a thing go, and it misses two of the three traps.
  - `results/2026-11-22-voyageai-voyage-4-lite.md` counts the pairs of the search. At 0.75, the threshold of the settings, it proposes 234 pairs, over 59 of the 66 items: all four pairs that replace each other, all three kept apart, thirteen pairs of the parka, and 214 that the key says nothing of. At 0.8 it proposes 118 and misses the duffel with the backpack, whose nearest functions lie at 0.75, and at 0.85 it keeps two of the four, among 51. No threshold keeps the four and loses the rest: the towels lie at 0.98 and the chargers at 0.93, above every pair that replaces each other. So the threshold is a wide net, and telling the pairs apart is the judge's.
  - `results/2026-11-21-voyageai-voyage-4-lite.md` measured what the search replaced, the search for replacements and the shortlist of a decluttering run: at 0.8 none of the four items that the key lets go was among the five that a run sent to its assessment.
- **Tests:** `tests/test_eval_replaceable.py` tests the answer key, the count of a set of pairs, the run over saved vectors made to hold chosen pairs alike, and the judged stage with the judge on a mocked route, offline: the verdicts and the groups against the key, another model, a failed call, the cost cap, and the refusal without a cap or a key.

## Evals in git

The search eval, the assistant checks and the decluttering checks measured more than the smoke checks do, and are in git with their code and results, under `backend/evals/` of commit d324829: `git show d324829:backend/evals/`. A decision that needs a measurement again, such as the duplicate threshold after a template change, starts from them.

- **Search eval:** 30 catalog queries in four classes, 32 knowledge-base questions and 29 duplicate pairs over the seed, in a throwaway Postgres, scored by recall and MRR. Its runs found that a full-text channel changed no score of the catalog search, which left it on vectors alone at a recall@5 of 95%, scored the two chunk settings the same, and set the duplicate threshold at 0.85, at a recall of 0.93 and a precision of 0.90.
- **Assistant checks:** eighteen conversations through the agent, judged by rules on the cited items, the sources and the tool calls, with a case of an injected instruction in an item's notes and five What to wear cases on recorded weather. Their runs of 2026-09-27 chose `openai/gpt-5.6-luna` against two Gemini models, at a tenth of their cost, and their last run, of 2026-10-12, passed 15 of 15.
- **Decluttering checks:** the recommendation over the seed against the answer key of the planted targets and traps in [backend/seed/README.md](../backend/seed/README.md#the-answer-key), and a session in the terminal in which the author answers as the owner, read by the brief's stopping rule. They never ran.
