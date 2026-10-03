# ADR-0003: One recognition model in production, chosen by evaluation

**Status:** Accepted · 2026-09-23 · Updated 2026-10-03

## Context

The frontend offered a selector with about 30 models and kept the user's choice. Quality, cost, latency and support for structured outputs all vary between models. Supporting many models in production multiplies the testing effort, and users cannot judge which model is better. An earlier draft plan also proposed `GET /api/models`, a backend default of `openai/gpt-5.6-luna`, and "preserving explicitly saved selections".

## Decision

- Production uses exactly one model, set by the backend setting `RECOGNITION_MODEL`. At startup the backend checks it against `backend/app/recognition/model_catalog.py`.
- The API has no model parameter, and there is no `GET /api/models`. The UI has no model selector. The frontend's persisted `recognitionModel` was removed by a settings migration.
- Other models run only in the recognition eval, which overrides the model at the service layer.
- The eval chose the model, and [ADR-0011](0011-gemini-flash-lite-recognition.md) records the choice and the evidence: `google/gemini-3.5-flash-lite`, which had been the frontend's default.

## Consequences

- The API and the UI are simpler, and only one configuration needs testing.
- Changing the model means changing configuration and re-running the eval, with no frontend release.
- Users cannot choose a model.
- A problem with the model or its provider affects everyone. The mitigation is to switch the setting. A provider-level fallback list could be added later and would be evaluated like any other model.
