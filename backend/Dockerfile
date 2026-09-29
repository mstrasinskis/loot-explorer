# The backend image, which Render builds and runs (docs/plans/stage-7-cloud-deployment.md).
# Local development does not use it: the server runs on the host with uv, and only the database
# in Docker. `docker build -t loot-explorer-backend .` in backend/ checks the file.
FROM python:3.13-slim@sha256:7c61056e61ac89e852de05f3dc6fa51a6dd2181797bceed46aa725dd7cb2cd3b

# uv, pinned by digest as the base image is
COPY --from=ghcr.io/astral-sh/uv:0.12.7@sha256:95f2aa1fe59274951cfe9b0cbc7972e879ff1004bc8945d130a32eb0dbd85945 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# The dependencies first, so that a change to the code does not install them again
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY alembic.ini ./
COPY app/ app/
COPY migrations/ migrations/
COPY knowledge/ knowledge/
COPY seed/ seed/
COPY predeploy.sh ./
RUN python -m compileall -q app migrations

# The server runs as a user of its own, who owns nothing in the image but a home. Render's shell
# and SSH need that user to have a login shell and a ~/.ssh directory.
RUN useradd --system --create-home --shell /bin/bash loot-explorer \
    && install -d -m 0700 -o loot-explorer -g loot-explorer /home/loot-explorer/.ssh
USER loot-explorer

# Render sets PORT. The container listens on every interface, behind Render's proxy.
CMD ["sh", "-c", "exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-10000}"]
