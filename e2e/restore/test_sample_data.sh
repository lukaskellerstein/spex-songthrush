#!/bin/sh
# FR-049: sample data never loads by itself, and is refused a second time.
set -eu
. "$(dirname "$0")/lib.sh"
trap down EXIT
up

expect "nothing loaded by itself" "$(sql school 'select count(*) from family')" 0
expect "no prices by themselves" "$(sql billing 'select count(*) from price')" 0
./songthrush sample-data
expect "rooms" "$(sql school 'select count(*) from room')" 11
expect "teachers" "$(sql school 'select count(*) from teacher')" 22
expect "families" "$(sql school 'select count(*) from family')" 40
eventually "billing knows the families" billing 'select count(*) from family_copy' 40
eventually "identity knows the parents" identity "select count(*) from account where kind = 'parent'" 40
if ./songthrush sample-data; then fail "a second load was accepted"; fi
expect "still 40 families" "$(sql school 'select count(*) from family')" 40
expect "no message to a sample family" "$(find "$SONGTHRUSH_OUTBOX" -type f | wc -l | tr -d ' ')" 0

# FR-048: copies are kept 30 days, and a failed backup is visible.
eventually_copy() {
  tries=0
  until ./songthrush backups | grep -q ' complete$'; do
    tries=$((tries + 1))
    [ "$tries" -lt 90 ] || fail "no backup was made at start"
    sleep 1
  done
  echo "ok: a backup was made at start"
}
eventually_copy
old="$SONGTHRUSH_BACKUPS/copies/$(date -v-31d +%Y-%m-%d 2>/dev/null || date -d '31 days ago' +%Y-%m-%d)T020000"
kept="$SONGTHRUSH_BACKUPS/copies/$(date -v-29d +%Y-%m-%d 2>/dev/null || date -d '29 days ago' +%Y-%m-%d)T020000"
mkdir -p "$old" "$kept"
docker compose exec -T backup sh /ops/backup.sh prune
[ ! -d "$old" ] || fail "a 31 day old copy was kept"
[ -d "$kept" ] || fail "a 29 day old copy was removed"
echo "ok: copies older than 30 days go"
docker compose stop billing >/dev/null 2>&1
if ./songthrush backup; then fail "a backup without billing was reported good"; fi
grep -q '"ok": false' "$SONGTHRUSH_BACKUPS/status/status.json" || fail "the failure is not reported"
echo "ok: a failed backup is reported"
expect "writing resumed" "$(docker compose exec -T school python -c "
import urllib.request as u
print(u.urlopen(u.Request('http://127.0.0.1:8000/public/applications', data=b'{}', method='POST', headers={'X-Requested-With': 't', 'Content-Type': 'application/json'})).status)
" 2>&1 | grep -c backup_pause)" 0
echo PASSED
