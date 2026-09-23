# Saccus

Saccus is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. The app then tracks what each item costs you over time and how often you use it.

It is a non-commercial project, built primarily for its author, and also the author's course project.

## Layout

| Directory | Contents |
|-----------|----------|
| [frontend/](frontend/) | The React app: capture, review, the item catalog and settings |
| [docs/](docs/) | The roadmap, stage plans, decisions (ADRs), backlog and debt register |

Each application can be installed, run and tested from a copy of its own directory.

## Running

The frontend needs Node.js 20.19 or newer. In `frontend/`:

```bash
npm ci
npm run dev
```

The app runs on http://localhost:5173. [frontend/README.md](frontend/README.md) lists the other scripts.

## Documentation

Start with the [roadmap](docs/roadmap.md). The [docs index](docs/README.md) explains how the documents fit together. Instructions for coding agents live in [AGENTS.md](AGENTS.md).
