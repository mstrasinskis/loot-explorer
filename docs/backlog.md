# Backlog

This file holds the open work: the gates of going live, what a self-hosted release still needs, the provisional decisions, the boards that the design canvas lacks, and the features and operations that nothing schedules. Add an entry when work is deferred, when a decision is taken provisionally, or when a known gap is accepted for now. When the work is done, record the outcome where it belongs, usually in an ADR or in [architecture.md](architecture.md), and delete the entry. Paths are relative to the repository root.

## Gates

Each entry says what it blocks. Going live is an instance that people other than its operator use, and nothing goes live while an entry blocks it.

### Privacy and legal terms (D3)

- **Blocks:** going live: no real data of other people goes into an instance until this entry is resolved. Until then, the author can accept it knowingly for a private trial with synthetic data.
- **Why it is open:**
  - The PRD kept all data in the browser "to avoid legal issues".
  - From Stage 3a the server stores catalogs and their photos ([ADR-0008](adr/0008-server-catalog.md)).
  - An account holds a name that the person picks and no email, so the data is pseudonymous rather than anonymous, and the data directory holds every catalog in the clear, so whoever runs an instance can read every catalog on it ([ADR-0039](adr/0039-no-encryption-at-rest.md)).
- **To resolve:** write an ADR that covers:
  - what is stored, and for how long, the logs included. The request log records the paths, which from Stage 3a hold item IDs, and no client IP. The assistant's conversation is stored too, the account's latest exchanges with the names of the items the answers cite, and a summary of the older ones, until the person clears it; the exchanges that a fold takes live on only in the summary ([ADR-0024](adr/0024-assistant-conversation-on-the-server.md)).
  - how deletion works in backups. Since Stage 3b, `DELETE /api/accounts/me` deletes an account with everything it owns, but a copy of the data directory taken before still holds it ([architecture.md](architecture.md#accounts-and-backups)).
  - who operates the instance, and where the data and its backups live: in the data directory of the instance, on the host that runs it ([ADR-0033](adr/0033-one-image-with-sqlite.md)).
  - which third parties receive data: OpenRouter and the model providers behind it, the host that runs the instance, and from What to wear Open-Meteo, which gets the person's rounded location or a place name with the server's IP address ([ADR-0018](adr/0018-open-meteo-weather.md)). LangSmith joins them only where an instance sets `LANGSMITH_API_KEY`: a trace holds the conversation and the catalog's names, so an instance that other people use traces nothing until this entry names it ([ADR-0015](adr/0015-langsmith-tracing.md)). The dictation sends recordings of the person's voice to OpenRouter and the provider behind its model, and the server keeps none. The recognitions send every photo, whatever it shows, to OpenRouter and to Google, the provider of `google/gemini-3.5-flash-lite`.
- **Until then:** demos use synthetic data only.

### Abuse and spending limits

- **Blocks:** a sign-up open to people the operator does not know. With `SIGNUP_PASSWORD` set, an instance creates an account only for a request with the sign-up password, which the operator gives only to people they trust with the credits ([ADR-0014](adr/0014-signup-password.md)).
- **Why:**
  - Everyone with an account can send photos to recognition, and the server's OpenRouter key pays for each one. They can also store items and photos.
  - A request to declutter is one request to the assistant, whose search for replaceable things judges up to 240 new pairs in up to twelve model calls, each with the notes about the person, and nothing limits the searches beyond the pace ([ADR-0036](adr/0036-decluttering-in-the-chat.md)).
  - Before you buy adds a recognition call per photo, an embedding per session and up to five model calls per turn ([ADR-0021](adr/0021-before-you-buy.md)).
  - The app bounds the pace, not the spending: an account may send 20 requests that call a model a minute, `MODEL_REQUESTS_PER_MINUTE`, so a script that keeps to it sends 28,800 a day. Each model call caps the tokens of its answer, so a call's output has a price ceiling, but not its input, which grows with the notes about the person and the tools' results. The saves' embeddings count against nothing. The checks on the model output run only after a call is billed.
  - The sign-up password is shared. It cannot be revoked per person, and nothing limits the guesses at it.
- **To resolve:** nothing plans the limits beyond the pace. The daily count of the requests that call a model, per account, left Stage 3b on 2026-09-28 and waits in [A daily limit per account](#a-daily-limit-per-account) below, and the key's small prepaid balance is the hard cap on spending. A sign-up for anyone needs at least:
  - sign-up per IP address, and an invite code per person instead of the shared password
  - items and photo storage per account. The size of a request body is already capped, before the sign-in check, and so is the upload's.
  - a daily spending budget for the server's OpenRouter key
  - 429 for each exceeded limit, as `rate_limited` answers the pace's
- **Until then:** on the author's machine, the backend binds to `127.0.0.1` ([backend/AGENTS.md](../backend/AGENTS.md)). On an instance that others reach, the sign-up password closes sign-up, the credit limit of the instance's own OpenRouter key caps the spending, and the password goes only to people the operator trusts with the credits.

## The self-hosted release

What an image for other people to run still needs, beside what [ADR-0033](adr/0033-one-image-with-sqlite.md), [ADR-0034](adr/0034-password-accounts-and-an-instance-key.md) and [ADR-0035](adr/0035-releases-and-versions.md) decide, in the steps of [Stage 9](roadmap.md#stage-9-the-self-hosted-release). It compares the app with what people expect of software they host themselves. Three entries below weigh more for such a release: [Prices in another currency](#prices-in-another-currency), [A daily limit per account](#a-daily-limit-per-account) and [Passkeys on real devices](#passkeys-on-real-devices).

### A history without secrets

- **Why:** the README once gave its readers the cloud's sign-up password and a demo token, and the history kept both. The history that this repository holds was rewritten without them: `***REMOVED***` stands in their place in every commit, and every commit carries the author's GitHub login with its `noreply` address ([security review, O-9](security-review.md#o-9--fixed--the-demo-credentials-in-the-history)). The history as it was stays in the repository's predecessor on GitHub, which is private, and in the author's clone. Neither string opens anything: the cloud of the release 0.1.0, where both worked, is taken down, with its services on Render, its Supabase project, which held the demo account, and its OpenRouter key deleted.
- **What a look through the history finds:** nothing. A script read every line that a commit of any branch adds, for the formats of the keys and tokens of the services that the project has used and of the common providers, and for long strings that look random. What it turned up is an image's digest, a hash in a lock file or in an eval's result, a test's made-up value or a picture written as text. It was a script of the moment and not a scanner with its rules, so a scanner's run is still worth its minutes ([Secret scanning](#secret-scanning)).
- **Where to start:**
  - **Delete the predecessor,** once nothing in it is missed. Until then it stays private, because it holds the two strings and the names and addresses that the commits carried.
  - **A link that opens for nobody else:** [style-guide.md](style-guide.md) links the author's design canvas, a private page.

### The advice that nobody checked

- **Why:** the advice in `backend/knowledge/` ships in the image, and wrong care advice can damage belongings. A model wrote it, a fact check by models compared it with sources, and the author approved it after that; the document on dressing for the weather came later and has had neither ([architecture.md](architecture.md#library)).
- **Where to start:** the same check of that document against sources, then the author's review.

### The README as a portfolio page

- **Why:** the repository is also the author's portfolio. The [README](../README.md) opens with the app's screens, from `docs/screenshots/`, and the start with Compose; what it still lacks is the author's to add.
- **Where to start:**
  - **A recording:** one short recording of a photo becoming items, beside the pictures.
  - **Badges of the release and the license,** beside that of the Checks workflow, now that a release gives them something to show ([ADR-0035](adr/0035-releases-and-versions.md)).
  - **The repository on GitHub:** its social preview. Its description and its topics are set.

### Another provider, or local models

- **Why:** people who host for their privacy expect to point an app at models of their own, through an OpenAI-compatible address such as Ollama's. The app speaks to OpenRouter alone: its model IDs, its transcription, its embeddings, and the prices that the app shows come from its `cost` field.
- **When:** after the self-hosted release. Until then OpenRouter is the only provider, and the app has no mode without its models (ADR-0033).
- **Where to start:** an ADR, which a new external service needs anyway. It decides what the app shows where a provider gives no cost, and which models pass the strict schema of the recognition.

### A catalog shared by a household

- **Why:** each account has a catalog of its own, and nothing shares one. A household expects one inventory that several people open and edit.
- **Where to start:** until it is built, a household shares one account, each person with a passkey of their own ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)). Sharing proper needs members of a catalog, and an answer to [edit conflicts between devices](#edit-conflicts-between-devices).

### Managing the people of an instance

- **Why:** whoever runs an instance has two commands, to list the accounts and to print a recovery code ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)). Removing somebody's catalog takes a recovery code, which signs their devices out, and a passkey made as them.
- **Where to start:** a command that deletes an account by its name. A screen for it needs an administrator, which an instance has none of.

### Keys for scripts

- **Why:** people automate what they host: a nightly export, a home automation that reads the catalog. With the token and the password gone ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)), a script takes the secret of a sign-in that a browser opened, from its cookie, and sends it as the Bearer until it expires ([ADR-0040](adr/0040-the-sign-in-in-a-cookie.md)). The image serves no interactive API pages, since `/docs` loads scripts that the site's policy refuses, and `/openapi.json` describes the API.
- **Where to start:** decide whether the API is for others to build on. If it is, named keys that Settings makes and revokes, and API pages that the policy allows; if not, nothing more.

### The conventions of home servers

- **Why:** small things that people look for in an image, and miss here: a setting for the log's level, with lines that read without a JSON parser; the user and group that own the data directory, as `PUID` and `PGID`, on a NAS; a path under another site's address, which the app cannot be served at; and templates for the app stores of home servers.
- **Where to start:** the log's level first, the rest when somebody asks. The install guide says that the app needs a host name of its own ([install.md](install.md#caddy-with-a-domain)).

### The files of a public repository

- **Why:** a public repository is expected to say how to report a vulnerability, how to contribute and what support there is, and to run its checks on every change. `SECURITY.md` with GitHub's private reporting, `CONTRIBUTING.md`, the two workflows of [ADR-0035](adr/0035-releases-and-versions.md) and Dependabot's weekly updates of the dependencies, the actions and the base images are in place; it has no issue templates.
- **Where to start:** issue templates for a bug, which asks for the version that Settings names, and for an idea.

## Provisional decisions

Each entry was decided for now and blocks nothing. It says how to settle the decision, with an eval or a check. The outcome then goes into an ADR or into [architecture.md](architecture.md), and the entry goes.

### Provisional embedding model (D4)

- **Blocks:** nothing. The author wants to revisit it together with the chat model ([D6](#provisional-chat-model-d6)).
- **Decision for now:** `voyageai/voyage-4-lite` through OpenRouter, chosen on 2026-09-24 without an evaluation.
  - OpenRouter listed it at $0.02 per million input tokens. It was released in July 2026.
  - It supports 2048, 1024, 512 and 256 dimensions. OpenRouter lists no request parameters for it, so the model's default dimension applies.
  - The Stage 4 spike confirmed a default of 1024 dimensions on 2026-09-25, so the knowledge base's vectors and the items' vectors hold 1,024 values each.
- **Why it is debt:**
  - The choice was not measured.
  - It is not the most common default either. That default is `openai/text-embedding-3-small`, which costs the same, has 1536 dimensions and is older.
- **To resolve:**
  - Restore the search eval from git, `git show d324829:backend/evals/search/` ([testing.md](testing.md#evals-in-git)), and run it with `voyageai/voyage-4-lite`, with `openai/text-embedding-3-small` as the common baseline and optionally with one stronger model.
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
- **Two newer models tried:** on 2026-11-22 the smoke checks passed 15 of 15 with each of two newer models as the chat model, twice each: `openai/gpt-6.1-terra`, listed at $1 and $5 per million tokens, for $0.0637 in the later run, and `openai/gpt-6-luna`, at $0.10 and $0.50, for $0.0201, where the chat model's run cost $0.0284 ([testing.md](testing.md#smoke-checks)). Both ran on the default's tunings, but for Terra's of the judge. As the judge of the search for replaceable things, Terra matched the seed's four planted pairs in every run, on a tuning of its own in rounds of 13 seconds, and GPT-6 Luna matched them on the default's tuning, in rounds of 47 to 62 seconds, twice the chat model's ([The search for replaceable things not calibrated](#the-search-for-replaceable-things-not-calibrated)). A trial of the assistant on the three models, nine questions asked several times each and not committed, counted the form of the answers and the tools they called. Under the prompt of that day GPT-6 Luna put Markdown asterisks around the names of buttons and screens in 8 of its 9 answers about the app, and the chat model in 2 of 9; Terra put none in 6. Under the rule that the prompt's help section has since, plain words for those names, no answer of the three held an asterisk, in 18, 18 and 6 answers about the app and 39, 51 and 18 in all, and each question called the tools it called before. A wording tried first, in the rule of every answer, took the asterisks away too, and with it the chat model stopped asking the knowledge base how to dress on the question of what to wear: in none of 11 answers, against 11 of 31 under the prompt of that day and 4 of 18 under the rule kept. Under the three wordings together GPT-6 Luna asked it in 11 of 12 answers and Terra in 6 of 6. So a rule for one kind of answer can change another, and a change to a prompt is measured on each model that runs on it. A trial of Before you buy on the three models, sessions on three things with a weak reason and a good one, each repeated two or three times and not committed, counted the form of the turns. No turn of any model held Markdown or an item's ID. Under the rules of that day the chat model and GPT-6 Luna asked a turn's question twice, at the end of the reply and in its own field, which the session shows under the reply: each in 10 of 21 turns, 8 and 9 of them among the 9 opening turns, and Terra in none of 14. Under the rule that the rules have since, a reply of statements alone, without a question mark, no turn of the chat model asked twice in 31, and none of Terra's in 14, while GPT-6 Luna still did in 4 of 7 opening turns. Three wordings tried before it, in the rule of the question, in the rule of the first turn and in the descriptions of the turn tool's fields, changed nothing on either Luna, so GPT-6 Luna has no rules of its own. The server therefore drops the question of a turn whose reply ends in a question itself, whatever the model: over the trial's 231 turns, 60 asked twice, and it leaves one of them, whose reply asks in its middle. To the good reason of a need that nothing covers, a week on a river every July with a rental dearer than the purchase, Terra answered that it is a good reason and stopped, in 6 sessions of 6; GPT-6 Luna said so and asked about the storage; and the chat model kept arguing, with waiting, renting and a used one, in 5 sessions of 6. To a jacket torn beyond repair all three stopped. Whether the chat model should stop there too is the author's to say: the rules name such a need a good reason. The extraction of the functions, 18 of the seed's items read twice by each model, kept its rules on all three: a median of 4 functions an item, every phrase in English and starting with a verb, 142 of 144 phrases of two to five words for the chat model, 133 of 138 for GPT-6 Luna and all 139 for Terra, the others six or seven words long, no function for a record that does not say what the thing is, and an instruction in a note followed by none. Nothing measured what the answers say, in either chat, beyond the smoke checks, and neither model is the chat model: the switch is the author's.
- **Both offered:** since [ADR-0038](adr/0038-quick-and-thorough-chats.md), a person chooses *Quick* or *Thorough* in Settings for the assistant and the Before you buy sessions, and the thorough mode, a new account's, runs on `THOROUGH_CHAT_MODEL`, `openai/gpt-6.1-terra` by default. `CHAT_MODEL` stays the quick mode's, and the judge's and the extraction's always.
- **To resolve:** an eval with more conversations, follow-ups included, and a judge of the answers, as the search eval measured the search. Nothing plans it.
- **Cost of a switch:**
  - a new `CHAT_MODEL` value
  - a run of the smoke checks on it
  - a tuning for the model in each use whose prompt or reasoning effort does not fit it ([ADR-0037](adr/0037-tunings-by-model.md)), the assistant's when the model lacks `none`. The Gemini Flash models above have `low` as their lowest.

### Provisional recognition model

- **Blocks:** nothing.
- **Decision for now:** `google/gemini-3.5-flash-lite`, chosen by the Stage 2 eval on 2026-09-24 ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)).
- **Why it is debt:**
  - The choice rested on two synthetic photos, and the eval has only three, so its outcome may not hold for other photos.
  - The top two models were close: a box score of 0.953 for the baseline against 0.944 for `google/gemini-3.8-flash`, by the golden boxes of the time. Both models have changed since.
- **To resolve:** when a model looks promising, run `evals.recognition.run` with it against the configured model and decide on its report ([testing.md](testing.md#recognition-eval)). A switch gets a new ADR, and the new default its own commit.

### The search for replaceable things not calibrated

- **Blocks:** nothing. The groups that the search shows are leads, which the person decides on with a mark.
- **Why it is open:** every number of the search is a guess ([ADR-0036](adr/0036-decluttering-in-the-chat.md)). `FUNCTION_MATCH_THRESHOLD`, the cosine similarity from which two functions make their items a pair for the judge, is 0.75, where the replaceable eval still found all four planted pairs of the seed, among 234 ([testing.md](testing.md#replaceable-eval)). The judge reads twenty pairs a call at a medium reasoning effort, six calls run at once, and a search judges 240 new pairs at most within three minutes. The chat's estimate counts 45 seconds for a round of calls. A run of the eval's judged stage reads the 234 pairs for $0.05, in two rounds of about 30 seconds. On version 1 of the judge's prompt the verdicts matched one of the four pairs that the answer key lets go and one of the three that it keeps apart, and on version 2 three of the four and two of the three, in each of its two runs. The two runs did not miss the same pair: one kept the field jacket and the other the headphones, both let either pool towel go, and of the eight pairs in which an item could go five were the same. So one run cannot tell two settings apart by a pair or two. `openai/gpt-6.1-terra` as the judge matched all four pairs and two of the three kept apart in each of its four runs. On the chat model's tuning it let an item go in 13 and 14 pairs, some of them wrongly, such as the blanket for the sweater, for $0.08 and $0.14 a run in rounds of 16 to 32 seconds; on a tuning of its own, one rule more at the reasoning effort `low`, in 10 and 8 pairs, none of those among them, for $0.06 a run in rounds of 13 seconds. `openai/gpt-6-luna` on the chat model's tuning matched all four pairs and one and two of the three kept apart in its two runs, with an item to go in 9 and 11 pairs, for $0.02 to $0.03 a run, in rounds of 47 to 62 seconds, longer than the chat's estimate. Every run of the two models let the duffel go for the suitcase, which the key keeps apart: the suitcase's own note says that it is used for weekend trips, so the verdict follows what the judge reads, and the key or that note may be what is wrong. Nothing has measured a higher reasoning effort or smaller calls. Trials outside the committed runs found no prompt for `openai/gpt-6-luna` that did better than the chat model's, and at the effort `low` it answered in rounds of 15 seconds and lost up to three of the four pairs.
- **To resolve:** each measured by several runs of the judged stage that the author starts, because two runs of one setting differ in three of their eight pairs: a higher reasoning effort, fewer pairs a call, another model, for the judge or for every chat, and a field of the verdict that names the reason to keep both from a closed list, which the code can hold the two answers to, and the author's word on the duffel with the suitcase in the key, until the verdicts match the answer key in every run; then the numbers are set, in `backend/app/config.py`, `backend/app/decluttering/judgment.py` and `backend/app/decluttering/search.py`. A change to the judge's prompt for a model raises the version of that model's tuning, and a change to what the judge reads raises every tuning's ([ADR-0037](adr/0037-tunings-by-model.md)). Then this entry goes.

### Duplicate threshold not calibrated for template version 3

- **Blocks:** nothing. The duplicate check only warns.
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Duplicate check](architecture.md#duplicate-check)) and was carried over. The captures and the results of both evals were made with the old prompt. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes. On 2026-09-28 the prompt changed once more: the size, with its minimum weights, and the volume estimate went, and the model gives only the dimensions in centimeters. The embedding template holds neither, but the capture round sees the new prompt, so the same runs cover that change too. On 2026-10-10 the prompt changed once more: the model names one to three colors instead of one, and the template, still version 2, puts them on one line. The same runs cover that change too. On 2026-10-11 notes replaced the description, the tags, the material, the weight and the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the prompt asks for three to six notes in their place, and the template, now version 3, renders the name, the category, the colors, then one line per note. The captures from before the notes read as items with one note, their description. The same runs cover that change too. On 2026-10-19 the prompt began to ask for the functions of each item ([ADR-0022](adr/0022-item-functions.md)), which the template does not hold, so the same runs cover that change too.
- **To resolve:** the author restores the search eval from git, `git show d324829:backend/evals/search/` ([testing.md](testing.md#evals-in-git)), runs its capture round and the eval with the current prompt, calibrates the threshold again and records it in [architecture.md](architecture.md#duplicate-check). Then this entry goes.

### The prompts of Before you buy checked only by the smoke checks

- **Blocks:** nothing in the code. Before you buy is built ([ADR-0021](adr/0021-before-you-buy.md)), and its tests run scripted turns.
- **Why it is open:** the recognition prompt of Before you buy, `build_before_you_buy_prompt()` in `backend/app/recognition/prompt.py`, the session rules in `backend/app/before_you_buy/prompt.py` and the assistant's offer of a session have run against a real model only in the smoke checks, because the runs spend credits and are the author's. The smoke checks see that each works: the offer, the recognition of a kitchen corner and a session on a black rain jacket ([testing.md](testing.md#smoke-checks)). Nothing has measured whether the prompt leaves a shop's fittings out and reads the prices from the tags, whether the opening names only the alike items among the ten nearest, or whether the agent stops at a good reason.
- **To resolve:** the author's runs. The recognition of Before you buy in the app on a few photos of products, on a shelf, on a screen and in a hand, some with a price tag, and a few sessions in the app on the seed catalog: a thing that duplicates an item, one that nothing is like, and one argued with a good reason. A prompt that needs a change gets a commit of its own, and the outcome goes into [architecture.md](architecture.md#before-you-buy). Then this entry goes.

### The knowledge base's full-text side

- **Blocks:** nothing. The vector side ranks the knowledge base well on its own.
- **Why it is open:** the hybrid search ranks the chunks by vector and by full text, and fuses the two ([architecture.md](architecture.md#knowledge-base-rag)). The full-text side matches only a chunk that holds every word of the question, so in the search eval, on PostgreSQL's full text with the same rule, it matched 10 of the 22 questions, while the vector side alone ranked an expected section first for all 22. The knowledge base now runs on SQLite's FTS5 ([ADR-0033](adr/0033-one-image-with-sqlite.md)), whose ranking no eval has measured ([testing.md](testing.md#what-nothing-checks)), and the eval's 22 questions are easy: they tell neither the chunk sizes nor the two sides apart.
- **To resolve:** restore the search eval from git, `git show d324829:backend/evals/search/` ([testing.md](testing.md#evals-in-git)), with harder questions, such as ones that two documents answer together, and run it on FTS5 with the full-text side and without it. If the full text changes no answer, it goes, as the catalog search's went; if it misses questions that it should match, a match on some of the words could replace the match on all. Then this entry goes.

## Design

The design canvas, the author's private claude.ai artifact, draws the main screens of the app in both themes, and the guide's [Screens](style-guide.md#screens) show its renders ([ADR-0020](adr/0020-heather-and-mist.md)).

### The boards that the canvas lacks

- **Blocks:** nothing. A screen or a state that no board draws is built from the guide's components alone, and its board then draws what the app shows.
- **What:** these screens and states of the app are not drawn yet, in either theme:
  - the start screen, with *Sign in with a passkey*, *Use a code*, *Create a new catalog* with the sign-up password, *Your sign-in expired* and the notice on plain HTTP
  - Settings' *Account*, with the name, *Sign out*, *Sign out everywhere* and *Delete catalog*, and *Passkeys*, with the list and whether each syncs, the ask for a second passkey, *Add a passkey* in its two steps, *Remove* and *Add a device* with its code, each change with the dialog that confirms it with a passkey
  - the item's editor and the photo's editor
  - the capture before its photo, while it analyses, after a failure and when it found nothing
  - the groups of a search for replaceable things under an answer of the chat, each thing with *Could go*, *Only this one:* or *No longer in your catalog*, and the buttons *Loved* and *Rethink*, the line under the groups, the chat's line while a search runs, and the two buttons on a thing's card; the decluttering renders show a page, a session and a trial that the app does not have ([style-guide.md](style-guide.md#decluttering))
  - the chat before the first question, with its greeting, *What can you do?* and the example questions, the steps while an answer is prepared, a clarifying question, the sources, and the offer to share the location with its notice
  - Settings while it loads, after a failure, with no notes and with no AI requests
  - Before you buy: the menu's item, the page without a photo, the recognition, the pick of a thing, the start, nothing found and a failure, the session with its decisions and once closed, and the chat's offer *Think it over*
  - the confirmations of a deletion
  - the catalog page, *Your things*, with its menu item: the grid with the search, the chips of the marks, *Loved* and *To rethink*, and of the categories, the order's menu, a thing's mark in its photo's corner, a name over a photo on hover, a thing without a photo, a thing open beside the grid, the loading, a failure, a view that matches nothing and the empty catalog
- **Where to start:** the canvas, with the guide's components only; then the renders of the new boards into `docs/style-guide/` and the guide's [Screens](style-guide.md#screens).
- **Done when:** the canvas has a board for each of these screens and states.

### The boards with an earlier name

- **Blocks:** nothing. The renders in `docs/style-guide/` show the wordmark as the guide writes it.
- **Why:** the canvas still draws the wordmark of an earlier name, in the headers of its boards and on the logo's board, and has that name in its title. The renders come from copies of the boards that write *Loot Explorer*, and on the logo's board the lockup's name is 72 px and its tagline 26 px, where the canvas has 100 and 30, since the longer name does not fit the panel at that size. A render made from the canvas as it is would bring the earlier name back.
- **Where to start:** the wordmark on the canvas as the guide's [logo](style-guide.md#the-logo) writes it, in the boards' headers and on the logo's board, with the lockup as `logo.png` shows it, and the canvas's title. A board renders outside the canvas, from its file and the canvas's runtime in a headless Chromium at the board's size, a phone board at twice it: the six boards without a wordmark come out pixel for pixel as their renders.
- **Done when:** a render of each board from the canvas equals its picture in `docs/style-guide/`.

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

- **Why:** the assistant has eight tools: five that read the catalog and the knowledge base, `search_catalog`, `list_catalog`, `summarize_catalog`, `search_knowledge_base` and `search_help`, then `get_weather` ([ADR-0018](adr/0018-open-meteo-weather.md)), `find_replaceable`, which stores the verdicts of its search ([ADR-0036](adr/0036-decluttering-in-the-chat.md)), and `update_item`, the one that changes an item. Further tools are decided once those work.
- **Candidates:**
  - an ownership-cost calculation, per use and per year. It must handle an unknown purchase date (`-1`) and never-used items (`daysBetweenUses === 0`).
  - an item's age in what `search_catalog` and `list_catalog` return, now that the prompt holds the date of today when the app sends it, or a tool for one item's details. Their results already hold the price, the upkeep and the usage frequency.
- **Where to start:** after Stage 5. A new tool's account comes from the request, and one that changes the catalog follows `update_item`: only an item that a tool returned in the request, only what the user asked for, and the old value in the answer.

### A wrong alert for a file that is not an image

- **Why:** the Stage 6 journey review of 2026-09-27 saw that when the picked file is not an image, the alert says that the camera could not provide a photo, though no camera was involved. The review's other finding, the catalog opening scrolled far down after "Add N Items", went with the item list on 2026-09-28.
- **Where to start:** a second wording in `handleStartCapture` of `frontend/src/features/capture/CaptureButton.tsx` for a file that cannot be read as an image.

### A daily limit per account

- **Why:** Stage 3b proposed a bound on the requests that call a model, per account and day. On 2026-09-28 the author decided to run without a limit for now, and the limit left the stage. The key's small prepaid balance stays the hard cap on spending ([Abuse and spending limits](#abuse-and-spending-limits)).
- **Decluttering adds a kind of run** that the design below must cover: the search for replaceable things inside a request to the assistant, `POST /api/assistant/messages`, up to twelve calls of its judge beside the assistant's own ([ADR-0036](adr/0036-decluttering-in-the-chat.md)).
- **Before you buy adds two more** ([ADR-0021](adr/0021-before-you-buy.md)): its recognition, `POST /api/before-you-buy/recognize`, and its session turns, `POST /api/before-you-buy/sessions`, which embeds the thing before the opening turn, and `…/{id}/messages`, each up to five model calls.
- **The design, as decided while detailing 3b:** count the account's `usage_records` of the UTC day, which are the billed calls that Settings already shows, so an assistant question counts each of its model calls, the judge's calls of a search included, and every saved item its embedding. The number is a setting. A dependency after `require_client_header` counts and commits, and refuses `POST /api/recognize`, `POST /api/transcribe`, `POST /api/items/duplicates`, `POST /api/functions/refresh`, `POST /api/assistant/messages`, `POST /api/before-you-buy/recognize`, `POST /api/before-you-buy/sessions` and `POST /api/before-you-buy/sessions/{id}/messages` with 429 and a code of its own before any model call; the per-minute limit's dependency, `within_request_limit()` in `backend/app/request_limit.py`, already sits on those eight routes, and on the import of a catalog, which this design has not weighed. A save at the limit keeps the item and skips its embedding in `embed_item`, with a log line, for the backfill. The seed and the backfill stay unlimited. The frontend adds the code to `ERROR_CODES` in `src/api/errors.ts`, and its text to `userMessage()` there, which every feature shares, as it shares that of `rate_limited`.
- **Where to start:** `backend/app/dependencies.py` for the dependency, `backend/app/usage/service.py` for the count, `backend/app/search/index.py` for the save. The DB-less tests override the dependency in `without_accounts()` of `backend/tests/conftest.py`.

### Names for the form fields

- **Why:** in a check of the app on 2026-09-30, Chrome's DevTools listed seven issues at the info level, each "A form field element should have an id or name attribute". They break nothing, but autofill and password managers recognize a field by its name. The screenshot did not show which fields they were. In the code, the chat's textarea has neither, and Radix's `Select`, `RadioGroup` and `Slider` put a hidden native input in the form they sit in, named only by the component's `name` prop.
- **Where to start:** a `name` for the `Textarea` in `frontend/src/features/assistant/AssistantChat.tsx`, and for the Radix fields in `frontend/src/components/fields/SelectField.tsx`, `frontend/src/components/fields/ColorSelectField.tsx`, `frontend/src/features/inventory/ItemMaterialSelectField.tsx` and `frontend/src/features/inventory/DaysBetweenUsesField.tsx`. Then the Issues panel, on the chat and on a review of a photo, must list none.

### Per-note vectors

- **Why:** a note is found through its item's embedding ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)): the item's text renders the name, the category, the colors and one line per note, and the notes about the person are not embedded at all, because the prompts hold them whole. Two triggers would change that: notes about the person that no longer fit in a prompt, and items with so many notes that one note's signal drowns in the item's vector. Neither has fired: the seed's owner has a few dozen notes, and an item has 30 at most.
- **Where to start:** the notes' vectors in the item's row beside its own and its functions', as `function_embeddings` holds those, written by the same background task, and a search of the notes for the prompts that hold them whole. Nothing is planned until a trigger fires. The functions of an item have vectors of their own ([ADR-0022](adr/0022-item-functions.md)), on the pattern this entry describes.

### A reminder of the things to rethink

- **Why:** a thing marked *Rethink* waits under the chip *To rethink* of *Your things* until the person looks there, and nothing brings it back to them, in the app or outside it; the mark holds no date ([ADR-0036](adr/0036-decluttering-in-the-chat.md)). The product brief of Stage 8 left notifications undecided.
- **Where to start:** the app has no push channel, no email and no scheduler. The day of the mark beside it, and a line in the chat about the things marked long ago, cost nothing. Anything beyond needs a channel, which is an external service and an ADR.

### Following an item through donation or sale

- **Why:** a thing that the person lets go, marked *Rethink* or not, leaves the catalog by the bin of its card, with its photo, and leaves no trace. Where it went, and for how much, is not recorded, and the brief left the disposal choices open.
- **Where to start:** a note on the item before its deletion, or a state of the item, such as parted with, which the search for replaceable things, the assistant's tools and the statistics would have to respect.

### Records of individual uses

- **Why:** the catalog holds how often an item is used as one figure per item, which the recognition guesses and the person edits, and nothing records a use. The judge of the search for replaceable things reads the figure, and would judge better with evidence of use. Usage from photos, a use recorded when the recognition sees an item again, was out of Stage 8's scope.
- **Where to start:** a `uses` table, or a note per use, and a way to record one: a button on the item, or the recognition noting an item it recognized again. The cost per use and `summarize_catalog` would then read the records.

### An LLM judge over the decluttering journey

- **Why:** the tests of the search for replaceable things run on a scripted judge, and the smoke check `assistant-replaceable` sees only that a request to declutter the bags gets a search that compared a pair. The replaceable eval compares the judge's verdicts and the groups with the seed's answer key, and no run of it is committed ([The search for replaceable things not calibrated](#the-search-for-replaceable-things-not-calibrated)). Nothing measures the assistant's side: whether it searches the part of the catalog that a request names, and whether its reply presents the groups as the prompt asks. The brief says that a review on a real collection decides whether the reduction decision is trustworthy, and the privacy gate governs it ([D3](#privacy-and-legal-terms-d3)).
- **Where to start:** the shape of the assistant checks in git, `git show d324829:backend/evals/assistant/`, over recorded conversations that ask to declutter the seed or a part of it: a judge model over the replies and the groups, and the same results folders. The real-collection review waits for D3.

### What you let go this year

- **Why:** the home renders of Heath open with a figure: the things let go this year, *14 things*, with the month's change, *+2 in October*, and a chart of the catalog's size over the year, *132 → 118* ([style-guide.md](style-guide.md#home)). It is the decluttering journey's result in one number, and the app has none of it: a thing let go leaves the catalog by the bin, and a deleted item leaves no trace. The render's *0.4 m³ of space back* needs the items' volume, which left with the dimensions ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), so it stays out unless they come back.
- **Where to start:** a record of the deletions, or of the things let go, with their day, for the count by month, and a count kept per day for the catalog's size over time. [Following an item through donation or sale](#following-an-item-through-donation-or-sale) decides what *let go* counts.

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
- **The photo in view:** the review scrolls as a whole page, so the photo leaves the screen after the first rows, and the mark would go unseen. The render keeps the photo in place and scrolls the rows in a column of their own, so this feature brings that layout to the review.
- **Where to start:** a marker's look for the pointed thing in `frontend/src/features/capture/preview/CapturePhotoOverlay.tsx`, beside the larger one of *Needs a look*, and the current row of the style guide.

### A missed thing from a point on the photo

- **Why:** the desktop render of the capture says *Missed something? Click it on the photo.*: a click names a point, and the app recognizes the thing there and adds it to the review ([style-guide.md](style-guide.md#capture)).
- **Where to start:** the question of [Recognize one item again](#recognize-one-item-again), what the model gets, such as a crop around the point, and a check of its own, since the recognition eval sends whole photos.

### The decluttering matrix

- **Why:** the decluttering renders show a group as a matrix: its items against its purposes, a dot where an item serves a purpose, a total per purpose, *Bags per job*, and a guessed purpose with a question mark, which a click corrects ([style-guide.md](style-guide.md#decluttering)). The groups in the chat show the job that a group shares and what only each thing does as lines, not as a matrix of the things against their purposes.
- **Where to start:** the purposes of each thing of a pair in the judge's schema, which raises the version of every tuning of the judge, drawn as a matrix under the answer, and a corrected dot written as a note on the item ([ADR-0016](adr/0016-notes-replace-the-descriptive-fields.md)), which changes what the judge reads and so asks for a new verdict.

### What Before you buy left for later

- **Why:** Before you buy was built without three parts that its design named ([ADR-0021](adr/0021-before-you-buy.md)): a list of the past sessions, which only their URLs reach now; the thing saved as an item once bought; and figures of what the person did not buy, such as the sessions closed with `skip` and the money they kept, beside [What you let go this year](#what-you-let-go-this-year).
- **Where to start:** `before_you_buy_sessions` holds the thing, its thumbnail, the outcome and the times, so the list, a `GET /api/before-you-buy/sessions`, and the figures need no change to the table. Saving the thing would open the item editor on the session's thing; its photo would be the thumbnail, because the session keeps no crop.

### Prices in another currency

- **Why:** the app keeps to US dollars, the author's choice of 2026-10-13: the item API stores the prices in them, recognition converts a price on a tag to them, OpenRouter bills in them, and every amount shows with the dollar sign. A person who thinks in another currency converts in their head.
- **Where to start:** decide whether an account keeps its prices in a currency of its own, which recognition, the item's editor and the prompts that quote prices would follow, or keeps US dollars and shows them at a rate. Rates from a service would be a new external service, with its ADR.

### Three steps of strictness

- **Why:** the pairs that the judge reads are found from `FUNCTION_MATCH_THRESHOLD` ([ADR-0036](adr/0036-decluttering-in-the-chat.md)), one number for every account, which the author calibrates on the seed. A person whose catalog turns up too much, or too little, has no way to say so, and a number in Settings would be no way to say it either.
- **Where to start:** three steps, strict, usual and loose, kept in the browser beside the theme and sent in the body of `POST /api/assistant/messages` for `find_replaceable`, as the chat sends the location, each a threshold around the calibrated one; the server stores nothing, and the checks run at the default. The calibration says what the steps should be, so this waits for it ([The search for replaceable things not calibrated](#the-search-for-replaceable-things-not-calibrated)).

### The functions in the embedding template

- **Why:** the item's embedding is made from its name, category, colors and notes, template version 3, and not from its functions, which have vectors of their own. In the template, the functions would give `search_catalog` and the duplicate check the capabilities too: "something to boil water" would find the kettle.
- **Where to start:** version 4 of the template in `backend/app/search/template.py`, one line per function after the notes, the backfill of every account on the instance, and the duplicate threshold calibrated again ([its entry](#duplicate-threshold-not-calibrated-for-template-version-3), [architecture.md](architecture.md#item-embeddings)).

### Passkeys on real devices

- **Why:** passkeys are an account's only key ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)): a catalog's creation with its first passkey, the sign-in, the confirmation of a change, a passkey's adding in Settings and its removal, and the passkey that a one-time code adds rest on tests with a fake authenticator, the specs' authenticator of software and Chromium's virtual one. On the author's Mac the passkeys of the release 0.2.0 work. Safari on the iOS Simulator, with its iCloud Keychain and a simulated Touch ID, ran every ceremony that step 4 of Stage 10 added, at `localhost`: the creation, *Use a code* with a recovery code and with a code from *Add a device*, the sign-in, the confirmations, and the refusal of a second passkey on a device that holds one. Over HTTPS, through a temporary tunnel to a throwaway instance, the author's Mac and iPhone created a catalog and signed in with its passkey. A second passkey on them, a passkey synced from one to the other, the sign-in by QR code and the Signal API remain, and the author has no Android phone or Windows computer, so Google Password Manager and Windows Hello stay untried. A failure there costs the way in: a code from *Add a device* on a device still signed in, or a recovery code from whoever runs the instance, brings the person back.
- **WebKit's prompts:** adding a passkey takes two presses, a confirmation and then the new passkey, because WebKit may give one prompt per press. In Safari on the iOS Simulator each of the two presses opens its prompt, after the request to the server that comes before it.
- **The domain:** an instance's passkeys belong to its host, that of its `BASE_URL`, and a move to another domain orphans every one of them. Each account then needs a recovery code, printed after the move ([running.md](running.md)).
- **Where to start:** on an instance served over HTTPS, from each of the author's devices, an iPhone and a Mac: create a catalog, sign out, sign in with the passkey, add a second passkey in Settings, give a code with *Add a device* and use it on another device, sign in there through the synced passkey and through the QR code, remove a passkey, and use a recovery code.
- **Locally:** `npm run dev-https` serves the dev server over HTTPS under the Mac's `.local` name, with a certificate of mkcert, so that a phone on the same network adds and uses passkeys against the local backend, with the HTTPS address as its `BASE_URL` ([frontend README](../frontend/README.md#https-on-the-local-network)). Nothing has run it from a real phone yet: the HTTPS server, its proxy and the backend's settings were checked from the Mac, and the ceremonies with the fake authenticator. Safari on the iOS Simulator needs none of it, since it opens the Mac's `localhost`, a secure context, and `xcrun simctl spawn DEVICE notifyutil -p com.apple.BiometricKit_Sim.fingerTouch.match` answers its prompt.
- **When:** on the author's server, which runs the release 0.3.0 of [Stage 10](roadmap.md#stage-10-accounts-with-passkeys-alone).

### A sign-in from another device

- **Why:** with the password gone ([ADR-0043](adr/0043-accounts-with-passkeys-alone.md)), a one-time code from Settings brings in only a device that then makes a passkey of its own. A device that makes no passkeys, and a browser on plain HTTP, do not come in at all.
- **Where to start:** the device shows a short code that lives a few minutes, keeps the secret of its request in an `HttpOnly` cookie of its own, and asks the server until a device that is signed in types the code in Settings and confirms with its passkey. It needs an answer to a code typed for a stranger, who would get a sign-in: what the approving screen shows of the device that asks comes from that device, so it stops a mistake and no deceit. On plain HTTP it also needs `BASE_URL` and the sign-in's cookie to take such an address again.

### Dictation on real devices

- **Why:** the specs run Chromium with a fake microphone that plays a tone, and mock the transcription ([testing.md](testing.md#what-nothing-checks)). Nothing has recorded in Safari, which records MP4, in Firefox or on a phone, and no real recording, in one language or a mix, has gone to the transcription model, chosen without an evaluation ([architecture.md](architecture.md#models)).
- **Where to start:** on an instance served over HTTPS, since the browser records only in a secure context, dictate a few messages from each of the author's devices, in English, in Russian and in a mix, and note what the text gets wrong, such as the names of the person's things. A paid run, so the author's.

### Other languages

- **Why:** the person may write and speak in any language, and the assistant answers in it, but the knowledge base, the help, the judge's texts of decluttering and the items' functions are in English, and every search was measured on English alone ([architecture.md](architecture.md#known-limits-and-possible-improvements)).
- **Where to start:** a multilingual embedding model, measured with queries in each language ([Provisional embedding model (D4)](#provisional-embedding-model-d4)); the stop words and the stemmer of the knowledge base's full text per language, or no full text ([The knowledge base's full-text side](#the-knowledge-bases-full-text-side)); and a decision on whether the functions and the judge's texts follow the person's language, which changes the pairs that the functions' vectors propose.

### The reply streamed as it is written

- **Why:** the chat shows each tool call of the assistant as it ends, and the reply only once the run is done, because the reply is the arguments of the reply tool, which the grounding check reads whole ([architecture.md](architecture.md#grounding-check)). A long answer therefore appears at once after a wait.
- **Where to start:** parse the reply tool's arguments as the model streams them, send the text of `reply` as it arrives, and hold back the cited items, the groups and the item to open until the check has read them whole. A Before you buy turn could follow.

### Decluttering a large part of the catalog

- **Why:** a search for replaceable things over a part of the catalog takes the handles that the tools returned in the request, at most the 50 items of `list_catalog` or the 10 nearest of `search_catalog`, so a category of more items is searched on the items shown, and a kind of thing on its ten nearest ([architecture.md](architecture.md#decluttering)).
- **Where to start:** let `find_replaceable` take the filters of `list_catalog` in place of handles, and select the items itself, as it does for the whole catalog.

## Operations

### The pictures sealed on the device

- **Why:** the pictures that a device has shown stay in the clear in its browser's HTTP cache, and whoever has the device and its browser profile reads them until a sign-out clears the cache ([ADR-0040](adr/0040-the-sign-in-in-a-cookie.md)).
- **Trigger:** a device that others share.
- **Where to start:** the app cannot seal the browser's own cache. The picture routes could answer `private, no-store` again, at the cost of a download each time a picture shows, or the app could keep the pictures in a store of its own again, sealed under a key that WebCrypto makes not extractable, IndexedDB keeps and *Sign out* deletes, which brings back the fetch of each picture by script. Either needs a revision of ADR-0040.

### The pictures after a sign-out in Safari

- **Why:** *Sign out*, *Sign out everywhere* and the deletion of the catalog answer `Clear-Site-Data: "cache"`, so that the browser drops the pictures it cached ([ADR-0040](adr/0040-the-sign-in-in-a-cookie.md)). Whether Safari honours it is not verified; where it does not, the pictures stay until the browser evicts them.
- **Where to start:** sign out in Safari on a Mac and on an iPhone, then open a picture's URL with the network off, or look in the Web Inspector's storage, and record what it shows. If the pictures stay, say so in the help and in [architecture.md](architecture.md#accounts-and-backups), or weigh the first way of [The pictures sealed on the device](#the-pictures-sealed-on-the-device).

### The searches' vectors, cached in the process

- **Why:** no index in the database serves the vectors, so every search reads all of the account's vectors from the database: about 1 KB per item, so 1 MB at 1,000 items for a search by the item, and 3 MB for the search for replaceable things at three functions an item ([architecture.md](architecture.md#scalability-one-process-and-what-sqlite-allows)). Comparing them takes milliseconds; the volume is the cost, in the reads of every search. A personal catalog of a few hundred items is far from it.
- **Trigger:** catalogs of thousands of items.
- **Where to start:** a cache in the process of the account's vectors by item, checked by a version of the account's vectors that every write of a vector bumps in the same transaction, so that a search reads the version and only the vectors that changed. A second process keeps a cache of its own, and the version keeps them right. Since the vectors are stored in the clear ([ADR-0039](adr/0039-no-encryption-at-rest.md)), a vector index in SQLite could serve them instead, at the cost of a new dependency.

### Embeddings that a failure left out

- **Why:** a save embeds the item in a background task after its commit, and an import after its own ([architecture.md](architecture.md#item-embeddings)). A failed embedding request, or a server stopped in the middle of one, leaves the item without a current vector until its next save or until someone runs `python -m app.search.backfill`, and nothing runs it on its own. Until then the catalog search, the duplicate check and the search for replaceable things miss the item, and nothing tells the person.
- **Where to start:** the image's start could run the backfill after the ingestion, as it runs the ingestion, logging a failure and serving all the same ([backend/app/AGENTS.md](../backend/app/AGENTS.md)). It spends the instance's key on whatever is missing, which is nothing on most starts.

### The catalog read whole

- **Why:** `GET /api/items` returns every item of the account in one response, without the pictures, and the frontend holds it whole through `useAllItems()`. The catalog page searches, filters, counts and sorts it in the browser, and five other places look a few items up in it: the chat's item cards and groups, the cards of a Before you buy turn, the item's container on its page, and the capture review, which numbers the new names against the old and shows the duplicate candidates. The assistant's `list_catalog` and `summarize_catalog` read the whole catalog too, and filter it in Python. The vectors are not the cost: a search over 1,000 items takes milliseconds. The response is, with the work of the browser that renders it.
- **Trigger:** catalogs of thousands of items, or a catalog page that opens slowly on a phone. Measure first, on an account seeded with 1,000 and 5,000 items: the response's size with and without compression, the route's time, and the time until the page shows on a phone.
- **Plan,** in this order, each step a change of its own that leaves the app working:
  1. **Compression.** The backend compresses nothing, and only a proxy in front may. Starlette's `GZipMiddleware` on the API's JSON, and not on the pictures or the chat's event streams, gives BREACH nothing to find, since no response's body holds a credential: the sign-in's secret travels only in a header. Measure again, as it may push the trigger far.
  2. **Lookups by ID.** `GET /api/items?id=…&id=…` returns only those items, through the `item_ids` that `list_items()` of the catalog's service already takes. The chat and a Before you buy session ask for the items of the turns they show, for each one's photo version, mark, and whether it still exists, and the item's page asks for its container. The capture needs no lookup once the server does its part: the recognition's answer numbers the names against the catalog, and the duplicate check returns what each candidate's row shows.
  3. **The page's view on the server.** `GET /api/items` takes the view of the catalog page: `q`, the words of the search over the name, the functions and the notes, each required; `category` and `mark`, each repeated; `sort`, one of `newest`, `name`, `price` and `least-used`; `limit` and `offset`. It answers with the page, `total` for the items that match, and the counts by category and by mark over the whole catalog, which the chips show. The server filters and sorts in Python over the account's rows, as the tools do, because SQLite's `lower()` and `LIKE` fold only ASCII and would miss the case of a Cyrillic word. Reading the rows costs milliseconds; sending them is the cost. Offset paging fits an order computed anyway: a save between two pages shifts the window by one, and the save's invalidation fetches the pages again. The backend's tests take the cases of `catalog.spec.ts`, so that the server's view matches the browser's before the browser's goes.
  4. **The catalog page on pages.** `useInfiniteQuery` with the view in its key, the next page fetched as the last tiles near the window, the search sent after a pause in the typing, the count from `total` and the chips from the counts. A tile's link carries the IDs loaded, so that the dialog pages through them, and `useSetItemMark` sets the mark in the loaded pages as it does in the list now. Then `useAllItems()` goes, with the route's answer without `limit`, and `limit` gets a default and a maximum.
  5. **The tools, only if the measure asks.** `list_catalog` already answers by pages of 50 and `summarize_catalog` with totals, and both read the rows on the server, where they cost milliseconds. A full-text table of the items' text in FTS5, as the knowledge base has, or the filters in SQL over the payload's JSON, would serve catalogs far larger ([ADR-0039](adr/0039-no-encryption-at-rest.md) keeps the content in the clear).
- **Each step also changes** `backend/openapi.json` and the generated types, the [API](architecture.md#api) table, the `AGENTS.md` of `src/item/` and `src/features/catalog/`, and the ten specs that mock `/api/items`. Step 4 changes the help's [your-things.md](../backend/knowledge/help/your-things.md) if the page shows its loading, and the changelog. Once the plan is done, its outcome goes to [architecture.md](architecture.md) and this entry is deleted.

### Data that no longer fits the model

- **Why:** there are no data migrations for now. A schema migration carries what a new column needs, and rows that a change leaves outside the model, such as items holding a value that left a list, are deleted, or the database recreated, in the author's environments, which hold seed and demo data. An account with such a row fails `GET /api/items`. The migration that drops `decluttering_sessions` and `trials` drops their rows with it, and the notes with the source `decluttering` stay ([ADR-0036](adr/0036-decluttering-in-the-chat.md)).
- **Where to start:** once a catalog is worth keeping, a value leaving a list gets a data migration that rewrites the rows holding it, in the same commit. Embedding those items again is optional: only the writers compare the text hash, and `app/search/backfill.py` renews a stale embedding, one account at a time with its token.

### Health checks in the request log

- **Why:** a health check requests `GET /api/health` every few seconds, the image's of [ADR-0033](adr/0033-one-image-with-sqlite.md) and a host's, and each request writes a JSON line, in `RequestLog` of `backend/app/main.py`. The tail of a quiet instance's log then holds nothing else.
- **Where to start:** skip the line of a health check that answered 200, and keep that of one that failed, the case that the checks exist for, in `RequestLog`. The backend README's [Logs](../backend/README.md#logs) section then names the exception.

### The open findings of the security review

- **Why:** the review of 2026-10-20 fixed what it confirmed within its scope, and left the findings O-1 to O-9 in [security-review.md](security-review.md#open-findings), of which six stay open: SR-11 closes O-5, the rewrite of the history O-9, and O-2 is withdrawn. O-1, a day's spending, is the gate [Abuse and spending limits](#abuse-and-spending-limits). The others block nothing.
- **Where to start**, by finding:
  - **O-4:**
    - drop the JPEG comment from the thumbnail in `_make_thumbnail()` of `backend/app/catalog/photos.py`
    - re-encode a photo that `PUT /api/items/{id}/photo` stores, so that a direct client's metadata goes too
  - **O-6:**
    - log the number of the dropped handles instead of the handles
    - keep the DETAIL of a database error out of the log
  - **O-7:**
    - lock the session's row for a turn, or compare a version before its write
    - check the notes limit under the database's write lock
  - **O-8:**
    - on the author's machine: a Host check in the backend, `allowedHosts` of Vite limited to the local names, and `SIGNUP_PASSWORD` set
    - on an instance that others reach: a Host check against `BASE_URL`, `Cache-Control: no-store` on the API's JSON, and HSTS
- **O-3** needs a paid check with an injection case on every change of a prompt or a model. The assistant checks held one, an item whose notes carry an instruction (`git show d324829:backend/evals/assistant/cases.json`); the smoke checks have none.

## Repository hygiene

### Secret scanning

- **Why:** the scan in [AGENTS.md](../AGENTS.md#secrets) runs by hand before each commit, and nothing blocks a commit that skips it.
- **Where to start:** an optional pre-commit hook, for example gitleaks. It adds to the `.gitignore` rules; it does not replace them.

### The own embeddings client

- **Why:** [ADR-0012](adr/0012-own-catalog-search-and-embeddings.md) wrote `OpenRouterEmbeddings`, a client of our own over `httpx`, because `OpenAIEmbeddings` drops the usage and cost that OpenRouter reports, and the usage records need both. On 2026-10-03 the author asked whether that was worth it: LangSmith traces the assistant's runs now ([ADR-0015](adr/0015-langsmith-tracing.md)), and the tokens of an embedding call might be read from a trace instead, which would let `OpenAIEmbeddings` from `langchain-openai` replace the class.
- **Where to start:** check what a trace of `search_catalog` or `search_knowledge_base` holds for the embedding call, and what `OpenAIEmbeddings` reports to its callbacks. Then weigh that against what the records need: one row per billed call for every account, in the cloud too, where nothing traces, and the cost in dollars, which OpenRouter reports per request and LangSmith prices by its own model names. The duplicate check, the save and the backfill embed outside the assistant, so they would need their usage from somewhere else. If the class stays, ADR-0012 records why. If it goes, `langchain-openai` and the `openai` SDK come in, and the usage records of the kind `embedding` need a new source.
