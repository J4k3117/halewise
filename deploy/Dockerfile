# syntax=docker/dockerfile:1.7
# SPDX-License-Identifier: AGPL-3.0-only
#
# Halewise image (build context: repository root).
#
#   docker build -f deploy/Dockerfile -t halewise .
#
# Build args HALEWISE_GIT_SHA, HALEWISE_GIT_BRANCH, HALEWISE_BUILT_AT (set by scripts/local-container.sh) become environment
# variables of the image; the sidebar shows them ("dev · fcc2af7"). Without them the UI says "local".
#
# Layer order: what changes rarely comes first (dependencies from uv.lock / package-lock.json), what changes with
# every commit comes last and is small (the Halewise wheel, the built frontend, migrations).

ARG PYTHON_IMAGE=python:3.13.13-slim-trixie
ARG NODE_IMAGE=node:22.22-trixie-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.1

FROM ${UV_IMAGE} AS uv

# --------------------------------------------------------------------------------------------------
# Frontend: built once, served by the app (HALEWISE_FRONTEND_DIST)
# --------------------------------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY contracts/ /src/contracts/
COPY frontend/ ./
RUN npm run build

# --------------------------------------------------------------------------------------------------
# Python environment (/opt/venv) with the dependencies only; the Halewise package comes as a wheel (below)
# --------------------------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS python-build
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /src/backend
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./

FROM python-build AS venv
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

FROM python-build AS wheel
COPY backend/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv build --wheel --out-dir /wheels

# --------------------------------------------------------------------------------------------------
# Runtime
# --------------------------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS app
LABEL org.opencontainers.image.title="Halewise" \
      org.opencontainers.image.description="Self-hosted training, nutrition and weight tracking with an AI coach"
RUN groupadd --gid 1000 halewise \
 && useradd --uid 1000 --gid halewise --create-home --shell /usr/sbin/nologin halewise \
 && mkdir -p /data /app \
 && chown halewise:halewise /data
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HALEWISE_HOST=0.0.0.0 \
    HALEWISE_PORT=8000 \
    HALEWISE_DATA_DIR=/data \
    HALEWISE_FRONTEND_DIST=/app/frontend/dist \
    HALEWISE_LOG_FORMAT=json \
    HALEWISE_MIGRATIONS_DIR=/app/migrations \
    DO_NOT_TRACK=1
WORKDIR /app
COPY --from=venv /opt/venv /opt/venv
COPY --from=frontend /src/frontend/dist /app/frontend/dist
COPY backend/migrations /app/migrations
COPY deploy/healthcheck.py /app/healthcheck.py
RUN --mount=type=bind,from=wheel,source=/wheels,target=/wheels \
    --mount=type=bind,from=uv,source=/uv,target=/usr/local/bin/uv \
    uv pip install --python /opt/venv/bin/python --no-deps --no-cache --compile-bytecode /wheels/*.whl
USER halewise
RUN halewise --help > /dev/null
EXPOSE 8000
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD ["python", "/app/healthcheck.py"]
CMD ["halewise", "serve"]
# Build information (last, so a new commit only changes metadata layers): shown in the UI and /api/system/health.
ARG HALEWISE_GIT_SHA="" HALEWISE_GIT_BRANCH="" HALEWISE_BUILT_AT=""
ENV HALEWISE_GIT_SHA=${HALEWISE_GIT_SHA} \
    HALEWISE_GIT_BRANCH=${HALEWISE_GIT_BRANCH} \
    HALEWISE_BUILT_AT=${HALEWISE_BUILT_AT}
LABEL org.opencontainers.image.revision=${HALEWISE_GIT_SHA} \
      org.opencontainers.image.created=${HALEWISE_BUILT_AT}
