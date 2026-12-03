#!/bin/sh
# Bring every database back from one backup folder. Run by scripts/restore.sh, which
# stops the services first.
#
#   restore.sh --list          the folders there are
#   restore.sh --check <name>  are all the copies there and readable?
#   restore.sh <name>          restore them
set -eu
. "$(dirname "$0")/databases.sh"

check() {
  case $1 in
    "" | .* | */*) echo "Not a backup name: '$1'" >&2 && return 1 ;;
  esac
  for database in $DATABASES; do
    if ! pg_restore --list "$BACKUPS/$1/$database.dump" >/dev/null 2>&1; then
      echo "There is no complete backup named $1: the copy of $database is missing or damaged." >&2
      return 1
    fi
  done
}

case ${1:-} in
  --list)
    ls -1 "$BACKUPS" | grep -E '^(before-restore-)?[0-9]{4}-[0-9]{2}-[0-9]{2}' || true
    exit 0
    ;;
  --check)
    check "${2:-}"
    exit
    ;;
esac

night=${1:-}
check "$night"

safety="before-restore-$(date +%F-%H%M%S)"
backup.sh "$safety" ||
  echo "WARNING: today's data could not be copied first. Restoring anyway." >&2

# Load every copy beside the live data, and swap only when all of them loaded.
for database in $DATABASES; do
  on "$database" dropdb --maintenance-db=postgres --if-exists --force "${database}_restore"
  on "$database" createdb --maintenance-db=postgres "${database}_restore"
  on "$database" pg_restore --exit-on-error --single-transaction \
    --dbname="${database}_restore" "$BACKUPS/$night/$database.dump"
done
for database in $DATABASES; do
  on "$database" dropdb --maintenance-db=postgres --if-exists --force "$database"
  on "$database" psql --dbname=postgres --quiet --set=ON_ERROR_STOP=1 \
    --command="ALTER DATABASE ${database}_restore RENAME TO $database"
done
echo "All databases are as in the backup $night."
