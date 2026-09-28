# ADR-0002: Photo recognition runs on the backend with a server-owned key

**Status:** Accepted · 2026-09-23

This ADR supersedes, for AI calls, three constraints in the [PRD](../prd.md): "no classic backend", "the server only returns static content" and "API secret keys must be stored strictly locally". The PRD's client-only storage of the catalog stays in force until decisions D1–D3 in the [roadmap](../roadmap.md) are made for Stage 3.

## Context

Today the browser calls OpenRouter with a key the user types into Settings and the app keeps in `localStorage`. As a result:

- any script running in the page can read the key
- every user needs their own OpenRouter account
- the prompt, schema and validation ship to the client and cannot be changed or evaluated centrally

The later stages (search and the assistant) need server-side AI anyway.

## Decision

- A FastAPI backend makes every OpenRouter call. The key comes from the server's environment, which is `backend/.env` locally. That file is gitignored and never committed.
- The browser sends the photo it has already resized to `POST /api/recognize`. It receives validated items and usage figures (tokens and cost).
- The prompt, the structured-output schema, the model configuration and the validation of model output live in the backend.
- In Stage 1, photos pass through the server in memory only. They are not stored, and they are never logged.
- The frontend keeps photo preparation, review, item confirmation and local persistence.

## Consequences

- The browser holds no provider key, and users need no OpenRouter account.
- The prompt, model and validation are in one place and can be evaluated (Stage 2).
- The operator pays for all recognition. Access control and usage limits are therefore required before any public deployment (Stage 3b). Until then the backend is local-only: it binds to `127.0.0.1`, uses a CORS allowlist and requires a custom header. The OpenRouter key has a credit limit. *(Since 2026-09-27 no stage plans a deployment, nor its limits. The daily limit per account left Stage 3b on 2026-09-28 for the backlog. The key's small prepaid balance is the cap, without a separate credit limit, as Stage 1 decided on 2026-09-24.)*
- Capture needs a running backend. It already needed a network connection to reach OpenRouter.
- Photos now leave the device and reach the operator's server. This needs a privacy statement before non-local use (D3).
