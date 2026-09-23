# Saccus backend

The FastAPI app for Saccus. Every call to an AI provider will go through it. [Stage 1](../docs/plans/stage-1-backend-recognition.md) moves photo recognition here from the browser. It serves a health check and `POST /api/recognize`.

## Setup

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.13, pinned in `.python-version`, if it is missing.

```bash
uv sync
cp -n .env.example .env
```

`cp -n` never overwrites an existing `.env`. Then set `OPENROUTER_API_KEY` in `.env`. The file is gitignored. Never commit it.

## Configuration

Settings come from environment variables and from `backend/.env`. Environment variables win over the file. Empty values fall back to the defaults.

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENROUTER_API_KEY` | none | Needed for recognition. The app starts without it. |
| `RECOGNITION_MODEL` | `google/gemini-3.5-flash-lite` | OpenRouter model ID for recognition. It must be listed in `app/recognition/model_catalog.py`, or the app does not start. |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_TIMEOUT_SECONDS` | `60` | |
| `MAX_UPLOAD_BYTES` | `8388608` | Largest accepted photo, 8 MiB |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed to call the API |

## Running

```bash
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --reload
```

`http://127.0.0.1:8000/api/health` returns `{"status": "ok"}`, and `http://127.0.0.1:8000/docs` shows the API. In development, the frontend's Vite server proxies `/api` to this address.

Bind the server only to `127.0.0.1`. The API has no access control yet, so anyone who can reach it can spend the OpenRouter credits.

## API

`openapi.json` is the API contract. While the server runs, `http://127.0.0.1:8000/docs` shows it.

- `GET /api/health` returns `{"status": "ok"}`.
- `POST /api/recognize` takes a photo in the multipart field `image` and returns the detected items with the usage that OpenRouter billed. It requires the header `X-Requested-With: saccus`.
- Every error response has the shape `{"error": {"code": "...", "message": "..."}, "usage": null}`, where `usage` is set when the provider billed the request. Section 1.2 of the [Stage 1 plan](../docs/plans/stage-1-backend-recognition.md) lists the codes.

To try recognition by hand, which calls the model and spends credits:

```bash
curl -H 'X-Requested-With: saccus' -F image=@../frontend/tests/assets/demo-small-stuff-01.jpg http://127.0.0.1:8000/api/recognize
```

After changing the API, rewrite the contract and commit it. A test fails while the committed file is stale.

```bash
uv run python -m app.openapi_export
```

## Logs

The server logs one JSON line per request, with a request ID that the response also returns in the `X-Request-ID` header. A recognition request adds the model, the image size, the upstream status, the token counts, the cost, the output length and the error code. The log never holds the API key, the image or the model output.

## Tests and checks

```bash
uv run pytest
uv run ruff check
uv run ruff format --check
```

The tests never read `.env` and never reach the network.
