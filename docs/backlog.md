# Backlog

This file holds the open work: the gates of going live, the provisional decisions, and the features and operations that nothing schedules. Add an entry when work is deferred, when a decision is taken provisionally, or when a known gap is accepted for now. When the work is done, record the outcome where it belongs, usually in an ADR or in [architecture.md](architecture.md), and delete the entry. Paths are relative to the repository root.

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
  - The decluttering discovery reads the whole catalog on each run, and nothing limits the runs; a session's turn is up to four model calls, each with the catalog ([ADR-0017](adr/0017-decluttering-with-write-tools.md)).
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
  - The checks are twelve conversations, judged by rules. They tell a broken agent from a working one and rank the candidates on cost and reliability, but not on the quality of the answers.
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

- **Why:** the course asks for at least three tools. Stage 5 meets that with `search_catalog`, `list_catalog`, `search_knowledge_base` and `summarize_catalog`. Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`daysBetweenUses === 0`).
  - an item's age in what `search_catalog` and `list_catalog` return, with the date of today in the prompt, or a tool for one item's details. Their results already hold the price, the upkeep and the usage frequency.
- **Where to start:** after Stage 5. Like the Stage 5 tools, a new tool only reads, and its account comes from the request.

### What to wear

- **Why:** the author asked for it on 2026-10-11: when the person asks what to wear, the assistant picks an outfit from the catalog for the weather, with an optional when and where. The first assistant plan had this scenario, with a `get_weather` tool; it left the plan on 2026-09-27, before any code, and `summarize_catalog` took its place ([More assistant tools](#more-assistant-tools)). ADR-0009, which chose the weather provider, left the repository with it, and this entry keeps what it found. The scenario is "What to wear" in the docs and the app, and `outfit` where the code needs a name, such as the eval cases.
- **The flow, as decided on 2026-10-11:** a question in the chat, in free text, with no button or form of its own. The model reads the when and the where from the question: "What should I wear tomorrow?", "… to the office?", "… in Riga on Saturday?". The when is a day, today by default, and a part of the day when the question names one. The where is a place, an occasion or both: a place, such as a city, is where the weather is looked up, through Open-Meteo's geocoding, and an occasion, such as the office, a wedding or a hike, shapes the choice. Without a place, the weather is looked up at the person's approximate location, which the browser gives with the person's permission.
  - **The tool:** `get_weather` takes a day, a part of the day and an optional place, and reads the location from the request, never from the model's arguments. With neither a place nor a location, it fails with an error of its own, the reply says that it needs the person's location or a place, and the response says so in a field, such as `needsLocation`. The forecast is Open-Meteo's hourly one, 16 days, in the place's time zone; for a day beyond it the tool says that there is no forecast, and the assistant says so. To resolve "tomorrow" or "Saturday", the prompt needs the date of today in the person's time zone, which the app sends with the request; [More assistant tools](#more-assistant-tools) lists the date already. The part of the day is a fixed window of local hours, the same for everyone, and the model picks it from the question's words: morning 6–12, day 12–18, evening 18–23, night 23–6, and a day without a part 7–22, without the night. A night belongs to the day whose evening it follows, and when the question leaves that open, the model asks, as the prompt requires of any ambiguity. A question over several days, such as the weekend, gets one window per day. The tool cuts the hours of the window and returns a summary that the code computes, not averages, because a mean hides what dressing depends on: the temperature as a range, measured and felt; the precipitation as a sum, with the hours it falls in and its highest probability; the strongest gust; and the most severe weather code of the window. The model then needs no arithmetic, and an answer such as "8 to 15 degrees, rain in the afternoon, gusty" comes from one line of the result.
  - **The permission:** on that field, the app shows a button under the reply, "Share my location". The tap asks the browser, which shows its own prompt, from a user gesture as the browsers expect, in a secure context, which HTTPS in the cloud and localhost give. With a position, the app rounds it to two decimal places, about 1 km, before it leaves the device, and sends a user turn, "Use my location", with the coordinates in the body of the request, never in a URL: a second paid turn, which answers. When the person denies the permission, or the browser has it denied already, which the Permissions API tells where the browser supports it, the app says under the reply that it cannot answer without a location, and names the two ways out: allow the location in the browser, or name a place in the question. With a place in the question, no permission is asked at all. Once the browser has granted the permission, the app could attach the location to the first request and save the second turn; that is decided later.
  - **Privacy:** nothing stores or logs the location. The backend alone calls Open-Meteo, as it alone calls every provider; it passes the location on and keeps nothing, the tool's result names no coordinates, and a LangSmith trace holds the tool's arguments and the forecast, not the coordinates ([ADR-0015](adr/0015-langsmith-tracing.md)).
  - **The answer:** the items come from `list_catalog`, by the categories clothing, footwear, accessories and sports, and from `search_catalog` for an occasion; a category of more than 50 pieces is cut at the tool's limit, which the model sees as a count. A knowledge document on dressing for the weather, layers, temperatures, rain and wind, gives the advice a cited source, as the care advice has one, and the reply credits Open-Meteo as a source beside it, as its CC BY 4.0 data requires.
- **What was decided on the provider, for reuse:** Open-Meteo's free API, checked on 2026-09-24. It needs no key and has a geocoding API, so the user can type a city. It allows non-commercial use only, with 600 calls per minute, 5,000 per hour, 10,000 per day and 300,000 per month and no uptime guarantee. Its data is CC BY 4.0, so the chat must credit Open-Meteo, and it logs IP addresses and coordinates for 90 days. A failure is an explicit tool error and never invented weather, and the tests use recorded responses.
- **Where to start:** a new ADR, because every external service needs one ([roadmap.md](roadmap.md#principles)). It must name the provider among the third parties of the privacy terms ([D3](#privacy-and-legal-terms-d3)), with the rounded location that goes to it, and say that Open-Meteo's free API blocks commercial use of Loot Explorer until the source changes: a paid plan, a self-hosted Open-Meteo server (AGPLv3) or another provider. Then `backend/app/assistant/tools.py` for the tool, `backend/app/assistant/schemas.py` for the location in the request and the field in the response, with `backend/openapi.json` and the frontend types regenerated, and `backend/app/assistant/prompt.py` for the tool's line, the date of today and the scope, where a haiku about the weather is the example of a request out of scope. In the frontend, `frontend/src/features/assistant/AssistantChat.tsx` for the button and the two messages, with the geolocation mocked in its tests. The eval, `backend/evals/assistant/cases.json`, gets cases on recorded Open-Meteo responses: a question without a location, one with, one with a place, one with an occasion and one beyond the forecast.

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
