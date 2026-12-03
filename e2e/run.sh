#!/usr/bin/env bash
# End-to-end test of the whole system in Docker, as its own compose project with its own
# data and port. Your Songthrush and its data are not touched. Needs Docker and uv.
#   e2e/run.sh          start, test, remove
#   KEEP=1 e2e/run.sh   leave the test system running for a look
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROJECT_NAME=songthrush-e2e
export SONGTHRUSH_PORT=${E2E_PORT:-18080}
work=$(mktemp -d "${TMPDIR:-/tmp}/songthrush-e2e.XXXXXX")
export OUTBOX_PATH="$work/outbox" BACKUP_PATH="$work/backups"
export ST_PASSWORD=e2e-password-123
mkdir -p "$OUTBOX_PATH" "$BACKUP_PATH"

finish() {
  status=$?
  if [ $status -ne 0 ]; then docker compose logs --tail 60 identity school billing messages gateway; fi
  if [ -z "${KEEP:-}" ]; then
    docker compose down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$work"
  else
    echo "left running at http://localhost:$SONGTHRUSH_PORT (password $ST_PASSWORD, files in $work)"
  fi
  exit $status
}
trap finish EXIT

docker compose down -v --remove-orphans >/dev/null 2>&1 || true
docker compose up -d --build --wait --quiet-pull
./songthrush sample-data
uv run --no-project --with pytest==9.2.0 --with httpx==0.29.0 pytest -q -p no:cacheprovider e2e/test_stack.py
