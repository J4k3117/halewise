#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Halewise dev/test database: PostgreSQL 18 on 127.0.0.1:55433.
#
# Usage: scripts/dev-db.sh <command> [options]
#
# Commands (all idempotent):
#   start               start the server (and create this worktree's dev database)
#   stop                stop the server
#   status              print mode, state and URL; exit 0 when running, 1 otherwise
#   url [opts] [db]     print a connection URL (default: this worktree's dev database)
#                         --admin   maintenance database "postgres" (tests create their own DBs there)
#                         --libpq   plain postgresql:// URL (psql, psycopg, procrastinate)
#   reset [--yes]       delete ALL data of the dev server and start fresh
#   psql [args]         open psql on the dev server
#   logs                show the server log
#
# Backends (chosen automatically, override with HALEWISE_DB_MODE=docker|conda):
#   docker  container "halewise-dev-db" (postgres:18-trixie), via "docker" or "sg docker -c"
#   conda   user-space Postgres binaries from ~/.local/share/halewise-tools, data in ~/.local/share/halewise-pgdata
#
# Port 5432 is left alone so that a system-wide Postgres is never touched.
set -euo pipefail

HOST=127.0.0.1
PORT="${HALEWISE_DB_PORT:-55433}"
DB_USER=postgres
CONTAINER="${HALEWISE_DB_CONTAINER:-halewise-dev-db}"
IMAGE="${HALEWISE_DB_IMAGE:-postgres:18-trixie}"
VOLUME="${HALEWISE_DB_VOLUME:-halewise-dev-db-data}"
TOOLS_DIR="${HALEWISE_TOOLS_DIR:-$HOME/.local/share/halewise-tools}"  # user-space Postgres binaries
PGDATA_DIR="${HALEWISE_PGDATA:-$HOME/.local/share/halewise-pgdata}"
MODE_REQUEST="${HALEWISE_DB_MODE:-auto}"

if [[ "$PORT" == "5432" ]]; then
  echo "dev-db: refusing to use port 5432 (reserved for a system-wide Postgres)" >&2
  exit 2
fi

if [[ -d "$TOOLS_DIR/bin" ]]; then
  export PATH="$TOOLS_DIR/bin:$PATH"
fi

log() { echo "dev-db: $*" >&2; }
die() { log "$*"; exit 1; }

# --------------------------------------------------------------------------------------------------
# Docker access: plain "docker", or "sg docker -c" when the user was just added to the docker group.
# --------------------------------------------------------------------------------------------------
DOCKER_VIA=""

detect_docker() {
  if [[ -n "$DOCKER_VIA" ]]; then
    [[ "$DOCKER_VIA" != "none" ]]
    return
  fi
  DOCKER_VIA=none
  if command -v docker >/dev/null 2>&1; then
    if timeout 15 docker info >/dev/null 2>&1; then
      DOCKER_VIA=direct
    elif command -v sg >/dev/null 2>&1 && timeout 15 sg docker -c "docker info" </dev/null >/dev/null 2>&1; then
      DOCKER_VIA=sg
    fi
  fi
  [[ "$DOCKER_VIA" != "none" ]]
}

docker_run() {
  case "$DOCKER_VIA" in
    direct) docker "$@" ;;
    sg) sg docker -c "docker $(printf '%q ' "$@")" </dev/null ;;
    *) die "docker is not usable" ;;
  esac
}

container_state() {
  # Prints "running", "exited", ... or nothing when the container does not exist.
  docker_run container inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || true
}

# --------------------------------------------------------------------------------------------------
# Conda (user-space) Postgres
# --------------------------------------------------------------------------------------------------
conda_available() { command -v pg_ctl >/dev/null 2>&1 && command -v initdb >/dev/null 2>&1; }

conda_running() {
  [[ -f "$PGDATA_DIR/PG_VERSION" ]] && conda_available && pg_ctl -D "$PGDATA_DIR" status >/dev/null 2>&1
}

# --------------------------------------------------------------------------------------------------
# Mode selection
# --------------------------------------------------------------------------------------------------
MODE=""

select_mode() {
  [[ -n "$MODE" ]] && return 0
  case "$MODE_REQUEST" in
    docker)
      detect_docker || die "HALEWISE_DB_MODE=docker, but docker is not usable (permission denied?)"
      MODE=docker ;;
    conda)
      conda_available || die "HALEWISE_DB_MODE=conda, but no Postgres found in $TOOLS_DIR/bin"
      MODE=conda ;;
    auto)
      # Stick with whatever already holds the data; otherwise prefer Docker.
      if conda_running; then
        MODE=conda
      elif detect_docker && [[ -n "$(container_state)" ]]; then
        MODE=docker
      elif [[ -f "$PGDATA_DIR/PG_VERSION" ]] && conda_available; then
        MODE=conda
      elif detect_docker; then
        MODE=docker
      elif conda_available; then
        MODE=conda
      else
        die "neither docker nor a user-space Postgres ($TOOLS_DIR/bin) is available"
      fi ;;
    *) die "unknown HALEWISE_DB_MODE '$MODE_REQUEST' (use auto, docker or conda)" ;;
  esac
}

# --------------------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------------------
port_answers() {
  if command -v pg_isready >/dev/null 2>&1; then
    pg_isready -q -h "$HOST" -p "$PORT" >/dev/null 2>&1
  else
    (exec 3<>"/dev/tcp/$HOST/$PORT") >/dev/null 2>&1
  fi
}

is_running() {
  select_mode
  case "$MODE" in
    docker) [[ "$(container_state)" == "running" ]] && docker_run exec "$CONTAINER" pg_isready -q -U "$DB_USER" >/dev/null 2>&1 ;;
    conda) conda_running ;;
  esac
}

run_psql() {
  # run_psql <database> <psql args...>
  local db="$1"
  shift
  if command -v psql >/dev/null 2>&1; then
    psql -X -v ON_ERROR_STOP=1 -h "$HOST" -p "$PORT" -U "$DB_USER" -d "$db" "$@"
  else
    docker_run exec -i "$CONTAINER" psql -X -v ON_ERROR_STOP=1 -U "$DB_USER" -d "$db" "$@"
  fi
}

worktree_db_name() {
  local top name
  top="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel 2>/dev/null || pwd)"
  name="$(basename "$top" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9_\n' '_')"
  name="halewise_${name}"
  echo "${name:0:63}"
}

ensure_database() {
  local db="$1"
  if [[ "$(run_psql postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$db'")" != "1" ]]; then
    run_psql postgres -qc "CREATE DATABASE \"$db\"" >/dev/null
    log "created database $db"
  fi
}

wait_ready() {
  local i
  for i in $(seq 1 60); do
    if is_running; then
      return 0
    fi
    sleep 1
  done
  die "server did not become ready within 60 s (see: scripts/dev-db.sh logs)"
}

# --------------------------------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------------------------------
cmd_start() {
  select_mode
  if is_running; then
    log "already running ($MODE) on $HOST:$PORT"
  else
    if port_answers; then
      die "port $PORT is already used by another server; stop it or set HALEWISE_DB_PORT"
    fi
    case "$MODE" in
      docker)
        case "$(container_state)" in
          "") log "creating container $CONTAINER ($IMAGE)"
              docker_run run -d --name "$CONTAINER" \
                -p "$HOST:$PORT:5432" \
                -e POSTGRES_USER="$DB_USER" -e POSTGRES_HOST_AUTH_METHOD=trust \
                -v "$VOLUME:/var/lib/postgresql" \
                --restart unless-stopped \
                "$IMAGE" -c max_connections=200 -c synchronous_commit=off >/dev/null ;;
          *) docker_run start "$CONTAINER" >/dev/null ;;
        esac ;;
      conda)
        if [[ ! -f "$PGDATA_DIR/PG_VERSION" ]]; then
          log "initialising cluster in $PGDATA_DIR"
          mkdir -p "$PGDATA_DIR"
          chmod 700 "$PGDATA_DIR"
          initdb -D "$PGDATA_DIR" -U "$DB_USER" --auth=trust -E UTF8 \
            --locale-provider=builtin --builtin-locale=C.UTF-8 --locale=C >/dev/null
          cat >>"$PGDATA_DIR/postgresql.conf" <<EOF

# --- Halewise dev/test server (scripts/dev-db.sh) ---
listen_addresses = '$HOST'
port = $PORT
unix_socket_directories = '$PGDATA_DIR'
max_connections = 200
synchronous_commit = off
EOF
        fi
        pg_ctl -D "$PGDATA_DIR" -l "$PGDATA_DIR/server.log" -w -t 60 start >/dev/null ;;
    esac
    wait_ready
    log "started ($MODE) on $HOST:$PORT"
  fi
  ensure_database "$(worktree_db_name)"
}

cmd_stop() {
  select_mode
  case "$MODE" in
    docker)
      if [[ "$(container_state)" == "running" ]]; then
        docker_run stop "$CONTAINER" >/dev/null
        log "stopped"
      else
        log "not running"
      fi ;;
    conda)
      if conda_running; then
        pg_ctl -D "$PGDATA_DIR" -m fast -w stop >/dev/null
        log "stopped"
      else
        log "not running"
      fi ;;
  esac
}

cmd_status() {
  select_mode
  if is_running; then
    echo "running  mode=$MODE  $(cmd_url --libpq --admin)"
    return 0
  fi
  echo "stopped  mode=$MODE  (start with: scripts/dev-db.sh start)"
  return 1
}

cmd_url() {
  local admin=0 libpq=0 db=""
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --admin) admin=1 ;;
      --libpq) libpq=1 ;;
      -*) die "unknown option for url: $1" ;;
      *) db="$1" ;;
    esac
    shift
  done
  if [[ -z "$db" ]]; then
    if [[ $admin -eq 1 ]]; then db=postgres; else db="$(worktree_db_name)"; fi
  fi
  local scheme="postgresql+asyncpg"
  [[ $libpq -eq 1 ]] && scheme="postgresql"
  echo "$scheme://$DB_USER@$HOST:$PORT/$db"
}

cmd_reset() {
  local yes=0
  [[ "${1:-}" == "--yes" ]] && yes=1
  if [[ $yes -eq 0 ]]; then
    if [[ -t 0 ]]; then
      read -r -p "Delete ALL databases of the Halewise dev server? [y/N] " answer
      [[ "$answer" == "y" || "$answer" == "Y" ]] || die "aborted"
    else
      die "reset deletes all data; re-run with --yes"
    fi
  fi
  select_mode
  case "$MODE" in
    docker)
      if [[ -n "$(container_state)" ]]; then
        docker_run rm -f "$CONTAINER" >/dev/null
      fi
      docker_run volume rm -f "$VOLUME" >/dev/null 2>&1 || true ;;
    conda)
      cmd_stop
      rm -rf "$PGDATA_DIR" ;;
  esac
  log "data deleted"
  cmd_start
}

cmd_psql() {
  select_mode
  is_running || die "not running (start with: scripts/dev-db.sh start)"
  run_psql "${HALEWISE_DB_NAME:-postgres}" "$@"
}

cmd_logs() {
  select_mode
  case "$MODE" in
    docker) docker_run logs --tail 200 "$CONTAINER" ;;
    conda) tail -n 200 "$PGDATA_DIR/server.log" ;;
  esac
}

main() {
  local cmd="${1:-}"
  [[ $# -gt 0 ]] && shift
  case "$cmd" in
    start) cmd_start "$@" ;;
    stop) cmd_stop "$@" ;;
    status) cmd_status "$@" ;;
    url) cmd_url "$@" ;;
    reset) cmd_reset "$@" ;;
    psql) cmd_psql "$@" ;;
    logs) cmd_logs "$@" ;;
    ""|-h|--help|help) sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' ;;
    *) die "unknown command '$cmd' (see: scripts/dev-db.sh --help)" ;;
  esac
}

main "$@"
