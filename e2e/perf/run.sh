#!/bin/sh
# Full-size check on a throw-away system: sh e2e/perf/run.sh
set -eu
cd "$(dirname "$0")/../.."
base=${COMPOSE_PROJECT_NAME:-songthrush}
sh e2e/run.sh up
export COMPOSE_PROJECT_NAME="$base-e2e" SONGTHRUSH_PORT="${E2E_PORT:-48310}" SONGTHRUSH_TEST_CLOCK=1
export SONGTHRUSH_OUTBOX="$PWD/e2e/.run/outbox" SONGTHRUSH_BACKUPS="$PWD/e2e/.run/backups"
trap 'docker compose down -v --remove-orphans >/dev/null 2>&1; rm -rf e2e/.run' EXIT
started=$(date +%s)
docker compose exec -T school python - < e2e/perf/generate.py
echo "generated in $(($(date +%s) - started)) s"
docker compose exec -T billing python -m app.cli.sample_data
# Billing learns of the enrolments by events.
tries=0
until [ "$(docker compose exec -T billing python -c "
from sqlalchemy import text
from common.config import load_settings
from common.db import Database
with Database(load_settings('billing').database_url).transaction() as s:
    print(s.execute(text('select count(*) from family_copy')).scalar())
")" -ge 210 ]; do
  tries=$((tries + 1)); [ "$tries" -lt 120 ] || exit 1; sleep 2
done
sleep 20
(cd e2e && SONGTHRUSH_URL="http://localhost:$SONGTHRUSH_PORT" npx playwright test -c perf/playwright.config.ts)
