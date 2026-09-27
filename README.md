# Saccus

Saccus is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. The app then tracks what each item costs you over time and how often you use it.

It is a non-commercial project, built primarily for its author, and also the author's course project.

## Layout

| Directory | Contents |
|-----------|----------|
| [frontend/](frontend/) | The React app: capture, review, the item catalog, the assistant chat and settings |
| [backend/](backend/) | The FastAPI app. It makes every AI provider call. It serves a health check, token accounts, an item API with photos, photo recognition, the duplicate check, the assistant chat, and the usage statistics. |
| [docs/](docs/) | The roadmap, stage plans, decisions (ADRs), backlog and debt register |

Each application can be installed, run and tested from a copy of its own directory.

## Running

The frontend needs Node.js 20.19 or newer. In `frontend/`:

```bash
npm ci
npm run dev
```

The app runs on http://localhost:5173. [frontend/README.md](frontend/README.md) lists the other scripts.

The backend needs [uv](https://docs.astral.sh/uv/) and Docker. First set up `backend/.env` with the OpenRouter key and a database password, as [backend/README.md](backend/README.md) describes. Then, in `backend/`:

```bash
uv sync
docker compose up -d --wait
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

The Vite dev server proxies `/api` to the backend. [backend/README.md](backend/README.md) also covers the other settings, the seed catalog, backups and tests.

## Documentation

Start with the [roadmap](docs/roadmap.md). The [docs index](docs/README.md) explains how the documents fit together. Instructions for coding agents live in [AGENTS.md](AGENTS.md).
