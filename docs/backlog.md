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
  - which third parties receive data: OpenRouter and the model providers behind it, and from Stage 7 Render and Supabase. LangSmith joins them only if the cloud ever sets `LANGSMITH_API_KEY`: a trace holds the conversation and the catalog's names, so the cloud traces nothing until this entry names it ([ADR-0015](adr/0015-langsmith-tracing.md)).
- **Until then:** demos use synthetic data only.

### Abuse and spending limits

- **Blocks:** a sign-up open to people the author does not know. Until 2026-09-29 it blocked going live, because anyone who found the Render URLs could create accounts and spend the key's credits. Since then, the cloud creates an account only for a request with the sign-up password, which Render generates, and the author gives it only to people they trust with the credits ([ADR-0014](adr/0014-signup-password.md)).
- **Why:**
  - Everyone with an account can send photos to recognition, and the server's OpenRouter key pays for each one. They can also store items and photos.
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
  - The checks are seven conversations, judged by rules. They tell a broken agent from a working one and rank the candidates on cost and reliability, but not on the quality of the answers.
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

### Duplicate threshold not calibrated for template version 2

- **Blocks:** nothing. The duplicate check only warns.
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Duplicate check](architecture.md#duplicate-check)) and was carried over. The captures and the results of both evals were made with the old prompt. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes. On 2026-09-28 the prompt changed once more: the size, with its minimum weights, and the volume estimate went, and the model gives only the dimensions in centimeters. The embedding template holds neither, but the capture round sees the new prompt, so the same runs cover that change too.
- **To resolve:** the author runs, in `backend/`, `uv run python -m evals.search.capture` and `uv run python -m evals.search.run` with the new prompt, calibrates the threshold again and records it in [architecture.md](architecture.md#duplicate-check). Then this entry goes.

## Features

### Recognize one item again

- **Why:** the author suggested it on 2026-09-24. The [recognition model's choice](adr/0011-gemini-flash-lite-recognition.md) rests on the boxes, because they are the slowest thing to fix by hand. When an item's name or description comes out poorly, the user could ask to recognize that one item again and keep its box.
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

### A weather tool for the assistant

- **Why:** the first assistant plan had a `get_weather` tool, so that the assistant could suggest clothing for today's weather. The scenario left the plan on 2026-09-27, before any code, and `summarize_catalog` took its place ([More assistant tools](#more-assistant-tools)). The decision on its provider, ADR-0009, left the repository with it, and this entry keeps what it found.
- **What was decided, for reuse:** Open-Meteo's free API, checked on 2026-09-24. It needs no key and has a geocoding API, so the user can type a city. It allows non-commercial use only, with 600 calls per minute, 5,000 per hour, 10,000 per day and 300,000 per month and no uptime guarantee. Its data is CC BY 4.0, so the chat must credit Open-Meteo, and it logs IP addresses and coordinates for 90 days. The design: the backend alone calls it, coordinates are rounded to two decimal places, about 1 km, before they leave the backend, the location is neither stored nor logged, a failure is an explicit tool error and never invented weather, and the tests use recorded responses.
- **Where to start:** a new ADR, because every external service needs one ([roadmap.md](roadmap.md#principles)). It must name the provider among the third parties of the privacy terms ([D3](#privacy-and-legal-terms-d3)), and say that Open-Meteo's free API blocks commercial use of Loot Explorer until the source changes: a paid plan, a self-hosted Open-Meteo server (AGPLv3) or another provider.

### Keep the assistant's conversation across pages

- **Why:** the chat keeps the conversation in its state. Since 2026-09-28 a cited item opens over the chat and keeps it, but the capture screen, Settings and a reload still start an empty chat, which the Stage 5 local check of 2026-09-27 ran into.
- **Where to start:** a store for the conversation, and a way to start a new conversation on purpose.

### A wrong alert for a file that is not an image

- **Why:** the Stage 6 journey review of 2026-09-27 saw that when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved. The review's other finding, the catalog opening scrolled far down after "Add N Items", went with the item list on 2026-09-28.
- **Where to start:** a second wording in `handleStartCapture` of `frontend/src/features/capture/CaptureButton.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** Stage 3b proposed a bound on the requests that call a model, per account and day, as the course's optional rate-limiting task. On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([Abuse and spending limits](#abuse-and-spending-limits)).
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/items/duplicates` and `POST /api/assistant/messages` with 429 and a code of its own before any model call. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to its maps in `src/api/client.ts`, `src/features/capture/services/recognitionApi.ts` and `src/features/assistant/assistantApi.ts`, and an explicit branch for the duplicate check, whose error has no map.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

### Names for the form fields

- **Why:** in the cloud's check 5 of 2026-09-30 ([deployment.md](deployment.md#checks)), Chrome's DevTools listed seven issues at the info level, each "A form field element should have an id or name attribute". They break nothing, but autofill and password managers recognize a field by its name. The screenshot did not show which fields they were. In the code, the chat's textarea has neither, and Radix's `Select`, `RadioGroup` and `Slider` put a hidden native input in the form they sit in, named only by the component's `name` prop.
- **Where to start:** a `name` for the `Textarea` in `frontend/src/features/assistant/AssistantChat.tsx`, and for the Radix fields in `frontend/src/components/fields/SelectField.tsx`, `frontend/src/components/fields/ColorSelectField.tsx`, `frontend/src/features/inventory/ItemMaterialSelectField.tsx` and `frontend/src/features/inventory/DaysBetweenUsesField.tsx`. Then the Issues panel, on the chat and on a review of a photo, must list none.

## Operations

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

## Simplification

Each entry is one mechanism in several places, or a mixed convention, found by a review of the code. None changes what the app does, except the closed lists of color and material, which turn a silent coercion into a validation error.

### One OpenRouter client

- **Why:** `recognize_image()` in `backend/app/recognition/service.py` and `OpenRouterEmbeddings.embed()` in `backend/app/llm/embeddings.py` repeat the same POST: the key check, the headers, the timeout, the mapping to `provider_timeout` and `provider_error`, and the reading of the JSON. The usage is parsed three times, there and in `backend/app/llm/chat.py`, and the key is read out of the settings four times, in `backend/app/assistant/agent.py` too.
- **Where to start:** `backend/app/llm/openrouter.py`, with the key check, one POST helper and one reader of the usage, and the two callers on them.

### One style of dependencies

- **Why:** four things come through `Depends`: the session, the session factory, the chat model and the knowledge store. The settings, the HTTP client, the photo store, the embeddings client and the tracing are read from `request.app.state` fourteen times in five routers, most of them in `backend/app/catalog/router.py`. With `Depends`, a route's signature says what it needs, and a test can override it.
- **Where to start:** `backend/app/dependencies.py`, with an annotation for each object on `app.state`, and the routers on them.

### The catalog owns the item's vocabulary

- **Why:** `backend/app/recognition/constants.py` holds the categories, the colors and the materials, their defaults and the text limits, and the catalog, the search and the assistant import them from recognition, while `backend/app/assistant/tools.py` derives a `CATEGORIES` of its own. The direction is reversed: the catalog is the core, and recognition one of its writers. `backend/app/config.py` likewise takes the password's length bounds from `backend/app/accounts/schemas.py`.
- **Where to start:** a module of the catalog with the lists, the limits, the `Storable*` types, the usage frequencies and `DimensionsCm`, which recognition, search and the assistant import; the password bounds in `config.py`, which the account schemas import.

### Color and material as closed lists in the catalog

- **Why:** recognition gives a color and a material from its lists, and the editor offers only those, but `ItemFields` in `backend/app/catalog/schemas.py` and `UnsavedItem` in `backend/app/search/schemas.py` take any short text. The frontend therefore keeps `Item.color` as a string, checks the recognition lists against unions of its own in `frontend/src/api/contractChecks.ts`, and `frontend/src/features/inventory/itemDraft.ts` silently turns an unknown color into `multicolor` and an unknown material into `mixed`.
- **Decision:** the lists close in the catalog too, as `Literal` string values: no Python `Enum`, no TypeScript `enum`, no Postgres `ENUM`. The column stays `text`, the OpenAPI schema lists the strings, and `openapi-typescript` makes a string union of them.
- **Where to start:** `color: Color` and `material: Material` in both models. `list_catalog` in `backend/app/assistant/tools.py` takes exact colors and refuses an unknown one, as it does for categories, with the list in its docstring. A data migration rewrites the rows outside the lists to the defaults, because nothing constrained the values before. The fixtures outside the lists in `backend/tests/` and `backend/evals/assistant/cases.json` change. Then `openapi.json`, and the frontend takes `ItemColor` and `ItemMaterial` from `schema.gen.ts`, derives `ITEM_COLORS` from its swatch table, and drops the normalizers, the coercions and `contractChecks.ts`.
- **The rule, for `backend/AGENTS.md`:** adding a value is the `Literal`, the frontend's swatch rows and the regenerated contract. A value leaves a list only with a data migration that rewrites the rows holding it, in the same commit, because `GET /api/items` fails for an account with a row outside the list. Embedding those items again is optional: only the writers compare the text hash, and `backend/app/search/backfill.py` renews a stale entry.

### Smaller repeats on the backend

- **Why:**
  - "Record the usage on success and on a billed error" appears six times, such as in `backend/app/recognition/router.py` and `backend/app/search/index.py`.
  - The three commands in `backend/app/seed.py`, `backend/app/search/backfill.py` and `backend/app/knowledge/ingest.py` share one skeleton of `main()`, two near-identical counters and one pair of `except` clauses.
  - `ItemInput` in `backend/app/catalog/schemas.py` is an empty subclass. `ToolCall` and `Source` are built field by field in `backend/app/assistant/router.py`, while the catalog uses `model_validate(from_attributes=True)`.
  - `backend/app/main.py` imports the model call's timeout from `app.assistant.agent` to build the chat model. The constant belongs next to the model.
- **Where to start:** one helper for the usage, one skeleton for the commands, and the two schema shortcuts.

### Comments that tell the history

- **Why:** comments explain the code by what came before it: Dexie in `backend/app/catalog/service.py`, the stages in `backend/app/config.py` and `backend/app/recognition/constants.py`, a section of a deleted plan in `backend/app/knowledge/store.py`, `backend/app/knowledge/chunking.py` and `backend/app/search/catalog.py`, and the TypeScript SDK in `backend/app/llm/openrouter.py`.
- **Where to start:** rewrite each into the current fact, or delete it. Git holds the history.

### One way to word a failed request, everywhere

- **Why:** `userMessage()` in `frontend/src/api/client.ts` words a failed request, but four places still test `instanceof ServerUnreachableError` themselves: `frontend/src/components/app/LoadError.tsx`, `frontend/src/features/account/StartScreen.tsx`, `frontend/src/features/account/TokenSignInForm.tsx` and `frontend/src/features/capture/CapturePreview.tsx`. `frontend/src/features/assistant/AssistantChat.tsx` repeats the markup of `LoadError`, and the "Photo capture failed" alert exists three times.
- **Where to start:** the four sites on `userMessage()`, `LoadError` in the chat, and one alert.

### Where the API calls live

- **Why:** five conventions: `frontend/src/itemStore.ts` at the root, named from the time of the browser database, `frontend/src/api/searchApi.ts`, `frontend/src/features/account/accountApi.ts`, `frontend/src/features/assistant/assistantApi.ts`, the one `services/` folder in `frontend/src/features/capture/services/recognitionApi.ts`, and an inline request in `frontend/src/features/settings/SettingsAiStatsSection.tsx`. `deleteItemWithPhoto()` sends one `DELETE`, so its suffix says more than it does.
- **Where to start:** one rule, such as `features/<feature>/<feature>Api.ts`, and the code map in `frontend/AGENTS.md`.

### The item's domain files in `src/`

- **Why:** eight files of the item's domain sit at the root of `frontend/src/`: `itemTypes.ts`, `itemCategory.ts`, `itemColor.ts`, `itemMaterial.ts`, `itemDimensions.ts`, `itemPurchaseDate.ts`, `daysBetweenUses.ts`, and `itemStorageLocation.ts` with one constant for one use, next to `constants.ts` with one `MAX_IMAGE_SIZE`, which `frontend/src/features/inventory/PhotoEditDialog.tsx` passes where it is already the default.
- **Where to start:** a folder for the domain, such as `frontend/src/item/`, the constant where it is used, and the code map in `frontend/AGENTS.md`.

### Dead code in the frontend

- **Why:** `ITEM_COLOR_HEX` in `frontend/src/itemColor.ts`, `CATEGORY_SELECT_OPTIONS` and the `description` of each category in `frontend/src/itemCategory.ts`, `getItemIndexBadgeStyle()` with its tables in `frontend/src/features/capture/preview/capturePreviewUtils.ts`, `lastScrollYRef` in `frontend/src/features/capture/CapturePreview.tsx`, the wrapper `fileToDataUrlInternal()` and the wrapped-array branch of `cropImage()` in `frontend/src/utils/imageUtils.ts`, though the backend guarantees a tuple of four. The barrel `frontend/src/features/inventory/index.ts` exports eleven names, two are imported, and `NewItemCard` goes around it. Biome finds unused imports, not unused exports.
- **Where to start:** a run of `knip`, then delete.

### Form fields too general for their users

- **Why:** `FieldBaseProps` in `frontend/src/components/fields/types.ts` carries `readOnly`, `required`, `autoFocus` and `onBlur` through six components; `required` and `autoFocus` are used once each, the other two never. `ColorSelectField` is generic over the color type, with three callbacks and a double `onChange`, for one `ColorDotSelector` with one call site. `SelectField` encodes its values as `option-N` for the sake of a generic, while its one user is the category, a string, and `frontend/src/features/inventory/ItemMaterialSelectField.tsx` builds a Select of its own instead of using it.
- **Where to start:** one `SelectField` for the category and the material, the color field merged into `ColorDotSelector`, and the base props cut to what is used.

### Repeated markup in the inventory

- **Why:** `ChipSize` with a `sizeClass` table in six chips of `frontend/src/features/inventory/`; `PageBlock` in `frontend/src/features/inventory/ItemDetail.tsx` and `frontend/src/features/settings/Settings.tsx`; `ContentSection` in `ItemDetail` and `frontend/src/features/capture/preview/NewItemCard.tsx`, and `Section` in `ItemEditDialog.tsx`; the segmented control with the same classes in `PriceModeControl.tsx` and `PurchaseDateModeSwitch.tsx`; the slider with three labels in `DaysBetweenUsesField.tsx` and `PurchaseDateField.tsx`.
- **Where to start:** one `ItemChip`, one page block, one section, one segmented control, one labeled slider.

### Three forms of one price

- **Why:** `ItemDraft` in `frontend/src/features/inventory/itemDraft.ts` keeps the prices as strings. `PriceModeControl.tsx` parses them into numbers for `MoneyNumberField`, which keeps a string draft of its own and emits a number, which becomes a string again.
- **Where to start:** either the draft keeps `number | null` for the prices, or the prices are entered with `TextField type="number"`, as the dimensions are.

### The save from the capture review

- **Why:** `saveAll()` in `frontend/src/features/capture/CapturePreview.tsx` builds each `Item` field by field, and `buildPendingItems()` in `frontend/src/features/capture/preview/capturePreviewUtils.ts` lists the fields again after a spread. `creationTime` and `lastEditedTime` are made up on the client, and `toItemInput()` never sends them.
- **Where to start:** mark the server's fields in the `Item` type, so that each conversion becomes one spread.

### An import cycle in `src/api/`

- **Why:** `frontend/src/api/client.ts` imports `authState.ts`, which imports `queryClient.ts`, which imports the error classes from `client.ts`. It works by the order of evaluation.
- **Where to start:** the error classes in a module of their own, or the client told from outside what to do on a 401.

### Leftovers

- **Why:** the migration in `frontend/src/store.ts` deletes eight legacy keys, with comments on three versions, where picking the two live fields would do. The service-worker cleanup in `frontend/src/main.tsx` was temporary. `useCamera` in `frontend/src/hooks/useCamera.ts` is a hook around a plain function. `useBackOnEscape` in `frontend/src/hooks/useBackOnEscape.ts` serves one "back" link in Settings.
- **Where to start:** each file, with the frontend's checks after.
