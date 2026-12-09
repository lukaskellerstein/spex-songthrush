# Tasks: Summer Course in July

**Input**: Design documents from `specs/003-summer-course/`: [spec.md](./spec.md),
[plan.md](./plan.md), [research.md](./research.md) (S1–S10), [data-model.md](./data-model.md),
[contracts/http-api.md](./contracts/http-api.md), [contracts/events.md](./contracts/events.md),
[quickstart.md](./quickstart.md)

**Tests**: required (constitution, Principle II). In each story write the tests first and see them
fail.

## Conventions (apply to every task)

- Follow the code that is already there: routers with `common.api.Tx` and
  `common.auth.require`, refusals with `common.web.conflict(code)`, events with
  `common.events.publish(session, shared, name, data)`, time only from `common.clock`.
- Handlers and jobs must be safe to repeat. Events of different names arrive in any order.
- Never log names, emails or event data. Audit entries hold ids and amounts only.
- Integration tests need `docker compose -p songthrush-test -f compose.test.yaml up -d --wait`;
  deliver events with `common.testing.deliver`; replace `app.state.bus.request` to answer
  request-reply (`start_bus=False`).
- Every new screen text goes into both `web/src/i18n/cs.json` and `web/src/i18n/en.json`; every new
  refusal code gets a text in both.
- New API paths a parent or teacher can reach return `404` for another family's or teacher's object.

## Phase 1: Setup

- [X] T001 Run `./songthrush test` and note the result in this file under "Baseline" before changing code, so that later failures can be told apart from old ones

## Phase 2: Foundational (blocks all stories)

- [ ] T002 [P] Write failing boundary tests in `services/school/tests/unit/test_summer_rules.py` for every rule of data-model.md "Rules": `decide_at` (Prague, 7 days before `first_day` at `start`), five days `first_day`…`first_day+4`, age 6/7/12/13 on `first_day` including a birthday on that day, places taken with expired and live holds at 11/12, booking open one minute before and at the first morning, give up one minute before and at `decide_at`, 5 versus 6 children
- [ ] T003 Implement those rules as pure functions in `services/school/app/domain/summer.py`, reusing `age_on` from `services/school/app/domain/timetable.py` (depends on T002)
- [ ] T004 Add to `services/school/app/db/models.py`: `SummerCourse` (name_cs, name_en, description_cs, description_en, first_day, start, minutes default 180, room_id, teacher_id nullable, min_age 7, max_age 12, min_children 6, max_children 12, price nullable whole CZK, state in `draft, published, going_ahead, cancelled`, published_at?, decided_at?, cancelled_at?, cancel_reason? in `too_few, school`; check `min_age <= max_age` and `min_children <= max_children`), `SummerSession` (course_id, day, teacher_id, room_id, start, minutes), `SummerBooking` (course_id, student_id, family_id, state in `held, booked, given_up, cancelled, lapsed, refused`, hold_until?, amount?, payment_id?, paid_at?, closed_at?), `SummerSignup` (contact_name, email, phone, language, course_id, submitted_at, family_id?, confirmed_at?), and `Family.came_for_summer` default false
- [ ] T005 Create `services/school/migrations/versions/school_summer.py` with `ops/make-migration.sh school school_summer` (down_revision `school_concerts`); add by hand the partial unique index on `summer_booking(course_id, student_id) WHERE state IN ('held','booked')` and the trigger `summer_session_month_lock BEFORE INSERT OR UPDATE OR DELETE ON summer_session` calling the existing function `lesson_month_lock()` (depends on T004)
- [ ] T006 [P] Add to `services/billing/app/db/models.py`: `SummerPayment` (booking_id, course_id, family_id, amount, provider_ref unique, state in `started, succeeded, failed, cancelled`, created_at, paid_at?, confirmed_at?, snapshot JSONB), `SummerRefund` (payment_id unique, reason in `given_up, course_cancelled, no_place, office`, requested_by, state in `due, done, failed, by_hand`, attempts default 0, note default "", done_at?), and `FakeCard.paid_at?`, `FakeCard.refund_fails` default false, `FakeCard.refunded_key?`
- [ ] T007 Create `services/billing/migrations/versions/billing_summer.py` with `ops/make-migration.sh billing billing_summer` (down_revision `billing_pay`) (depends on T006)
- [ ] T008 Write tests in `services/billing/tests/integration/test_card_refund.py` and extend `CardProvider` and `FakeCardProvider` in `services/billing/app/adapters/card.py` with `paid_at(session, provider_ref)` and `refund(session, key, provider_ref, amount_czk) -> "succeeded" | "failed"`: the same key never pays out twice, `refund_fails` answers `failed`, a refund of an unpaid card answers `failed` (depends on T006)

**Checkpoint**: both services migrate and the existing tests still pass. Commit.

## Phase 3: User Story 1 - The office puts the summer course on sale (P1)

**Goal**: the office creates and publishes a course; the hall and the teacher are booked.

**Independent Test**: create and publish a July course; a visitor sees it on `/summer`.

- [ ] T009 [P] [US1] Write failing tests in `services/school/tests/integration/test_summer_course.py`: defaults filled in (the room with `is_hall`); publish refused with `price_missing`, `teacher_missing`, `too_late`; `room_busy` and `teacher_busy` against a lesson, a free make-up time, a confirmed concert and another summer course; `check_days` for a weekend or closed day unless `accept_warnings`; five sessions made although the building is closed and the teacher has no stated hours; `max_children` above room capacity refused; after the first hold only names, descriptions, price and teacher change; a lesson, make-up offer or concert on a session's time is refused; public list shows no people
- [ ] T010 [US1] Implement create, change and publish in `services/school/app/db/summer.py` under `timetable.lock(session)`, checking clashes with `timetable.rules.clash` against `timetable.bookings()` (not opening hours or availability, research S6)
- [ ] T011 [US1] Include `summer_session` rows in `bookings()` of `services/school/app/db/timetable.py`, and refuse confirming a concert that overlaps one (room or program teacher) in `services/school/app/db/concerts.py` and `services/school/app/api/concerts.py`
- [ ] T012 [US1] Add `GET/POST /summer/courses`, `PATCH /summer/courses/{id}`, `POST /summer/courses/{id}/publish` (office) in new `services/school/app/api/summer.py`, `GET /public/summer` in `services/school/app/api/public.py` (fields as in contracts/http-api.md), and register the router in `services/school/app/main.py`
- [ ] T013 [US1] Build `web/src/features/office/summer/Summer.tsx` (create, edit, publish with the warning confirmation) and add the `/office/summer` page in `web/src/app/pages.tsx` and the i18n files
- [ ] T014 [US1] Build the public `web/src/features/apply/Summer.tsx` showing dates, times, ages, price, free places, decision time and the cancelling rule in cs and en; add public route `/summer` in `web/src/app/pages.tsx` and a header link in `web/src/app/App.tsx`

**Checkpoint**: US1 works on its own. Commit. Do not publish a real course before Phase 5 is done.

## Phase 4: User Story 2 - A parent books a place and pays (P1)

**Goal**: signed-in and new parents book, pay by card, get an email, and can give up in time.

**Independent Test**: one successful and one failed payment; one give-up before the decision time
and one attempt after it.

### Tests

- [ ] T015 [P] [US2] Write failing tests in `services/school/tests/integration/test_summer_booking.py`: every refusal of `POST /summer/courses/{id}/bookings`; two concurrent holds for the 12th place give one success (pattern of `test_clash_race.py`); hold lapses after 15 minutes; `summer_paid` books once even when delivered twice; late payment with room books, without room or on a cancelled course publishes `summer_refund_due` and `summer_booking_refused`; second paid payment for a booked child is refunded; `summer_payment_failed` frees the place; give up before `decide_at` publishes `summer_refund_due`, at `decide_at` answers `too_late`
- [ ] T016 [P] [US2] Write failing tests in `services/billing/tests/integration/test_summer_payments.py`: start refused with `hold_lapsed`, `already_paid`, and for another family; success publishes `summer_paid` once, also when found by the job instead of the browser; fail and cancel publish `summer_payment_failed`; no `invoice`, `payment`, `credit_entry` or number is created; a refund runs once per payment even if the job runs twice and the event arrives twice; `summer_booked` sets `confirmed_at`
- [ ] T017 [P] [US2] Write failing tests in `services/identity/tests/integration/test_summer_signup.py`: link sent for known and unknown address alike; using it signs the parent in with one email; `confirm_signup` unanswered gives `503` and the link still works; a disabled account is refused; the link works once
- [ ] T018 [P] [US2] Write failing tests in `services/messages/tests/integration/test_summer_messages.py`: booked email in cs and en with child, dates, times, room, amount and cancelling rule; refused email; each written once; switched off by the parent's `summer_booked` / `summer_cancelled` choice

### School

- [ ] T019 [US2] Implement hold, confirm payment, lapse and give up in `services/school/app/db/summer.py`: under `timetable.lock`; lapse expired holds of the course first; reuse the child lookup `_child` of `services/school/app/db/applications.py` for a new child (with `photo_consent`, default no); publish `family_changed` when a child is added; publish `summer_booked`, `summer_refund_due`, `summer_booking_refused` with the data of contracts/events.md
- [ ] T020 [US2] Add `GET /my/summer`, `POST /summer/courses/{id}/bookings`, `POST /summer/bookings/{id}/give-up` (parent) in `services/school/app/api/summer.py`
- [ ] T021 [US2] Add `services/school/app/events/summer.py`: handlers for `billing.summer_paid`, `billing.summer_payment_failed`, `billing.summer_refunded` (booking `given_up` or `cancelled`; reason `course_cancelled` also marks the course cancelled, research S7), and replier `summer_hold` (refuses another family or a lapsed hold); register in `services/school/app/main.py`

### Billing

- [ ] T022 [US2] Implement `services/billing/app/domain/summer.py`: start a payment, refresh it from the provider (set `paid_at`, publish `summer_paid` or `summer_payment_failed`), request a refund (one row per payment), run due refunds with key = payment id and publish `summer_refunded`; write an audit entry for each change
- [ ] T023 [US2] Add `POST /summer/bookings/{booking_id}/card-payments` and `GET /summer/card-payments/{id}` in new `services/billing/app/api/summer.py`; make `/test-card/{ref}` in `services/billing/app/api/cards.py` serve invoice and summer payments, record `FakeCard.paid_at`, return to `/summer`, and add the button "pay, but a later refund fails"
- [ ] T024 [US2] Add `services/billing/app/events/summer.py` (handlers `school.summer_refund_due`, `school.summer_booked`) and `services/billing/app/jobs/summer.py` (every 60 s: refresh `started` payments, run `due` refunds; a provider error leaves `due`); register routers, handlers and job in `services/billing/app/main.py`

### Sign-in, messages, web

- [ ] T025 [US2] Add `POST /public/summer/sign-up` (always `202`) in `services/school/app/api/public.py` publishing `summer_signup_submitted`; replier `confirm_signup` in `services/school/app/events/summer.py` that finds the family by contact email or creates it with `came_for_summer`, clears `left_on`, publishes `family_changed`, and returns the same on repeat
- [ ] T026 [US2] Add `signup_id` to `SignInLink` in `services/identity/app/db/models.py` with migration `services/identity/migrations/versions/identity_summer.py`; handle `school.summer_signup_submitted` in new `services/identity/app/events/summer.py` using `send_link` of `services/identity/app/db/links.py`; in `use_link` of `services/identity/app/api/auth.py` ask `school.confirm_signup`, create the parent account if missing, start the session, return the account with `summer_course_id`
- [ ] T027 [US2] Add a rate limit for `/api/school/public/summer/sign-up` in `gateway/nginx.conf`, like `/api/school/public/applications`
- [ ] T028 [P] [US2] Add topics `summer_booked` and `summer_cancelled` to `services/messages/app/domain/preferences.py`, templates in `services/messages/app/domain/templates.py` (cs and en, booked and refused), handlers in new `services/messages/app/events/summer.py` using `families.email_once` or `families.email` with keys by booking id, and register them in `services/messages/app/main.py`
- [ ] T029 [US2] Extend `web/src/features/apply/Summer.tsx` (email form for visitors) and add `web/src/features/parent/summer/MySummer.tsx` (choose or add a child, pay, wait for confirmation by polling, list bookings, give up with a confirmation stating the amount, or why not); send a summer link from `web/src/features/auth/SignIn.tsx` to `/summer`; add `topics.summer_booked`, `topics.summer_cancelled` and all texts to the i18n files; works on a phone

**Checkpoint**: US1 and US2 pass. Commit.

## Phase 5: User Story 3 - Too few children: cancel and give the money back (P1)

**Goal**: at the decision time the course goes ahead or is cancelled and refunded by itself.

**Independent Test**: let the decision time pass once with 5 bookings and once with 6.

- [ ] T030 [P] [US3] Write failing tests in `services/school/tests/integration/test_summer_decision.py`: 5 cancels, 6 goes ahead; a payment at `decide_at` counts and one a second later does not, also when its event has not arrived; a given-up place does not count; billing unanswered decides nothing; a job run days late decides the same; running twice changes nothing; cancel frees hall and teacher and publishes one `summer_course_cancelled` naming both children of a family; office cancel with `changed` and `already_started`; below 6 after going ahead is not cancelled
- [ ] T031 [P] [US3] Write failing tests in `services/billing/tests/integration/test_summer_refunds.py`: `summer_paid_before` refreshes unfinished payments and leaves out refunded ones; failed refund appears in `/summer/attention`; retry; by hand with a note; "paid, no booking" appears after 15 minutes and can be refunded
- [ ] T032 [US3] Implement the decision and cancelling in `services/school/app/db/summer.py` (apply the payments billing reports before counting; remove sessions; bookings `cancelled`; `summer_refund_due` per booking; one `summer_course_cancelled`) and run it every 60 s from new `services/school/app/jobs/summer.py`, registered in `services/school/app/main.py`
- [ ] T033 [US3] Add `POST /summer/courses/{id}/cancel` with `{confirm_bookings}` in `services/school/app/api/summer.py`
- [ ] T034 [US3] Add replier `summer_paid_before` in `services/billing/app/events/summer.py` and `GET /summer/attention`, `POST /summer/refunds/{id}/retry`, `POST /summer/refunds/{id}/by-hand`, `POST /summer/payments/{id}/refund` (office) in `services/billing/app/api/summer.py`
- [ ] T035 [P] [US3] Add the cancellation template and handler for `summer_course_cancelled` (one email per family, children and amounts, key course + family) in `services/messages/app/domain/templates.py` and `services/messages/app/events/summer.py`, with a test in `services/messages/tests/integration/test_summer_messages.py`
- [ ] T036 [US3] In `web/src/features/office/summer/Summer.tsx` add cancel (confirmation states families and total), "decision pending", and the "needs action" list; show its count on `web/src/features/office/home/Home.tsx`; i18n

**Checkpoint**: all three P1 stories pass. Commit.

## Phase 6: User Story 4 - The office and the teacher follow the course (P2)

**Goal**: the office sees who is coming and the money; the teacher sees who is coming.

**Independent Test**: with a few bookings, open the course as office, teacher and another parent.

- [ ] T037 [P] [US4] Write failing access tests in `services/school/tests/integration/test_summer_access.py` and `services/billing/tests/integration/test_summer_payments.py`: office sees child, age, contacts, state, count against 6 and 12; only the course's teacher sees names, parents' phone and email, no money; another teacher and parents are refused; money view is office only
- [ ] T038 [US4] Add `GET /summer/courses/{id}` and `GET /my/summer-teaching` in `services/school/app/api/summer.py`, and `GET /summer/courses/{course_id}/money` in `services/billing/app/api/summer.py`
- [ ] T039 [US4] Show bookings with money in `web/src/features/office/summer/Summer.tsx`; add `web/src/features/teacher/summer/SummerTeaching.tsx` and its page in `web/src/app/pages.tsx`; i18n

**Checkpoint**: all four stories pass. Commit.

## Phase 7: Cross-cutting

- [ ] T040 [P] Count summer sessions as group lessons (180 minutes, no marks needed) in `services/school/app/events/freeze.py`; test in `services/school/tests/integration/test_summer_course.py` that July gives the teacher 900 group minutes, a cancelled course gives none, and the teacher of a locked month cannot be changed
- [ ] T041 In `services/school/app/jobs/summer.py` delete unconfirmed sign-ups after 7 days and set `left_on` for `came_for_summer` families with no enrolment and no application (last day of their latest summer course, or sign-up day; cleared by a new booking) (research S8)
- [ ] T042 Add summer bookings to the download in `services/school/app/api/privacy.py` and delete the family's sign-ups in `services/school/app/jobs/erasure.py`; tests in `services/school/tests/integration/test_summer_access.py`, including erasure one year after a summer-only course
- [ ] T043 In `services/billing/app/events/privacy.py`: add payments and refunds to the export; count refunds `due` or `failed` as money owed in `family_balance`; on `family_erased` remove birth date, email and phone from snapshots and journal; delete unsuccessful payments after 30 days and others after ten years; test in `services/billing/tests/integration/test_summer_refunds.py`
- [ ] T044 Journal every successful payment and refund change in `services/billing/app/domain/journal.py`; in `apply` put missing rows back (the journal's refund state wins) and publish `summer_paid` or `summer_refunded` again; in `services/school/app/db/summer.py` re-create a missing family, child and booking from the snapshot (never for an erased family, never refund by itself when the course is unknown); tests in `services/billing/tests/integration/test_journal.py` and `services/school/tests/integration/test_summer_booking.py`
- [ ] T045 Extend `e2e/restore/test_restore.sh`: a booking and a refund made after the backup survive, nothing is refunded twice, no summer email is written twice
- [ ] T046 [P] Add 5 and 6 July 2027 as holidays to `_holidays()` in `services/school/app/cli/sample_data.py` and update `services/school/tests/integration/test_sample_data.py`
- [ ] T047 [P] Write the journey `e2e/tests/summer.spec.ts` following quickstart.md steps 1–9 (new family by one link, failed payment, cancel at the decision time, going ahead, failed refund), in cs and en and at phone width
- [ ] T048 [P] Describe the summer course in `README.md` (what the office does, the "needs action" list, that card payments are pretend and a real provider must refund to the same card)
- [ ] T049 Run `./songthrush test`, `sh e2e/restore/test_restore.sh`, `sh e2e/restore/test_sample_data.sh` and the quickstart walk-through; record the results in this file; commit (do not push)

## Dependencies and order

```text
T001 → Phase 2 → US1 → US2 → US3 → US4 → Phase 7
```

- US2 needs a published course (US1). US3 needs bookings and the refund machinery (US2).
- US4 needs only US2 and could be built before US3.
- Within a story: tests, then data and rules, then endpoints and events, then screens.
- T040 needs only US1. T041–T045 need US3.
- Tasks that touch the same file are not marked [P]: `app/db/summer.py`, `app/api/summer.py`,
  `app/main.py` and the i18n files are edited one task at a time.

## Parallel examples

- Phase 2: T002 with T006.
- US2: T015, T016, T017, T018 together; then T028 beside the school and billing work.
- US3: T030 with T031; T035 beside T032–T034.
- US4: T037 alone first.
- Phase 7: T040, T046, T047, T048 together.

Parallel work in one checkout shares the test databases server; each test run makes its own
database.

## Implementation strategy

1. **First thing to show the office**: Phases 1–3 (create, publish, public page).
2. **Smallest releasable feature**: all three P1 stories (Phases 1–5) plus T043 and T044. Taking
   money without cancelling, refunds and restore safety must not go to real families.
3. Then US4 and the rest of Phase 7.
4. Commit at each checkpoint; do not push.

## Baseline

2026-12-07, before any code change, `./songthrush test` passed: ruff and mypy clean; pytest
18 (common), 12 (identity), 141 (school), 67 (billing), 23 (messages); web 2; browser journeys 15.
