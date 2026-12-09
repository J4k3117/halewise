#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Run Halewise locally exactly like on the server: the production image (deploy/Dockerfile) plus Postgres via
# deploy/docker-compose.yml, profile "prod" (Alembic migrations, frontend served by the app).
#
# Usage: scripts/local-container.sh <command>
#   up       build the image from the working tree and start (http://localhost:8090)
#   down     stop the containers (data stays)
#   logs     follow the app log
#   status   show containers and run the smoke test
#   reset    stop and DELETE the local data (database volume)
#
# Settings live in deploy/.env.local (created on first "up", git-ignored): port HALEWISE_HTTP_PORT (8090), secrets,
# optional language model for the coach (HALEWISE_MODULES__LLM__OPENAI_*). The compose project is "halewise-local", separate from the
# dev database of "make dev" (port 55433).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DEPLOY=$ROOT/deploy
ENV_FILE=$DEPLOY/.env.local
PROJECT=halewise-local
IMAGE=halewise:local

log() { printf '\033[36m[halewise-local]\033[0m %s\n' "$*" >&2; }
die() { printf '\033[31m[halewise-local]\033[0m %s\n' "$*" >&2; exit 1; }

DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
  if command -v sg >/dev/null 2>&1 && sg docker -c "docker info" </dev/null >/dev/null 2>&1; then
    DOCKER=(sg docker -c)
  else
    die "docker is not reachable (is Docker Desktop / the Docker service running?)"
  fi
fi

docker_cmd() {
  if [[ ${DOCKER[0]} == sg ]]; then
    sg docker -c "$(printf '%q ' docker "$@")" </dev/null
  else
    docker "$@"
  fi
}

compose() {
  (cd "$DEPLOY" && HALEWISE_ENV_FILE=$ENV_FILE HALEWISE_IMAGE=$IMAGE \
    docker_cmd compose --project-name "$PROJECT" --env-file "$ENV_FILE" "$@")
}

env_value() {
  # env_value <key> <default> - read a value from the env file
  local value
  value=$(sed -n "s/^$1=//p" "$ENV_FILE" 2>/dev/null | tail -n 1)
  echo "${value:-$2}"
}

ensure_env() {
  if [[ -f $ENV_FILE ]]; then
    return
  fi
  log "Creating $ENV_FILE (with random secrets)"
  (
    umask 077
    cat >"$ENV_FILE" <<EOT
# Local Halewise container (scripts/local-container.sh). Do not commit.
HALEWISE_INSTANCE=$PROJECT
HALEWISE_HTTP_PORT=8090
HALEWISE_BIND=127.0.0.1
POSTGRES_PASSWORD=$(python3 -c "import secrets; print(secrets.token_hex(16))")
HALEWISE_SECRET_KEY=$(python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())")
HALEWISE_ALLOWED_HOSTS=localhost,127.0.0.1
TZ=Europe/Berlin
# For the AI coach: an OpenAI-compatible server (e.g. Ollama), see docs/operations.md.
# HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://<host>:11434/v1
# HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
EOT
  )
}

up() {
  ensure_env
  local commit branch
  commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo "")
  branch=$(git -C "$ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "local")
  if [[ -n $(git -C "$ROOT" status --porcelain 2>/dev/null) ]]; then
    branch="$branch+local"
  fi
  log "Building $IMAGE from the working tree ($branch, ${commit:0:7}) - a few minutes the first time ..."
  HALEWISE_GIT_SHA=$commit HALEWISE_GIT_BRANCH=$branch HALEWISE_BUILT_AT=$(date -u '+%Y-%m-%dT%H:%M:%SZ') \
    compose build app
  compose up -d --wait
  local port
  port=$(env_value HALEWISE_HTTP_PORT 8090)
  python3 "$DEPLOY/smoke.py" --url "http://127.0.0.1:$port" --timeout 120 >/dev/null || {
    compose logs --no-color --tail 40 app >&2
    die "smoke test failed (log above)"
  }
  log "Running: http://localhost:$port  ·  logs: $0 logs"
}

main() {
  case ${1:-} in
    up) up ;;
    down) compose down ;;
    logs) compose logs -f app ;;
    status)
      [[ -f $ENV_FILE ]] || die "not set up yet - run first: $0 up"
      compose ps
      python3 "$DEPLOY/smoke.py" --url "http://127.0.0.1:$(env_value HALEWISE_HTTP_PORT 8090)" --timeout 10
      ;;
    reset)
      read -r -p "Really delete the local Halewise data (database)? [y/N] " answer
      [[ $answer == [yY] ]] || die "aborted"
      compose down -v
      ;;
    *) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
  esac
}

main "$@"
