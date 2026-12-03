#!/usr/bin/env bash
# Copies of the four databases in /backups/<date_time>/, kept for 30 days.
#   backup.sh nightly            run for ever: one backup each night (02:00)
#   backup.sh now [label]        one backup now
#   backup.sh restore <folder>   put every database back as it was in that backup
#                                (the services must be stopped; use ./songthrush restore)
set -euo pipefail

ROOT=${BACKUP_ROOT:-/backups}
SERVICES="identity school billing messages"
KEEP_DAYS=30

on() { # on <service> <command...>: run a PostgreSQL client against that service's database
  local service=$1 upper
  shift
  upper=$(echo "$service" | tr '[:lower:]' '[:upper:]')
  local password="${upper}_DB_PASSWORD" host="${upper}_DB_HOST"
  PGPASSWORD="${!password}" PGHOST="${!host:-$service-db}" PGUSER="$service" "$@"
}

backup() {
  local name
  name="$(date +%Y-%m-%d_%H%M%S)${1:+-$1}"
  local partial="$ROOT/.partial-$name"
  mkdir -p "$partial"
  for service in $SERVICES; do
    if ! on "$service" pg_dump --format=custom --file="$partial/$service.dump" "$service"; then
      rm -rf "$partial"
      echo "BACKUP FAILED: $service" >&2
      return 1
    fi
  done
  # A folder with a date name is always a complete backup.
  mv "$partial" "$ROOT/$name"
  echo "backup made: $name"
  prune
}

prune() {
  local cutoff folder day
  cutoff=$(date -d "$KEEP_DAYS days ago" +%Y-%m-%d)
  for folder in "$ROOT"/20??-??-??_*; do
    [ -d "$folder" ] || continue
    day=$(basename "$folder" | cut -c1-10)
    if [[ "$day" < "$cutoff" ]]; then
      rm -rf "$folder"
      echo "old backup removed: $(basename "$folder")"
    fi
  done
}

restore() {
  local folder="$ROOT/$1"
  for service in $SERVICES; do
    [ -s "$folder/$service.dump" ] || { echo "no complete backup in $1" >&2; exit 1; }
    on "$service" pg_restore --list "$folder/$service.dump" >/dev/null
  done
  for service in $SERVICES; do
    on "$service" dropdb --force --maintenance-db=postgres "$service"
    on "$service" createdb --maintenance-db=postgres "$service"
    on "$service" pg_restore --exit-on-error --single-transaction --no-owner --dbname="$service" "$folder/$service.dump"
    echo "restored: $service"
  done
}

nightly() {
  # The "backup day" begins at 02:00. A computer that was off at night catches up when it starts.
  while true; do
    day=$(date -d '2 hours ago' +%Y-%m-%d)
    if ! compgen -G "$ROOT/nightly-done-$day" >/dev/null; then
      if backup; then
        rm -f "$ROOT"/nightly-done-*
        touch "$ROOT/nightly-done-$day"
      else
        sleep 240
      fi
    fi
    prune
    sleep 60
  done
}

case "${1:-}" in
  nightly) nightly ;;
  now) backup "${2:-}" ;;
  restore) restore "${2:?which backup?}" ;;
  *) echo "usage: backup.sh nightly | now [label] | restore <folder>" >&2; exit 2 ;;
esac
