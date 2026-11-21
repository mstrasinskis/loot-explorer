# ADR-0002: Photo recognition runs on the backend with a server-owned key

**Status:** Accepted · 2026-09-23 · Updated 2026-11-20

This ADR superseded, for AI calls, three constraints of the original PRD: "no classic backend", "the server only returns static content" and "API secret keys must be stored strictly locally". [ADR-0008](0008-server-catalog.md) later moved the catalog to the server too.

## Context

Before this decision the browser called OpenRouter with a key the user typed into Settings and the app kept in `localStorage`. As a result:

- any script running in the page could read the key
- every user needed their own OpenRouter account
- the prompt, schema and validation shipped to the client and could not be changed or evaluated centrally

Search and the assistant needed server-side AI anyway.

## Decision

- A FastAPI backend makes every OpenRouter call. The key comes from the server's environment, which is `backend/.env` locally. That file is gitignored and never committed.
- The browser sends the photo it has already resized to `POST /api/recognize`. It receives validated items and usage figures (tokens and cost).
- The prompt, the structured-output schema, the model configuration and the validation of model output live in the backend.
- The photo of a recognition passes through the server in memory only, and is never logged. The crops of the items that the user saves are stored, as ADR-0008 decides.
- The frontend keeps photo preparation, review and item confirmation.

## Consequences

- The browser holds no provider key, and users need no OpenRouter account.
- The prompt, model and validation are in one place, and the recognition eval measures them ([ADR-0011](0011-gemini-flash-lite-recognition.md)).
- The operator pays for all recognition. On the author's machine the backend binds to `127.0.0.1`, allows no other origin and requires a custom header. In the cloud, the sign-up password decides who gets an account ([ADR-0014](0014-signup-password.md)), the credit limit of the cloud's own key caps the spend, and a daily limit per account waits in the [backlog](../backlog.md#a-daily-limit-per-account).
- Capture needs a running backend. It already needed a network connection to reach OpenRouter.
- Photos leave the device and reach the operator's server. This needs a privacy statement before non-local use (D3, [backlog.md](../backlog.md#privacy-and-legal-terms-d3)).
