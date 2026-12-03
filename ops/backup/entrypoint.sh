#!/bin/sh
set -eu
directory="${BACKUP_DIR:-/backups}"
if [ "$(id -u)" = 0 ]; then
    # Not fatal (a read-only mount): the tool then logs the failure and shows unhealthy,
    # where exiting here would only restart the container for ever.
    mkdir -p "$directory" || echo "backup: cannot create $directory" >&2
    chown app:app "$directory" || echo "backup: cannot take ownership of $directory" >&2
    exec setpriv --reuid=app --regid=app --init-groups python /srv/backup.py "$@"
fi
exec python /srv/backup.py "$@"
