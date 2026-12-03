#!/bin/sh
# One copy of every database, in one folder of the backup folder.
#
#   backup.sh          the folder is named after today; a second copy of the same day
#                      also gets the time, so nothing is ever written over
#   backup.sh <name>   the folder is <name>
#
# A folder appears only when all the copies in it are complete. Then folders older than
# 30 days are removed (not after the copy that a restore makes first).
set -eu
. "$(dirname "$0")/databases.sh"
KEEP_DAYS=30

name=${1:-}
if [ -z "$name" ]; then
  name=$(date +%F)
  [ ! -e "$BACKUPS/$name" ] || name=$(date +%F-%H%M%S)
fi
if [ -e "$BACKUPS/$name" ]; then
  echo "There is a copy named $name already." >&2
  exit 1
fi

partial="$BACKUPS/.partial-$name"
trap 'rm -rf "$partial"' EXIT
trap 'exit 1' INT TERM
mkdir -p "$partial"
for database in $DATABASES; do
  on "$database" pg_dump --format=custom --file="$partial/$database.dump" "$database"
done
mv "$partial" "$BACKUPS/$name"
echo "Backup made: $name"

case $name in before-restore-*) exit 0 ;; esac
oldest=$(date -d "@$(($(date +%s) - KEEP_DAYS * 86400))" +%F)
for folder in "$BACKUPS"/[0-9]* "$BACKUPS"/before-restore-*; do
  [ -d "$folder" ] || continue
  made=${folder##*/}
  made=$(printf %.10s "${made#before-restore-}")
  if [ "$made" \< "$oldest" ]; then
    rm -rf "$folder"
    echo "Removed the copy older than $KEEP_DAYS days: ${folder##*/}"
  fi
done
