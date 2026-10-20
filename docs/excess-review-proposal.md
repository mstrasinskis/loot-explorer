# Implementation proposal: the excess review

Status: accepted and built on 2026-10-11, as Stage 8 of [roadmap.md](roadmap.md). The section [Decisions taken while building](#decisions-taken-while-building) records what the implementation decided on its own. It implements the journey of [product-direction.md](product-direction.md) and fixes what the brief left open: the data model, the package layout, the API, the order of the work and the acceptance criteria. Its decisions are [ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md) and [ADR-0017](adr/0017-decluttering-with-write-tools.md), which override it where they differ, and [ADR-0023](adr/0023-decluttering-by-item.md) replaced its discovery and its groups with a session on one item, the target that the vectors of the functions, a shortlist by rules and one assessment find; [architecture.md](architecture.md#decluttering) describes what the app runs, under the name decluttering, which the journey got after step 7 ([The rename to decluttering](#the-rename-to-decluttering)). The gate is a pass of the smoke checks ([architecture.md](architecture.md#smoke-checks), [backlog.md](backlog.md#the-decluttering-gate)); the scripts of the assisted reviews and the answer key's file are in git, `git show 09f6256:backend/evals/decluttering/`.

## Decisions

- **Notes replace the description, the tags and the material.** A note is free text of up to 500 characters with a source and a date, and no type: what kind of statement it is, a purpose, a feature, a reason to keep, lives in the text. The model is the only reader of notes, one mechanism with provenance beats three fields, and the form gets shorter.
- **The weight and the dimensions go.** The recognition guesses them, nothing computes with them, and the space an item takes is better said in a note. They are cheap to bring back.
- **The category list stays as it is:** twenty values, one per item. The discovery groups items by purpose, not by category, and a finer list would only add classification errors at the boundaries.
- **Purposes come from the recognition,** as notes, one purpose per note, and from the person's answers during a review.
- **Facts about the person and links between items are notes too.** A note without an item is about the person. A note with a related item is a link, and its text says which. One table.
- **No vectors per note.** The notes are part of the item's embedded text, so a note is found through its item: "I take this bag to the pool" lands in the bag's embedding, and "what do I take to the pool" finds the bag. Per-note vectors wait for one of two triggers: profile notes that no longer fit in a prompt, or items with so many notes that one note's signal drowns in the item's vector.
- **The journey is a package of its own,** `backend/app/review/` and `frontend/src/features/review/`, with the discovery, the agent, the tools, the trials and the prompts in modules of their own, so that the flow can be reviewed in one place.
- **No limit on the analysis runs** in the first version, as the brief says. The author's key pays, and every call is recorded under a usage kind of its own.
- **The assisted reviews run on a synthetic collection with planted excess,** and the brief's stopping rule decides whether the discovery, the sessions and the trials are built.
- **No end-to-end tests for the journey.** Unit tests with scripted model turns, as the assistant has. An LLM judge over the whole flow is later work.

## Scope

In: the item model change, the recognition's notes, the profile notes, the discovery, the sessions with two write tools, the trials with their cards, the synthetic collection and the documents.

Out, and listed in the backlog with the work: per-note vectors, limits per account, notifications when a trial ends, following an item through donation or sale, records of individual uses, usage from photos, a store for the assistant's own conversation, other languages, and the LLM judge.

## Data model

### Items

| Field | Change |
|-------|--------|
| `description`, `tags`, `material` | Removed. The recognition's sentences become notes. |
| `weight`, `dimensions_cm` | Removed. |
| `name`, `category`, `colors`, `purchase_date`, `purchase_price`, `annual_upkeep`, `days_between_uses`, `stored_in`, `is_container`, the thumbnail and the photo | Unchanged. |

### `notes`

| Column | Type | Meaning |
|--------|------|---------|
| `id` | uuid | |
| `account_id` | uuid, references `accounts`, cascade | Every note belongs to an account |
| `item_id` | uuid or null, references `items`, cascade | Null: a fact about the person |
| `related_item_id` | uuid or null, references `items`, cascade | Set: the note is a link to that item, and the text says which |
| `text` | text, 1 to 500 characters | |
| `source` | `recognition`, `user` or `review` | The recognition at capture, the person in a form, or the session agent from what the person said |
| `created_at` | timestamptz | |

- At most 30 notes per item and 100 about the person. These are validation limits, like the field limits of the item API, not product rules.
- A note's identity within its item is its text and its related item. A save that changes a text deletes the old row and inserts a new one, so `created_at` survives for the notes that stay, and an edited recognition note becomes the person's statement.
- Deleting a note deletes the row. Nothing derived keeps it: the only derived data is the item's embedding, and the next embedding is built from the notes that remain.
- Row-level security with no policy, as every table ([ADR-0013](adr/0013-render-and-supabase.md)).

### The review tables

| Table | Columns | Rows |
|-------|---------|------|
| `review_analyses` | `account_id` as the key, `created_at`, `model`, `groups` as JSONB: a list of `{title, purposes, why, item_ids}` | One per account, the latest result |
| `review_sessions` | `id`, `account_id`, `created_at`, `updated_at`, `status` of `open` or `closed`, `group` as JSONB, the snapshot of the reviewed group, `messages` as JSONB, the turns with the person's text and the agent's structured reply | One per review session |
| `trials` | `id`, `account_id`, `item_id`, `session_id` or null, `started_at`, `ends_at`, `substitutes` as text of up to 500 characters, `status` of `active` or `ended`, `outcome` of null, `keep` or `part`, `ended_at` | One per trial; a partial unique index allows one active trial per item |

All three reference `accounts` with cascade, `trials` references `items` with cascade, and `session_id` is set to null when its session goes.

The schema change is one Alembic revision. There is no data migration ([backlog.md](backlog.md#data-that-no-longer-fits-the-model)): the development database is recreated, and the cloud holds synthetic data and is recreated too.

### Embedding template, version 3

The text renders the name, the category, the colors, then the notes one per line, a link note with the other item's name. The version becomes 3, the duplicate request carries the name, the category, the colors and the notes' texts, and every item is embedded again when the database is recreated. The duplicate threshold stays uncalibrated, as it already is for version 2 ([backlog.md](backlog.md#duplicate-threshold-not-calibrated-for-template-version-3)).

## Recognition

The output per item becomes the name, the category, the colors, the price and three to six notes, each one sentence: what the item is and what it is made of, its notable features, and its likely purposes, one purpose per note. The validation checks the counts and the lengths as it checks the fields today, and the category instructions stay as they are. The description, the tags, the material, the weight and the dimensions leave the schema and the prompt. In the eval, the "short description" flag becomes "fewer than three notes", and the report lists the notes.

## API

- **Items.** `GET /api/items` and `GET /api/items/{id}` carry `notes`, each with `text`, `source`, `relatedItemId` and `createdAt`. `PUT /api/items/{id}` takes `notes` with `text`, `source` and `relatedItemId`, and replaces the list with the identity rule above. A related item must be the account's and not the item itself.
- **Profile.** `GET /api/profile` returns the person's notes, `PUT /api/profile` replaces them with the same rule.
- **Duplicates.** The items of `POST /api/items/duplicates` carry the name, the category, the colors and the notes' texts.
- **Review.**

| Method | Path | Does |
|--------|------|------|
| `POST` | `/api/review/analysis` | Runs the discovery over the account's catalog, stores the result and returns it |
| `GET` | `/api/review/analysis` | Returns the latest result, or 404 |
| `POST` | `/api/review/sessions` | Takes a group's index in the latest analysis, snapshots the group, runs the opening turn and returns the session |
| `GET` | `/api/review/sessions` | Lists the account's sessions, open ones first |
| `GET` | `/api/review/sessions/{id}` | Returns the session with its messages |
| `POST` | `/api/review/sessions/{id}/messages` | Takes the person's text, runs the agent and returns its turn |
| `POST` | `/api/review/sessions/{id}/close` | Closes the session |
| `GET` | `/api/review/trials` | Lists the active trials with each item's name and thumbnail |
| `POST` | `/api/review/trials/{id}/needed` | Takes what happened, writes it as a note on the item; the trial stays active |
| `POST` | `/api/review/trials/{id}/extend` | Takes the new end date |
| `POST` | `/api/review/trials/{id}/end` | Takes the outcome, `keep` or `part`; the item stays either way |

The agent's turn holds the reply text, the candidates in order, each with the item's ID, why it is a candidate, its substitutes by ID, the losses, the benefit and the missing information, one optional question, what the tools saved, notes and a trial, and the usage. IDs stay in the fields and out of the text, as the assistant does, and a grounding check keeps only the group's items and the items that a tool returned in this turn.

Every endpoint needs the token. `DELETE /api/accounts/me` cascades through the new tables. `openapi.json` and the frontend's types are regenerated.

## The review package

`backend/app/review/` holds `router.py`, `schemas.py`, `discovery.py`, `agent.py`, `tools.py`, `prompts.py`, `trials.py` and `sessions.py`. The read tools `search_catalog` and `list_catalog` come from `app/assistant/tools.py` as they are, bound to the request's account.

### Discovery

One structured call to the chat model, with the output schema enforced as the recognition enforces its own. The input lists every item as an index, the name, the category, the colors, the container, the frequency and the notes, then the profile notes, then the items in an active trial. The output is a list of groups, each with a title, the shared purposes, why the group may hold excess, and item indexes. The code maps the indexes to IDs, drops unknown indexes and groups of fewer than two items, keeps at most ten groups, and stores the result as the account's latest analysis. The prompt carries the brief's rules: a group is a hypothesis, say which purposes come from notes and which are inferred, an item in a trial is absent, and infrequent use alone is not excess. The call is billed under the usage kind `review`.

### Sessions

The agent is `create_agent` with `ToolStrategy`, the limit middlewares and the deadline of the assistant. The system prompt holds the group's items with their notes, the profile notes, the active trials and the rules of the brief's steps 2 to 5: rank by the least meaningful loss; give every candidate its why, substitutes, losses, benefit and missing information; say when a substitute would need a purchase; ask one question when its answer can change the order, and never one the notes already answer; an item set aside in this session or in a trial is not a substitute; "every item has a role" is a valid reply; save only what the person stated, never an inference; no IDs in the text.

The tools, each a function of its own in `tools.py`:

- `save_note(text, item_id, related_item_id)`, the item and the related item optional, writes a note with the source `review`.
- `start_trial(item_id, days, substitutes)` writes a trial when the item is the account's and has no active trial, and refuses substitutes that are in a trial.

Both write only to the request's account, the reply lists what they wrote, and the UI shows it with a delete. That is the brief's authorization design in its smallest form.

The server opens a session by sending "Start the review" as the first turn, so the first reply is the ranked list. The turns are stored on the session; each request replays the texts and the structured replies, not the tool results, as the assistant does.

### Trials

`trials.py` creates a trial for the tool, lists the active ones, and applies the three actions. "Needed" writes a note on the item, "Needed during the trial on {date}: {what}", with the source `user`. "End" records the outcome and never deletes the item. "Extend" moves the end date.

### Frontend

- `features/review/`: the page at `/review` with the latest groups, a "Find excess" button that runs the analysis, and "Review" on a group that opens a session; the session view with the candidate cards in order, the thread, the composer, and period buttons on a candidate that send "Try living without {name} for {n} days"; the trial cards on the home page above the chat, each with the name, the end date, the substitutes, "Needed it" with a text, and "Finish" with keep, part or extend.
- The item dialog and the edit dialog show the notes with add and delete, in place of the description, the tags, the material, the weight and the dimensions. The capture preview shows the recognition's notes, editable. Settings gets a section "About you" with the profile notes. The header links to the review page.
- The material icon and chip, the weight chip, the dimensions and the tags leave.

## The synthetic collection and the gate

The seed, 56 items of one household, becomes the collection of the brief's assisted reviews. Step 1 converts its descriptions to notes. The reviews then need three additions, committed to `backend/seed/`:

- `profile.json`: the owner's notes, their activities, habits and reasons to keep things, enough to answer the questions of a review.
- Four planted groups and three traps in `items.json`. For example: three bags that cover the same short trips; two jackets for the same cool weather; a kettle and a stovetop kettle; two pairs of headphones for the same use. Traps: two towels used on the same day, a charger kept at work as a backup, a winter coat that no trial in summer can judge.
- The answer key in the seed's README: the planted groups, the traps and the reason each trap must survive, written before any model run.

The reviews run the discovery prompt as a script over the seed's JSON, with no app change, and then one chat per proposed group in which the author answers as the owner from the profile. Each review is recorded as the brief lists, the stopping rule is applied, and its outcome gates the steps that build the discovery, the trials and the sessions. Passing it means the journey is worth building for a bounded domain, not that a reduction decision is trustworthy; that waits for a real collection and the privacy gate.

The search eval runs its queries over the seed, so added items may change its results. It re-runs after the template change anyway.

## Tests and evals

- **Backend:** pytest on Postgres in testcontainers, and the scripted chat model of the assistant's tests for the discovery and the session turns, tool calls included. Tests cover the identity rule of notes on an item and on the profile, the cascades, template 3, the recognition's validation of notes, the discovery's mapping and caps, the agent's grounding and its two tools, the account scope and the trial rules, the three trial actions, and the usage kind.
- **Frontend:** the unit tests change where the item form changes. The journey gets no Playwright tests; the existing Playwright tests change where the form changes.
- **Evals:** the recognition eval's code changes with its report; its run, the search eval's re-run after template 3 and the duplicate threshold are the author's paid runs. The seven assistant checks run again later, because the tools' results change.
- **Later:** an LLM judge over the whole journey, with the real-collection review, in the backlog.

## Cost

The paid runs of the work: the discovery script over about 60 items, one call per run, and five chats in step 3; the development runs of steps 4 to 6; after them, the recognition eval and the search eval. Nothing limits the analysis runs, and every discovery and session call is recorded under the usage kind `review`, so Settings shows what the journey costs. The first real figures come from the records of step 3.

## Answers to the brief's open decisions

| Decision | Answer |
|----------|--------|
| 1. Audience and domain | The author, on the seed's household first; bags are the planted domain among others |
| 2. Catalog coverage | Not assessed by code. The discovery says what is inferred, and a sparse item gets a question before a proposal |
| 3. Discovery | On demand, when the person presses "Find excess"; the latest result is kept until the next run; no limit on runs |
| 4. Ranking | An ordered list with reasons, no scores |
| 5. Knowledge capture | The agent saves only what the person stated; the reply shows what was saved, with a delete; a correction is an edit or a deletion, and the next embedding and the next session follow it |
| 6. Sessions | Stored with their turns; the group is a snapshot of IDs, and an item deleted meanwhile drops out of the prompt |
| 7. Trials | The person picks the days; "needed" is a note; the end is keep, part or extend; no notifications |
| 8. Outcomes | `part` is an outcome on the trial; the item stays until the person deletes it |
| 9. Evaluation | The stopping rule for the synthetic reviews; the real-collection review is open |

## Work order

On a branch of its own, in steps that each leave the app working. Steps 1 and 2 are useful without the journey.

1. **Notes replace the fields.** The model and the migration, template 3, the recognition's schema, prompt and validation, the API and `openapi.json`, the backend tests; the frontend's types, forms, dialogs and tests; the seed's conversion; the recognition eval's code. Several commits: the backend and API, the frontend, the seed.
2. **Profile notes.** The API and the Settings section.
3. **The synthetic collection and the assisted reviews.** The profile, the planted groups and traps, the answer key, the discovery script, the reviews, the stopping rule. The gate.
4. **Discovery.** The analysis, its storage and the groups page.
5. **Trials.** The table, the API and the cards.
6. **Sessions.** The agent, the tools, the session view. This closes the journey.
7. **Documents.** The ADRs, the architecture, the backlog, the roadmap, the agent instructions, the README and the demo.

## Acceptance criteria

- An item saved with notes shows them in its dialog; a deleted note is gone from the item's next embedded text.
- The recognition returns notes, the capture preview shows them, and an edited note is saved with the source `user`.
- The profile notes are editable in Settings and reach the discovery and the sessions.
- The discovery over the seed proposes groups of the account's items only, each with its purposes and its why, and finds the planted groups as the stopping rule demands.
- A session opens with a ranked list, and every candidate carries its why, substitutes, losses, benefit and missing information. No substitute is in a trial, in this session or in another.
- An answer given in a session appears as a note with the source `review` in the item's dialog, and a later session does not ask it again.
- A trial started in a session shows as a card on the home page; "needed" adds a note; keep and part end it with the item kept; extend moves the date.
- Deleting a note changes the next session's reasoning, shown with scripted turns.
- Every discovery and session call writes a usage record of the kind `review`, and Settings shows it.
- No review endpoint answers without a token, and deleting the account removes its notes, analyses, sessions and trials.
- The known limits are written down: no limit on runs, text-only replay between turns, English only.

## Documents to update with the work

- ADRs: one for the notes replacing the description and the descriptive fields, one for the review with its write tools.
- [architecture.md](architecture.md): the components, the data, the API, the flows, the tools, the known limits.
- [backlog.md](backlog.md): per-note vectors with their triggers, limits per account, notifications, disposal, usage events, the LLM judge.
- [roadmap.md](roadmap.md): the stage. The root [AGENTS.md](../AGENTS.md) and the two nested ones: the project paragraph, the code maps. The [README](../README.md) and [demo.md](demo.md): the new step.

## Decisions taken while building

What the implementation decided where the proposal was silent or where it deviated, by step, for the author's review.

### Step 1, notes replace the fields

- **A `position` column** keeps a note's place in its list. The recognition writes its notes in a meaningful order, and one save gives every new note the same time, so the time could not order them.
- **A kept note keeps its source too,** not only its time. The client sends a source with every note, because a new note needs one, and for a note that is already there the stored source wins. The uniqueness of the text and the related item within a list is checked in the request, as `duplicate_note`, not by a database constraint.
- **A link note renders as its text alone** in the embedding, without the other item's name, against the proposal's wording. With the name in the text, a rename of the other item would make this item's entry stale, and nothing would notice, because a save compares only the item's own text.
- **The request checks the related items:** `related_item_self` for the item's own ID and `unknown_related_item` for an ID that is not the account's, each a `FieldError` on `body.notes.{i}.relatedItemId`, so that the frontend can show the problem at the note. The foreign keys enforce the same in the database.
- **Reads load the notes with the item,** as a read-only `selectin` relationship ordered by position, because an async session cannot lazy-load. The writes go through `app/catalog/notes.py` with statements of their own, and the save refreshes the item's notes after them.
- **One index** on `(account_id, item_id)`. The person's notes are the rows with no item, and the profile API of step 2 reads them through the same filter.
- **The seed's descriptions became notes,** one sentence each, split at the sentence ends. Nine items whose sentences did not say what they are mostly made of got a last note such as "Made mostly of plastic.", so that nothing the material field said is lost: 30, 32, 35, 36, 38, 40, 47, 54 and 55. The seed converted in the backend commit, because the backend tests load it.
- **The old captures of the search eval stay readable:** the loader reads a capture from before the notes as an item with one note, its description, so the eval runs on them until the capture round runs again. Until the recognition returns notes, the capture round writes the description as the one note.
- **The migration's downgrade** brings the five columns back empty and drops the notes with their table.
- **The recognition's notes are repaired as the tags were,** not refused: each is trimmed and clipped to 500 characters, blank and repeated notes are left out, and the list is cut at 30, so that the item API takes the notes as they are. An item with no usable note keeps an empty list, and the eval's *few notes* flag points at it.
- **The prompt orders the notes:** what the item is and what it is mostly made of first, then one visible detail per note, then one purpose per note, at least one. The counts, three to six, live in `app/recognition/constants.py`, where the output schema and the eval's flag read them; the prompt's text repeats them, as it repeats the colors' count.
- **The eval's report still shows a run from before the notes,** its description as the one note, with its tags, material, weight and dimensions, and the *few notes* flag leaves such an item alone, so that `--against` compares the new prompt with the one before it. The recognition eval's run on the new prompt is the author's.
- **The app's note is the API's input shape,** its text, its source and its related item, and nothing in the app reads a note's time. The save names the three fields, because the API refuses an input with the time.
- **The editor lists the notes** under a heading of their own, between *Basic* and *Cost & Usage*: a text field and a remove button each, and *Add note*, disabled at 30. A note whose text stayed is sent as it was, a changed or added text as the user's, a changed one with its link kept, and the save leaves out blank notes and repeats, which the API refuses. The length of a note is not checked, as the name's is not: the API's 400 shows as *Update failed*.
- **The item page and the capture review's rows show the notes** under the name, where the description was, without their sources. The editor's *Physical* section stays, with the colors alone.
- **The capture preview** sends the texts of the notes to the duplicate check and saves the recognition's notes with the source `recognition`; a note edited in a row's editor becomes the user's.
- **The Playwright specs** cover keeping and adding a note in the item dialog, editing and removing one in the capture review, and that a save sends no note times.

### Step 2, profile notes

- **The profile is a package of its own,** `app/profile/`, with the schemas and the two routes, and no service: `GET` reads the person's notes and `PUT` replaces them through `read_notes()` and `replace_notes()` of the catalog's notes module, with no item, so the identity rule has one implementation. Both routes answer `{notes: [...]}`, and `PUT` takes the same shape with the input notes, so that the errors of the notes sit at `body.notes.{i}` as in the item API.
- **The link check is shared.** `related_item_problems()` in the notes module gives the item route and the profile route the same `FieldError`s, `related_item_self` and `unknown_related_item`, and `missing_items()` left the catalog service, because that check was its one caller. `invalid_request()` in `app/errors.py` builds the error from the problems, as both routes did by hand.
- **The person's cap, 100, sits beside the item's** in `app/catalog/fields.py`, and the uniqueness rule of a list of notes, `duplicate_note`, is one validator that both input models use.
- **The notes about the person go with the account:** the foreign key cascades, and the account deletion test fills the account with a note about the person too.
- **The frontend edits both lists with one field.** The item editor's notes list became `TextListField` in `src/components/fields/`, a list of texts with stable row keys, and the note drafts, the rule that turns them back into notes included, moved from the item editor's draft module to `src/item/noteDraft.ts`, so that the Settings section edits the person's notes the same way. `ItemNote` is `Note` now, because the person's notes have the same shape.
- **Settings got the band *About you*,** second, after the account: one line on what the notes are for, the list in the shared field, *Add note*, disabled at 100, and *Save*, enabled while the list differs from the loaded or last saved one. The save sends the notes with the rule of the item editor, a kept note as it was and a changed or new one as the user's, and shows *Save failed* when the API refuses. The form keeps its inputs across a refetch, and starts anew from the saved notes after each save.
- **The profile API module** keeps the saved notes in the query's cache after a save, instead of refetching, and strips the time from a note before sending it, as the item API module does.
- **The account-start spec** mocks `GET /api/profile` wherever Settings opens, and one test saves the notes: it checks the request's body, the kept note without its time, and that *Save* is disabled again after the answer.

### Step 3, the synthetic collection and the assisted reviews

- **The discovery lives in the app from this step.** Its prompt, its output schema, the rendering of the catalog and the call sit in `app/review/`, and the scripts in `evals/review/` import them, so that step 4's endpoint runs the very prompt the reviews judged, and a revision of the prompts after the runs changes one place. Nothing in the app calls the package yet.
- **The discovery is one direct `post()` with a strict JSON schema,** as recognition, not an agent: it has no tools and one answer. Its timeout is 120 seconds, above the 60 of the other calls, because the prompt carries the whole catalog. `completion_text()` and `json_text()` moved from the recognition service into `app/llm/openrouter.py`, so that both read a completion the same way. LangSmith does not trace it: the tracing covers the agent runs only ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **The review's reasoning effort is `low`,** `REVIEW_REASONING_EFFORT`, above the assistant's `none`: grouping a catalog by purpose is a harder judgment than picking a tool. Both scripts take `--reasoning-effort` and `--model`, so that runs can compare.
- **The discovery's answer names items by their number in the prompt,** not by ID, and the mapping turns the numbers into IDs: an unknown or repeated number is dropped, a group of fewer than two items, or with a blank title or why, is dropped and counted, the texts are clipped to the note limits, and at most ten groups with at most ten purposes each are kept. The rules of the prompt: one group per item, infrequent use alone is not excess, a container is not excess for what it holds, an item in a trial is absent, a stated purpose is told from an inferred one, and the why names no candidate, because the session decides the order.
- **The session prompt labels the items `ID <uuid>`,** the group's with their costs and the rest of the catalog without, and the rules ask for plain text without IDs in the reply and the question. In the chat script the agent has no tools: `notes_to_save` and `trial` are fields of its structured turn, printed and recorded, because the sessions get the tools in step 6, and the script then runs the app's session code.
- **Grounding in the script:** a candidate or a trial outside the group, a substitute outside the catalog and a note on an unknown item are dropped from the turn and recorded under `dropped_ids`; an item named as its own substitute is removed silently. A group item deleted meanwhile is left out of the prompt.
- **The conversation is replayed as text:** the person's opening line is "Start the review", and each earlier turn of the agent goes back as the JSON of its structured reply, so that the model sees its own candidates and questions as it gave them.
- **One results folder per configuration and date:** the hash covers the chat model, its reasoning effort, the group cap, the discovery prompt with its schema, the session rules, the inputs and `--today`, so the reviews of a run sit beside its discovery, and a second review of the same group becomes `review-<n>-2`. `summary.md` computes the three lines of the stopping rule that the files decide and lists the rest for the author.
- **The seed loads the profile through `replace_notes()`** after the items, because the link notes need them, and the seed's test compares `GET /api/profile` with `profile.json`. The seed counts become 66 items and the notes about the person wherever the docs state them.
- **The planted items are acceptable, not expected, in the search and assistant cases,** so that the earlier results stay comparable: the navy pool towel joins the navy things the listing case allows, the statistics case's total becomes 7929, and the search cases allow the new jackets, the parka, the kettle, the backpack, the chargers and the earbuds where their queries fit. The parka could become an expected item of "warm things" after the author's run. The duplicate scores of the search eval may move with the new items; that run is the author's.
- **`inputs_hash()` of the assistant eval became public,** so that the review scripts hash their inputs the same way.
- **The answer key is in the seed's README before any run,** and a test checks that every entry of `answer_key.json` is a row of it with its items. The reviews run with `--today 2026-07-15`, so that the parka trap is tested in summer.
- **The gate does not hold the next steps.** The paid runs are the author's, so steps 4 to 6 are built without waiting for them, and the author judges the gate with the results folder when the runs are done.

### Step 4, discovery

- **The analysis is one row per account,** `review_analyses`, which each run replaces, as the proposal's table says: the page shows the latest groups, and the sessions of step 6 snapshot the group they review, so no history is kept. The groups are stored as JSONB in the shape the API returns, because nothing queries inside them.
- **The route orchestrates as recognition's does:** it checks the key first, so that a missing key fails before any query; reads the catalog and commits, so that no transaction is open during the call ([ADR-0007](adr/0007-postgres-pgvector.md)); runs the discovery; records the usage under the kind `review`, in a failed request too, with the error's code; and stores the result in a transaction of its own. The response is built from the values the route holds, not from the row after its commit.
- **A catalog of fewer than two items gets an empty analysis without a call,** stored like any other, with `usage` null: a group has two items, so the model has nothing to propose, and the page still shows that a review ran.
- **The response models share a shape:** `ReviewAnalysisResult` is `ReviewAnalysis` with the `usage` of the run, so the page's query holds the `GET` shape, and a run puts its answer in the cache without the usage.
- **The discovery gets no trial yet.** It takes the list of active trials, and the route passes an empty one until step 5 writes the table.
- **The date of a run is the UTC date.** The server does not know the person's time zone, and a day's difference does not change a season.
- **The page is a route of its own,** `/review`, linked from the header with a scale icon beside the settings, and not a section of the chat: the groups are read at leisure, and step 6 opens a session from a group. Its button says "Find excess" before the first run and "Look again" after it, its deadline is 130 seconds, above the backend's 120, and a failed run shows its message under the button while the last analysis stays.
- **The chat starts a run on a part of the catalog, and the page reads the whole.** When the person asks the assistant to declutter a category, a kind of thing, a container or an occasion, the assistant finds the part with its catalog tools, cites every item and judges none, and its reply offers the run; the chat's button sends `POST /api/decluttering/analysis` with the cited IDs, at least two of the account's, each once, and the discovery sees the chosen items alone, told that the rest of the catalog exists. The run replaces the account's analysis, which keeps the chosen IDs, so the page says what it covered, and its button then reads "Look at the whole catalog". The analysis stays one row per account, and a session still reads the whole catalog on each turn.
- **A group's card reuses the assistant's item cards,** which open the item dialog with the group's items to page through, and takes the names and thumbnails from the catalog query, so a deleted item is left out of the card. An inferred purpose is an outlined badge with a question mark, a stated one a filled badge, because the brief asks the review to tell the two apart.
- **The usage statistics in Settings count the review's calls** with the others, with no label of their own.
- **The tests of the route** run on the test database against a mocked OpenRouter, in `tests/test_review_api.py`: the request that the discovery sends, the stored result against the run's, the usage records of a billed success and a billed failure, the account scope, the empty analysis, and the missing key, for which the app is built without a database.

### Step 5, trials

- **One row per trial, in `trials`,** with the item, the start, the last day, the substitutes and, once it has ended, the outcome and the end time. A trial's status is whether `ended_at` is set, so there is no status column to keep in step. A partial unique index on the account and the item where `ended_at` is null allows one active trial per item, and the service checks the same before it inserts, so the person gets a message, not a constraint error. Alembic compares no partial index's condition, so `alembic check` is blind to a drift there.
- **The session's ID comes with step 6,** whose table does not exist yet: the proposal's `session_id` column waits for it.
- **The last day is a date,** `ends_on`, `YYYY-MM-DD` in the API, because a trial ends on a day, not at a time, and the frontend's date input speaks that form. The API neither knows nor guesses the person's time zone, and judges "after today" by the UTC date, as the discovery takes its date. The card bounds its date input by the local date, so the two disagree only around midnight, and the card then shows the API's refusal.
- **A trial runs one to 365 days,** and an extension may move the last day to any day after today within a year. A trial whose last day has passed stays active until the person ends it: the card still shows it, and "Finish" is the way out.
- **"Needed it" writes a note on the item,** "Needed during the trial on {date}: {what}", with the source `user`, so that the item's page, the search and the next discovery see it, and the trial keeps running. The words are limited to 461 characters, a note's 500 less the prefix. The same words on the same day are one note, so a repeated tap saves nothing twice. An item with its 30 notes gets 400 with the code `too_many_notes`, and the person deletes one first: the limit is the item's, and a trial does not bend it. The note bumps the item's edit time and embeds the item again after the response, as a save does.
- **Ending a trial writes nothing on the item.** The outcome stays in the trial's row, the item stays in the catalog, and deleting an item the person parts with is their own step, as the proposal says. The row of an ended trial stays, so that a later session can read what happened, and deleting the item takes its trials with it.
- **The actions are `POST`s on the trial,** `needed`, `extend` and `end`, not a `PATCH` of its fields, because each is a decision with a rule of its own, and `end` returns 204, since the trial is gone from the list.
- **No route starts a trial.** The session's `start_trial` tool does, in step 6, and the tests start theirs through the service.
- **The cards sit above the chat on the home page,** because a trial is a standing question that the person should meet on every visit, and the review page is for the groups. The section is absent while there is no trial. "Needed it" opens a text field in the card, and "Finish" opens the end of the trial, a screen of its own with the two outcomes and "Extend…", which opens the date input. The item's name and thumbnail come with the trial, so the cards need no catalog query, and the name links to the item dialog.
- **The discovery now receives the active trials,** so that their items count as absent, as the prompt says.
- **The tests** cover the list with its order and its thumbnails, the rules of a start, the note of a need with its repeat and its limits, the rules of an extension, the end with its outcomes, the account scope, the item's deletion and the discovery's input, in `tests/test_review_trials.py`.

### Step 6, sessions

- **One row per session, in `review_sessions`,** with the group as the analysis proposed it when the session started, snapshotted as JSONB, its status, `open` or `closed`, and its messages, each the person's text and the agent's turn, as JSONB in the shape the API returns. Nothing queries inside a message, and the whole thread is read at once. `trials.session_id` is a plain foreign key, set null when the session goes, not the composite key of the proposal's table: a trial is scoped by its account already, and a session's deletion leaves its trials standing.
- **The agent lives in the app,** `run_turn()` in `app/review/agent.py`, over a catalog that the caller read, the notes about the person and the active trials: the turn has no read tool, because the prompt holds the whole catalog, as the chat script's did. Its tools are two closures over a writer: `save_note`, a note on an item or about the person with the source `review`, and `start_trial`, which takes its substitutes as IDs and starts the trial through the service of step 5, with the session's ID.
- **The tools write at once,** through the `ReviewWriter` protocol. The app's writer, `CatalogWriter`, commits each write in a session of its own, so a note or a trial is kept when the turn fails after it, and the session's row is not touched by the failure: the person sees the error with a retry, the thread as it was, and the note or the trial where the app shows them. A failed opening turn deletes the session's row, so the list holds no empty session. The result of a tool tells the model what was written, or why nothing was, and the rules tell it to say so in the reply.
- **The tools run one at a time,** under a lock in the tool context, because LangChain runs the tool calls of one model message at once, and two writes on one database session clashed in the tests.
- **The grounding moved into the app,** `ground()`: a candidate outside the group, a substitute outside the catalog, in a trial or the candidate itself, are dropped and recorded under `dropped_ids`, which the script prints and the API does not return. The `Turn` tool has the reply, the candidates and the question only: the notes and the trial are what the tools wrote, which the turn lists after them, not fields the model fills.
- **A turn replays the last ten exchanges,** the person's text and the agent's turn as JSON with the turn tool's field names, saved notes and trials included, and not the tool calls and their results, because the catalog of the next turn's prompt holds the notes already and the trials stand in its *Active trials*. The catalog is read anew for each turn, so an edit between turns shows in the next one.
- **The session's model is a second `ChatOpenRouter`,** `app.state.review_model`, at the review's reasoning effort `low`, with 60 seconds per call, because a turn thinks; the assistant's stays at `none` and 30. A turn has 120 seconds, 4 model calls and 6 tool calls, and its run is named `review` in LangSmith, so the traces of the two agents are told apart. The usage middleware takes the kind, `review` here, and `run_tool()`, `record_billed()` and `sum_usage()` moved to `app/assistant/tools.py`, where both agents import them.
- **The API:** `POST /api/review/sessions` starts a session by the group's index in the latest analysis, with the opening turn, and answers 201 with the session and the turn's usage, 404 without an analysis and 400 `unknown_group` for an index the analysis lacks; `GET` lists the sessions without their messages, the open ones first, then by their last turn; `GET …/{id}` reads one; `POST …/{id}/messages` takes up to the assistant's 4,000 characters, refuses a blank one with the code `blank`, and answers 400 `session_closed` on a closed session; `POST …/{id}/close` returns 204, again for a closed one. There is no delete: a session is a record of what was decided, and the account's deletion takes it.
- **The chat script runs the app's agent,** over a `RecordingWriter` that writes the collection in memory, so the next turn's prompt shows the note or the trial and the run leaves no trace. A turn's record holds the turn with its saved notes and trials, the tool calls with their results, the model calls and the cost, and the summary's trial column names the trial's days. The cost table counts model calls, no longer one per turn.
- **The frontend:** the session page is `/review/sessions/:id`, with the group's items as chips, the thread, the composer and *Close review*, and a deadline of 130 seconds on a turn, above the backend's 120. The opening message, "Start the review", is hidden, because the app sent it. The candidates render inside their turn, as cards with the why, the substitutes, the purchase, the losses, the gain and what is unknown, and on the latest turn of an open session each has the buttons *Try 14, 30 or 90 days*, which send "Try living without {name} for {n} days." as the person's message, so the agent proposes and starts the trial as its rules say. A candidate's name is not a link: the item dialog is a child of the home route, and the session page has no dialog of its own. The notes the agent saved and the trials it started show as lines under the turn, with no delete there: the item editor, the settings and the trial cards are where they are managed. After a turn, the items, the profile and the trials are read again, so that the dialog and the cards show what the tools wrote.
- **The review page** lists the sessions above the groups, the open ones first, and each group's card has *Review*, one start at a time on the page, whose error shows under the button, and which opens the session's page when the turn is in.
- **The tests** cover the agent with its tools, the grounding, the history, the writer, the routes with their codes, the usage records and the account scope, in `tests/test_review_sessions.py`, and the chat script's run of the app's agent in `tests/test_eval_review.py`.

### Step 7, documents

- **One ADR for the review,** [ADR-0017](adr/0017-decluttering-with-write-tools.md), beside [ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md) of step 1: the package, the direct discovery call, the second agent, the two write tools with their authorization, the grounding, the stored sessions, the trials as rows, the usage kind and the gate. The proposal stays as the record of the plan and of these decisions, and the ADRs override it where they differ.
- **The review got a section of its own in [architecture.md](architecture.md#decluttering),** after the assistant's and in its shape: the discovery, the session with its prompt, its turn, its tools, its limits, its history, its model and its storage, the grounding check, the trials and the security, with the flows and a sequence diagram of a turn under the request flows, the review in the code diagram and in the user's journey, and its own list of known limits.
- **The backlog holds the gate as a provisional decision,** because the journey was built before the synthetic reviews ran, with the commands to run and what each outcome of the stopping rule means, and the features the scope left out: per-note vectors with their triggers, notifications, following an item through donation or sale, records of individual uses, and an LLM judge with the real-collection review. The daily limit per account lists the review's routes.
- **The work is Stage 8 in the roadmap,** with two new principles' worth of text in one: a tool that writes is explicit. The brief keeps its text and gets a status that points here, to the ADR and to the gate.
- **The README gets the review** in the scenario, the features, a subsection of the engineering focus, the reviewer's map, the limitations and the next steps, whose first item is the gate. The demo gets the review's step with the planted groups as the expected outcome, and its costs as estimates, marked so, until the author's run measures them.
- **The figures of the review in the demo are estimates,** about a cent for a discovery over the seed and under a cent per turn, from the token counts of the prompts at the chat model's prices. The author's run replaces them.

### The rename to decluttering

- **The journey is called decluttering** in the code, the API, the database, the evals, the UI and the documents, instead of the excess review of this proposal and of the brief. The author chose the name on 2026-10-11, after step 7 and before the merge, because "review" said nothing about what the journey does and collided with the capture review and with the course's reviewers. The brief and this proposal keep their file names and their wording, with the names of the time they were written; [ADR-0017](adr/0017-decluttering-with-write-tools.md) and [architecture.md](architecture.md#decluttering) carry the new ones.
- **What the name reaches:** the package `backend/app/decluttering/`, its schemas `Decluttering*`, its model, `build_decluttering_model()` with `DeclutteringModelDep`, and `DECLUTTERING_REASONING_EFFORT`; the routes under `/api/decluttering/`; the tables `decluttering_analyses` and `decluttering_sessions`, renamed in the migrations themselves, not in a new one, because no database but the author's had run them; the usage kind, the note source and the LangSmith run name, each `decluttering`; the scripts `evals.decluttering.discover` and `evals.decluttering.chat`, whose files are `session-<n>` and whose summary is titled "Decluttering checks", the gate's name, beside the assistant checks; the frontend feature `features/decluttering/`, with the pages `/decluttering` and `/decluttering/sessions/:id`; and the tests.
- **What kept its name:** the sub-terms, excess, group, session and trial; the opening message "Start the review" and the prompts, because a change of a prompt is a change of behavior, which the gate must judge; and the capture review and the reviewer of the course, which the name no longer collides with. In the UI, the session's button reads *Close session*, and the list *Sessions*.
