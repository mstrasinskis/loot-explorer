# ADR-0003: One recognition model in production, chosen by evaluation

**Status:** Accepted · 2026-09-23

## Context

The frontend offers a selector with about 30 models and keeps the user's choice. Quality, cost, latency and support for structured outputs all vary between models. Supporting many models in production multiplies the testing effort, and users cannot judge which model is better. An earlier draft plan also proposed `GET /api/models`, a backend default of `openai/gpt-5.6-luna`, and "preserving explicitly saved selections".

## Decision

- Production uses exactly one model, set by the backend setting `RECOGNITION_MODEL`. At startup the backend checks it against `backend/app/recognition/model_catalog.py`.
- The API has no model parameter, and there is no `GET /api/models`. The UI has no model selector. The frontend's persisted `recognitionModel` is removed by a settings migration.
- Other models run only in the evaluation harness (Stage 2). The harness overrides the model at the service layer.
- The winning model and the evidence for it are recorded in a new ADR, written during Stage 2. Until then the default stays `google/gemini-3.5-flash-lite`, today's frontend default, so the Stage 1 port can be checked for parity. The draft's `openai/gpt-5.6-luna` default is dropped.

## Consequences

- The API and the UI are simpler, and only one configuration needs testing.
- Changing the model means changing configuration and re-running the eval, with no frontend release.
- Users cannot choose a model.
- A problem with the model or its provider affects everyone. The mitigation is to switch the setting. A provider-level fallback list could be added later and would be evaluated like any other model.
