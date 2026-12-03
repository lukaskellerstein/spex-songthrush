#!/bin/sh
# `./songthrush restore <backup>`, run on the computer that runs Docker Compose.
set -eu
cd "$(dirname "$0")/../.."
name=$1
# </dev/null: a container run here must not swallow the confirmation typed below.
tool() { docker compose run --rm --no-deps -T backup sh /ops/backup.sh "$@" </dev/null; }

if ! tool list | grep -qx "$name  complete"; then
  echo "There is no complete backup named $name. Nothing was changed."
  exit 1
fi
echo "This replaces ALL data with the backup $name. Anything entered since then is lost, except"
echo "invoices, credit notes, closed months and erasures, which are kept."
printf 'Type the name of the backup to go on: '
read -r typed
[ "$typed" = "$name" ] || { echo "Not confirmed. Nothing was changed."; exit 1; }

docker compose up -d --wait postgres
tool safety || { echo "The safety copy failed. Nothing was changed."; exit 1; }
docker compose stop gateway identity school billing messages backup nats

failed() {
  echo "RESTORE FAILED: $1. The services are stopped; the databases may be partly restored." >&2
  echo "The data from before is in the newest copy ending in -before-restore." >&2
  exit 1
}
tool restore "$name" || failed "a database could not be restored"
# Events on the way belong to the data that was replaced.
docker compose run --rm --no-deps -T --entrypoint sh nats -c 'rm -rf /data/jetstream' ||
  failed "the old events could not be removed"
docker compose up -d --wait nats || failed "NATS did not start"
for service in school billing; do
  docker compose run --rm --no-deps -T "$service" python -m app.cli.restore ||
    failed "the journal of $service could not be applied"
done
docker compose up -d --wait || failed "the system did not start"
echo "Restored from $name."
