# The app's image: the backend, which serves the API and the built frontend on one port, with
# its data in /data (docs/adr/0033-one-image-with-sqlite.md). `docker compose up` beside
# compose.yaml runs it, built from here where no release has published it, and `docker build .`
# builds it alone. Development runs on the
# host, without it. The base images are pinned by the digests of their multi-platform indexes,
# so that one file builds for amd64 and arm64.

# The frontend, built on the builder's own platform: its files are the same for every platform.
FROM --platform=$BUILDPLATFORM node:24-slim@sha256:dc26ae92c9fb15cf6b1d63e20f0944b2efe0f115b20e00be48fb23fceb061c54 AS frontend

WORKDIR /frontend

# The dependencies first, so that a change to the code does not install them again
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build


# The background blur's model files, also on the builder's platform: IS-Net's weights from rembg's
# release, checked by their SHA-256, rewritten by the onnx package into one weights' file and a
# small graph for each input that BACKGROUND_BLUR_MODEL offers, and the onnx package left behind
# (docs/adr/0044-background-blur-by-a-model-in-the-image.md). app/background_blur/model_files.py
# names the same address and checksum.
FROM --platform=$BUILDPLATFORM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7 AS models

COPY --from=ghcr.io/astral-sh/uv:0.12.7@sha256:95f2aa1fe59274951cfe9b0cbc7972e879ff1004bc8945d130a32eb0dbd85945 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/prepare/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH="/prepare/.venv/bin:$PATH"

WORKDIR /prepare

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --only-group models

ADD --checksum=sha256:60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a \
    https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx \
    /weights/isnet-general-use.onnx

COPY backend/app/__init__.py app/
COPY backend/app/background_blur/__init__.py backend/app/background_blur/model_files.py \
    backend/app/background_blur/prepare.py app/background_blur/
RUN python -m app.background_blur.prepare --weights /weights/isnet-general-use.onnx /models


FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

COPY --from=ghcr.io/astral-sh/uv:0.12.7@sha256:95f2aa1fe59274951cfe9b0cbc7972e879ff1004bc8945d130a32eb0dbd85945 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock ./
# The app's dependencies alone: neither the development tools nor the onnx package
RUN uv sync --frozen --no-default-groups

# Before the code, so that a change to it copies the 180 MB again only when they change
COPY --from=models /models/ models/

COPY backend/alembic.ini ./
COPY backend/app/ app/
COPY backend/migrations/ migrations/
COPY backend/knowledge/ knowledge/
COPY backend/seed/ seed/
COPY --from=frontend /frontend/dist/ static/
RUN python -m compileall -q app migrations

# The user that the server and the commands run as (app/commands.py), who owns nothing in the
# image. Its IDs are those of the first user of most Linux systems, so that the data directory
# beside compose.yaml stays that person's to read, copy and delete.
RUN groupadd --gid 1000 loot-explorer \
    && useradd --uid 1000 --gid 1000 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin loot-explorer

# Render's shell and SSH need the running user's ~/.ssh, and the container runs as root
# (docs/running.md#on-a-host-in-the-cloud).
RUN mkdir -m 0700 /root/.ssh

ENV DATA_DIR=/data \
    STATIC_DIR=/app/static \
    PORT=8000
EXPOSE 8000

# The start migrates and ingests before the server answers, so the first check waits a minute.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % (os.environ.get('PORT') or 8000), timeout=4)"]

# What the image is, under the names of the OCI annotations (docs/adr/0035-releases-and-versions.md):
# the release workflow passes the version, the commit and the source's address, and a plain
# `docker build .` leaves them empty. Last, so that a new commit builds no layer again.
ARG VERSION=""
ARG REVISION=""
ARG SOURCE=""
LABEL org.opencontainers.image.version="${VERSION}" \
    org.opencontainers.image.revision="${REVISION}" \
    org.opencontainers.image.source="${SOURCE}" \
    org.opencontainers.image.licenses="AGPL-3.0-only"

# As root, which the start leaves once the data directory is the image's user's (ADR-0033)
CMD ["python", "-m", "app.start"]
