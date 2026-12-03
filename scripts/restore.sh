#!/usr/bin/env bash
# Bring all the data back as it was in one backup.
#
#   scripts/restore.sh                  list the backups
#   scripts/restore.sh 2026-12-03       restore that one (asks before it does)
#   scripts/restore.sh 2026-12-03 --yes the same, without asking
set -euo pipefail
cd "$(dirname "$0")/.."

SERVICES="gateway identity school billing messages backup"
DATABASES="identity-db school-db billing-db messages-db"

# Nothing here may read the keyboard: the answer to the question below is ours.
in_backup() {
  docker compose --progress quiet run --rm --no-deps -T backup restore.sh "$@" </dev/null
}

night=${1:-}
if [ -z "$night" ]; then
  echo "Say which backup to restore: scripts/restore.sh <name>"
  echo "The backups there are:"
  in_backup --list
  exit 1
fi
in_backup --check "$night"

if [ "${2:-}" != "--yes" ]; then
  echo "This puts ALL data back as it was in the backup $night."
  echo "Everything entered after it is gone from the system."
  read -r -p "Type yes to go on: " answer || answer=""
  if [ "$answer" != "yes" ]; then
    echo "Nothing changed."
    exit 1
  fi
fi

start_again() {
  echo "Starting the system..."
  docker compose up --detach --wait </dev/null
}

docker compose stop $SERVICES </dev/null
# Whatever happens next, do not leave the school without its system.
trap start_again EXIT
docker compose up --detach --wait $DATABASES </dev/null
in_backup "$night"
# Events still on their way belong to the data that was just replaced.
docker compose stop nats </dev/null
docker compose run --rm --no-deps -T --entrypoint sh nats -c 'rm -rf /data/*' </dev/null
trap - EXIT
start_again
echo "Restored the backup $night."
