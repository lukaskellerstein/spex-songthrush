# Summer course Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Parents book and pay by card for a five-morning summer course; too few children cancels it and returns the money.

**Architecture:** School owns the course and the bookings (places, ages, hall, cancelling). Billing owns the card money. Messages writes the emails. They talk only through events.

**Spec:** the owners' note, quoted in `docs/decisions.md` (task 4), and the choices below it.

## Global Constraints

- Five calendar days in a row, 9:00–12:00, in the hall; ages 7–12 on the first day; at most 12; at least 6.
- Pay by card at booking, no invoice. Emails on booking and on cancellation; they always go.
- Only **new tables**: there is no migration tool.
- Card provider stays behind `st_billing/cards.py`. Parent texts in Czech and English.

## Choices (the developer's, for the owners to check)

Anyone books from the public website. Director sets first day and price. A place is held 30 minutes while paying, never past the 7th day before the start. The check runs just after that day ends (5 minutes allowed for the last payment). Booking closes the day before the start. The unpaid-invoice block does not apply. Building opening hours do not apply.

## Events

| Event | From → to | Payload |
|---|---|---|
| `summer.checkout` | school → billing | booking_id, family_id, family_name, email, amount, expires (ISO datetime) |
| `summer.paid` | billing → school | booking_id |
| `summer.booked` | school → messages | booking_id, family_id, student_name, date, last, total |
| `summer.refund` | school → billing, messages | as `summer.booked`, plus reason: `cancelled` or `full` |

## Review Focus

1. Payment arrives after the course was cancelled or filled: money goes back, parent is told.
2. Parent declines or closes the card page and books again: same place, no double booking.
3. A concert or lesson is put into the hall during the course: refused.
4. The computer was off on the check day: never cancel a course that has already started.
5. A family known only from a summer booking is erased a year after the course.

---

### Task 1: School — course, bookings, cancelling

**Files:** create `backend/st_school/summer.py`, `backend/tests/test_summer.py`; modify `models.py`, `scheduling.py`, `concerts.py`, `joining.py`, `people.py`, `handlers.py`, `main.py`, `api_family.py`, `api_office.py`.

**Produces:** `summer.create(s, first_day, room_id, price)`, `summer.book(s, course_id, *, parent_name, email, phone, language, child_name, birth_date, family_id=None) -> SummerBooking`, `summer.paid(s, booking_id)`, `summer.decide(s)` (hourly job), `summer.free_places(s, course)`; `joining.child_of(...) -> (Family, Student)`; routes `GET /api/school/public/summer`, `POST /api/school/public/summer/{id}/bookings`, `POST /api/school/me/summer/{id}/bookings`, `GET|POST /api/school/summer` (POST director only).

- [ ] Failing tests, run, implement, run all, commit.

### Task 2: Billing and messages

**Files:** create `backend/st_billing/summer.py`; modify `cards.py` (`refund(reference, amount)`), `models.py` (`SummerPayment`), `api.py`, `handlers.py`; `st_messages/handlers.py`, `templates.py`; tests in `test_summer.py`.

**Produces:** `POST /api/billing/public/summer/{booking_id}/card -> {url}` (404 until billing has heard of it); fake session id `summer-<booking_id>`; `GET|POST /api/billing/public/fake-card/{session}`.

- [ ] Failing tests, run, implement, run all, commit.

### Task 3: Web and gateway

**Files:** create `web/src/pages/summer.tsx`; modify `main.tsx`, `i18n.ts`, `gateway/default.conf.template` (rate limit on public bookings).

- [ ] `npm test` and `npm run build` pass, commit.

### Task 4: Docs and end to end

**Files:** `README.md`, `docs/decisions.md`, `ops/e2e.py`.

- [ ] Run the whole system in Docker and `ops/e2e.py`, commit.
