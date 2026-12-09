# Data Model: Summer Course

Adds to [001](../001-songthrush-system/data-model.md). Ids are UUIDs, times UTC instants, money
whole CZK.

## school

| Entity | Fields | Rules |
|:--|:--|:--|
| summer_course | name_cs, name_en, description_cs, description_en, first_day, start, minutes (180), room, teacher?, min_age (7), max_age (12), min_children (6), max_children (12), price?, state, published_at?, decided_at?, cancelled_at?, cancel_reason? (too_few, school) | both names; max ≤ room capacity; min ≤ max |
| summer_session | course, day, teacher, room, start, minutes | five, on `first_day` … `first_day + 4`; made on publish, removed on cancel; no write in a locked month (database trigger) |
| summer_booking | course, student, family, state, hold_until?, amount?, payment_id?, paid_at?, closed_at? | one `held` or `booked` per course and student (partial unique index) |
| summer_signup | contact_name, email, phone, language, course, submitted_at, family?, confirmed_at? | unconfirmed ones deleted after 7 days |
| family (new field) | came_for_summer | drives the leaving date (S8) |

**Course states**: `draft → published → going_ahead`; `published | going_ahead → cancelled`.
"Held" is not stored: a `going_ahead` course whose last day has passed.

**Booking states**: `held → booked → given_up | cancelled`; `held → lapsed` (time out or failed
payment); a late payment turns `lapsed → booked` if there is room, otherwise `lapsed → refused`.

### Rules (pure functions, `domain/summer.py`)

- `decide_at` = Prague instant of (`first_day` − 7 days) at `start`.
- Publish: price and teacher present; now < `decide_at`; hall and teacher free on all five days.
  Weekend or closed days among them are returned as warnings that the office confirms.
- Places taken = `booked` + `held` with `hold_until` > now. A hold needs places taken < max.
- Booking open: course `published` or `going_ahead` and now < start of the first morning.
- Age: `min_age ≤ age_on(birth_date, first_day) ≤ max_age`.
- Give up: booking `booked` and now < `decide_at`.
- Decision: bookings paid at or before `decide_at` and not given up; `< min_children` → cancel.
- Office cancel: now < start of the first morning.
- Change after the first hold or booking: only name, description, price (new bookings) and teacher
  (clash checked).

## billing

| Entity | Fields | Rules |
|:--|:--|:--|
| summer_payment | booking_id, course_id, family_id, amount, provider_ref (unique), state (started, succeeded, failed, cancelled), created_at, paid_at?, confirmed_at?, snapshot | one `succeeded`, unrefunded payment per booking is kept; any other is refunded |
| summer_refund | payment_id (unique), reason (given_up, course_cancelled, no_place, office), requested_by, state (due, done, failed, by_hand), attempts, note, done_at? | amount = the payment's amount |
| fake_card (new fields) | paid_at, refund_fails, refunded_key | pretend provider only |

No invoice, invoice number, credit entry or `payment` row is ever created (FR-016). Each change of
a payment or refund writes an `audit_entry` (account, or `system`) and the journal (S7).

**Needs the office** = refunds `failed`, plus payments `succeeded` without `confirmed_at` and
without a refund for more than 15 minutes.

Removed ten years after `paid_at`; unsuccessful payments after 30 days.

## identity

`sign_in_link` gets `signup_id?`.

## messages

`preference.topic` gets `summer_booked`, `summer_cancelled` (no schema change).

## Erasure and export

School: booking rows stay without names (student anonymised as today); sign-ups of the family's
addresses are deleted. Billing: strip the snapshot (S8). Both services add summer bookings,
payments and refunds to the family's data download.
