#!/bin/bash
# Put the whole system back to one night:  ./scripts/restore.sh 2026-12-03
set -euo pipefail
cd "$(dirname "$0")/.."
copy=${1:-}

if [[ -z "$copy" || ! "$copy" =~ ^[a-z0-9-]+$ || ! -d "backups/$copy" ]]; then
    echo "Use: ./scripts/restore.sh <night>. The nights you have:"
    ls backups 2>/dev/null || echo "(none)"
    exit 1
fi
for service in identity school billing messages; do
    if [[ ! -s "backups/$copy/$service.dump" ]]; then
        echo "The copy $copy is not complete ($service is missing). Nothing was changed."
        exit 1
    fi
done

echo "ALL data goes back to the copy $copy. What was entered after it will be gone."
read -r -p "Type yes to continue: " answer
if [[ "$answer" != "yes" ]]; then
    echo "Nothing was changed."
    exit 1
fi

docker compose stop gateway identity school billing messages
# First a copy of how it is now, in case this was the wrong night.
docker compose exec -T backup sh /backup/backup.sh once "before-restore-$(date +%F-%H%M%S)"
docker compose exec -T backup sh /backup/backup.sh restore "$copy"
# Messages still waiting between the services belong to the data that was replaced.
docker compose stop nats
docker compose run --rm --no-deps --entrypoint sh nats -c 'rm -rf /data/*'
# Returns only when every part answers again.
docker compose up -d --wait --no-recreate --no-build nats identity school billing messages gateway
echo "Done. The system holds the data of $copy."
