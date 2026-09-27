# Debt

This file lists provisional decisions and known gaps that must not be forgotten. Each entry says what it blocks and how to resolve it.

- Add an entry when a decision is taken provisionally, or when a known gap is accepted for now.
- When an entry is resolved, record the outcome where it belongs, usually in an ADR or a stage plan, and delete the entry.
- Stage 6 cannot finish while an entry blocks the release.

| Entry | Blocks |
|-------|--------|
| [Privacy and legal terms (D3)](#privacy-and-legal-terms-d3) | The release: any deployment beyond the author's machine |
| [Abuse and spending limits](#abuse-and-spending-limits) | The release: any deployment beyond the author's machine |
| [Weather data for commercial use](#weather-data-for-commercial-use) | Any commercial use |
| [Provisional embedding model (D4)](#provisional-embedding-model-d4) | Nothing. Revisit it with the chat model (D6). |
| [Provisional chat model (D6)](#provisional-chat-model-d6) | Nothing. The Stage 5 real-model checks settle it. |
| [Provisional description judge](#provisional-description-judge) | Nothing. The Stage 2 model choice does not use its scores. |
| [Provisional recognition model](#provisional-recognition-model) | Nothing. It rests on two synthetic photos. |
| [Duplicate threshold not calibrated for template version 2](#duplicate-threshold-not-calibrated-for-template-version-2) | Nothing. The check warns with the threshold of version 1. |

## Privacy and legal terms (D3)

- **Blocks:** the release. Nothing is deployed beyond the author's machine until this entry is resolved. That covers the Stage 3b limits for a non-local deployment and the Stage 6 deployment.
- **Why it is open:**
  - The PRD kept all data in the browser "to avoid legal issues".
  - From Stage 3a the server stores catalogs and their photos ([ADR-0008](adr/0008-server-catalog.md)).
  - Token accounts hold no names or emails, but the data is pseudonymous rather than anonymous ([ADR-0006](adr/0006-token-accounts.md)).
- **To resolve:** write an ADR that covers:
  - what is stored, and for how long, the logs included. uvicorn's access log records client IPs next to the request paths, and from Stage 3a the paths hold item IDs.
  - how deletion works, including in backups
  - who operates the service, and where the data and its backups live
  - which third parties receive data: OpenRouter and the model providers behind it, and Open-Meteo ([ADR-0009](adr/0009-open-meteo-weather.md))
- **Until then:** demos use synthetic data only.

## Abuse and spending limits

- **Blocks:** the release. Nothing is deployed beyond the author's machine until the limits of [Stage 3b](plans/stage-3-catalog-storage.md) are in place.
- **Why:**
  - Anyone who reaches the API can send photos to recognition, and the server's OpenRouter key pays for each one. From Stage 3a, anyone can also create an account and store items and photos.
  - The app bounds neither the number of requests nor the spending. The checks on the model output run only after a call is billed.
- **To resolve:** implement the Stage 3b limits:
  - sign-up per IP address, and by invite code outside local development
  - upload size, and items and photo storage per account
  - recognition requests per account per day
  - a daily spending budget for the server's OpenRouter key, with a credit limit on the key itself as the hard cap
  - 429 for an exceeded limit
- **Until then:** the backend binds to `127.0.0.1` ([backend/AGENTS.md](../backend/AGENTS.md)).

## Weather data for commercial use

- **Blocks:** any commercial use of Saccus, such as subscriptions, ads or a paid offering.
- **Why:** Open-Meteo's free API is for non-commercial use only ([ADR-0009](adr/0009-open-meteo-weather.md)).
- **To resolve:** before any commercial use, a new ADR switches to one of these:
  - a paid Open-Meteo plan. Its API key follows the rules for secrets in `AGENTS.md`.
  - a self-hosted Open-Meteo server, which is licensed under AGPLv3
  - another provider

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
- **Decision for now:** `openai/gpt-5.6-luna` through OpenRouter, chosen by the author on 2026-09-25 as the first version, without an evaluation.
  - OpenRouter listed it at $0.20 per million input tokens and $1.20 per million output tokens. It was released in July 2026.
  - Its reasoning can be switched off. The effort ranges from `none` to `max`, and the default is `medium`.
  - OpenRouter serves it from OpenAI, Azure and Amazon Bedrock. Bedrock serves it without structured output ([Stage 4](plans/stage-4-search.md), section 4.1).
- **Why it is debt:**
  - The choice was not measured on our tasks.
  - It is not the strongest candidate on OpenRouter's τ²-bench airline, which tests tool calling on the endpoints that serve OpenRouter's traffic. On 2026-09-25 it scored 70.7% at $0.009 per task, against 80.6% at $0.077 per task for `google/gemini-3.7-flash`.
- **To resolve:**
  - Run the Stage 5 real-model checks with `openai/gpt-5.6-luna`, `google/gemini-3.7-flash` and `google/gemini-3.8-flash`. OpenRouter had not yet measured `google/gemini-3.8-flash` on τ²-bench.
  - Compare the checks' results, latency and cost.
  - Record the choice in the Stage 5 plan.
- **Cost of a switch:**
  - a new `CHAT_MODEL` value
  - the Stage 5 real-model checks run again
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
- **Why it is open:** on 2026-09-27 the long description was merged into the description. That changed the recognition prompt and made version 2 of the embedding template. The duplicate threshold of 0.85 was calibrated for version 1 ([Stage 4](plans/stage-4-search.md), section 4.6) and was carried over. The captures and the results of both evals were made with the old prompt, and the description judge scored two descriptions. Later that day, the prompt's wording was fixed too: the low-confidence rule said "not enough unreliable", and the first category was indented deeper than the others. The same runs cover both changes.
- **To resolve:** the author runs, in `backend/`, `uv run python -m evals.search.capture` and `uv run python -m evals.search.run` with the new prompt, calibrates the threshold again and records it in the Stage 4 plan, then `uv run python -m evals.recognition.run` and `uv run python -m evals.recognition.judge` for the Stage 2 plan. Then this entry goes.
