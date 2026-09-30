# ADR-0010: Agent instructions live in `AGENTS.md` files

**Status:** Accepted · 2026-09-24

This ADR supersedes [ADR-0004](0004-agents-md.md). It keeps that decision and corrects how it reads: ADR-0004 chose a file name, not a single file.

## Context

ADR-0004 replaced three overlapping instruction files with `AGENTS.md` and small import shims. Its title, "`AGENTS.md` is the single source of agent instructions", and the root file's sentence "This is the only instruction file" can be read as "one file for the whole repository".

That was not the intent. Every agent instruction lives in a file named `AGENTS.md`, and there can be as many of these files as the code needs.

Nested files keep the context small:

- Tools that read `AGENTS.md` apply the file nearest to the code they work on.
- Claude Code loads a nested `CLAUDE.md` when it reads files in that directory, so each nested `AGENTS.md` reaches it through a shim.

## Decision

- **Name:** agent instructions live only in files named `AGENTS.md`.
  - There is no `GEMINI.md`. `.gemini/settings.json` keeps `{"context": {"fileName": ["AGENTS.md"]}}`. *(From 2026-09-30 the repository no longer tracks it, and git ignores `.gemini/`: the file stays on the author's machine, and a clone that uses Gemini CLI creates it with this content.)*
  - Each `AGENTS.md` has a `CLAUDE.md` next to it that contains only `@AGENTS.md`. Claude-specific additions, if any are ever needed, go below the import.
- **Number:** not fixed. Add an `AGENTS.md` to a directory when that directory has rules that apply only there and are worth their own context.
  - Examples are an application, such as `frontend/` or `backend/`, or a subsystem with conventions of its own.
  - A single rule that fits in the parent file does not need a new file.
- **Scope:**
  - The root file holds the rules for the whole repository and the layout.
  - A nested file holds only what is specific to its directory. It never repeats its parents' rules.
- **Content** is unchanged from ADR-0004: rules, commands and pointers. Plans, rationale and history live in `docs/`.

## Consequences

- An agent loads a directory's rules only when it works there, so no single file grows long with rules that most tasks do not need.
- Every new `AGENTS.md` needs its `CLAUDE.md` shim. Without the shim, Claude Code does not see the file.
- More files mean more places where facts can go stale. A change that alters a fact updates the `AGENTS.md` that states it.
