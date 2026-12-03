#!/bin/sh
# Browser journeys against a fresh system of their own: separate containers, volumes, port and
# folders, all removed afterwards. Your data is never touched.
#   sh e2e/run.sh all                 up, test, down
#   sh e2e/run.sh up|test|down        one step (test passes further arguments to Playwright)
set -eu
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-songthrush}-e2e"
export SONGTHRUSH_PORT="${E2E_PORT:-48310}"
export SONGTHRUSH_TEST_CLOCK=1
export SONGTHRUSH_OUTBOX="$PWD/e2e/.run/outbox"
export SONGTHRUSH_BACKUPS="$PWD/e2e/.run/backups"

up() {
  down
  mkdir -p "$SONGTHRUSH_OUTBOX" "$SONGTHRUSH_BACKUPS/journal" "$SONGTHRUSH_BACKUPS/status"
  docker compose up -d --build --wait --wait-timeout 600
  docker compose exec -T -e DIRECTOR_PASSWORD=e2e-director-password identity \
    python -m app.cli.director director@e2e.test
}
down() {
  docker compose down -v --remove-orphans
  rm -rf e2e/.run
}
run() {
  (cd e2e && SONGTHRUSH_URL="http://localhost:$SONGTHRUSH_PORT" npx playwright test "$@")
}

step="${1:-all}"
[ $# -gt 0 ] && shift
case "$step" in
  up) up ;;
  down) down ;;
  test) run "$@" ;;
  all)
    up
    status=0
    run "$@" || status=$?
    down
    exit "$status" ;;
  *) echo "usage: e2e/run.sh up|test|down|all" >&2; exit 2 ;;
esac
