#!/bin/sh
# Copies of the four databases. Runs inside a PostgreSQL container.
#   backup.sh loop            every night after BACKUP_HOUR (used by Docker)
#   backup.sh once [name]     one copy now, into BACKUP_DIR/<name> (default: today)
#   backup.sh restore <name>  put all four databases back from that copy
set -eu

DIR=${BACKUP_DIR:-/backups}
KEEP_DAYS=${KEEP_DAYS:-30}
SERVICES="identity school billing messages"

# Sets host and password of one service's database.
connect() {
    upper=$(echo "$1" | tr '[:lower:]' '[:upper:]')
    eval "host=\${${upper}_DB_HOST:-$1-db}"
    eval "PGPASSWORD=\${${upper}_DB_PASSWORD:-$1-local}"
    export PGPASSWORD
}

# The day KEEP_DAYS ago. GNU and BusyBox take -d, BSD takes -r.
oldest_day() {
    then_=$(($(date +%s) - KEEP_DAYS * 86400))
    date -d "@$then_" +%F 2>/dev/null || date -r "$then_" +%F
}

# Only called after a good copy, so a failing backup never removes the old ones.
prune() {
    limit=$(oldest_day | tr -d -)
    for folder in "$DIR"/????-??-?? "$DIR"/before-restore-*; do
        [ -d "$folder" ] || continue
        day=$(basename "$folder" | sed 's/^before-restore-//' | cut -c1-10 | tr -d -)
        if [ "$day" -lt "$limit" ]; then rm -rf "$folder"; fi
    done
}

once() {
    name=${1:-$(date +%F)}
    partial="$DIR/.$name.partial"
    rm -rf "$partial"
    mkdir -p "$partial"
    for service in $SERVICES; do
        connect "$service"
        if ! pg_dump -h "$host" -U "$service" -d "$service" -Fc -f "$partial/$service.dump"; then
            echo "BACKUP FAILED: $service" >&2
            rm -rf "$partial"
            return 1
        fi
    done
    rm -rf "${DIR:?}/$name"
    mv "$partial" "$DIR/$name"
    echo "Backup made: $name"
    prune
}

restore() {
    folder="$DIR/$1"
    # Look at all four copies before touching any database.
    for service in $SERVICES; do
        pg_restore -l "$folder/$service.dump" >/dev/null
    done
    for service in $SERVICES; do
        connect "$service"
        pg_restore --no-owner -f "/tmp/$service.sql" "$folder/$service.dump"
        # One transaction: the old data goes only if the copy loads completely.
        {
            echo "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
            cat "/tmp/$service.sql"
            # Send the last day's events again; a receiver that has one ignores it.
            echo "UPDATE public.outbox SET sent_at = NULL WHERE sent_at >"
            echo "  (SELECT max(sent_at) - interval '1 day' FROM public.outbox);"
        } | psql -q -v ON_ERROR_STOP=1 --single-transaction -h "$host" -U "$service" -d "$service" >/dev/null
        rm -f "/tmp/$service.sql"
        echo "Restored: $service"
    done
}

case "${1:-loop}" in
    once) once "${2:-}" ;;
    restore) restore "${2:?which copy?}" ;;
    loop)
        while true; do
            if [ "$(date +%H)" -ge "${BACKUP_HOUR:-2}" ] && [ ! -d "$DIR/$(date +%F)" ]; then
                once || true # tried again in ten minutes
            fi
            sleep 600
        done
        ;;
    *) echo "usage: backup.sh loop | once [name] | restore <name>" >&2; exit 2 ;;
esac
