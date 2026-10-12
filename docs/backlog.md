# Backlog

This file holds the open work: the gates of going live, the provisional decisions, the restyle to Heath with its tasks in order, and the features and operations that nothing schedules. Add an entry when work is deferred, when a decision is taken provisionally, or when a known gap is accepted for now. When the work is done, record the outcome where it belongs, usually in an ADR or in [architecture.md](architecture.md), and delete the entry. Paths are relative to the repository root.

## Gates

Each entry says what it blocks. Going live on Render and Supabase, which Stage 7 prepared, is the author's step ([deployment.md](deployment.md#going-live)), and nothing goes live while an entry blocks it.

### Privacy and legal terms (D3)

- **Blocks:** going live. Stage 7 prepared the deployment on 2026-09-28, and no real data goes into the cloud until this entry is resolved. Until then, the author can accept it knowingly for a private trial with synthetic data ([deployment.md](deployment.md#going-live)).
- **Why it is open:**
  - The PRD kept all data in the browser "to avoid legal issues".
  - From Stage 3a the server stores catalogs and their photos ([ADR-0008](adr/0008-server-catalog.md)).
  - Token accounts hold no names or emails, but the data is pseudonymous rather than anonymous ([ADR-0006](adr/0006-token-accounts.md)).
- **To resolve:** write an ADR that covers:
  - what is stored, and for how long, the logs included. uvicorn's access log records client IPs next to the request paths, and from Stage 3a the paths hold item IDs.
  - how deletion works in backups. Since Stage 3b, `DELETE /api/accounts/me` deletes an account with everything it owns, but a dump taken before still holds it ([architecture.md](architecture.md#accounts-and-backups)).
  - who operates the service, and where the data and its backups live. From Stage 7, Render runs the app and Supabase holds the database and the photos, both in Frankfurt ([ADR-0013](adr/0013-render-and-supabase.md)).
  - which third parties receive data: OpenRouter and the model providers behind it, from Stage 7 Render and Supabase, and from What to wear Open-Meteo, which gets the person's rounded location or a place name with the server's IP address ([ADR-0018](adr/0018-open-meteo-weather.md)). LangSmith joins them only if the cloud ever sets `LANGSMITH_API_KEY`: a trace holds the conversation and the catalog's names, so the cloud traces nothing until this entry names it ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Until then:** demos use synthetic data only.

### Abuse and spending limits

- **Blocks:** a sign-up open to people the author does not know. Until 2026-09-29 it blocked going live, because anyone who found the Render URLs could create accounts and spend the key's credits. Since then, the cloud creates an account only for a request with the sign-up password, which Render generates, and the author gives it only to people they trust with the credits ([ADR-0014](adr/0014-signup-password.md)).
- **Why:**
  - Everyone with an account can send photos to recognition, and the server's OpenRouter key pays for each one. They can also store items and photos.
  - The decluttering discovery reads the whole catalog, or the part the chat named, on each run, and nothing limits the runs; a session's turn is up to four model calls, each with the catalog ([ADR-0017](adr/0017-decluttering-with-write-tools.md)).
  - The app bounds neither the number of requests nor the spending. The checks on the model output run only after a call is billed.
  - The sign-up password is shared. It cannot be revoked per person, and nothing limits the guesses at it.
- **To resolve:** nothing plans these limits. Stage 7 prepared a deployment without them on 2026-09-28. The daily count of the requests that call a model, per account, left Stage 3b on 2026-09-28 and waits in [A daily limit per account](#a-daily-limit-per-account) below, and the key's small prepaid balance is the hard cap on spending. A sign-up for anyone needs at least:
  - sign-up per IP address, and an invite code per person instead of the shared password
  - items and photo storage per account. The upload size is already capped.
  - a daily spending budget for the server's OpenRouter key
  - 429 for each exceeded limit
- **Until then:** on the author's machine, the backend binds to `127.0.0.1` ([backend/AGENTS.md](../backend/AGENTS.md)). In the cloud, the sign-up password closes sign-up, the credit limit of the cloud's own OpenRouter key caps the spending, and the password goes only to people the author trusts with the credits ([deployment.md](deployment.md#the-sign-up-password)).

## Provisional decisions

Each entry was decided for now and blocks nothing. It says how to settle the decision, with an eval or a check. The outcome then goes into an ADR or into [architecture.md](architecture.md), and the entry goes.

### Provisional embedding model (D4)

- **Blocks:** nothing. The author wants to revisit it together with the chat model ([D6](#provisional-chat-model-d6)).
- **Decision for now:** `voyageai/voyage-4-lite` through OpenRouter, chosen on 2026-09-24 without an evaluation.
  - OpenRouter listed it at $0.02 per million input tokens. It was released in July 2026.
  - It supports 2048, 1024, 512 and 256 dimensions. OpenRouter lists no request parameters for it, so the model's default dimension applies.
  - The Stage 4 spike confirmed a default of 1024 dimensions on 2026-09-25, so the columns are `vector(1024)`. Above 2,000 dimensions, an HNSW index would need `halfvec` ([ADR-0007](adr/0007-postgres-pgvector.md)).
- **Why it is debt:**
  - The choice was not measured.
  - It is not the most common default either. That default is `openai/text-embedding-3-small`, which costs the same, has 1536 dimensions and is older.
- **To resolve:**
  - Run the Stage 4 eval with `voyageai/voyage-4-lite`, with `openai/text-embedding-3-small` as the common baseline and optionally with one stronger model.
  - Compare search recall and MRR per query class, knowledge-base recall, and the duplicate check's precision and recall.
  - Record the choice in an ADR.
- **Cost of a switch:**
  - a migration changes the column's dimension
  - every item and knowledge-base chunk is embedded again
  - the duplicate threshold is calibrated again
- **Worth trying:** a multimodal model, such as `google/gemini-embedding-2`, can embed photos as well as text. That might help the duplicate check tell similar items apart.

### Provisional chat model (D6)

- **Blocks:** nothing.
- **Decision:** `openai/gpt-5.6-luna` through OpenRouter, chosen by the author on 2026-09-25 as the first version, and confirmed on 2026-09-27 by the [assistant checks](architecture.md#assistant-checks).
  - OpenRouter listed it at $0.20 per million input tokens and $1.20 per million output tokens. It was released in July 2026.
  - Its reasoning can be switched off. The effort ranges from `none` to `max`, and the default is `medium`.
  - OpenRouter serves it from OpenAI, Azure and Amazon Bedrock. Bedrock serves it without structured output.
  - In the checks, it passed all five conversations, for $0.0026 a run and 5.3 seconds per answer at the median. `google/gemini-3.7-flash` passed them too, at ten times the cost and the same latency, and `google/gemini-3.8-flash` lost cases to `HTTP 504` from OpenRouter in two runs out of three.
- **Why it is still debt:**
  - The checks are fifteen conversations, judged by rules. They tell a broken agent from a working one and rank the candidates on cost and reliability, but not on the quality of the answers.
  - On OpenRouter's τ²-bench airline, which tests tool calling on the endpoints that serve OpenRouter's traffic, it scored 70.7% at $0.009 per task on 2026-09-25, against 80.6% at $0.077 per task for `google/gemini-3.7-flash`. The checks did not show that difference; a harder question might.
- **To resolve:** an eval with more conversations, follow-ups included, and a judge of the answers, as the Stage 4 eval measures the search. Nothing plans it.
- **Cost of a switch:**
  - a new `CHAT_MODEL` value
  - the Stage 5 checks run again
  - a new `REASONING_EFFORT` in `app/llm/chat.py`, when the model lacks `none`. The Gemini Flash models above have `low` as their lowest.

### Provisional recognition model

- **Blocks:** nothing.
- **Decision for now:** `google/gemini-3.5-flash-lite`, chosen by the Stage 2 eval on 2026-09-24 ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)).
- **Why it is debt:**
  - The eval has only two synthetic photos, so its outcome may not hold for other photos.
  - The top two models were close: a box score of 0.953 for the baseline against 0.944 for `google/gemini-3.8-flash`, by the golden boxes of the time. Both models have changed since.
- **To resolve:** when a model looks promising, run `evals.recognition.run` with it against the configured model and decide on its report ([architecture.md](architecture.md#recognition-eval)). A switch gets a new ADR, and the new default its own commit.

### Duplicate threshold not calibrated for template version 3

- **Blocks:** nothing. The duplicate check only warns.
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Duplicate check](architecture.md#duplicate-check)) and was carried over. The captures and the results of both evals were made with the old prompt. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes. On 2026-09-28 the prompt changed once more: the size, with its minimum weights, and the volume estimate went, and the model gives only the dimensions in centimeters. The embedding template holds neither, but the capture round sees the new prompt, so the same runs cover that change too. On 2026-10-10 the prompt changed once more: the model names one to three colors instead of one, and the template, still version 2, puts them on one line. The same runs cover that change too. On 2026-10-11 notes replaced the description, the tags, the material, the weight and the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the prompt asks for three to six notes in their place, and the template, now version 3, renders the name, the category, the colors, then one line per note. The captures from before the notes read as items with one note, their description. The same runs cover that change too.
- **To resolve:** the author runs, in `backend/`, `uv run python -m evals.search.capture` and `uv run python -m evals.search.run` with the new prompt, calibrates the threshold again and records it in [architecture.md](architecture.md#duplicate-check). Then this entry goes.

### The decluttering gate

- **Blocks:** nothing in the code. The journey is built ([ADR-0017](adr/0017-decluttering-with-write-tools.md)), and the author's judgment of it waits.
- **Why it is open:** the brief set a stopping rule for the assisted reviews on the synthetic collection ([product-direction.md](product-direction.md#stopping-rule)), and the proposal made them the gate of the discovery, the sessions and the trials ([excess-review-proposal.md](excess-review-proposal.md#the-synthetic-collection-and-the-gate)). The runs spend credits and are the author's, so the steps were built without waiting for them, and no run is recorded. The prompts in `backend/app/decluttering/prompts.py` rest on no measured run.
- **To resolve:** in `backend/`, `uv run python -m evals.decluttering.discover --today 2026-07-15`, then `uv run python -m evals.decluttering.chat <group>` for up to five proposed groups, answering as the owner from `backend/seed/profile.json` and the answer key in `backend/seed/README.md`. Judge the stopping rule with the run's `summary.md` and the transcripts, fill in the capture points of each session, commit the results folder and record the outcome in [architecture.md](architecture.md#decluttering-checks). If the rule says revise, the prompts change, each in a commit of its own, and the checks run again; if it says stop, ADR-0017 records why and the journey is rethought. Then this entry goes.
- **Not covered:** a run over a part of the catalog, as the chat starts one. `evals.decluttering.discover` reads the whole seed, and the API tests check the chosen items and the line that tells the model about them. A scoped check against the answer key's bags would be a flag of that command, if the gate's runs call for it.

## Restyle to Heath

The tasks that move the app to Heather and Mist ([style-guide.md](style-guide.md), [ADR-0020](adr/0020-heather-and-mist.md)), in their order. The [rename to Minifull](#rename-to-minifull) comes first, in commits of its own. Tasks 1 to 3 follow, one after another. Task 4 draws what a screen's task needs, before that task starts. The screens, tasks 5 to 11, may then go in any order. Task 12 brings back the light theme once every screen is done, and task 13 clears what is left.

What holds for every task:

- **A restyle changes the look, never the behaviour,** but for the one change that the author decided, in [Heath 9](#heath-9-decluttering). Every control, state and `data-test-id` of the app stays, also where the canvas leaves it out, and a control that moves keeps its ID. What the renders show beyond the app's data is a feature in [Features](#features), never part of a task.
- **The dark theme stays fixed until task 12.** A task checks its screens against the dark renders, and against the light ones with the `dark` class removed in the browser's tools.
- **Done when:** the screens match their renders as far as the guide's rules allow; the guide's [checks](style-guide.md#checks) print nothing for the files the task touched; `npm run lint`, `npx tsc -b` and `npm run build` pass in `frontend/`; and the specs that cover the screens pass. A spec that a moved control breaks is updated in the same task, with its coverage kept.
- **Then** the documents lose any statement that the task made wrong, such as where a control sits: `frontend/AGENTS.md`, the main scenario of the [README](../README.md) and [demo.md](demo.md). The task's entry goes.

### Rename to Minifull

- **What:** the app's name is Minifull, with the tagline *Rethink your stuff.*, and the name changes wherever a person reads it:
  - the interface: the header, the start screen, the messages that name the server, the capture's hint, the label that a password manager saves with a new token, the `<title>` of `index.html`, and the manifest's `name` and `short_name`
  - the API's title in `openapi.json`, and `APP_TITLE` in `backend/app/llm/openrouter.py`, the app's name on OpenRouter
  - the assistant's system prompt, which names the app
  - the documents, the `AGENTS.md` files and the READMEs
  - the names that hold no data: the packages `loot-explorer-app` and `loot-explorer-backend`, which become `minifull-app` and `minifull-backend`, and the image's tag and user
- **What stays,** by the author's choice: the names that tokens, data or a deployment depend on.
  - The tokens' prefix `loot_`, and with it the token's checks in the backend and the frontend and the secret scan.
  - The cloud: the Render services `loot-explorer` and `loot-explorer-api` with their addresses, so `render.yaml` and the policy's `connect-src` too, and the bucket `loot`.
  - The local database's role, database and Compose project, so that no database is created again; the client header `X-Requested-With: loot-explorer`, which the site and the API would have to change at once; the LangSmith project; and the repository's name.
  - Changing one of them is a task of its own, with its migration or its deployment.
- **Where to start:** `git grep -n -i loot`, and of its lines, those that name the app for a reader. The wordmark is *minifull*, in lower case, and the name in a sentence is *Minifull*. The tagline belongs to the logo, never to a sentence.
- **Done when:** `git grep -i 'loot explorer'` prints nothing, and `git grep -i loot` finds only the names that stay; the backend's tests and Ruff pass, and so do `npm run lint`, `npx tsc -b`, `npm run build` and the specs. The assistant's prompt changes only in the name, and whether its paid checks run again is the author's call.

### Heath 1: tokens, fonts and icons

- **What:**
  - The guide's tokens in `frontend/src/index.css`: the `:root` and `.dark` blocks, the new mappings in `@theme inline`, the utilities `bg-heather` and `bg-heather-soft`, and the base focus rule. shadcn's `--radius` with its steps, the sidebar and chart tokens, which nothing uses, the slate values of `:root.dark` and the body's own colours go.
  - The `theme-*` classes point at the tokens, so that every screen takes Heath's dark greys at once: `theme-page` at `bg-background text-foreground`, `theme-surface` at `bg-card`, `theme-heading` at `text-foreground`, and `theme-muted-text` and `theme-subtle-text` at `text-muted-foreground`.
  - Onest: `npm install @fontsource/onest`, its weights 400 and 500 imported in `src/main.tsx`, and `--font-heading` as the guide sets it.
  - Lucide in place of Heroicons, by the guide's names, in the nine files that import `@heroicons/react`, which then leaves `package.json`.
  - The `theme-color` of `index.html` and the colours of `public/manifest.webmanifest` take the dark background, `#17171A`.
- **Where to start:** the guide's [token block](style-guide.md#tokens), which is the code, and its [icons](style-guide.md#icons).
- **Done when**, beyond the common rules: the app looks as before but for the greys, the headings' font and the icons, still in the dark theme.

### Heath 2: primitives and fields

- **What:** the primitives of `frontend/src/components/ui/`, restyled in place, and the fields of `frontend/src/components/fields/` follow the guide's [components](style-guide.md#components): the button's sizes and roles, the heather one among them, the input, the textarea, the select, the checkbox, the slider, the badge as the chips, the card, the dialog, the alert as a failure in text, and the tooltip; `SegmentedControl`, `OptionSlider`, `TextField`, `TextListField`, `SelectField`, `CheckboxField` and `FieldShell`. A primitive's classes and variants change to the guide's, and its structure and behaviour stay as shadcn generated them. `npx shadcn add switch dropdown-menu sheet` brings the three primitives that the design needs, which import from the `radix-ui` package that the app already has, and this task restyles them too. `radio-group`, which nothing renders, is deleted, as `frontend/AGENTS.md` asks of an unused primitive.
- **Where to start:** the Settings and capture renders, which show most of them.
- **Done when**, beyond the common rules: every screen still works, and all four specs pass.

### Heath 3: the shell

- **What:**
  - `AppHeader`: the logo's mark and the wordmark *minifull* on the left, followed on the desktop by the page's name after a slash, and the ⋮ menu on the right, a `dropdown-menu` with *Declutter* and *Settings* and the current page's item marked. The IDs `decluttering-link` and `settings-link` move to the menu's items. On the phone, an inner page shows a back button and its title instead.
  - The logo's mark as a component, in CSS as the canvas draws it, and `public/favicon.svg`, Vite's bolt, replaced by an SVG of the mark, which the manifest uses too.
  - `PageBlock` and `ContentSection`: the page's gutters and columns, and a section's heading in Small, without its small caps.
  - `AppDialog`, `LoadError` and `BackLinkButton` as the guide's dialog, failure and icon button.
- **Where to start:** the menu renders and [logo.png](style-guide/logo.png); the canvas's board R1 holds the mark's CSS.

### Heath 4: draw what the canvas lacks

- **What:** the canvas draws the main screens, and these screens and states of the app are not drawn yet, in either theme:
  - the start screen, with the sign-up password and the new catalog's token shown once
  - the item's editor and the photo's editor
  - the capture while it analyses, after a failure and when it found nothing
  - the decluttering page before the first analysis, while a run is pending and after a failure, the list of sessions, a group while its session starts, and a closed session
  - the chat before the first question, the steps while an answer is prepared, a clarifying question, the sources, the offer to share the location with its notice, and the offer *Find excess among these N items*
  - an active trial with its actions, *Needed it*, *Extend* and *Finish*
  - the confirmations of a deletion
- **Where to start:** the canvas, with the guide's components only; then the renders of the new boards into `docs/style-guide/` and the guide's [Screens](style-guide.md#screens).
- **Done when:** each screen's task has its boards before it starts.

### Heath 5: home

- **What:** `/` as the home renders:
  - the chat, `AssistantChat` and `AssistantMessage`: the person's bubble, the answer as text, the cited items as photos, the footer line with the credit, the tool calls and the price, and the thinking line with the steps above it
  - the composer at the foot, with the camera: the floating **+** of `CaptureButton` moves into it and keeps `home-add-item-button`; on the desktop, the camera is the pill *Add from a photo*
  - the trials above the chat, `TrialCards` and `TrialCard`, as rows: an active trial with its actions as task 4 draws them, and a trial whose last day has come as *N days without it, done*, with *How did it go*, which opens its end (task 6). That row is the mark that [Notifications when a trial ends](#notifications-when-a-trial-ends) says costs nothing.
- **Where to start:** the home renders; `frontend/src/features/assistant/`, `TrialCards.tsx` and `TrialCard.tsx` in `frontend/src/features/decluttering/`, and `frontend/src/features/capture/CaptureButton.tsx`; `tests/assistant-chat.spec.ts`.
- **Not here:** the figure of what was let go, the weather line and the dropped photos, which are features.

### Heath 6: the end of a trial

- **What:** a trial whose last day has come opens a screen of its own, as the trial's renders show: the item, the days without it, and the decision, *Let it go* for `part` and *Bring it back* for `keep`, through `POST /api/decluttering/trials/{trial_id}/end`, and *Extend* as today. The line under the title says only what the app knows; the render's *You didn't miss it* needs the [check-ins](#check-ins-during-a-trial).
- **Where to start:** the *Finish* mode of `frontend/src/features/decluttering/TrialCard.tsx`, which does the same inline today; a route of its own or a sheet over the home page.

### Heath 7: the item

- **What:** `ItemDialog` and `ItemDetail` as the item renders: a bottom sheet on the phone and a panel beside the chat on the desktop, with the paging, the photo, the name and its line of category, colours and the container it is stored in, the cost per use as the Figure, the item's other figures in a grid, the notes, and *Edit* and *Delete* at the foot. The frequency reads *Worn* for clothing and footwear and *Used* for the rest. `ItemEditDialog` and `PhotoEditDialog` as task 4 draws them.
- **Where to start:** `frontend/src/features/inventory/`; `tests/item-dialog.spec.ts`.
- **Not here:** the chart of the cost per use with *Spent so far* and *Uses so far*, and *Ask about it*, which are features. Until *Ask about it* exists, the foot holds no heather button.

### Heath 8: the capture review

- **What:** `CapturePreview` and `frontend/src/features/capture/preview/` as the capture renders: the photo with its markers; *Needs a look* for a thing that may be stored already, whose *Same one, skip it* and *Keep both* set its keep; a row per thing with its keep switch and its editor; and *Keep N things* as the heather action, with *Cancel*. On the desktop, the photo and the list side by side. The analysing, failed and empty states as task 4 draws them.
- **Where to start:** `tests/capture-recognition.spec.ts`.
- **Not here:** the price and the use on the rows, and a missed thing from a point on the photo, which are features.

### Heath 9: decluttering

- **What:** `/decluttering` and `/decluttering/sessions/:id` as the decluttering renders: on the desktop, the groups and the trials in a column on the left, the group in the middle and its session on the right; on the phone, a group's page with its session below it. A group shows its title, its why, its purposes as chips, and its items with their use and cost per use. The session shows its turns, a candidate as a card with what is lost and what is gained, the trial's length as a segmented control with *Live without it* as the heather action, which sends the message that *Try 14, 30 or 90 days* sends today, and the composer. The analysis's line, its run button and the list of sessions as task 4 draws them.
- **The one change of behaviour,** which the author decided: opening a group starts its session, as the renders show, and the *Discuss* button goes.
  - A start is a billed model call of up to two minutes, so only the person's opening of a group makes one: the page never starts a session as it loads, and the desktop selects no group of its own accord.
  - A group with an open session opens that session instead of starting another. A session keeps a copy of its group, so the match is by the group's title and items. A group whose sessions are all closed starts a new one, and the closed ones stay in the list of sessions.
  - The control that opens a group keeps `decluttering-group-discuss-button`, and its starting and failed states keep `decluttering-group-starting` and `decluttering-group-error`.
  - The documents that name the *Discuss* button say what starts a session instead: the README's main scenario, [architecture.md](architecture.md) with its diagram, [demo.md](demo.md) and the code map of `frontend/AGENTS.md`.
- **Where to start:** `DeclutteringAnalysis.tsx` and `DeclutteringGroupCard.tsx` in `frontend/src/features/decluttering/`, with `useStartSession()` and `useSessions()` of `sessionsApi.ts`; no spec covers it.
- **Not here:** the matrix and the quick answers, which are features.

### Heath 10: Settings

- **What:** `/settings` as the Settings renders: the title; the account with the token, which keeps its show, hide and copy, *Sign out* and *Delete catalog*; the notes about the person as a list with *Add a note*, which keeps its save button, though the render leaves it out; the currency; and the AI use as a statistics grid. The deletion's confirmation as task 4 draws it.
- **Where to start:** `frontend/src/features/settings/`; `tests/account-start.spec.ts`, and the usage test of `tests/capture-recognition.spec.ts`.

### Heath 11: the start screen

- **What:** the start screen of `frontend/src/features/account/` as task 4 draws it: creating a catalog, opening one with its token, the sign-up password when the server asks for it, and the new token, shown once.
- **Where to start:** `tests/account-start.spec.ts`.

### Heath 12: the light theme and the choice

- **What:**
  - `theme: 'auto' | 'light' | 'dark'` in `useUserStore`, version 12, whose migration sets `auto`.
  - `public/theme.js`, loaded by a plain `<script src="/theme.js">` in the head of `index.html`: it reads the choice from `user-storage` in `localStorage` and sets the `dark` class and `color-scheme` on `<html>` before the first paint, following `prefers-color-scheme` for Auto. A test guards that the key and the field match between `store.ts` and the script. The app updates both when the choice or the system's scheme changes, and `index.html` loses its fixed `class="dark"`.
  - The `theme-color` meta, one per scheme with `media="(prefers-color-scheme: …)"`; the manifest's colours take the light background.
  - The Theme row of the ⋮ menu: Auto, Light and Dark.
- **Where to start:** `frontend/src/store.ts` and `frontend/index.html`, then a pass over every screen in light against its renders.
- **Done when**, beyond the common rules: a reload in either theme shows no flash of the other, and a production build under the site's policy runs the script, which `frontend/AGENTS.md` says the dev server cannot show.

### Heath 13: the cleanup

- **What:** the `theme-*` classes leave `index.css`, the guide's checks print nothing over the whole of `frontend/src/`, the UI rules of `frontend/AGENTS.md` point at the guide in place of the old visual language, and this section goes.
- **Where to start:** the guide's [checks](style-guide.md#checks).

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
- **Where to start:** after Stage 5. Like the Stage 5 tools, a new tool only reads, and its account comes from the request.

### Keep the assistant's conversation across pages

- **Why:** the chat keeps the conversation in its state. Since 2026-09-28 a cited item opens over the chat and keeps it, but the capture screen, Settings and a reload still start an empty chat, which the Stage 5 local check of 2026-09-27 ran into.
- **Where to start:** a store for the conversation, and a way to start a new conversation on purpose.

### A wrong alert for a file that is not an image

- **Why:** the Stage 6 journey review of 2026-09-27 saw that when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved. The review's other finding, the catalog opening scrolled far down after "Add N Items", went with the item list on 2026-09-28.
- **Where to start:** a second wording in `handleStartCapture` of `frontend/src/features/capture/CaptureButton.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** Stage 3b proposed a bound on the requests that call a model, per account and day, as the course's optional rate-limiting task. On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([Abuse and spending limits](#abuse-and-spending-limits)).
- **Decluttering added two kinds of runs** that the design below must cover: the discovery, `POST /api/decluttering/analysis`, whose one call reads the whole catalog, so its cost grows with the catalog, and the session turns, `POST /api/decluttering/sessions` and `…/{id}/messages`, each up to four model calls. The proposal put no limit on them until the validation says what the journey is worth ([excess-review-proposal.md](excess-review-proposal.md#cost)).
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, a decluttering turn each of its own, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/items/duplicates`, `POST /api/assistant/messages`, `POST /api/decluttering/analysis`, `POST /api/decluttering/sessions` and `POST /api/decluttering/sessions/{id}/messages` with 429 and a code of its own before any model call. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to its maps in `src/api/errors.ts`, `src/features/capture/recognitionApi.ts`, `src/features/assistant/assistantApi.ts`, `src/features/decluttering/declutteringApi.ts` and `src/features/decluttering/sessionsApi.ts`, and an explicit branch for the duplicate check, whose error has no map.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

### Names for the form fields

- **Why:** in the cloud's check 5 of 2026-09-30 ([deployment.md](deployment.md#checks)), Chrome's DevTools listed seven issues at the info level, each "A form field element should have an id or name attribute". They break nothing, but autofill and password managers recognize a field by its name. The screenshot did not show which fields they were. In the code, the chat's textarea has neither, and Radix's `Select`, `RadioGroup` and `Slider` put a hidden native input in the form they sit in, named only by the component's `name` prop.
- **Where to start:** a `name` for the `Textarea` in `frontend/src/features/assistant/AssistantChat.tsx`, and for the Radix fields in `frontend/src/components/fields/SelectField.tsx`, `frontend/src/components/fields/ColorSelectField.tsx`, `frontend/src/features/inventory/ItemMaterialSelectField.tsx` and `frontend/src/features/inventory/DaysBetweenUsesField.tsx`. Then the Issues panel, on the chat and on a review of a photo, must list none.

### Per-note vectors

- **Why:** a note is found through its item's embedding ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the item's text renders the name, the category, the colors and one line per note, and the notes about the person are not embedded at all, because the prompts hold them whole. Two triggers would change that: notes about the person that no longer fit in a prompt, and items with so many notes that one note's signal drowns in the item's vector. Neither has fired: the seed's owner has a few dozen notes, and an item has 30 at most.
- **Where to start:** a `note_embeddings` table beside `item_embeddings`, written by the same background task, and a search of the notes for the session prompt and the assistant. Nothing is planned until a trigger fires.

### Notifications when a trial ends

- **Why:** a trial ends only when the person ends it. Past its last day the card stays on the home page, and nothing tells the person outside the app. The brief left notifications undecided ([product-direction.md](product-direction.md#decisions-still-needed-before-implementation)).
- **Where to start:** the app has no push channel, no email and no scheduler. A mark on the card of a trial past its last day costs nothing. Anything beyond needs a channel, which is an external service and an ADR.

### Following an item through donation or sale

- **Why:** a trial ends with `keep` or `part`, and `part` records the decision only: the item stays in the catalog with its photo until the person deletes it ([ADR-0017](adr/0017-decluttering-with-write-tools.md)). Where it went, and for how much, is not recorded, and the brief left the disposal choices open.
- **Where to start:** a note on the item at the end of the trial, or a state of the item, such as parted with, which the discovery, the search and the statistics would have to respect.

### Records of individual uses

- **Why:** the catalog holds how often an item is used as one figure per item, which the recognition guesses and the person edits, and nothing records a use. Decluttering reads the figure, and a trial would be stronger with evidence of use. Usage from photos, a use recorded when the recognition sees an item again, was named in the proposal's scope as out ([excess-review-proposal.md](excess-review-proposal.md#scope)).
- **Where to start:** a `uses` table, or a note per use, and a way to record one: a button on the item, or the recognition noting an item it recognized again. The cost per use and `summarize_catalog` would then read the records.

### An LLM judge over the decluttering journey

- **Why:** the decluttering tests run on scripted model turns, and the decluttering checks are judged by the author. Nothing measures the sessions' quality: whether the ranking is plausible, whether a question changed the order, whether a trap survived. The brief says that a review on a real collection decides whether the reduction decision is trustworthy, and the privacy gate governs it ([D3](#privacy-and-legal-terms-d3)).
- **Where to start:** the assistant eval's shape, `backend/evals/assistant/`, over recorded sessions: cases with the seed's planted groups and traps, a judge model over the turns, and the same results folders. The real-collection review waits for D3.

### What you let go this year

- **Why:** the home renders of Heath open with a figure: the things let go this year, *14 things*, with the month's change, *+2 in October*, and a chart of the catalog's size over the year, *132 → 118* ([style-guide.md](style-guide.md#home)). It is the decluttering journey's result in one number, and the app has none of it: `GET /api/decluttering/trials` lists the active trials only, a trial that ends with `part` leaves its item in the catalog ([ADR-0017](adr/0017-decluttering-with-write-tools.md)), and a deleted item leaves no trace. The render's *0.4 m³ of space back* needs the items' volume, which left with the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), so it stays out unless they come back.
- **Where to start:** a read of the ended trials with their outcome and their day, for the count by month. The catalog's size over time needs a record of the deletions or a count kept per day. [Following an item through donation or sale](#following-an-item-through-donation-or-sale) decides what *let go* counts.

### Cost per use over the years

- **Why:** the item renders chart the cost per use from the purchase to five years on, with its drop since the first year, *−62% since year 1*, and add two figures to the price and the upkeep: *Spent so far* and *Uses so far* ([style-guide.md](style-guide.md#the-item)). All of it comes from the item's price, upkeep, purchase date and days between uses, so the API needs no change.
- **Where to start:** `calculateCostPerUse` in `frontend/src/utils/itemCostUtils.ts`, for each year of ownership. An unknown purchase date (`-1`) has no curve, and an item never used (`daysBetweenUses === 0`) has no cost per use. *Uses so far* is an estimate from the frequency, shown with `~`, until [Records of individual uses](#records-of-individual-uses) gives a count.

### Ask about an item

- **Why:** the item renders make *Ask about it* the item's main action, and on the desktop the composer reads *Ask about the yellow rain jacket…* while the item is open: a question about one item, without naming it ([style-guide.md](style-guide.md#the-item)).
- **Where to start:** the simplest form puts the question to the chat with the item's name in it. A scoped form sends the item's handle with the request, so that the tools start from it ([ADR-0019](adr/0019-item-handles.md)).

### The weather line of an answer

- **Why:** the home renders open an answer that used the weather with a line of it, *Rain 9:00–16:00 · 9–12 °C · wind 6 m/s*, with the weather's icon ([style-guide.md](style-guide.md#home)). `get_weather` computes that summary in the backend, but `AssistantResponse` carries only the reply's text ([ADR-0018](adr/0018-open-meteo-weather.md)).
- **Where to start:** a `weather` field in the response, with the tool's summary when its call succeeded. The credit to Open-Meteo stays.

### Photos dropped on the composer

- **Why:** the composer of the desktop renders reads *Ask about your things, or drop photos here…*: a photo dropped on it starts its capture, as the camera button does ([style-guide.md](style-guide.md#home)).
- **Where to start:** the file handling of `frontend/src/features/capture/CaptureButton.tsx`, with one photo at first, since the capture reviews one photo.

### Price and use on the capture rows

- **Why:** the capture renders put each thing's price and use on its row, as two sliders, so that the review needs no editor for them, and a row points at its marker on the photo while hovered, as a marker already scrolls to its row ([style-guide.md](style-guide.md#capture)).
- **Where to start:** `OptionSlider` in `frontend/src/components/fields/`, with steps of price for the one and `DAYS_BETWEEN_USES_OPTIONS` of `frontend/src/item/daysBetweenUses.ts` for the other.

### A missed thing from a point on the photo

- **Why:** the desktop render of the capture says *Missed something? Click it on the photo.*: a click names a point, and the app recognizes the thing there and adds it to the review ([style-guide.md](style-guide.md#capture)).
- **Where to start:** the question of [Recognize one item again](#recognize-one-item-again), what the model gets, such as a crop around the point, and a check of its own, since the recognition eval sends whole photos.

### The decluttering matrix

- **Why:** the decluttering renders show a group as a matrix: its items against its purposes, a dot where an item serves a purpose, a total per purpose, *Bags per job*, and a guessed purpose with a question mark, which a click corrects ([style-guide.md](style-guide.md#decluttering)). `DeclutteringGroup` holds the group's purposes, not each item's.
- **Where to start:** each item's purposes in the discovery's output, in `backend/app/decluttering/`, and a corrected dot written as a note on the item, as a session writes what the person said ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)).

### Quick answers to a session's question

- **Why:** the decluttering renders offer the likely answers to the session's question as buttons, *Yes, often*, *Rarely* and *Never* ([style-guide.md](style-guide.md#decluttering)). `DeclutteringTurn.question` is one string.
- **Where to start:** a list of answers beside the question in the turn's schema, from the session agent. A button sends its text as the person's message, so nothing else changes.

### Check-ins during a trial

- **Why:** the render of a trial's end says *You said you didn't need it at both check-ins.* ([style-guide.md](style-guide.md#the-end-of-a-trial)): the app would ask during a trial whether the item was needed, and the end would say whether it was missed. Today the person records a need with *Needed it*, which writes a note on the item, and a trial carries no count of the needs.
- **Where to start:** a count of the needs on `Trial`, which the end of a trial can use at once. The check-ins themselves need a prompt during the trial, in the app or through a channel, the question of [Notifications when a trial ends](#notifications-when-a-trial-ends).

## Operations

### Data that no longer fits the model

- **Why:** there are no data migrations for now. A schema migration carries what a new column needs, and rows that a change leaves outside the model, such as items holding a value that left a list, are deleted, or the database recreated, in the author's environments, which hold seed and demo data. An account with such a row fails `GET /api/items`.
- **Where to start:** once a catalog is worth keeping, a value leaving a list gets a data migration that rewrites the rows holding it, in the same commit. Embedding those items again is optional: only the writers compare the text hash, and `app/search/backfill.py` renews a stale entry.

### Backups of the cloud's photos

- **Why:** the photos in the Supabase bucket have no backup. Supabase's database backups hold only the objects' metadata, and the runbook's dump holds only the tables ([deployment.md](deployment.md#backups)). A lost bucket loses every photo, while the items keep their thumbnails.
- **Where to start:** a command in `backend/` that lists each account's folder through the Storage API, as `SupabasePhotoStore` does when it deletes an account, and downloads the objects into the layout of `PHOTO_DIR`, to run with the dump. It spends nothing, and its tests can use the Storage fake of `backend/tests/test_supabase_photos.py`.

### Verify the database's certificate

- **Why:** `ssl=require` in the cloud's `DATABASE_URL` encrypts the connection to Supabase, but does not check the server's certificate. Someone in the network path could pose as the database and ask the backend for its password ([deployment.md](deployment.md#supabase)).
- **Where to start:** Supabase's root certificate, which its database settings offer for download, shipped in the image, and `ssl=verify-full` with asyncpg pointed at the certificate. A check against a server with a certificate of another authority would show that the connection is refused.

### Health checks in the request log

- **Why:** Render requests `GET /api/health`, the `healthCheckPath` of `render.yaml`, every five seconds, and each request writes two lines: the JSON line of `log_request` in `backend/app/main.py`, and uvicorn's access line. On 2026-09-30 the tail of the cloud's log held nothing else, so the runbook's check 9 has to search the log ([deployment.md](deployment.md#checks)).
- **Where to start:** skip both lines of a health check that answered 200, and keep those of one that failed, the case that Render's checks exist for: in `log_request`, and with a filter on uvicorn's access logger, to which `_configure_logging` in the same file already adds the token filter. The backend README's [Logs](../backend/README.md#logs) section then names the exception.

## Repository hygiene

### Secret scanning

- **Why:** the scan in [AGENTS.md](../AGENTS.md#secrets) runs by hand before each commit, and nothing blocks a commit that skips it.
- **Where to start:** an optional pre-commit hook, for example gitleaks. It adds to the `.gitignore` rules; it does not replace them.

### The own embeddings client

- **Why:** [ADR-0012](adr/0012-own-catalog-search-and-embeddings.md) wrote `OpenRouterEmbeddings`, an `Embeddings` class of our own over `httpx`, because `OpenAIEmbeddings` drops the usage and cost that OpenRouter reports, and the usage records need both. On 2026-10-03 the author asked whether that was worth it: LangSmith traces the assistant's runs now ([ADR-0015](adr/0015-langsmith-tracing.md)), and the tokens of an embedding call might be read from a trace instead, which would let `OpenAIEmbeddings` from `langchain-openai` replace the class.
- **Where to start:** check what a trace of `search_catalog` or `search_knowledge_base` holds for the embedding call, and what `OpenAIEmbeddings` reports to its callbacks. Then weigh that against what the records need: one row per billed call for every account, in the cloud too, where nothing traces, and the cost in dollars, which OpenRouter reports per request and LangSmith prices by its own model names. The duplicate check, the save and the backfill embed outside the assistant, so they would need their usage from somewhere else. If the class stays, ADR-0012 records why. If it goes, `langchain-openai` and the `openai` SDK come in, and the usage records of the kind `embedding` need a new source.
