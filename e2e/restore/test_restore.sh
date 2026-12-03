#!/bin/sh
# Quickstart walk-through 14: back up, change, restore. Issued invoices and their numbers, a
# month closed since, and an erasure all survive, and no message is written twice.
set -eu
. "$(dirname "$0")/lib.sh"
trap down EXIT
up
./songthrush sample-data >/dev/null
DIRECTOR_PASSWORD=restore-test-password
docker compose exec -T -e DIRECTOR_PASSWORD="$DIRECTOR_PASSWORD" identity \
  python -m app.cli.director director@sample.example.test >/dev/null
eventually "billing knows the enrolments" billing \
  'select count(*) > 0 from enrolment_copy' t
# September's lessons have happened.
./songthrush clock 2026-10-05T09:00 >/dev/null

JAR=e2e/.run-restore/cookies
api() { # method path [json]
  curl -sS -f -b "$JAR" -c "$JAR" -X "$1" -H 'X-Requested-With: test' \
    -H 'Content-Type: application/json' ${3:+-d "$3"} "$BASE/api/$2"
}
api POST identity/sign-in/password \
  "{\"email\":\"director@sample.example.test\",\"password\":\"$DIRECTOR_PASSWORD\"}" >/dev/null

./songthrush backup
BEFORE=$(./songthrush backups | awk '/complete/ && !/before/ {print $1}' | tail -n1)
[ -n "$BEFORE" ] || fail "no backup listed"

# After the backup: invoices go out, September is closed, one family is erased.
TERM_ID=$(sql school 'select id from term where number = 1')
api POST billing/invoice-runs "{\"term_id\":\"$TERM_ID\"}" >/dev/null
INVOICES=$(sql billing "select string_agg(number || ' ' || total, ',' order by number) from invoice")
[ -n "$INVOICES" ] || fail "no invoice was issued"
sql school "update participant set mark = 'attended' from lesson
  where lesson.id = participant.lesson_id and lesson.day < '2026-10-01' and lesson.state = 'planned'" >/dev/null
api POST billing/months/2026-09/close >/dev/null
PAY=$(sql billing "select string_agg(teacher_id::text || individual_pay || '/' || group_pay, ',' order by teacher_id) from pay_line")
MARKS=$(sql school "select count(*) from participant join lesson on lesson.id = lesson_id where day < '2026-10-01' and mark = 'attended'")
FAMILY=$(sql school 'select family_id from contact order by email limit 1')
docker compose exec -T school python -c "
from app.db.models import Family
from app.jobs import erasure
from app.domain import journal
from common.config import load_settings
from common.db import Database
journal.DIRECTORY = '/journal/school'
with Database(load_settings('school').database_url).transaction() as s:
    erasure.erase(s, s.get(Family, '$FAMILY'))
"
sleep 10
MESSAGES=$(find "$SONGTHRUSH_OUTBOX" -type f | wc -l | tr -d ' ')
# A later day: a message written again would get a new date in its name.
./songthrush clock 2026-10-07T09:00 >/dev/null

printf '%s\n' "$BEFORE" | ./songthrush restore "$BEFORE"

expect "invoices and numbers" "$(sql billing "select string_agg(number || ' ' || total, ',' order by number) from invoice")" "$INVOICES"
expect "month still closed" "$(sql billing "select count(*) from month_close where month = '2026-09'")" 1
expect "same pay" "$(sql billing "select string_agg(teacher_id::text || individual_pay || '/' || group_pay, ',' order by teacher_id) from pay_line")" "$PAY"
expect "school month locked" "$(sql school "select count(*) from month_lock where month = '2026-09'")" 1
expect "same marks" "$(sql school "select count(*) from participant join lesson on lesson.id = lesson_id where day < '2026-10-01' and mark = 'attended'")" "$MARKS"
expect "family erased again" "$(sql school "select count(*) from contact where family_id = '$FAMILY'")" 0
eventually "school knows what is invoiced" school 'select count(*) > 0 from enrolment where invoiced' t
sleep 15
expect "no message written twice" "$(find "$SONGTHRUSH_OUTBOX" -type f -name '*invoice*' | sed 's/.*_//' | sort | uniq -d | wc -l | tr -d ' ')" 0
echo "messages before: $MESSAGES, after: $(find "$SONGTHRUSH_OUTBOX" -type f | wc -l | tr -d ' ')"
echo PASSED
