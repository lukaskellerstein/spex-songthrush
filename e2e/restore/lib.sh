# A throw-away system for the two shell tests, with its own project, port and folders.
cd "$(dirname "$0")/../.."
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-songthrush}-restore"
export SONGTHRUSH_PORT="${RESTORE_PORT:-48320}"
export SONGTHRUSH_TEST_CLOCK=1
export SONGTHRUSH_OUTBOX="$PWD/e2e/.run-restore/outbox"
export SONGTHRUSH_BACKUPS="$PWD/e2e/.run-restore/backups"
BASE="http://localhost:$SONGTHRUSH_PORT"

down() {
  docker compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf e2e/.run-restore
}
up() {
  down
  mkdir -p "$SONGTHRUSH_OUTBOX" "$SONGTHRUSH_BACKUPS"
  docker compose up -d --build --wait --wait-timeout 600
}
sql() { docker compose exec -T postgres psql -U postgres -d "$1" -tAc "$2"; }
fail() { echo "FAILED: $*" >&2; exit 1; }
expect() { [ "$2" = "$3" ] || fail "$1: expected $3, got $2"; echo "ok: $1"; }
# Waits until a query gives the wanted answer: events take a moment.
eventually() {
  tries=0
  until [ "$(sql "$2" "$3")" = "$4" ]; do
    tries=$((tries + 1))
    [ "$tries" -lt 60 ] || fail "$1: expected $4, got $(sql "$2" "$3")"
    sleep 1
  done
  echo "ok: $1"
}
