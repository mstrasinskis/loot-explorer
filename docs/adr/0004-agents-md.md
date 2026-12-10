# ADR-0004: Agent instructions live in `AGENTS.md` files

**Status:** Accepted · 2026-09-23 · Updated 2026-12-10

## Context

The repository had three instruction files that overlapped and contradicted each other: `AGENTS.md` held general rules, `CLAUDE.md` was long and described routes, features, fonts and tests that no longer existed, and `GEMINI.md` forbade any backend.

`AGENTS.md` is an open format, stewarded by the Agentic AI Foundation under the Linux Foundation. Codex, Cursor, GitHub Copilot and other agents read it natively. Tool support differs:

- **Claude Code** reads `AGENTS.md` directly only in some sessions: not when a `CLAUDE.md` exists in the working directory or above it, and not, for example, on Amazon Bedrock, with telemetry disabled, or in the first session after an upgrade. A `CLAUDE.md` that imports it with `@AGENTS.md` works in every session and never loads it twice. Claude Code loads a nested `CLAUDE.md` when it reads files in that directory.
- **Gemini CLI** reads `GEMINI.md` by default. The `context.fileName` setting can point it at `AGENTS.md`.

Nested files keep the context small, because a tool applies the file nearest to the code it works on.

## Decision

- **Name:** agent instructions live only in files named `AGENTS.md`.
  - There is no `GEMINI.md`. Git ignores `.gemini/`, so a clone that uses Gemini CLI creates `.gemini/settings.json` with `{"context": {"fileName": ["AGENTS.md"]}}`.
  - Each `AGENTS.md` has a `CLAUDE.md` next to it that contains only `@AGENTS.md`. Claude-specific additions, if any are ever needed, go below the import. There are no other `CLAUDE.md` files.
- **Number:** not fixed. Add an `AGENTS.md` to a directory when that directory has rules that apply only there and are worth their own context.
  - Examples are an application, such as `frontend/` or `backend/`, or a subsystem with conventions of its own.
  - A part of the code whose map is worth its own context gets one too, such as `backend/app/assistant/` or `frontend/src/features/capture/`: the code map lives beside the code it describes, and the application's file lists those parts and keeps the commands, the rules and the pitfalls.
  - A single rule that fits in the parent file does not need a new file.
- **Scope:**
  - The root file holds the rules for the whole repository and the layout.
  - A nested file holds only what is specific to its directory. It never repeats its parents' rules.
  - Links in a nested file are relative to its directory. A file named in its text is named from its application's directory, or by its name alone within its own part.
- **Content:** rules, commands and pointers. Plans, rationale and history live in `docs/`, so that the instructions stay short and accurate.

## Consequences

- Every tool gets the same rules, and an agent loads a directory's rules only when it works there, so no single file grows long with rules that most tasks do not need.
- Every `AGENTS.md` needs its `CLAUDE.md` shim. Without the shim, Claude Code does not see the file.
- Stale facts in an `AGENTS.md` mislead every agent. A change that alters a fact updates the file that states it.
