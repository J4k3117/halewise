#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Reproducible README images (docs/images/): screenshots of a fresh English demo instance plus the overview
# diagrams (docs/diagrams/*.html) and the progress-photo silhouettes, all rendered with Playwright.
#
# Usage: scripts/screenshots.sh [options of scripts/screenshots.py, e.g. --only home,coach or --no-app]
#
# What it does:
#   1. creates a throw-away database on the dev server (127.0.0.1:55433) and seeds it with "halewise demo-seed"
#   2. starts the backend (profile "demo": fake language model) and the Vite dev server on their own ports
#   3. runs scripts/screenshots.py (Playwright and Pillow are pulled in by "uv run --with", not project deps)
#   4. stops both servers and drops the database again
#
# Environment: SCREENSHOTS_API_PORT (8010), SCREENSHOTS_WEB_PORT (5180), SCREENSHOTS_DB (halewise_screens),
# HALEWISE_DB_PORT (55433). Needs "make sync" once. If Chromium does not start because of missing system
# libraries: cd backend && uv run --with playwright==1.65.3 playwright install-deps chromium (needs root).
set -euo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
BACKEND=$ROOT/backend
FRONTEND=$ROOT/frontend
API_PORT=${SCREENSHOTS_API_PORT:-8010}
WEB_PORT=${SCREENSHOTS_WEB_PORT:-5180}
DB=${SCREENSHOTS_DB:-halewise_screens}
DB_PORT=${HALEWISE_DB_PORT:-55433}
WITH=(--with playwright==1.65.3 --with pillow==12.2.0)
export PATH="$HOME/.local/bin:$PATH"
unset VIRTUAL_ENV

log() { printf '\033[36m[screenshots]\033[0m %s\n' "$*" >&2; }
die() { printf '\033[31m[screenshots]\033[0m %s\n' "$*" >&2; exit 1; }
port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

# psql on the dev server's maintenance database (host binary if there is one, else via scripts/dev-db.sh).
db_psql() {
  if command -v psql >/dev/null 2>&1; then
    psql -X -q -h 127.0.0.1 -p "$DB_PORT" -U postgres -d postgres "$@"
  else
    "$ROOT/scripts/dev-db.sh" psql "$@"
  fi
}

ARGS=("$@")
NEEDS_APP=1
for arg in "${ARGS[@]}"; do [[ "$arg" == "--no-app" ]] && NEEDS_APP=0; done

[[ -x "$BACKEND/.venv/bin/halewise" && -d "$FRONTEND/node_modules" ]] || die "run 'make sync' first"
log "Chromium for Playwright"
(cd "$BACKEND" && uv run --frozen "${WITH[@]}" playwright install chromium >/dev/null)

if [[ $NEEDS_APP -eq 0 ]]; then
  cd "$BACKEND" && exec uv run --frozen "${WITH[@]}" python "$ROOT/scripts/screenshots.py" "${ARGS[@]}"
fi

for port in "$API_PORT" "$WEB_PORT"; do
  port_open "$port" && die "port $port is in use (set SCREENSHOTS_API_PORT / SCREENSHOTS_WEB_PORT)"
done
port_open "$DB_PORT" || "$ROOT/scripts/dev-db.sh" start

DATA_DIR=$(mktemp -d)
PIDS=()
cleanup() {
  for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  db_psql -c "DROP DATABASE IF EXISTS \"$DB\" WITH (FORCE)" || true
  rm -rf "$DATA_DIR"
}
trap cleanup EXIT

log "database $DB (fresh demo data)"
db_psql -c "DROP DATABASE IF EXISTS \"$DB\" WITH (FORCE)"
db_psql -c "CREATE DATABASE \"$DB\""
export HALEWISE_PROFILE=demo HALEWISE_DATA_DIR="$DATA_DIR"
export HALEWISE_DATABASE_URL="postgresql+asyncpg://postgres@127.0.0.1:$DB_PORT/$DB"
(cd "$BACKEND" && .venv/bin/halewise demo-seed --language en >/dev/null)

log "backend :$API_PORT, frontend :$WEB_PORT"
(cd "$BACKEND" && exec .venv/bin/halewise serve --host 127.0.0.1 --port "$API_PORT" >"$DATA_DIR/backend.log" 2>&1) &
PIDS+=($!)
(cd "$FRONTEND" && HALEWISE_BACKEND_URL="http://127.0.0.1:$API_PORT" \
  exec ./node_modules/.bin/vite --host 127.0.0.1 --port "$WEB_PORT" --strictPort >"$DATA_DIR/frontend.log" 2>&1) &
PIDS+=($!)
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$WEB_PORT/api/system/health" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$WEB_PORT/api/system/health" >/dev/null || {
  tail -n 30 "$DATA_DIR/backend.log" "$DATA_DIR/frontend.log" >&2
  die "the demo instance did not start"
}

(cd "$BACKEND" && uv run --frozen "${WITH[@]}" python "$ROOT/scripts/screenshots.py" \
  --base-url "http://127.0.0.1:$WEB_PORT" "${ARGS[@]}")
log "done: docs/images/"
