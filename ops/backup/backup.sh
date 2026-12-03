#!/bin/sh
# backup.sh once [suffix]   copy all four databases now
# backup.sh loop            every night at 02:00 (or at start, if one was missed)
set -eu
DIR=/backups
KEEP_DAYS=30
SERVICES="identity school billing messages"

once() {
    name="$(date +%Y-%m-%d_%H%M%S)${1:+_$1}"
    tmp="$DIR/.partial-$name"
    mkdir -p "$tmp"
    for s in $SERVICES; do
        host="$(printenv "$(echo "$s" | tr a-z A-Z)_DB_HOST" || echo "$s-db")"
        pg_dump -h "$host" -U songthrush -d songthrush -Fc -f "$tmp/$s.dump" || { rm -rf "$tmp"; return 1; }
    done
    mv "$tmp" "$DIR/$name"   # a folder with this kind of name is always complete
    echo "backup $name done"
    prune
}

prune() {
    limit="$(date -d "@$(( $(date +%s) - KEEP_DAYS * 86400 ))" +%Y-%m-%d)"
    for d in "$DIR"/20*; do
        [ -d "$d" ] || continue
        day="$(basename "$d" | cut -c1-10)"
        if [ "$day" \< "$limit" ]; then rm -rf "$d"; echo "removed old backup $(basename "$d")"; fi
    done
}

# The date of the latest 02:00 that has passed.
due_day() {
    now="$(date +%s)"
    date -d "@$(( now - 2 * 3600 ))" +%Y-%m-%d
}

case "${1:-}" in
once) once "${2:-}" ;;
loop)
    while true; do
        day="$(due_day)"
        have=""
        for d in "$DIR"/20*_nightly-"$day"; do [ -d "$d" ] && have=1; done
        [ -n "$have" ] || once "nightly-$day" || echo "BACKUP FAILED, will try again" >&2
        sleep 300
    done ;;
*) echo "usage: backup.sh once|loop" >&2; exit 2 ;;
esac
