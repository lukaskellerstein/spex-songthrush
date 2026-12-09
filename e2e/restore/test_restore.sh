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

# A summer course on sale, and one family with a paid place.
HALL=$(sql school 'select id from room where is_hall limit 1')
TEACHER=$(sql school 'select id from teacher order by name limit 1')
COURSE=$(api POST school/summer/courses "{\"name_cs\":\"Léto\",\"name_en\":\"Summer\",\"first_day\":\"2027-07-12\",\"room_id\":\"$HALL\",\"teacher_id\":\"$TEACHER\",\"price\":3000}" |
  sed 's/.*"id":"\([^"]*\)".*/\1/')
api POST "school/summer/courses/$COURSE/publish" '{}' >/dev/null
# Two children of the right age, from two families that are not the one erased below.
child() { # position -> "student email"
  sql school "select s.id || ' ' || min(c.email) from student s join contact c on c.family_id = s.family_id
    where s.birth_date between '2015-01-01' and '2019-12-31'
      and s.family_id <> (select family_id from contact order by email limit 1)
    group by s.id, s.family_id order by min(c.email) desc limit 1 offset $1"
}
FIRST=$(child 0)
SECOND=$(sql school "select s.id || ' ' || min(c.email) from student s join contact c on c.family_id = s.family_id
  where s.birth_date between '2015-01-01' and '2019-12-31'
    and s.family_id not in (select family_id from contact where email in ('${FIRST#* }', (select min(email) from contact)))
  group by s.id order by min(c.email) desc limit 1")
parent() { # cookie-jar method path [json]
  curl -sS -f -b "$1" -c "$1" -X "$2" -H 'X-Requested-With: test' \
    -H 'Content-Type: application/json' ${4:+-d "$4"} "$BASE/api/$3"
}
book() { # cookie-jar "student email" -> booking id
  parent "$1" POST identity/sign-in/link "{\"email\":\"${2#* }\"}" >/dev/null
  tries=0
  until TOKEN=$(grep -l "To: ${2#* }" "$SONGTHRUSH_OUTBOX"/email/*.eml 2>/dev/null | xargs cat 2>/dev/null |
    grep -o 'token=[A-Za-z0-9_-]*' | tail -n1 | cut -d= -f2) && [ -n "$TOKEN" ]; do
    tries=$((tries + 1)); [ "$tries" -lt 30 ] || fail "no sign-in link"; sleep 1
  done
  parent "$1" POST identity/sign-in/link/use "{\"token\":\"$TOKEN\"}" >/dev/null
  BOOKING=$(parent "$1" POST "school/summer/courses/$COURSE/bookings" "{\"student_id\":\"${2% *}\"}" |
    sed 's/.*"booking_id":"\([^"]*\)".*/\1/')
  PAGE=$(parent "$1" POST "billing/summer/bookings/$BOOKING/card-payments" |
    sed 's/.*"redirect_url":"\([^"]*\)".*/\1/')
  curl -sS -f -o /dev/null -b "$1" -X POST -H 'X-Requested-With: test' "$BASE$PAGE/pay"
  echo "$BOOKING"
}
A=e2e/.run-restore/parent-a
B=e2e/.run-restore/parent-b
BOOKING_A=$(book "$A" "$FIRST")
eventually "first summer place booked" school "select state from summer_booking where id = '$BOOKING_A'" booked

DISCOUNTS=$(sql billing "select string_agg(term_number || ':' || percent || ':' || covers_rent, ',' order by term_number) from family_discount")
[ "$DISCOUNTS" = "1:10:f,2:15:t" ] || fail "sample data has no family discount rules: $DISCOUNTS"
./songthrush backup
BEFORE=$(./songthrush backups | awk '/complete/ && !/before/ {print $1}' | tail -n1)
[ -n "$BEFORE" ] || fail "no backup listed"

# After the backup: a second family books, the first gives up and gets its money back.
BOOKING_B=$(book "$B" "$SECOND")
eventually "second summer place booked" school "select state from summer_booking where id = '$BOOKING_B'" booked
parent "$A" POST "school/summer/bookings/$BOOKING_A/give-up" >/dev/null
eventually "the money went back" billing 'select state from summer_refund' done
SUMMER="select string_agg(booking_id::text || ' ' || amount, ',' order by booking_id) from summer_payment where state = 'succeeded'"
PAID=$(sql billing "$SUMMER")

# Also after the backup: invoices go out, September is closed, one family is erased.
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
expect "family discount rules" "$(sql billing "select string_agg(term_number || ':' || percent || ':' || covers_rent, ',' order by term_number) from family_discount")" "$DISCOUNTS"
expect "month still closed" "$(sql billing "select count(*) from month_close where month = '2026-09'")" 1
expect "same pay" "$(sql billing "select string_agg(teacher_id::text || individual_pay || '/' || group_pay, ',' order by teacher_id) from pay_line")" "$PAY"
expect "school month locked" "$(sql school "select count(*) from month_lock where month = '2026-09'")" 1
expect "same marks" "$(sql school "select count(*) from participant join lesson on lesson.id = lesson_id where day < '2026-10-01' and mark = 'attended'")" "$MARKS"
expect "family erased again" "$(sql school "select count(*) from contact where family_id = '$FAMILY'")" 0
eventually "school knows what is invoiced" school 'select count(*) > 0 from enrolment where invoiced' t
expect "same summer payments" "$(sql billing "$SUMMER")" "$PAID"
eventually "the place booked after the backup is back" school "select state from summer_booking where id = '$BOOKING_B'" booked
eventually "the place given up stays given up" school "select state from summer_booking where id = '$BOOKING_A'" given_up
sleep 15
expect "one refund, still done" "$(sql billing "select count(*) || ' ' || min(state) || ' ' || max(attempts) from summer_refund")" "1 done 1"
expect "no summer email written twice" "$(find "$SONGTHRUSH_OUTBOX" -type f -name '*summer*' | sed 's/.*_//' | sort | uniq -d | wc -l | tr -d ' ')" 0
expect "one booking email to each parent address" "$(grep -l 'Zaplaceno kartou\|Paid by card' "$SONGTHRUSH_OUTBOX"/email/*.eml | xargs grep -h '^To: ' | sort | uniq -d | wc -l | tr -d ' ')" 0
expect "no message written twice" "$(find "$SONGTHRUSH_OUTBOX" -type f -name '*invoice*' | sed 's/.*_//' | sort | uniq -d | wc -l | tr -d ' ')" 0
echo "messages before: $MESSAGES, after: $(find "$SONGTHRUSH_OUTBOX" -type f | wc -l | tr -d ' ')"
echo PASSED
