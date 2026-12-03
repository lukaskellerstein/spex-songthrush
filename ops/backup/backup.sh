#!/bin/sh
# The nightly copy of the four databases (research R11).
#   backup.sh loop            at 02:00, and at once if the last good copy is over a day old
#   backup.sh now             one copy now
#   backup.sh safety          a copy without pausing anything, before a restore
#   backup.sh list            the copies and whether each is complete
#   backup.sh prune           removes copies older than 30 days (every backup does this)
#   backup.sh restore <name>  replaces the four databases; services must be stopped
set -u
ROOT=${BACKUP_DIR:-/backups}
COPIES=$ROOT/copies
STATUS=$ROOT/status
SERVICES="identity school billing messages"
KEEP_DAYS=30
export PGHOST=${PGHOST:-postgres}

log() { echo "$(date '+%F %T') $*"; }

complete() {
  [ -f "$1/complete" ] || return 1
  for name in $SERVICES; do [ -s "$1/$name.dump" ] || return 1; done
}

# $1: true or false. $2: what went wrong, without any personal data.
write_status() {
  mkdir -p "$STATUS"
  now=$(date '+%Y-%m-%dT%H:%M:%S%z')
  [ "$1" = true ] && echo "$now" >"$STATUS/last_ok"
  good=$(cat "$STATUS/last_ok" 2>/dev/null || true)
  printf '{"ok": %s, "at": "%s", "last_ok": "%s", "error": "%s"}\n' "$1" "$now" "$good" "$2" \
    >"$STATUS/status.tmp"
  mv "$STATUS/status.tmp" "$STATUS/status.json"
}

call() { wget -q -T 10 -O - --post-data='' "http://$1:8000/internal/$2" >/dev/null; }

resume() { for name in $SERVICES; do call "$name" resume || true; done; }

# Writes stop, and every event is delivered, so the four copies agree with each other.
quiet() {
  for name in $SERVICES; do call "$name" pause || return 1; done
  tries=0
  while :; do
    busy=0
    for name in $SERVICES; do
      answer=$(wget -q -T 10 -O - "http://$name:8000/internal/pending") || return 1
      case "$answer" in *'"pending":0}'*) ;; *) busy=1 ;; esac
    done
    [ "$busy" = 0 ] && return 0
    tries=$((tries + 1))
    [ "$tries" -ge 60 ] && return 1
    sleep 1
  done
}

dump() {
  stamp=$(date '+%Y-%m-%dT%H%M%S')
  target=$COPIES/$stamp${1:-}
  partial=$target.partial
  mkdir -p "$partial" || return 1
  for name in $SERVICES; do
    PGUSER=backup PGPASSWORD=$BACKUP_DB_PASSWORD pg_dump -Fc -d "$name" -f "$partial/$name.dump" ||
      { rm -rf "$partial"; return 1; }
  done
  touch "$partial/complete" && mv "$partial" "$target" && echo "$target"
}

prune() {
  limit=$(date -d "@$(($(date +%s) - KEEP_DAYS * 86400))" '+%Y-%m-%d')
  for copy in "$COPIES"/*; do
    [ -d "$copy" ] || continue
    day=$(basename "$copy" | cut -c1-10)
    if [ "$(printf '%s\n%s\n' "$day" "$limit" | sort | head -n1)" = "$day" ] && [ "$day" != "$limit" ]; then
      rm -rf "$copy"
    fi
  done
}

# One at a time: a second one would let the services write while the first is copying.
backup() {
  mkdir -p "$ROOT"
  if ! mkdir "$ROOT/.running" 2>/dev/null; then
    log "a backup is already running"
    return 1
  fi
  trap 'resume; rmdir "$ROOT/.running"' EXIT INT TERM
  error=""
  made=""
  if quiet; then
    made=$(dump) || error="a database could not be copied"
  else
    error="the services did not become quiet"
  fi
  resume
  rmdir "$ROOT/.running"
  trap - EXIT INT TERM
  prune
  if [ -z "$error" ]; then
    write_status true ""
    log "backup written: $(basename "$made")"
    return 0
  fi
  write_status false "$error"
  log "backup FAILED: $error"
  return 1
}

list() {
  for copy in "$COPIES"/*; do
    [ -d "$copy" ] || continue
    if complete "$copy"; then state=complete; else state=INCOMPLETE; fi
    echo "$(basename "$copy")  $state"
  done
}

restore() {
  copy=$COPIES/$1
  complete "$copy" || { echo "The backup $1 is incomplete or missing. Nothing was changed."; return 1; }
  export PGUSER=postgres PGPASSWORD=$POSTGRES_PASSWORD
  run() { psql -q -v ON_ERROR_STOP=1 "$@"; }
  for name in $SERVICES; do
    run -d postgres -c "DROP DATABASE IF EXISTS $name WITH (FORCE);" || return 1
    run -d postgres -c "CREATE DATABASE $name OWNER $name;" || return 1
    run -d postgres -c "REVOKE CONNECT ON DATABASE $name FROM PUBLIC;" || return 1
    run -d postgres -c "GRANT CONNECT ON DATABASE $name TO $name, backup;" || return 1
    pg_restore --exit-on-error -d "$name" "$copy/$name.dump" || return 1
    log "restored $name"
  done
}

# Due at 02:00 every day, and whenever the last good copy is over a day old.
due() {
  now=$(date +%s)
  good=$(stat -c %Y "$STATUS/last_ok" 2>/dev/null || echo 0)
  tried=$(stat -c %Y "$STATUS/status.json" 2>/dev/null || echo 0)
  # After a failure, try again in an hour.
  [ "$tried" -gt "$good" ] && [ $((now - tried)) -lt 3600 ] && return 1
  [ $((now - good)) -ge 86400 ] && return 0
  two=$(date -d "$(date '+%Y-%m-%d') 02:00:00" +%s)
  [ "$now" -ge "$two" ] && [ "$good" -lt "$two" ]
}

case "${1:-}" in
  loop)
    rmdir "$ROOT/.running" 2>/dev/null # left by a container that was killed
    while :; do
      due && backup
      sleep 60
    done ;;
  now) backup ;;
  safety) dump -before-restore >/dev/null && echo "safety copy written" ;;
  list) list ;;
  prune) prune ;;
  restore) restore "$2" ;;
  *) echo "usage: backup.sh loop|now|safety|list|restore <name>" >&2; exit 2 ;;
esac
