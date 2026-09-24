# ADR-0004: `AGENTS.md` is the single source of agent instructions

**Status:** Superseded by [ADR-0010](0010-agents-md-files.md) on 2026-09-24 · Accepted 2026-09-23

## Context

The repository had three instruction files that overlapped and contradicted each other:

- `AGENTS.md` held general rules.
- `CLAUDE.md` was long and described routes, features, fonts and tests that no longer exist.
- `GEMINI.md` forbade any backend.

`AGENTS.md` is an open format, now stewarded by the Agentic AI Foundation under the Linux Foundation. Codex, Cursor, GitHub Copilot and other agents read it natively. Tool support differs:

- **Claude Code** (v2.1.277 or later) reads `AGENTS.md` directly, but only when no `CLAUDE.md` exists in the working directory or above it. Some sessions cannot read it directly, for example on Amazon Bedrock, with telemetry disabled, or in the first session after an upgrade. A `CLAUDE.md` that imports it with `@AGENTS.md` works in every session and never loads it twice.
- **Gemini CLI** reads `GEMINI.md` by default. The `context.fileName` setting can point it at `AGENTS.md`.

## Decision

- `AGENTS.md` holds all agent instructions.
- `CLAUDE.md` contains only `@AGENTS.md`. Claude-specific additions, if any are ever needed, go below the import.
- `.gemini/settings.json` sets `{"context": {"fileName": ["AGENTS.md"]}}`, and `GEMINI.md` is deleted.
- From Stage 1 on, `frontend/AGENTS.md` and `backend/AGENTS.md` hold the rules specific to each application, each with its own `CLAUDE.md` import shim. The root file keeps only repository-wide rules.
- `AGENTS.md` holds rules, commands and pointers. Plans, rationale and history live in `docs/`, so that the instructions stay short and accurate.

## Consequences

- There is one file per directory to maintain, and every tool gets the same rules.
- Every directory that has an `AGENTS.md` also needs a small `CLAUDE.md` shim.
- Stale facts in `AGENTS.md` mislead every agent. Keeping it accurate is part of each change that alters the facts it states.
