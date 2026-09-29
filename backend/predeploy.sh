#!/bin/sh
# Render's pre-deploy command (render.yaml), after each build and before the new version takes
# traffic: the migrations, then the knowledge base made to match the library in the image. Render
# runs that command without a shell, so the two steps cannot be chained there with `&&`.
set -eu
cd "$(dirname "$0")"
alembic upgrade head
exec python -m app.knowledge.ingest
