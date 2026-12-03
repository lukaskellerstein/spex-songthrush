#!/bin/sh
# restore.sh <backup name>   put all four databases back. The services must be stopped.
set -eu
src="/backups/${1:?which backup?}"
SERVICES="identity school billing messages"
for s in $SERVICES; do
    [ -s "$src/$s.dump" ] || { echo "$src/$s.dump is missing; nothing was changed" >&2; exit 1; }
    pg_restore --list "$src/$s.dump" >/dev/null || { echo "$s.dump is damaged; nothing was changed" >&2; exit 1; }
done
for s in $SERVICES; do
    host="$s-db"
    run() { psql -q -v ON_ERROR_STOP=1 -h "$host" -U songthrush -d songthrush "$@"; }
    run -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
    pg_restore -h "$host" -U songthrush -d songthrush --no-owner --exit-on-error --single-transaction "$src/$s.dump"
    # The databases were copied one after another. Send the last hour's events again;
    # whoever already handled one ignores it.
    run -c "UPDATE event_outbox SET sent_at = NULL
            WHERE created_at > (SELECT max(created_at) FROM event_outbox) - interval '1 hour';"
    echo "restored $s"
done
# Messages waiting in the bus belong to the time after the backup.
rm -rf /nats-data/jetstream
echo "restore finished"
