#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-only
# Halewise backup and restore for the Docker Compose installation in this directory.
#
#   ./backup.sh                       back up database (pg_dump) and /data into $HALEWISE_BACKUP_DIR
#   ./backup.sh --with-env            ... and include .env (contains HALEWISE_SECRET_KEY - keep the file safe)
#   ./backup.sh list                  list backups
#   ./backup.sh restore FILE [--yes]  restore a backup into this installation (replaces database and /data)
#
# A backup is one tar file: db.dump (pg_dump, custom format), data.tar (/data without the model cache)
# and manifest.txt. Extra compose files: export COMPOSE_FILE=docker-compose.yml:compose.gpu.yml
# Settings (environment or .env): HALEWISE_BACKUP_DIR (default ./backups), HALEWISE_BACKUP_KEEP (default 14).
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

if [[ -f .env ]]; then
  # Only the two settings of this script are read from .env; everything else is Compose's business.
  BACKUP_DIR_FROM_ENV=$(sed -n 's/^HALEWISE_BACKUP_DIR=//p' .env | tail -n 1)
  BACKUP_KEEP_FROM_ENV=$(sed -n 's/^HALEWISE_BACKUP_KEEP=//p' .env | tail -n 1)
fi
BACKUP_DIR=${HALEWISE_BACKUP_DIR:-${BACKUP_DIR_FROM_ENV:-./backups}}
BACKUP_KEEP=${HALEWISE_BACKUP_KEEP:-${BACKUP_KEEP_FROM_ENV:-14}}
DB_USER=halewise
DB_NAME=halewise

WORK=""
cleanup() { if [[ -n $WORK ]]; then rm -rf "$WORK"; fi; }
trap cleanup EXIT

compose() { docker compose "$@"; }
log() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*" >&2; }
die() { log "Error: $*"; exit 1; }

usage() {
  sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'
  exit "${1:-0}"
}

wait_for_db() {
  log "Waiting for the database ..."
  for _ in $(seq 1 60); do
    if compose exec -T db pg_isready -U "$DB_USER" -d postgres >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  die "the database does not respond"
}

backup() {
  local with_env=$1
  command -v docker >/dev/null || die "docker is not installed"
  compose up -d db >/dev/null
  wait_for_db
  mkdir -p "$BACKUP_DIR"
  local stamp work target
  stamp=$(date '+%Y%m%d-%H%M%S')
  WORK=$(mktemp -d)
  work=$WORK
  target="$BACKUP_DIR/halewise-$stamp.tar"

  log "Backing up the database (pg_dump) ..."
  compose exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" --format=custom --no-owner --no-privileges \
    >"$work/db.dump"

  # After the dump: the data volume (local files) is archived as well.
  log "Backing up /data ..."
  compose run --rm --no-deps -T --entrypoint tar app -C /data --exclude=./cache -cf - . >"$work/data.tar"

  {
    echo "halewise-backup 1"
    echo "created: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    echo "host: $(hostname)"
    echo "image: $(compose images app --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | head -n 1)"
    echo "postgres: $(compose exec -T db postgres --version 2>/dev/null | tr -d '\r')"
    echo "db_bytes: $(stat -c %s "$work/db.dump")"
    echo "data_bytes: $(stat -c %s "$work/data.tar")"
  } >"$work/manifest.txt"
  local files=(manifest.txt db.dump data.tar)
  if [[ $with_env == yes && -f .env ]]; then
    cp .env "$work/env"
    files+=(env)
  fi
  tar -C "$work" -cf "$target.partial" "${files[@]}"
  mv "$target.partial" "$target"
  chmod 600 "$target"
  log "Done: $target ($(du -h "$target" | cut -f1))"

  if [[ $BACKUP_KEEP =~ ^[0-9]+$ ]] && ((BACKUP_KEEP > 0)); then
    find "$BACKUP_DIR" -maxdepth 1 -name 'halewise-*.tar' -printf '%f\n' | sort -r | tail -n +"$((BACKUP_KEEP + 1))" |
      while read -r old; do
        log "Removing old backup $old"
        rm -f -- "$BACKUP_DIR/$old"
      done
  fi
  echo "$target"
}

list_backups() {
  [[ -d $BACKUP_DIR ]] || { log "No backups in $BACKUP_DIR yet"; return 0; }
  find "$BACKUP_DIR" -maxdepth 1 -name 'halewise-*.tar' -printf '%TY-%Tm-%Td %TH:%TM  %10s  %p\n' | sort
}

restore() {
  local file=$1 assume_yes=$2
  [[ -f $file ]] || die "Backup not found: $file"
  local work
  WORK=$(mktemp -d)
  work=$WORK
  tar -C "$work" -xf "$file"
  [[ -f $work/manifest.txt && -f $work/db.dump && -f $work/data.tar ]] || die "$file is not a Halewise backup"
  head -n 1 "$work/manifest.txt" | grep -q '^halewise-backup 1$' || die "unknown backup format"
  log "Backup: $(sed -n 's/^created: //p' "$work/manifest.txt")"

  if [[ $assume_yes != yes ]]; then
    read -r -p "This replaces the database and /data of this installation. Continue? [y/N] " answer
    [[ $answer =~ ^[yY]$ ]] || die "aborted"
  fi

  # Afterwards start what ran before (e.g. without speech/ollama); on a fresh installation everything.
  local running
  running=$(compose ps --services --status running 2>/dev/null | grep -vx db || true)
  compose up -d db >/dev/null
  wait_for_db
  log "Stopping app ..."
  compose stop app >/dev/null 2>&1 || true

  log "Restoring the database ..."
  compose exec -T db psql -v ON_ERROR_STOP=1 -q -U "$DB_USER" -d postgres \
    -c "DROP DATABASE IF EXISTS $DB_NAME WITH (FORCE)" \
    -c "CREATE DATABASE $DB_NAME OWNER $DB_USER"
  compose exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" --no-owner --no-privileges --exit-on-error \
    <"$work/db.dump"

  log "Restoring /data ..."
  compose run --rm --no-deps -T --entrypoint sh app -c \
    'find /data -mindepth 1 -maxdepth 1 ! -name cache -exec rm -rf {} + && tar -C /data -xf -' \
    <"$work/data.tar"

  if [[ -f $work/env ]]; then
    if [[ -f .env ]] && ! cmp -s "$work/env" .env; then
      cp "$work/env" ".env.restored"
      log "The backup contains a .env; it was saved next to it as .env.restored (compare HALEWISE_SECRET_KEY)."
    elif [[ ! -f .env ]]; then
      cp "$work/env" .env
      chmod 600 .env
      log ".env restored from the backup."
    fi
  fi

  log "Starting Halewise ..."
  if [[ -n $running ]]; then
    # shellcheck disable=SC2086 # one service name per word
    compose up -d $running >/dev/null
  else
    compose up -d >/dev/null
  fi
  log "Done. Stored API keys can only be read with the HALEWISE_SECRET_KEY used at backup time."
}

main() {
  local command=backup with_env=no assume_yes=no file=""
  while (($#)); do
    case $1 in
      backup) command=backup ;;
      restore) command=restore; file=${2:-}; [[ -n $file ]] || usage 2; shift ;;
      list) command=list ;;
      --with-env) with_env=yes ;;
      --yes|-y) assume_yes=yes ;;
      -h|--help|help) usage 0 ;;
      *) log "Unknown argument: $1"; usage 2 ;;
    esac
    shift
  done
  case $command in
    backup) backup "$with_env" ;;
    list) list_backups ;;
    restore) restore "$file" "$assume_yes" ;;
  esac
}

main "$@"
