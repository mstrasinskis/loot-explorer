# ADR-0001: Monorepo with self-contained `frontend/` and `backend/`

**Status:** Accepted · 2026-09-23

## Context

Loot Explorer is a Vite SPA located at the repository root. The roadmap adds a Python FastAPI backend. Review works by handing over a copy of one application's directory, so each application must stand on its own. One developer maintains both applications.

## Decision

- Keep one repository, with `frontend/` (React/Vite) and `backend/` (FastAPI).
- Each directory is self-contained: its own dependency manifest and lockfile, README, tests, synthetic fixtures and `AGENTS.md`.
- The root holds only repository-wide material: agent instructions, `docs/`, `.gitignore` and the README.
- The two applications communicate only over HTTP. The contract is the backend's committed `openapi.json`. The frontend commits types generated from it.
- Neither application depends on files in the other's directory at build time or at run time. Only regenerating the frontend types reads `../backend/openapi.json`.
- Moving the existing app into `frontend/` is a pure `git mv` commit, so history and blame survive.
- There is no export tooling and no code-hiding mechanism. Review works by copying a directory from a fresh clone.

## Consequences

- Changes that touch both applications land atomically, in one history.
- Either application can be installed, run and tested from a copy of its directory.
- When both applications need the same fixture, it is duplicated, so shared fixtures are kept to a minimum.
- Tooling paths must be checked after the move. For example, Biome reads `.gitignore` from its own directory by default.
- There are no root-level `npm` scripts. Commands run inside each application's directory.
