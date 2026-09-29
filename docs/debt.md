# Debt

This file lists provisional decisions and known gaps that must not be forgotten. Each entry says what it blocks and how to resolve it.

- Add an entry when a decision is taken provisionally, or when a known gap is accepted for now.
- When an entry is resolved, record the outcome where it belongs, usually in an ADR or a stage plan, and delete the entry.
- Nothing goes live while an entry blocks it. [Stage 7](plans/stage-7-cloud-deployment.md) prepared the deployment on Render and Supabase, and going live is the author's step ([deployment.md](deployment.md#going-live)).

| Entry | Blocks |
|-------|--------|
| [Privacy and legal terms (D3)](#privacy-and-legal-terms-d3) | Going live on Render and Supabase, which Stage 7 prepared |
| [Abuse and spending limits](#abuse-and-spending-limits) | A sign-up open to people the author does not know. The sign-up password keeps it closed. |
| [No Content Security Policy](#no-content-security-policy) | Going live on Render and Supabase, which Stage 7 prepared |
| [Provisional embedding model (D4)](#provisional-embedding-model-d4) | Nothing. Revisit it with the chat model (D6). |
| [Provisional chat model (D6)](#provisional-chat-model-d6) | Nothing. The Stage 5 checks confirmed it on 2026-09-27, and an eval of the answers would settle it. |
| [Provisional description judge](#provisional-description-judge) | Nothing. The Stage 2 model choice does not use its scores. |
| [Provisional recognition model](#provisional-recognition-model) | Nothing. It rests on two synthetic photos. |
| [Duplicate threshold not calibrated for template version 2](#duplicate-threshold-not-calibrated-for-template-version-2) | Nothing. The check warns with the threshold of version 1. |

## Privacy and legal terms (D3)

- **Blocks:** going live. Stage 7 prepared the deployment on 2026-09-28, and no real data goes into the cloud until this entry is resolved. Until then, the author can accept it knowingly for a private trial with synthetic data ([deployment.md](deployment.md#going-live)).
- **Why it is open:**
  - The PRD kept all data in the browser "to avoid legal issues".
  - From Stage 3a the server stores catalogs and their photos ([ADR-0008](adr/0008-server-catalog.md)).
  - Token accounts hold no names or emails, but the data is pseudonymous rather than anonymous ([ADR-0006](adr/0006-token-accounts.md)).
- **To resolve:** write an ADR that covers:
  - what is stored, and for how long, the logs included. uvicorn's access log records client IPs next to the request paths, and from Stage 3a the paths hold item IDs.
  - how deletion works in backups. Since Stage 3b, `DELETE /api/accounts/me` deletes an account with everything it owns, but a dump taken before still holds it ([architecture.md](architecture.md#accounts-and-backups)).
  - who operates the service, and where the data and its backups live. From Stage 7, Render runs the app and Supabase holds the database and the photos, both in Frankfurt ([ADR-0013](adr/0013-render-and-supabase.md)).
  - which third parties receive data: OpenRouter and the model providers behind it, and from Stage 7 Render and Supabase
- **Until then:** demos use synthetic data only.

## Abuse and spending limits

- **Blocks:** a sign-up open to people the author does not know. Until 2026-09-29 it blocked going live, because anyone who found the Render URLs could create accounts and spend the key's credits. Since then, the cloud creates an account only for a request with the sign-up password, which Render generates, and the author gives it only to people they trust with the credits ([ADR-0014](adr/0014-signup-password.md)).
- **Why:**
  - Everyone with an account can send photos to recognition, and the server's OpenRouter key pays for each one. They can also store items and photos.
  - The app bounds neither the number of requests nor the spending. The checks on the model output run only after a call is billed.
  - The sign-up password is shared. It cannot be revoked per person, and nothing limits the guesses at it.
- **To resolve:** no stage plans these limits. Stage 7 prepared a deployment without them on 2026-09-28. The daily count of the requests that call a model, per account, left [Stage 3b](plans/stage-3-catalog-storage.md) on 2026-09-28 and waits in the [backlog](backlog.md#a-daily-limit-per-account), and the key's small prepaid balance is the hard cap on spending. A sign-up for anyone needs at least:
  - sign-up per IP address, and an invite code per person instead of the shared password
  - items and photo storage per account. The upload size is already capped.
  - a daily spending budget for the server's OpenRouter key
  - 429 for each exceeded limit
- **Until then:** on the author's machine, the backend binds to `127.0.0.1` ([backend/AGENTS.md](../backend/AGENTS.md)). In the cloud, the sign-up password closes sign-up, the credit limit of the cloud's own OpenRouter key caps the spending, and the password goes only to people the author trusts with the credits ([deployment.md](deployment.md#the-sign-up-password)).

## No Content Security Policy

- **Blocks:** going live.
- **Why:** the token is the whole account, and it sits in `localStorage`, where any script that runs in the page can read it ([ADR-0006](adr/0006-token-accounts.md)). Stage 6 named a strict policy, with `connect-src` limited to the app's own origin. On Render the backend has an origin of its own, so the policy must name that one ([ADR-0007](adr/0007-postgres-pgvector.md)). The Render site sends only `X-Content-Type-Options` and `Referrer-Policy`.
- **To resolve:** a `Content-Security-Policy` header for `/*` in the site's `headers` in `render.yaml`, with `connect-src` limited to the backend's origin, which is known once the Blueprint exists. Then a check of every screen under the policy, because the thumbnails and some icons are data URLs, and the service worker must still register.
- **Until then:** the cloud holds synthetic data only, and the URLs are not shared.

## Provisional embedding model (D4)

- **Blocks:** nothing. The author wants to revisit it together with the chat model (D6 in the [roadmap](roadmap.md)).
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
  - Record the choice in the Stage 4 plan.
- **Cost of a switch:**
  - a migration changes the column's dimension
  - every item and knowledge-base chunk is embedded again
  - the duplicate threshold is calibrated again
- **Worth trying:** a multimodal model, such as `google/gemini-embedding-2`, can embed photos as well as text. That might help the duplicate check tell similar items apart.

## Provisional chat model (D6)

- **Blocks:** nothing.
- **Decision:** `openai/gpt-5.6-luna` through OpenRouter, chosen by the author on 2026-09-25 as the first version, and confirmed on 2026-09-27 by the Stage 5 checks ([Stage 5](plans/stage-5-assistant.md#57-real-model-checks)).
  - OpenRouter listed it at $0.20 per million input tokens and $1.20 per million output tokens. It was released in July 2026.
  - Its reasoning can be switched off. The effort ranges from `none` to `max`, and the default is `medium`.
  - OpenRouter serves it from OpenAI, Azure and Amazon Bedrock. Bedrock serves it without structured output ([Stage 4](plans/stage-4-search.md), section 4.1).
  - In the checks, it passed all five conversations, for $0.0026 a run and 5.3 seconds per answer at the median. `google/gemini-3.7-flash` passed them too, at ten times the cost and the same latency, and `google/gemini-3.8-flash` lost cases to `HTTP 504` from OpenRouter in two runs out of three.
- **Why it is still debt:**
  - The checks are five conversations, judged by rules. They tell a broken agent from a working one and rank the candidates on cost and reliability, but not on the quality of the answers.
  - On OpenRouter's τ²-bench airline, which tests tool calling on the endpoints that serve OpenRouter's traffic, it scored 70.7% at $0.009 per task on 2026-09-25, against 80.6% at $0.077 per task for `google/gemini-3.7-flash`. The checks did not show that difference; a harder question might.
- **To resolve:** an eval with more conversations, follow-ups included, and a judge of the answers, as the Stage 4 eval measures the search. Nothing plans it.
- **Cost of a switch:**
  - a new `CHAT_MODEL` value
  - the Stage 5 checks run again
  - new reasoning-effort values, if the code sets any. The Gemini Flash models above have no `none`, and their lowest effort is `low`.

## Provisional description judge

- **Blocks:** nothing. The Stage 2 model choice rests on the boxes and does not use the description scores ([decision rule](plans/stage-2-recognition-eval.md#decision-rule-and-candidates)).
- **Decision for now:** Jev, `typesafe/jev-1.13`, scores the model descriptions in the Stage 2 eval against golden descriptions. It runs on OpenRouter's Decisions API, as the author decided on 2026-09-24 ([Stage 2](plans/stage-2-recognition-eval.md#description-judge)).
- **Why it is debt:**
  - Jev is in beta on OpenRouter, and the Decisions API is alpha. Either can change or go away without notice.
  - No one has checked the judge's scores against a person's labels yet. LangChain's test of Jev did so only for pass-or-fail answers, on five cases, and our questions use score levels.
  - Jev sees no photo. Its scores are only as good as the golden descriptions.
- **To resolve:** before a decision rests on the description scores, such as a prompt change for better descriptions, a person labels a sample of judged items and compares the labels with the judge's answers. The author decided on 2026-09-24 not to do this in Stage 2, because the model choice rests on the boxes. Until then, the author reads the descriptions by eye.
- **If the API changes:** only the adapter in `backend/evals/recognition/judge.py` speaks it.

## Provisional recognition model

- **Blocks:** nothing.
- **Decision for now:** `google/gemini-3.5-flash-lite`, chosen by the Stage 2 eval on 2026-09-24 ([ADR-0011](adr/0011-gemini-flash-lite-recognition.md)).
- **Why it is debt:**
  - The eval has only two synthetic photos, so its scores may not hold for other photos.
  - The top two models are close: a box score of 0.953 for the baseline against 0.944 for `google/gemini-3.8-flash`. More photos could change the order.
- **To resolve:** add more synthetic photos to the eval, run it again, and record the outcome in an ADR.

## Duplicate threshold not calibrated for template version 2

- **Blocks:** nothing. The duplicate check only warns.
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Stage 4](plans/stage-4-search.md), section 4.6) and was carried over. The captures and the results of both evals were made with the old prompt, and the description judge scored two descriptions. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes. On 2026-09-28 the prompt changed once more: the size, with its minimum weights, and the volume estimate went, and the model gives only the dimensions in centimeters. The embedding template holds neither, but the capture round and the description judge see the new prompt, so the same runs cover that change too.
- **To resolve:** the author runs, in `backend/`, `uv run python -m evals.search.capture` and `uv run python -m evals.search.run` with the new prompt, calibrates the threshold again and records it in the Stage 4 plan. Then this entry goes. *(The recognition eval and its judge, which this entry asked for too, ran with the prompt of 2026-09-28 on the same day, as the [Stage 2 plan](plans/stage-2-recognition-eval.md#outcome) records.)*
