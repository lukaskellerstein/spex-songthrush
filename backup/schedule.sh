#!/bin/sh
# Make the nightly copy: after 02:00 of each day. A computer that was off or asleep at
# that time makes it as soon as it runs again. The very first start makes one at once.
#
#   schedule.sh                      run for ever
#   schedule.sh --due <date> <hour>  only answer: is a copy due then? (exit status)
set -u
BACKUPS=${BACKUPS:-/backups}
AT_HOUR=2
FAILED=/tmp/backup-failed  # the health check looks for it

due() {
  set -- "$1" "$2" "$BACKUPS"/????-??-??
  [ -d "$3" ] || return 0
  [ "$2" -ge "$AT_HOUR" ] && [ ! -d "$BACKUPS/$1" ]
}

if [ "${1:-}" = "--due" ]; then
  due "$2" "$3"
  exit
fi

# The postgres image stops its containers with SIGINT.
trap 'exit 0' INT TERM
rm -f "$FAILED"
while true; do
  if due "$(date +%F)" "$(date +%H)"; then
    if backup.sh; then
      rm -f "$FAILED"
    else
      echo "THE BACKUP FAILED. Trying again in a minute." >&2
      touch "$FAILED"
    fi
  fi
  sleep 60 &
  wait $!
done
