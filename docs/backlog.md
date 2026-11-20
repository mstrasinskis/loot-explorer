# Backlog

This file holds the open work: the gates of going live, what a self-hosted release still needs, the provisional decisions, the boards that the design canvas lacks, and the features and operations that nothing schedules. Add an entry when work is deferred, when a decision is taken provisionally, or when a known gap is accepted for now. When the work is done, record the outcome where it belongs, usually in an ADR or in [architecture.md](architecture.md), and delete the entry. Paths are relative to the repository root.

## Gates

Each entry says what it blocks. Going live on Render and Supabase, which Stage 7 prepared, is the author's step ([deployment.md](deployment.md#going-live)), and nothing goes live while an entry blocks it.

### Privacy and legal terms (D3)

- **Blocks:** going live. Stage 7 prepared the deployment on 2026-09-28, and no real data goes into the cloud until this entry is resolved. Until then, the author can accept it knowingly for a private trial with synthetic data ([deployment.md](deployment.md#going-live)).
- **Why it is open:**
  - The PRD kept all data in the browser "to avoid legal issues".
  - From Stage 3a the server stores catalogs and their photos ([ADR-0008](adr/0008-server-catalog.md)).
  - Token accounts hold no names or emails, but the data is pseudonymous rather than anonymous ([ADR-0006](adr/0006-token-accounts.md)).
- **To resolve:** write an ADR that covers:
  - what is stored, and for how long, the logs included. uvicorn's access log records client IPs next to the request paths, and from Stage 3a the paths hold item IDs. The assistant's conversation is stored too, the account's last ten exchanges with the names of the items the answers cite, until the person clears it or newer exchanges push them out ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)).
  - how deletion works in backups. Since Stage 3b, `DELETE /api/accounts/me` deletes an account with everything it owns, but a dump taken before still holds it ([architecture.md](architecture.md#accounts-and-backups)).
  - who operates the service, and where the data and its backups live. From Stage 7, Render runs the app and Supabase holds the database and the photos, both in Frankfurt ([ADR-0013](adr/0013-render-and-supabase.md)).
  - which third parties receive data: OpenRouter and the model providers behind it, from Stage 7 Render and Supabase, and from What to wear Open-Meteo, which gets the person's rounded location or a place name with the server's IP address ([ADR-0018](adr/0018-open-meteo-weather.md)). LangSmith joins them only if the cloud ever sets `LANGSMITH_API_KEY`: a trace holds the conversation and the catalog's names, so the cloud traces nothing until this entry names it ([ADR-0015](adr/0015-langsmith-tracing.md)). The dictation sends recordings of the person's voice to OpenRouter and the provider behind its model, and the server keeps none. The privacy check sends every photo, one with personal data included, to OpenRouter and to Google, the provider of `google/gemini-3.5-flash-lite`, as the recognitions do ([ADR-0026](adr/0026-photo-privacy-check.md)).
- **Until then:** demos use synthetic data only.

### Abuse and spending limits

- **Blocks:** a sign-up open to people the author does not know. Until 2026-09-29 it blocked going live, because anyone who found the Render URLs could create accounts and spend the key's credits. Since then, the cloud creates an account only for a request with the sign-up password, which Render generates, and the author gives it only to people they trust with the credits ([ADR-0014](adr/0014-signup-password.md)).
- **Why:**
  - Everyone with an account can send photos to recognition, and the server's OpenRouter key pays for each one. They can also store items and photos.
  - A decluttering start is one assessment call over at most five items and an opening turn, and nothing limits the starts; a session's turn is up to four model calls, each with the catalog ([ADR-0017](adr/0017-decluttering-with-write-tools.md), [ADR-0023](adr/0023-decluttering-by-item.md)).
  - Before you buy adds a recognition call per photo, an embedding per session and up to five model calls per turn ([ADR-0021](adr/0021-before-you-buy.md)).
  - The app bounds the pace, not the spending: an account may send 20 requests that call a model a minute, `MODEL_REQUESTS_PER_MINUTE`, so a script that keeps to it sends 28,800 a day. Each model call caps the tokens of its answer, so a call's output has a price ceiling, but not its input, which grows with the catalog in a session's prompt. The saves' embeddings count against nothing. The checks on the model output run only after a call is billed.
  - The sign-up password is shared. It cannot be revoked per person, and nothing limits the guesses at it.
- **To resolve:** nothing plans the limits beyond the pace. Stage 7 prepared a deployment without them on 2026-09-28. The daily count of the requests that call a model, per account, left Stage 3b on 2026-09-28 and waits in [A daily limit per account](#a-daily-limit-per-account) below, and the key's small prepaid balance is the hard cap on spending. A sign-up for anyone needs at least:
  - sign-up per IP address, and an invite code per person instead of the shared password
  - items and photo storage per account. The size of a request body is already capped, before the token check, and so is the upload's.
  - a daily spending budget for the server's OpenRouter key
  - 429 for each exceeded limit, as `rate_limited` answers the pace's
- **Until then:** on the author's machine, the backend binds to `127.0.0.1` ([backend/AGENTS.md](../backend/AGENTS.md)). In the cloud, the sign-up password closes sign-up, the credit limit of the cloud's own OpenRouter key caps the spending, and the password goes only to people the author trusts with the credits ([deployment.md](deployment.md#the-sign-up-password)).

## The self-hosted release

What an image for other people to run still needs, beside what [ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md) and [ADR-0035](adr/0035-releases-and-versions.md) decide, in the steps of [Stage 9](roadmap.md#stage-9-the-self-hosted-release). It compares the app with what people expect of software they host themselves. Three entries below weigh more for such a release: [Prices in another currency](#prices-in-another-currency), [A daily limit per account](#a-daily-limit-per-account) and [Passkeys on real devices](#passkeys-on-real-devices).

### A history without secrets

- **Blocks:** publishing the repository.
- **Why:** the tree holds no secret, and the history holds two: the cloud's sign-up password, in the README from commit `96d0fdb6` on, and a demo token, in commit `f188cc22` ([security review, O-9](security-review.md#o-9--low--accepted--the-demo-credentials-in-the-history)). The scan of [AGENTS.md](../AGENTS.md#secrets) reads what a commit adds, never the history.
- **Where to start:**
  - **End what the two open:** a new `SIGNUP_PASSWORD` in Render, or the cloud taken down, and the demo account deleted. After that the history holds two strings that open nothing.
  - **Then choose:** publish the history as it is, or rewrite it with `git filter-repo --replace-text`, which replaces the two strings in every commit. A rewrite gives every commit a new hash and needs a forced push, which costs nothing while the repository is private and has one author.
  - **Run a scanner over the whole history first** ([Secret scanning](#secret-scanning)).

### The sources of the knowledge base

- **Blocks:** publishing the repository.
- **Why:** the texts in `backend/knowledge/` ship in the image, and nothing says where each came from or under what terms it may be passed on.
- **Where to start:** a line of source in each document's front matter, or one statement that the author wrote them, and whether they go out under the code's license.

### Documentation for the people who run it

- **Blocks:** the first release.
- **Why:** the [README](../README.md) describes the app for somebody who reads its code, [deployment.md](deployment.md) is the runbook of one cloud and [demo.md](demo.md) a walk-through from a clone. Somebody who wants an instance finds no page written for them.
- **Where to start:**
  - **The README:** what the app does, with its pictures ([below](#the-readme-as-a-portfolio-page)), the start with Compose in a few lines, and what it does not do: one language, US dollars, OpenRouter alone, no shared catalog.
  - **What leaves an instance:** the photos, texts and recordings to OpenRouter and the model providers, the rounded location to Open-Meteo, and nothing else: no telemetry, no mail.
  - **The install guide:** Compose, the hosts of ADR-0033, HTTPS in front with Caddy or a private network, the first catalog and the sign-up password.
  - **The settings:** each one with its default, an example and what it changes, from `.env.example`.
  - **Running it:** upgrading, backing up and restoring, a forgotten password, a new instance key, and the errors that people meet first.
  - **The help in the app,** `backend/knowledge/help/`, with the new name and the new sign-in.
  - **The documents for a developer,** `AGENTS.md`, [architecture.md](architecture.md) and [testing.md](testing.md), follow the three ADRs. What was written for the course's review goes: the roadmap's stages and the README's table of what to check. The demo script stays, as the tour of the app from a clone.

### The README as a portfolio page

- **Why:** the repository is also the author's portfolio. A visitor decides on the README's first screen whether to read on, and it opens with two paragraphs of text and shows no picture of the app.
- **Where to start:**
  - **When:** after the rename and the new sign-in, so that no picture shows *Minifull* or a start screen that is gone.
  - **The pictures:** from the seed catalog, in the light theme, at a phone's width and a desktop's: the chat with an answer that cites items, the capture review, *Your things*, a decluttering session and Before you buy. One short recording of a photo becoming items. They live in `docs/screenshots/`, and a script takes them, so that a restyle takes them again.
  - **The first screen:** one line of what the app is, a picture, the start with Compose, then the features, each with its picture.
  - **Around the README:** badges of the release, the license and the checks, once [ADR-0035](adr/0035-releases-and-versions.md) gives them something to show, and the repository's description, topics and social preview on GitHub.

### Releases and versions

- **Blocks:** the first release.
- **Why:** nothing shows the app's version, no tag names a release, and no workflow builds an image. People pin an image by its version, read what a release changes before they take it, and say which one they run when something breaks.
- **Where to start:** [ADR-0035](adr/0035-releases-and-versions.md) decides it. Both packages say 0.1.0, [CHANGELOG.md](../CHANGELOG.md) has its entry, and the tag `v0.1.0` names it. Still to build: the release script, the two workflows, and the version in `/api/health` and in Settings, with the link to the source.

### A backup while the instance runs

- **Why:** ADR-0033 has a backup taken while the container is stopped. People copy a data directory on a schedule, without stopping anything, and a copy of a SQLite database in the middle of a write may not open.
- **Where to start:** a command that writes a consistent copy of the database with SQLite's online backup, for the scheduled copy to take; a restore that the install guide describes and that somebody has tried; and a line that the data directory belongs on a local disk, because SQLite's locks do not hold on a network share.

### Another provider, or local models

- **Why:** people who host for their privacy expect to point an app at models of their own, through an OpenAI-compatible address such as Ollama's. The app speaks to OpenRouter alone: its model IDs, its transcription, its embeddings, and the prices that the app shows come from its `cost` field.
- **When:** after the self-hosted release. Until then OpenRouter is the only provider, and the app has no mode without its models (ADR-0033).
- **Where to start:** an ADR, which a new external service needs anyway. It decides what the app shows where a provider gives no cost, and which models pass the strict schemas of the recognition and the privacy check.

### A catalog shared by a household

- **Why:** each account has a catalog of its own, and nothing shares one. A household expects one inventory that several people open and edit.
- **Where to start:** until it is built, a household shares one account, each person with a passkey of their own (ADR-0034). Sharing proper needs members of a catalog, and an answer to [edit conflicts between devices](#edit-conflicts-between-devices).

### Managing the people of an instance

- **Why:** ADR-0034 gives whoever runs an instance two commands, to list the accounts and to set a new password. Removing somebody's catalog takes a new password and a sign-in as them.
- **Where to start:** a command that deletes an account by its name. A screen for it needs an administrator, which ADR-0034 gives an instance none of.

### Keys for scripts

- **Why:** people automate what they host: a nightly export, a home automation that reads the catalog. With the token gone (ADR-0034), a script signs in with a person's password, and the interactive API pages at `/docs` are served to anyone who reaches the instance.
- **Where to start:** decide whether the API is for others to build on. If it is, named keys that Settings makes and revokes; if not, the image serves no `/docs`.

### The conventions of home servers

- **Why:** small things that people look for in an image, and miss here: a setting for the log's level, with lines that read without a JSON parser; the user and group that own the data directory, as `PUID` and `PGID`, on a NAS; a path under another site's address, which the app cannot be served at; and templates for the app stores of home servers.
- **Where to start:** the log's level and the README's line about a host name of its own first, the rest when somebody asks.

### The files of a public repository

- **Why:** a public repository is expected to say how to report a vulnerability, how to contribute and what support there is, and to run its checks on every change. This one has no `SECURITY.md`, no `CONTRIBUTING.md`, no issue templates and no workflow.
- **Where to start:** `SECURITY.md` with a private way to report; a short `CONTRIBUTING.md` from the commands of the two `AGENTS.md` files; the two workflows of [ADR-0035](adr/0035-releases-and-versions.md), which run the checks and publish the image; and updates of the dependencies and of the base image on a schedule.

## Provisional decisions

Each entry was decided for now and blocks nothing. It says how to settle the decision, with an eval or a check. The outcome then goes into an ADR or into [architecture.md](architecture.md), and the entry goes.

### Provisional embedding model (D4)

- **Blocks:** nothing. The author wants to revisit it together with the chat model ([D6](#provisional-chat-model-d6)).
- **Decision for now:** `voyageai/voyage-4-lite` through OpenRouter, chosen on 2026-09-24 without an evaluation.
  - OpenRouter listed it at $0.02 per million input tokens. It was released in July 2026.
  - It supports 2048, 1024, 512 and 256 dimensions. OpenRouter lists no request parameters for it, so the model's default dimension applies.
  - The Stage 4 spike confirmed a default of 1024 dimensions on 2026-09-25, so the knowledge base's column is `vector(1024)`, and the items' sealed vectors hold 1,024 values each ([ADR-0007](adr/0007-postgres-pgvector.md), [ADR-0028](adr/0028-encryption-at-rest.md)).
- **Why it is debt:**
  - The choice was not measured.
  - It is not the most common default either. That default is `openai/text-embedding-3-small`, which costs the same, has 1536 dimensions and is older.
- **To resolve:**
  - Restore the search eval from git, `git show 09f6256:backend/evals/search/` ([testing.md](testing.md#evals-in-git)), and run it with `voyageai/voyage-4-lite`, with `openai/text-embedding-3-small` as the common baseline and optionally with one stronger model.
  - Compare search recall and MRR per query class, knowledge-base recall, and the duplicate check's precision and recall.
  - Record the choice in an ADR.
- **Cost of a switch:**
  - a migration changes the column's dimension
  - every item and knowledge-base chunk is embedded again
  - the duplicate threshold is calibrated again
- **Worth trying:** a multimodal model, such as `google/gemini-embedding-2`, can embed photos as well as text. That might help the duplicate check tell similar items apart.

### Provisional chat model (D6)

- **Blocks:** nothing.
- **Decision:** `openai/gpt-5.6-luna` through OpenRouter, chosen by the author on 2026-09-25 as the first version, and confirmed on 2026-09-27 by the assistant checks, which are in git ([testing.md](testing.md#evals-in-git)).
  - OpenRouter listed it at $0.20 per million input tokens and $1.20 per million output tokens. It was released in July 2026.
  - Its reasoning can be switched off. The effort ranges from `none` to `max`, and the default is `medium`.
  - OpenRouter serves it from OpenAI, Azure and Amazon Bedrock. Bedrock serves it without structured output.
  - In the checks, it passed all five conversations, for $0.0026 a run and 5.3 seconds per answer at the median. `google/gemini-3.7-flash` passed them too, at ten times the cost and the same latency, and `google/gemini-3.8-flash` lost cases to `HTTP 504` from OpenRouter in two runs out of three.
- **Why it is still debt:**
  - The assistant checks, conversations judged by rules, ranked the candidates on cost and reliability, not on the quality of the answers, and the smoke checks only tell a broken agent from a working one.
  - On OpenRouter's τ²-bench airline, which tests tool calling on the endpoints that serve OpenRouter's traffic, it scored 70.7% at $0.009 per task on 2026-09-25, against 80.6% at $0.077 per task for `google/gemini-3.7-flash`. The checks did not show that difference; a harder question might.
- **To resolve:** an eval with more conversations, follow-ups included, and a judge of the answers, as the search eval measured the search. Nothing plans it.
- **Cost of a switch:**
  - a new `CHAT_MODEL` value
  - a run of the smoke checks on it
  - a new `REASONING_EFFORT` in `app/llm/chat.py`, when the model lacks `none`. The Gemini Flash models above have `low` as their lowest.

### Provisional recognition model

- **Blocks:** nothing.
- **Decision for now:** `google/gemini-3.5-flash-lite`, chosen by the Stage 2 eval on 2026-09-24 ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)).
- **Why it is debt:**
  - The eval has only two synthetic photos, so its outcome may not hold for other photos.
  - The top two models were close: a box score of 0.953 for the baseline against 0.944 for `google/gemini-3.8-flash`, by the golden boxes of the time. Both models have changed since.
- **To resolve:** when a model looks promising, run `evals.recognition.run` with it against the configured model and decide on its report ([testing.md](testing.md#recognition-eval)). A switch gets a new ADR, and the new default its own commit.

### The crops finer than the privacy check saw

- **Blocks:** nothing.
- **Decision for now:** the capture and Before you buy cut each item's photo from the photo as taken, while the privacy check sees the scene resized to 1,024 px, and the crops are not checked again ([ADR-0026](adr/0026-photo-privacy-check.md)).
- **Why it is debt:** a phone takes its photo at up to 4,000 px, so a small item's crop can hold four times the detail that the check saw. A pharmacy label or a parcel's address too small to read in the checked scene can be legible in the item's stored photo, or in the crop that a Before you buy session stores.
- **To resolve:** a way that keeps the detail and closes the gap, measured with the privacy eval on scenes with small print, such as:
  - the check on the scene at a larger size, such as 2,048 px, for more image tokens per check
  - one more check after the recognition, on the crops laid out as one image
  - a check only of the crops that come out much finer than the checked scene, the small items'
- **Not chosen:** cutting the crops from the checked photo closes the gap, and leaves a small item's photo only the pixels it had in the 1,024 px scene. The author keeps the detail.

### The function-match threshold not calibrated

- **Blocks:** nothing. The matches are leads, which the assessment judges and the session's page shows with their similarity.
- **Why it is open:** `FUNCTION_MATCH_THRESHOLD`, the cosine similarity from which a function of another item counts as a match of one of an item's ([ADR-0023](adr/0023-decluttering-by-item.md)), is 0.8 by a guess for the embedding model, and no run has measured it: too low, and the shortlist fills with alike wording of different capabilities; too high, and two wordings of one capability are not found.
- **To resolve:** a run over the seed that writes the nearest functions of every pair of the planted items, which the answer key in `backend/seed/README.md` lists, and of the nearest pairs outside them, as the recommendation of the decluttering checks did (`git show 09f6256:backend/evals/decluttering/recommend.py`). The author picks the threshold that keeps the planted replacements and loses the rest, and sets the default in `backend/app/config.py`, recorded in [architecture.md](architecture.md#the-target-replacements-shortlist-assessment). Then this entry goes.

### Duplicate threshold not calibrated for template version 3

- **Blocks:** nothing. The duplicate check only warns.
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Duplicate check](architecture.md#duplicate-check)) and was carried over. The captures and the results of both evals were made with the old prompt. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes. On 2026-09-28 the prompt changed once more: the size, with its minimum weights, and the volume estimate went, and the model gives only the dimensions in centimeters. The embedding template holds neither, but the capture round sees the new prompt, so the same runs cover that change too. On 2026-10-10 the prompt changed once more: the model names one to three colors instead of one, and the template, still version 2, puts them on one line. The same runs cover that change too. On 2026-10-11 notes replaced the description, the tags, the material, the weight and the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the prompt asks for three to six notes in their place, and the template, now version 3, renders the name, the category, the colors, then one line per note. The captures from before the notes read as items with one note, their description. The same runs cover that change too. On 2026-10-19 the prompt began to ask for the functions of each item ([ADR-0022](adr/0022-item-functions.md)), which the template does not hold, so the same runs cover that change too.
- **To resolve:** the author restores the search eval from git, `git show 09f6256:backend/evals/search/` ([testing.md](testing.md#evals-in-git)), runs its capture round and the eval with the current prompt, calibrates the threshold again and records it in [architecture.md](architecture.md#duplicate-check). Then this entry goes.

### The prompts of Before you buy checked only by the smoke checks

- **Blocks:** nothing in the code. Before you buy is built ([ADR-0021](adr/0021-before-you-buy.md)), and its tests run scripted turns.
- **Why it is open:** the recognition prompt of Before you buy, `build_before_you_buy_prompt()` in `backend/app/recognition/prompt.py`, the session rules in `backend/app/before_you_buy/prompt.py` and the assistant's offer of a session have run against a real model only in the smoke checks, because the runs spend credits and are the author's. The smoke checks see that each works: the offer, the recognition of a kitchen corner and a session on a black rain jacket ([testing.md](testing.md#smoke-checks)). Nothing has measured whether the prompt leaves a shop's fittings out and reads the prices from the tags, whether the opening names only the alike items among the ten nearest, or whether the agent stops at a good reason.
- **To resolve:** the author's runs. The recognition of Before you buy in the app on a few photos of products, on a shelf, on a screen and in a hand, some with a price tag, and a few sessions in the app on the seed catalog: a thing that duplicates an item, one that nothing is like, and one argued with a good reason. A prompt that needs a change gets a commit of its own, and the outcome goes into [architecture.md](architecture.md#before-you-buy). Then this entry goes.

## Design

The design canvas, the author's private claude.ai artifact, draws the main screens of the app in both themes, and the guide's [Screens](style-guide.md#screens) show its renders ([ADR-0020](adr/0020-heather-and-mist.md)).

### The boards that the canvas lacks

- **Blocks:** nothing. A screen or a state that no board draws is built from the guide's components alone, and its board then draws what the app shows.
- **What:** these screens and states of the app are not drawn yet, in either theme:
  - the start screen, with the sign-up password, the step *Your new catalog* with *Create with a passkey* and *Create with a token instead*, the new catalog's token shown once, *Sign in with a passkey* and *Your sign-in expired*
  - Settings' *Passkeys*, with the list, *Add a passkey*, the last passkey's rule and *Sign out everywhere*, and *Account* on a catalog without a token, with *Make a backup token*, and with one, *New token* and *Remove the token*, each with its confirmation and the token shown once
  - the item's editor and the photo's editor
  - the capture before its photo, while it analyses, after a failure and when it found nothing
  - the decluttering page before the first session, while a start is pending, when nothing stands out and after a failure, the list of sessions, and the session on one item with its replacements and the assessment, open, in a trial and closed; the canvas drew the groups of the earlier decluttering ([style-guide.md](style-guide.md#decluttering))
  - the chat before the first question, with its greeting, *What can you do?* and the example questions, the steps while an answer is prepared, a clarifying question, the sources, the offer to share the location with its notice, and the offer *Declutter these N things*
  - an active trial with its actions, *Needed it* and *Finish*, and the end of a trial on the desktop and with its *Extend…*
  - Settings while it loads, after a failure, with no notes and with no AI requests
  - Before you buy: the menu's item, the page without a photo, the recognition, the pick of a thing, the start, nothing found and a failure, the session with its decisions and once closed, and the chat's offer *Think it over*
  - the confirmations of a deletion
  - the catalog page, *Your things*, with its menu item: the grid with the search, the category chips and the order's menu, a name over a photo on hover, a thing without a photo, a thing open beside the grid, the loading, a failure, a view that matches nothing and the empty catalog
- **Where to start:** the canvas, with the guide's components only; then the renders of the new boards into `docs/style-guide/` and the guide's [Screens](style-guide.md#screens).
- **Done when:** the canvas has a board for each of these screens and states.

## Features

### User-funded AI through OpenRouter (BYOK)

- **Decision for now:** on 2026-10-10, the author deferred BYOK as premature optimization. Keep using the author's server-side OpenRouter key; no implementation is scheduled, and this does not block a release or remove the existing abuse and spending gates.
- **Option to revisit:** each account supplies its own OpenRouter key, potentially through [OAuth PKCE](https://openrouter.ai/docs/guides/overview/auth/oauth), which avoids manually creating and copying a key. Users still need an OpenRouter account and credits. On 2026-10-10, OpenRouter's [terms](https://openrouter.ai/terms) listed a $5 minimum credit purchase; a smaller key spending limit does not lower that purchase minimum. Recheck these terms before implementation.
- **Where to start:** an ADR covering account-scoped credentials, secure storage and revocation, and who pays for catalog embeddings, backfills and shared knowledge-base ingestion. Keep AI calls on the backend, with no automatic fallback to the author's key. BYOK would shift AI costs to users, but storage quotas, request limits and the other release gates would remain necessary.

### Recognize one item again

- **Why:** the author suggested it on 2026-09-24. The [recognition model's choice](adr/0011-gemini-flash-lite-recognition.md) rests on the boxes, because they are the slowest thing to fix by hand. When an item's name or notes come out poorly, the user could ask to recognize that one item again and keep its box.
- **Where to start:** decide what the model gets, such as the crop of the item's box. The recognition eval sends only whole photos, so this needs its own check.

### Edit conflicts between devices

- **Why:** from Stage 3a, two devices that edit the same item overwrite each other, and the last save wins without a warning.
- **Where to start:** a version check on `PUT /api/items/{id}`, such as `If-Match` with the `lastEditedTime` that the client last read, and 409 when it differs. The UI then needs a way to show the conflict and let the user choose.

### More assistant tools

- **Why:** the course asks for at least three tools. Stage 5 meets that with `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`, and What to wear added `get_weather` ([ADR-0018](adr/0018-open-meteo-weather.md)). Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`daysBetweenUses === 0`).
  - an item's age in what `search_catalog` and `list_catalog` return, now that the prompt holds the date of today when the app sends it, or a tool for one item's details. Their results already hold the price, the upkeep and the usage frequency.
- **Where to start:** after Stage 5. A new tool's account comes from the request, and one that writes follows `update_item`: only an item that a tool returned in the request, only what the user asked for, and the old value in the answer.

### A summary of a long conversation

- **Why:** the server keeps the conversation's last ten exchanges, text only, and older ones drop out ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)). A summary of the older exchanges could stand before them instead, so that a long talk keeps its start.
- **Not now:** the history is small, 20 messages at most, without the tool results of earlier turns, and a summary costs a model call per exchange that drops out. A run repeats the system prompt and its tool results in each of up to six model calls, and a summary of the history does not touch them.
- **Where to start:** a summary beside the exchanges, written by the run that drops one, and replayed before them; or LangChain's `SummarizationMiddleware` in `create_agent`, with a token threshold in place of the ten exchanges, over the same history. First, the LangSmith traces show what the history costs in a run's input against the prompt and the tools. The decluttering and Before you buy sessions replay their last ten exchanges and stay short by design, so they need no summary.

### A wrong alert for a file that is not an image

- **Why:** the Stage 6 journey review of 2026-09-27 saw that when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved. The review's other finding, the catalog opening scrolled far down after "Add N Items", went with the item list on 2026-09-28.
- **Where to start:** a second wording in `handleStartCapture` of `frontend/src/features/capture/CaptureButton.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** Stage 3b proposed a bound on the requests that call a model, per account and day, as the course's optional rate-limiting task. On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([Abuse and spending limits](#abuse-and-spending-limits)).
- **Decluttering added two kinds of runs** that the design below must cover: the start, `POST /api/decluttering/sessions`, one assessment call over at most five items and the opening turn, and the session turns, `…/{id}/messages`, each up to four model calls. The proposal put no limit on them until the validation says what the journey is worth ([excess-review-proposal.md](excess-review-proposal.md#cost)).
- **Before you buy added two more** ([ADR-0021](adr/0021-before-you-buy.md)): its recognition, `POST /api/before-you-buy/recognize`, and its session turns, `POST /api/before-you-buy/sessions`, which embeds the thing before the opening turn, and `…/{id}/messages`, each up to five model calls.
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, a decluttering turn each of its own, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/photos/check`, `POST /api/transcribe`, `POST /api/items/duplicates`, `POST /api/functions/refresh`, `POST /api/assistant/messages`, `POST /api/decluttering/sessions`, `POST /api/decluttering/sessions/{id}/messages`, `POST /api/before-you-buy/recognize`, `POST /api/before-you-buy/sessions` and `POST /api/before-you-buy/sessions/{id}/messages` with 429 and a code of its own before any model call; the per-minute limit's dependency, `within_request_limit()` in `backend/app/request_limit.py`, already sits on those eleven routes. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to `ERROR_CODES` in `src/api/errors.ts`, and its text to `userMessage()` there, which every feature shares, as it shares that of `rate_limited`.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

### Names for the form fields

- **Why:** in the cloud's check 5 of 2026-09-30 ([deployment.md](deployment.md#checks)), Chrome's DevTools listed seven issues at the info level, each "A form field element should have an id or name attribute". They break nothing, but autofill and password managers recognize a field by its name. The screenshot did not show which fields they were. In the code, the chat's textarea has neither, and Radix's `Select`, `RadioGroup` and `Slider` put a hidden native input in the form they sit in, named only by the component's `name` prop.
- **Where to start:** a `name` for the `Textarea` in `frontend/src/features/assistant/AssistantChat.tsx`, and for the Radix fields in `frontend/src/components/fields/SelectField.tsx`, `frontend/src/components/fields/ColorSelectField.tsx`, `frontend/src/features/inventory/ItemMaterialSelectField.tsx` and `frontend/src/features/inventory/DaysBetweenUsesField.tsx`. Then the Issues panel, on the chat and on a review of a photo, must list none.

### Per-note vectors

- **Why:** a note is found through its item's embedding ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the item's text renders the name, the category, the colors and one line per note, and the notes about the person are not embedded at all, because the prompts hold them whole. Two triggers would change that: notes about the person that no longer fit in a prompt, and items with so many notes that one note's signal drowns in the item's vector. Neither has fired: the seed's owner has a few dozen notes, and an item has 30 at most.
- **Where to start:** the notes' vectors sealed in the item's row beside its own and its functions', as `function_embeddings` holds those, written by the same background task, and a search of the notes for the session prompt and the assistant. Nothing is planned until a trigger fires. The functions of an item have vectors of their own ([ADR-0022](adr/0022-item-functions.md)), on the pattern this entry describes.

### Notifications when a trial ends

- **Why:** a trial ends only when the person ends it. Past its last day the card stays on the home page, and nothing tells the person outside the app. The brief left notifications undecided ([product-direction.md](product-direction.md#decisions-still-needed-before-implementation)).
- **Where to start:** the app has no push channel, no email and no scheduler. A mark on the card of a trial past its last day costs nothing. Anything beyond needs a channel, which is an external service and an ADR.

### Following an item through donation or sale

- **Why:** a trial ends with `keep` or `part`, and `part` records the decision only: the item stays in the catalog with its photo until the person deletes it ([ADR-0017](adr/0017-decluttering-with-write-tools.md)). Where it went, and for how much, is not recorded, and the brief left the disposal choices open.
- **Where to start:** a note on the item at the end of the trial, or a state of the item, such as parted with, which a start, the search and the statistics would have to respect.

### Records of individual uses

- **Why:** the catalog holds how often an item is used as one figure per item, which the recognition guesses and the person edits, and nothing records a use. Decluttering reads the figure, and a trial would be stronger with evidence of use. Usage from photos, a use recorded when the recognition sees an item again, was named in the proposal's scope as out ([excess-review-proposal.md](excess-review-proposal.md#scope)).
- **Where to start:** a `uses` table, or a note per use, and a way to record one: a button on the item, or the recognition noting an item it recognized again. The cost per use and `summarize_catalog` would then read the records.

### An LLM judge over the decluttering journey

- **Why:** the decluttering tests run on scripted model turns, and the smoke checks see only that a start over the whole seed finds a target and that its session answers; a start over a part of the catalog, or on one item, as the chat starts one, has only the API tests. Nothing measures the sessions' quality: whether the target and its replacements are plausible, whether a question changed the decision, whether a trap survived. The brief's stopping rule over the seed's planted targets and traps ([product-direction.md](product-direction.md#stopping-rule)) has no check, and the decluttering checks that read it, with their answer key, are in git ([testing.md](testing.md#evals-in-git)). The brief says that a review on a real collection decides whether the reduction decision is trustworthy, and the privacy gate governs it ([D3](#privacy-and-legal-terms-d3)).
- **Where to start:** the shape of the assistant checks in git, `git show 09f6256:backend/evals/assistant/`, over recorded sessions: cases with the seed's planted targets and traps, a judge model over the turns, and the same results folders. The real-collection review waits for D3.

### What you let go this year

- **Why:** the home renders of Heath open with a figure: the things let go this year, *14 things*, with the month's change, *+2 in October*, and a chart of the catalog's size over the year, *132 → 118* ([style-guide.md](style-guide.md#home)). It is the decluttering journey's result in one number, and the app has none of it: `GET /api/decluttering/trials` lists the active trials only, a trial that ends with `part` leaves its item in the catalog ([ADR-0017](adr/0017-decluttering-with-write-tools.md)), and a deleted item leaves no trace. The render's *0.4 m³ of space back* needs the items' volume, which left with the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), so it stays out unless they come back.
- **Where to start:** a read of the ended trials with their outcome and their day, for the count by month. The catalog's size over time needs a record of the deletions or a count kept per day. [Following an item through donation or sale](#following-an-item-through-donation-or-sale) decides what *let go* counts.

### Cost per use over the years

- **Why:** the item renders chart the cost per use from the purchase to five years on, with its drop since the first year, *−62% since year 1*, and add two figures to the price and the upkeep, in a grid of three columns: *Spent so far* and *Uses so far* ([style-guide.md](style-guide.md#the-item)). All of it comes from the item's price, upkeep, purchase date and days between uses, so the API needs no change.
- **Where to start:** `calculateCostPerUse` in `frontend/src/utils/itemCostUtils.ts`, for each year of ownership. An unknown purchase date (`-1`) has no curve, and an item never used (`daysBetweenUses === 0`) has no cost per use. *Uses so far* is an estimate from the frequency, shown with `~`, until [Records of individual uses](#records-of-individual-uses) gives a count.

### Ask about an item

- **Why:** the item renders make *Ask about it* the item's main action, the heather button at the foot before *Edit* and *Delete*, and on the desktop the composer reads *Ask about the yellow rain jacket…* while the item is open: a question about one item, without naming it ([style-guide.md](style-guide.md#the-item)). Until then the foot holds no heather button.
- **Where to start:** the simplest form puts the question to the chat with the item's name in it. A scoped form sends the item's handle with the request, so that the tools start from it ([ADR-0019](adr/0019-item-handles.md)).

### The weather line of an answer

- **Why:** the home renders open an answer that used the weather with a line of it, *Rain 9:00–16:00 · 9–12 °C · wind 6 m/s*, with the weather's icon ([style-guide.md](style-guide.md#home)). `get_weather` computes that summary in the backend, but `AssistantResponse` carries only the reply's text ([ADR-0018](adr/0018-open-meteo-weather.md)).
- **Where to start:** a `weather` field in the response, with the tool's summary when its call succeeded. The credit to Open-Meteo stays.

### Photos dropped on the composer

- **Why:** the composer of the desktop renders reads *Ask about your things, or drop photos here…*: a photo dropped on it starts its capture, as the camera button does ([style-guide.md](style-guide.md#home)).
- **Where to start:** the file handling of `frontend/src/features/capture/CaptureButton.tsx`, with one photo at first, since the capture reviews one photo.

### A capture row pointing at its marker

- **Why:** the desktop render of the capture marks a thing's marker on the photo while its row is hovered, *Point at a row to find it on the photo*, as a marker already scrolls to its row ([style-guide.md](style-guide.md#capture)).
- **The photo in view:** the review scrolls as a whole page, so the photo leaves the screen after the first rows, and the mark would go unseen. The render keeps the photo in place and scrolls the rows in a column of their own, as decluttering does on the desktop, so this feature brings that layout to the review.
- **Where to start:** a marker's look for the pointed thing in `frontend/src/features/capture/preview/CapturePhotoOverlay.tsx`, beside the larger one of *Needs a look*, and the current row of the style guide.

### A missed thing from a point on the photo

- **Why:** the desktop render of the capture says *Missed something? Click it on the photo.*: a click names a point, and the app recognizes the thing there and adds it to the review ([style-guide.md](style-guide.md#capture)).
- **Where to start:** the question of [Recognize one item again](#recognize-one-item-again), what the model gets, such as a crop around the point, and a check of its own, since the recognition eval sends whole photos.

### The decluttering matrix

- **Why:** the decluttering renders show a group as a matrix: its items against its purposes, a dot where an item serves a purpose, a total per purpose, *Bags per job*, and a guessed purpose with a question mark, which a click corrects ([style-guide.md](style-guide.md#decluttering)). The session on one item shows what the replacements cover and what they do not as chips, and each replacement's pairs of functions as lines, not as a matrix of the item's functions against its replacements.
- **Where to start:** the assessment's covered functions, each with the replacements that cover it, in `Target`, drawn as a matrix on the session's page, and a corrected dot written as a note on the item, as a session writes what the person said ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)).

### Quick answers to a session's question

- **Why:** the decluttering renders offer the likely answers to the session's question as buttons, *Yes, often*, *Rarely* and *Never* ([style-guide.md](style-guide.md#decluttering)). `DeclutteringTurn.question` is one string.
- **Where to start:** a list of answers beside the question in the turn's schema, from the session agent. A button sends its text as the person's message, so nothing else changes.

### Check-ins during a trial

- **Why:** the render of a trial's end says *You said you didn't need it at both check-ins.* ([style-guide.md](style-guide.md#the-end-of-a-trial)): the app would ask during a trial whether the item was needed, and the end would say whether it was missed. Today the person records a need with *Needed it*, which writes a note on the item, and a trial carries no count of the needs.
- **Where to start:** a count of the needs on `Trial`, which the end of a trial can use at once. The check-ins themselves need a prompt during the trial, in the app or through a channel, the question of [Notifications when a trial ends](#notifications-when-a-trial-ends).

### What Before you buy left for later

- **Why:** Before you buy was built without three parts that its design named ([ADR-0021](adr/0021-before-you-buy.md)): a list of the past sessions, which only their URLs reach now; the thing saved as an item once bought; and figures of what the person did not buy, such as the sessions closed with `skip` and the money they kept, beside [What you let go this year](#what-you-let-go-this-year).
- **Where to start:** `before_you_buy_sessions` holds the thing, its thumbnail, the outcome and the times, so the list, a `GET /api/before-you-buy/sessions` as the decluttering sessions have, and the figures need no change to the table. Saving the thing would open the item editor on the session's thing; its photo would be the thumbnail, because the session keeps no crop.

### Prices in another currency

- **Why:** the app keeps to US dollars, the author's choice of 2026-10-13: the item API stores the prices in them, recognition converts a price on a tag to them, OpenRouter bills in them, and every amount shows with the dollar sign. A person who thinks in another currency converts in their head.
- **Where to start:** decide whether an account keeps its prices in a currency of its own, which recognition, the item's editor and the prompts that quote prices would follow, or keeps US dollars and shows them at a rate. Rates from a service would be a new external service, with its ADR.

### Three steps of strictness

- **Why:** the replacements are found from `FUNCTION_MATCH_THRESHOLD` ([ADR-0023](adr/0023-decluttering-by-item.md)), one number for every account, which the author calibrates on the seed. A person whose catalog turns up too much, or too little, has no way to say so, and a number in Settings would be no way to say it either.
- **Where to start:** three steps, strict, usual and loose, kept in the browser beside the theme and sent in the body of `POST /api/decluttering/sessions`, as the chat sends the location, each a threshold around the calibrated one; the server stores nothing, and the checks run at the default. The calibration says what the steps should be, so this waits for it ([The function-match threshold not calibrated](#the-function-match-threshold-not-calibrated)).

### The functions in the embedding template

- **Why:** the item's embedding is made from its name, category, colors and notes, template version 3, and not from its functions, which have vectors of their own. In the template, the functions would give `search_catalog` and the duplicate check the capabilities too: "something to boil water" would find the kettle.
- **Where to start:** version 4 of the template in `backend/app/search/template.py`, one line per function after the notes, the backfill of each account whose token the author holds, the other accounts' items embedded again by their saves, and the duplicate threshold calibrated again ([its entry](#duplicate-threshold-not-calibrated-for-template-version-3), [architecture.md](architecture.md#item-embeddings)).

### Passkeys on real devices

- **Why:** passkey sign-in ([ADR-0030](adr/0030-passkey-sign-in.md)), the creation of a catalog with a passkey and the confirmation of a change of the keys ([ADR-0031](adr/0031-passkeys-first.md)) rest on tests with a fake authenticator and on one Playwright spec with Chromium's virtual authenticator, and nothing has run them with a real authenticator or browser:
  - **PRF on the author's devices and browsers.** As the vendors' tables stood in 2026-09: iCloud Keychain from iOS 18.4 and macOS 15, in Safari 18, Chrome 132 and Firefox 139 and later; Google Password Manager on Android, in Chrome and in Firefox 149 and later; Windows Hello from the update of 2026-02 of Windows 11 24H2 and 25H2, in Chrome and Edge 147 and Firefox 148 and later, where Chrome and Edge 146 give it at a sign-in alone. Third-party password managers differ: 1Password gives it, Dashlane and NordPass none, and Bitwarden not on every platform.
  - **The sign-in by QR code from a phone,** which gives PRF by the same tables, with iOS 18.4 or later on the phone.
  - **An export between password managers.** The Credential Exchange Format carries a passkey's PRF secret, `hmacCredentials` under `fido2Extensions`, which the importing manager must use as it is. Which managers carry it over in practice is unchecked; a passkey imported without it signs, but its PRF bytes open no seal, and its sign-in gets 401.
- **The domain:** the cloud's passkeys belong to `loot-explorer.onrender.com`, its `PASSKEY_RP_ID`, and a move to a Minifull or custom domain orphans every one of them. The token recovers from that: a sign-in with it, and a new passkey from Settings, so a catalog without a token makes a backup token first ([deployment.md](deployment.md#operations)).
- **Where to start:** in the cloud, from each of the author's devices: create a catalog with a passkey, make a backup token, confirming with the passkey, sign out, sign in with the passkey, then sign in on another device through the synced passkey and through the QR code, and add a passkey from a passkey sign-in, three prompts. A browser without PRF must make no passkey and say so. The cloud deploy of the creation and the confirmation waits for this check on at least one real device.
- **Locally, before a deploy:** `npm run dev-https` serves the dev server over HTTPS under the Mac's `.local` name, with a certificate of mkcert, so that a phone on the same network adds and uses passkeys against the local backend, with the name as its `PASSKEY_RP_ID` ([frontend README](../frontend/README.md#https-on-the-local-network)). Nothing has run it from a real phone yet: the HTTPS server, its proxy and the backend's settings were checked from the Mac, and the ceremonies with the fake authenticator.

## Operations

### The pictures opened in the browser

- **Why:** the pictures that a device keeps are unsealed there, and whoever has the device and its browser profile reads them while the catalog is open; each one also passes through Render on its first download ([ADR-0029](adr/0029-pictures-on-the-device.md)).
- **Trigger:** a device that others share, or Render's bandwidth near its cap.
- **Where to start:** the store's objects are sealed in WebCrypto's format ([ADR-0028](adr/0028-encryption-at-rest.md)), so the browser could keep the ciphertext and open it with the account key, unwrapped from the token or a sign-in as the server unwraps it. The device would then hold no image, and the pictures could come from the bucket without passing through Render. It needs the account's ID and wrapped key in the browser, the thumbnails as objects in the store beside the photos, the Supabase host in the CSP, links that stay the same from one request to the next, which a private bucket's signed links do not, a path for the directory store, and a revision of ADR-0028, ADR-0029 and the rule that the frontend calls only our API.

### The searches' vectors, cached in the process

- **Why:** the vectors are sealed, so no index in the database can serve them, and every search reads all of the account's vectors from Postgres and opens them: about 1 KB per item, so 1 MB at 1,000 items for a search by the item, and 3 MB for decluttering at three functions an item ([architecture.md](architecture.md#scalability-what-is-configured-and-what-the-architecture-allows)). Opening and comparing them takes milliseconds; the volume is the cost, in time on the wire and in the egress of Supabase's Free plan. A personal catalog of a few hundred items is far from either.
- **Trigger:** catalogs of thousands of items, or the database's egress near its cap.
- **Where to start:** a cache in the process of the account's vectors by item, still sealed, so that a dump of the process's memory holds no more than the database does, checked by a version of the account's vectors that every write of a vector bumps in the same transaction, so that a search reads the version and only the vectors that changed. A second instance keeps a cache of its own, and the version keeps them right.

### Data that no longer fits the model

- **Why:** there are no data migrations for now. A schema migration carries what a new column needs, and rows that a change leaves outside the model, such as items holding a value that left a list, are deleted, or the database recreated, in the author's environments, which hold seed and demo data. An account with such a row fails `GET /api/items`.
- **Where to start:** once a catalog is worth keeping, a value leaving a list gets a data migration that rewrites the rows holding it, in the same commit. Embedding those items again is optional: only the writers compare the text hash, and `app/search/backfill.py` renews a stale embedding, one account at a time with its token.

### Backups of the cloud's photos

- **Why:** the photos in the Supabase bucket have no backup. Supabase's database backups hold only the objects' metadata, and the runbook's dump holds only the tables ([deployment.md](deployment.md#backups)). A lost bucket loses every photo, while the items keep their thumbnails.
- **Where to start:** a command in `backend/` that lists each account's folder through the Storage API, as `SupabasePhotoStore` does when it deletes an account, and downloads the objects into the layout of `PHOTO_DIR`, to run with the dump. It spends nothing, and its tests can use the Storage fake of `backend/tests/test_supabase_photos.py`.

### Verify the database's certificate

- **Why:** `ssl=require` in the cloud's `DATABASE_URL` encrypts the connection to Supabase, but does not check the server's certificate. Someone in the network path could pose as the database and ask the backend for its password ([deployment.md](deployment.md#supabase)).
- **Where to start:** Supabase's root certificate, which its database settings offer for download, shipped in the image, and `ssl=verify-full` with asyncpg pointed at the certificate. A check against a server with a certificate of another authority would show that the connection is refused.

### Health checks in the request log

- **Why:** Render requests `GET /api/health`, the `healthCheckPath` of `render.yaml`, every five seconds, and each request writes two lines: the JSON line of `log_request` in `backend/app/main.py`, and uvicorn's access line. On 2026-09-30 the tail of the cloud's log held nothing else, so the runbook's check 9 has to search the log ([deployment.md](deployment.md#checks)).
- **Where to start:** skip both lines of a health check that answered 200, and keep those of one that failed, the case that Render's checks exist for: in `log_request`, and with a filter on uvicorn's access logger, to which `_configure_logging` in the same file already adds the token filter. The backend README's [Logs](../backend/README.md#logs) section then names the exception.

### The open findings of the security review

- **Why:** the review of 2026-10-20 fixed what it confirmed within its scope, and left the findings O-1 to O-9 in [security-review.md](security-review.md#open-findings), of which eight stay open: SR-11 closes O-5. O-1, a day's spending, is the gate [Abuse and spending limits](#abuse-and-spending-limits). O-2, the crops finer than the privacy check saw, is the entry [of its own](#the-crops-finer-than-the-privacy-check-saw), and O-9, the demo credentials in the README and the history, the author accepted. The others block nothing.
- **Where to start**, by finding:
  - **O-4:**
    - drop the JPEG comment from the thumbnail in `_make_thumbnail()` of `backend/app/catalog/photos.py`
    - re-encode a photo that `PUT /api/items/{id}/photo` stores, so that a direct client's metadata goes too
  - **O-6:**
    - log the number of the dropped handles instead of the handles
    - keep the DETAIL of a database error out of the log
  - **O-7:**
    - lock the session's row for a turn, or compare a version before its write
    - check the notes limit under the item's row lock
  - **O-8:**
    - on the author's machine: a Host check in the backend, `allowedHosts` of Vite limited to the local names, and `SIGNUP_PASSWORD` set
    - in the cloud: `Cache-Control: no-store` on the API's JSON, HSTS, and no `/docs`
- **O-3** needs a paid check with an injection case on every change of a prompt or a model. The assistant checks held one, an item whose notes carry an instruction (`git show 09f6256:backend/evals/assistant/cases.json`); the smoke checks have none.

## Repository hygiene

### Secret scanning

- **Why:** the scan in [AGENTS.md](../AGENTS.md#secrets) runs by hand before each commit, and nothing blocks a commit that skips it.
- **Where to start:** an optional pre-commit hook, for example gitleaks. It adds to the `.gitignore` rules; it does not replace them.

### The own embeddings client

- **Why:** [ADR-0012](adr/0012-own-catalog-search-and-embeddings.md) wrote `OpenRouterEmbeddings`, an `Embeddings` class of our own over `httpx`, because `OpenAIEmbeddings` drops the usage and cost that OpenRouter reports, and the usage records need both. On 2026-10-03 the author asked whether that was worth it: LangSmith traces the assistant's runs now ([ADR-0015](adr/0015-langsmith-tracing.md)), and the tokens of an embedding call might be read from a trace instead, which would let `OpenAIEmbeddings` from `langchain-openai` replace the class.
- **Where to start:** check what a trace of `search_catalog` or `search_knowledge_base` holds for the embedding call, and what `OpenAIEmbeddings` reports to its callbacks. Then weigh that against what the records need: one row per billed call for every account, in the cloud too, where nothing traces, and the cost in dollars, which OpenRouter reports per request and LangSmith prices by its own model names. The duplicate check, the save and the backfill embed outside the assistant, so they would need their usage from somewhere else. If the class stays, ADR-0012 records why. If it goes, `langchain-openai` and the `openai` SDK come in, and the usage records of the kind `embedding` need a new source.
