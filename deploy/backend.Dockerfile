# The backend image: AgentBu (base) + ContentBu, SupportBu and ReviewBu (apps) + both halves of the industries. One image, one process.
# Build from the REPOSITORY ROOT:  docker build -f deploy/backend.Dockerfile .
# No secret, no .env, no business data goes in: Cloud Run gives DATABASE_URL and NEBIUS_API_KEY at start (Secret Manager).

# ---- build: install the four packages into /install (wheels only, nothing to compile) ----------------------------------------
FROM python:3.14-slim AS build
WORKDIR /src
COPY agentbu/backend/pyproject.toml agentbu/backend/pyproject.toml
COPY agentbu/backend/agentbu agentbu/backend/agentbu
COPY apps/contentbu/backend/pyproject.toml apps/contentbu/backend/pyproject.toml
COPY apps/contentbu/backend/contentbu apps/contentbu/backend/contentbu
COPY apps/supportbu/backend/pyproject.toml apps/supportbu/backend/pyproject.toml
COPY apps/supportbu/backend/supportbu apps/supportbu/backend/supportbu
COPY apps/reviewbu/backend/pyproject.toml apps/reviewbu/backend/pyproject.toml
COPY apps/reviewbu/backend/reviewbu apps/reviewbu/backend/reviewbu
# No [dev] extra. The base goes first because both apps depend on it.
# One command for all four: each app depends on "agentbu", which pip finds among the local paths (a separate install
# into --prefix would not see the first one and would look for "agentbu" on PyPI). Without an app here its entry point
# (agentbu.apps: <name>) is not found and none of its routes exist.
RUN pip install --no-cache-dir --prefix=/install ./agentbu/backend ./apps/contentbu/backend ./apps/supportbu/backend ./apps/reviewbu/backend

# ---- run -----------------------------------------------------------------------------------------------------------------
FROM python:3.14-slim
WORKDIR /srv
COPY --from=build /install /usr/local
# Migrations (the Cloud Run job runs `alembic` from here; the app code itself is installed in site-packages).
COPY agentbu/backend/alembic.ini migrate/alembic.ini
COPY agentbu/backend/alembic migrate/alembic
# Industries are Python files loaded by path, so they stay plain files. Real business profiles are not here
# (.dockerignore drops every businesses/ folder); the owner seeds them from their own machine.
COPY agentbu/industries agentbu/industries
COPY apps/contentbu/industries apps/contentbu/industries
# Compile them now: the user below cannot write __pycache__, and a cold start should not compile on every boot.
RUN python -m compileall -q agentbu/industries apps/contentbu/industries migrate

ENV AGENTBU_INDUSTRIES_DIR=/srv/agentbu/industries \
    CONTENTBU_INDUSTRIES_DIR=/srv/apps/contentbu/industries \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
USER 10001
# Cloud Run sets PORT. uvicorn's own access log is off: it would print /mcp/<secret> before the app could redact it.
CMD exec uvicorn agentbu.api.app:create_default_app --factory --host 0.0.0.0 --port ${PORT:-8080} --no-access-log
