# Loot Explorer

Loot Explorer is a personal inventory. You photograph your belongings, AI recognizes them, and you review and save them. The app then tracks what each item costs you over time and how often you use it.

It is a non-commercial project, built primarily for its author, and also the author's course project.

## Layout

| Path | Contents |
|------|----------|
| [frontend/](frontend/) | The React app: capture, review, the assistant chat with the item pages over it, and settings |
| [backend/](backend/) | The FastAPI app. It makes every AI provider call. It serves a health check, token accounts, an item API with photos, photo recognition, the duplicate check, the assistant chat, and the usage statistics. |
| [docs/](docs/) | The roadmap, the architecture overview, the demo script, the deployment runbook, stage plans, decisions (ADRs), backlog and debt register |
| [render.yaml](render.yaml) | The Render Blueprint of the cloud deployment: the backend's web service and the frontend's static site |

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

The Vite dev server proxies `/api` to the backend. [backend/README.md](backend/README.md) also covers the other settings, the seed catalog, the knowledge base, backups and tests.

## Demonstration

[docs/demo.md](docs/demo.md) takes a reviewer from a fresh clone to the demonstration: the setup, the seed catalog, the recognition of a demo photo, the review, the assistant, an item and the usage statistics, with the expected outcome of each step and what it costs. Everything in it is synthetic data.

## Deployment

The app can also run in the cloud: the frontend and the backend on Render, the database and the photos in Supabase ([ADR-0013](docs/adr/0013-render-and-supabase.md)). [docs/deployment.md](docs/deployment.md) takes the author from empty accounts to a running app, and names what still gates going live. In the cloud, only those who have its sign-up password can create a catalog ([ADR-0014](docs/adr/0014-signup-password.md)). Local development stays as above.

## Documentation

Start with the [roadmap](docs/roadmap.md). The [architecture overview](docs/architecture.md) explains how the system works, with its evaluation results and its known limits. The [debt register](docs/debt.md) holds the provisional decisions, and the [backlog](docs/backlog.md) the deferred work. The [docs index](docs/README.md) explains how the documents fit together. Instructions for coding agents live in [AGENTS.md](AGENTS.md).
