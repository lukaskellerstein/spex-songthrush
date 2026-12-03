---
description: "Task list for the Songthrush school system"
---

# Tasks: Songthrush School System

**Input**: `specs/001-songthrush-system/`: [plan.md](./plan.md), [spec.md](./spec.md),
[research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/),
[quickstart.md](./quickstart.md), [owner-decisions.md](./owner-decisions.md)

**Tests**: included, because the constitution (Principle II) requires automated tests for the
school rules, including their boundaries.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel with its neighbours marked [P] (different files, no dependency)
- **[US#]**: the user story in spec.md

## Rules for every task

- Read the cited FR (spec.md), R (research.md) and contract before starting a task.
- Rules go in `services/<name>/app/domain/` as pure functions: no database, network or system clock.
- Time comes only from `libs/common` clock. Money is `Decimal` or whole-CZK integers, never float.
- No service reads another's database. Every endpoint checks role and ownership as in
  `contracts/http-api.md`; another family's data answers 404.
- Every change to money, attendance or pay writes an `audit_entry`.
- Text for parents exists in `cs` and `en`; staff screens in `cs`.
- Only made-up data. Never log names, emails, phones, links or tokens.
- Each endpoint task includes its request and response models; after it, regenerate web types.
- Commit when a phase or a coherent part of it passes. Do not push. Do not deploy and do not start a
  cluster.

---

## Phase 1: Setup

- [X] T001 Create the directory layout of plan.md "Source Code" with `README.md` stub; add `outbox/`, `backups/`, `web/node_modules/` and `*.tsbuildinfo` to `.gitignore`
- [X] T002 Create the uv workspace in `pyproject.toml` (Python 3.13) with members `libs/common` and `services/{identity,school,billing,messages}`, dependencies as in research.md R1, and commit `uv.lock`
- [X] T003 Configure ruff, mypy and pytest (markers `unit`, `integration`) in `pyproject.toml`
- [X] T004 [P] Scaffold the web app in `web/` (`package.json`, `tsconfig.json`, `vite.config.ts`): React 19.3, React Router 8.5, TanStack Query 5, i18next, Vite 8.4, Vitest 5, TypeScript pinned to 5.9, openapi-typescript 7.13; commit the lockfile
- [X] T005 [P] Create `compose.test.yaml` with PostgreSQL 18 and NATS 2 with JetStream for integration tests
- [X] T006 [P] Create the Playwright project in `e2e/package.json` and `e2e/playwright.config.ts` (base URL `http://localhost:8080`, desktop and phone-width projects)

---

## Phase 2: Foundational (blocks every story)

### Shared library

- [X] T007 [P] Implement the clock in `libs/common/common/clock.py` with `Europe/Prague` helpers and a movable test clock read from a file, active only when `SONGTHRUSH_TEST_CLOCK=1` (R7), with DST unit tests in `libs/common/tests/test_clock.py`
- [X] T008 [P] Implement settings, database engine and transaction helpers in `libs/common/common/db.py` and `libs/common/common/config.py`
- [X] T009 [P] Implement signed internal identity tokens (Ed25519, 60 s, account, role, family_id, teacher_id) and role dependencies in `libs/common/common/auth.py`, with expiry and tampering tests in `libs/common/tests/test_auth.py` (R3)
- [X] T010 [P] Implement error responses `{ "code", "details" }` with 400, 401, 403, 404, 409, 423, 503, the `X-Requested-With` check on writes and log redaction in `libs/common/common/web.py`
- [X] T011 Implement shared tables `outbox_event`, `processed_event`, `audit_entry` (who, when, what, before, after; FR-046; ids, amounts and marks only, never names, contacts or notes) in `libs/common/common/models.py`
- [X] T012 Implement the outbox relay, durable JetStream consumers, envelope `id`, `name`, `occurred_at`, `data`, per-object `version` (older ignored), and request-reply in `libs/common/common/events.py` per contracts/events.md; streams are file-stored with max age 30 days, a separate 1-hour stream for sign-in links; delete sent outbox rows after 7 days; report a consumer more than a day behind (R18)
- [X] T013 Implement the app factory in `libs/common/common/app.py`: `/health`, `/internal/pause`, `/internal/resume`, `/internal/pending`, writes answer 503 while paused, and a catch-up job scheduler
- [X] T014 Integration tests in `libs/common/tests/test_events.py`: an event published while the consumer is down arrives later; a redelivered event has one effect; a rolled-back transaction publishes nothing

### Containers, services, gateway

- [X] T015 [P] Create the identity skeleton: `services/identity/Dockerfile`, `app/main.py`, `migrations/env.py`
- [X] T016 [P] Create the school skeleton: `services/school/Dockerfile`, `app/main.py`, `migrations/env.py` (enable `btree_gist`)
- [X] T017 [P] Create the billing skeleton: `services/billing/Dockerfile`, `app/main.py`, `migrations/env.py`
- [X] T018 [P] Create the messages skeleton: `services/messages/Dockerfile`, `app/main.py`, `migrations/env.py`
- [X] T019 Create `ops/postgres/init.sh`: four databases, one user each that cannot connect to the others, and a read-only backup user (R11, R12)
- [X] T020 Create `gateway/nginx.conf` and `gateway/Dockerfile` (builds and serves `web/`): route `/api/<service>/`, `auth_request` to identity, strip client-sent identity headers, block `/internal/` from outside, rate limit public and sign-in paths
- [X] T021 Create `compose.yaml`: postgres, nats, four services, gateway on port 8080, a one-shot that generates the signing key into a volume, migrations on start, health checks, the journal folder in `backups/` mounted into school and billing; `docker compose up -d` must need no manual setup (FR-047)
- [X] T022 Create the `songthrush` operator script with subcommand dispatch and `test` (ruff, mypy, pytest, Vitest, Playwright) per contracts/commands.md

### Sign-in message path and web shell

- [X] T023 Implement `EmailSender.send(key, to, subject, text, html)` and the file sender (`outbox/email/<date>_<key>.eml`, temporary file then rename, not written if any file with that key exists, whatever its date) in `services/messages/app/adapters/email.py` per contracts/adapters.md (FR-041), with tests in `services/messages/tests/unit/test_email.py`
- [X] T024 Create the `message` table (key unique, channel, family?, topic, language, recipient, subject, body, state pending/written/skipped/failed, error) in `services/messages/migrations/versions/messages_core.py` and the send pipeline with cs/en templates in `services/messages/app/domain/send.py`
- [X] T025 [P] Create the web shell: routing, role-based layouts, API client with error code translation and `X-Requested-With` in `web/src/app/` and `web/src/api/`
- [X] T026 [P] Create i18n setup with `web/src/i18n/cs.json` and `web/src/i18n/en.json`, and a Vitest test in `web/tests/i18n.test.ts` that both have the same keys (FR-045)
- [X] T027 [P] Create `web/scripts/gen-api.sh` generating types from each service's OpenAPI into `web/src/api/types/`

**Checkpoint**: `docker compose up -d` is healthy; a test event crosses two services. Commit.

---

## Phase 3: User Story 1 - Set up the school and sign in (Priority: P1) 🎯 MVP

**Goal**: Director, office, teachers and parents sign in; school data, prices and pay rates can be entered.

**Independent Test**: From an empty system create the director, an office and a teacher account and the school data; each role sees only its own (spec US1 scenarios 1 to 4).

### Tests for User Story 1 (write first, see them fail)

- [X] T028 [P] [US1] Integration tests in `services/identity/tests/integration/test_sign_in.py`: link works once, expires after 15 minutes, unknown email also answers 202, repeated wrong passwords are delayed, disabled account loses its session at once
- [X] T029 [P] [US1] Integration tests in `services/identity/tests/integration/test_accounts.py`: director creates only office accounts, office only teacher accounts, creator can reset and disable; same email may exist once as parent and once as staff
- [X] T030 [P] [US1] Unit tests in `services/school/tests/unit/test_calendar.py`: lesson dates for a weekday in a term skip holidays and breaks, both term ends included
- [X] T031 [P] [US1] Playwright journey in `e2e/tests/us1-setup.spec.ts`

### Implementation for User Story 1

- [X] T032 [US1] Create `account` (kind parent/staff, email, role parent/teacher/office/director, name, language, password_hash?, family_id?, teacher_id?, disabled; unique (kind, lower email); parents have no password; FR-001), `session`, `sign_in_link` (token_hash, 15 minutes, single use), `failed_attempt` in `services/identity/migrations/versions/identity_core.py` and `app/db/models.py`
- [X] T033 [US1] Implement password sign-in (argon2id, at least 10 characters, growing delay), sessions (HttpOnly, SameSite=Lax; parents 30 days, staff 12 hours), link request and use (POST only uses it), `/me`, `/internal/authorize` in `services/identity/app/api/auth.py` (FR-002, FR-003, R3)
- [X] T034 [US1] Implement `/accounts` create, list, reset password, disable in `services/identity/app/api/accounts.py` (FR-004)
- [X] T035 [US1] Implement `create-director <email>` (creates or resets; refuses an email of another role; prompts for password) in `services/identity/app/cli/director.py` and wire it into `songthrush`
- [X] T036 [US1] Consume `family_changed` and `teacher_changed` to maintain parent accounts and teacher links, and publish `signin_link_requested`, deleting the link from the outbox row after publishing, in `services/identity/app/events/`
- [X] T037 [US1] Handle `signin_link_requested` with the cs/en sign-in email, not keeping the link in `message.body`, in `services/messages/app/events/signin.py`
- [X] T038 [US1] Create `contact_copy` in `services/messages/migrations/versions/messages_contacts.py` and consume `family_changed` in `services/messages/app/events/families.py`
- [X] T039 [US1] Create school tables `building`, `opening_hours`, `room` (capacity, has_piano, has_grand, is_drum_room, is_hall), `school_year`, `term` (two per year, no overlap, confirm_by?), `closed_day` (holiday/break; `name_cs` and `name_en` required), `course` (individual/group; `name_cs` and `name_en` required; individual minutes 30, 45, 60), `teacher`, `availability` (per building and weekday), `family`, `contact` (1 or 2 emails; an email belongs to one family), `student` (birth_date, photo_consent default no, plays) in `services/school/migrations/versions/school_setup.py` and `app/db/models.py`
- [X] T040 [US1] Implement lesson-date calculation in `services/school/app/domain/calendar.py` (FR-017)
- [X] T041 [US1] Implement office endpoints for buildings, opening hours, rooms, years, terms, closed days, courses (FR-008 list), teachers and availability (FR-007, FR-010) in `services/school/app/api/setup.py`, publishing `teacher_changed`, `course_changed` and `term_changed`
- [X] T042 [US1] Implement families, contacts and students endpoints (parent reads and edits own contacts) publishing `family_changed` in `services/school/app/api/families.py` (FR-005, FR-006)
- [X] T043 [US1] Create `price` (per school year and course), `pay_rate` (teacher, individual/group, per_hour, valid_from), `school_details`, `teacher_copy`, `term_copy`, course copy tables in `services/billing/migrations/versions/billing_setup.py`; consume `course_changed`, `term_changed` and `teacher_changed` in `services/billing/app/events/catalog.py`; endpoints in `services/billing/app/api/prices.py`: director writes, office reads (FR-009)
- [X] T044 [P] [US1] Build sign-in screens (link and password) and account management in `web/src/features/auth/`
- [X] T045 [P] [US1] Build school set-up screens (buildings, rooms, year and breaks, courses, teachers, availability, families) in `web/src/features/office/setup/`
- [X] T046 [P] [US1] Build price, pay rate and school details screens in `web/src/features/director/prices/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 4: User Story 3 - Plan the timetable (Priority: P1)

**Goal**: Weekly lessons are planned without rule breaches and every dated lesson of the term exists. Done before US2 because accepting a place creates timetable lessons.

**Independent Test**: Each rule breach is refused with its reason; valid entries produce the term's dated lessons.

### Tests for User Story 3 (write first, see them fail)

- [X] T047 [P] [US3] Boundary tests for every FR-018 rule in `services/school/tests/unit/test_timetable_rules.py`: touching times allowed, 1 minute overlap refused; 29 and 30 minute building change; drum and piano rooms; room capacity below size limit; availability and opening hour edges; group full; age on the first day of term
- [X] T048 [P] [US3] Concurrency test in `services/school/tests/integration/test_clash_race.py`: two simultaneous bookings of one room or teacher, exactly one succeeds
- [X] T049 [P] [US3] Integration tests in `services/school/tests/integration/test_cancel_days.py`: all of a teacher's lessons on chosen days cancelled in one step, one `lessons_cancelled` event with `same_day` set correctly; chosen lessons cancelled by the school are `cancelled_school` (parents' messages are checked in US7)
- [X] T050 [P] [US3] Playwright journey in `e2e/tests/us3-timetable.spec.ts`

### Implementation for User Story 3

- [X] T051 [US3] Create `group` (size_limit, min_age, max_age), `enrolment` (states offered, active, ended, awaiting_confirmation, lapsed), `lesson` (kind regular/trial/makeup; state planned, cancelled_teacher, cancelled_school, moved; date, start, minutes, starts_at), `participant` (mark attended/excused/not_excused/cancelled_teacher/cancelled_school, note) with exclusion constraints on teacher, room and student for lessons not cancelled, in `services/school/migrations/versions/school_timetable.py`
- [X] T052 [US3] Implement the FR-018 rules in `services/school/app/domain/timetable.py`, returning the rule and the clashing item
- [X] T053 [US3] Implement the timetable writer in `services/school/app/db/timetable.py`: one transaction-wide advisory lock, check, write enrolment or group and its dated lessons (R6); publish `enrolment_changed` with every field listed in contracts/events.md (`N` = lessons in term, `k` = lessons from start)
- [X] T054 [US3] Implement groups and enrolments create and change endpoints (future lessons only) in `services/school/app/api/timetable.py`
- [X] T055 [US3] Implement `GET /lessons?from&to` filtered by role (teacher sees own students only) in `services/school/app/api/lessons.py`
- [X] T056 [US3] Implement preview then confirm for cancelling a teacher's days, cancelling chosen lessons by the school (`POST /lessons/cancel`, state `cancelled_school`, publishes `lessons_cancelled`), and moving a cancelled group lesson, in `services/school/app/api/cancellations.py` (FR-019)
- [X] T057 [US3] Implement closed-day and opening-hour change previews listing affected lessons, and applying them to future lessons only, in `services/school/app/domain/calendar_changes.py`; for an enrolment already invoiced, removed lessons become `cancelled_school`, otherwise they are removed (R8)
- [X] T058 [P] [US3] Build the office timetable (week by room and by teacher, booking form with refusal reasons, cancel days, cancel chosen lessons by the school, move) in `web/src/features/office/timetable/`
- [X] T059 [P] [US3] Build lesson lists for teachers in `web/src/features/teacher/lessons/` and parents in `web/src/features/parent/lessons/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 5: User Story 2 - Apply, try, and get a place (Priority: P1)

**Goal**: A parent applies on the website; the office runs trial, offer and waiting list.

**Independent Test**: An application goes through to timetable lessons; a full group puts the next one on the waiting list.

### Tests for User Story 2 (write first, see them fail)

- [X] T060 [P] [US2] Unit tests for application states `unconfirmed → new → (trial_booked →) (waiting ↔ offered) → accepted`, `offered → declined`, open → `withdrawn`, and waiting list order by submission time in `services/school/tests/unit/test_applications.py`
- [X] T061 [P] [US2] Integration tests in `services/school/tests/integration/test_joining.py`: unconfirmed deleted after 7 days; known email joins its family only after the link; offer holds the slot; decline frees it; mid-term start gets only remaining lessons; group trial needs and holds a free place
- [X] T062 [P] [US2] Playwright journey in `e2e/tests/us2-joining.spec.ts`

### Implementation for User Story 2

- [X] T063 [US2] Create `application` (student data, contacts, course, preferred times, experience, submitted_at, state, closed_at?) in `services/school/migrations/versions/school_joining.py`
- [X] T064 [US2] Implement the state machine and waiting list order in `services/school/app/domain/applications.py` (FR-013)
- [X] T065 [US2] Implement `/public/courses` and `/public/applications` in `services/school/app/api/public.py` (FR-011, R4), publishing `application_submitted`
- [X] T066 [US2] Handle `application_submitted` (send link) and publish `application_email_confirmed` on use, in `services/identity/app/events/applications.py`; school consumes it and creates or joins the family in `services/school/app/events/applications.py`
- [X] T067 [US2] Implement office trial, offer, withdraw and `/waiting-lists`, and parent `/my/applications`, accept and decline, in `services/school/app/api/applications.py` (FR-012, FR-015); publish `place_offered`
- [X] T068 [US2] Show who is first on the waiting list whenever an enrolment ends or an offer is declined, in `services/school/app/api/applications.py`
- [X] T069 [US2] Add the cs/en place-offered email in `services/messages/app/events/offers.py`
- [X] T070 [P] [US2] Build the public application form (phone first, cs/en) in `web/src/features/apply/`
- [X] T071 [P] [US2] Build office applications and waiting list screens in `web/src/features/office/applications/`
- [X] T072 [P] [US2] Build parent application status and accept/decline in `web/src/features/parent/applications/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 6: User Story 4 - Mark attendance and read notes (Priority: P2)

**Goal**: Teachers mark lessons and write notes; parents excuse and read.

**Independent Test**: Excuses exactly 24 h and 23 h 59 min before give excused and not excused; marks and notes are visible to the right people.

### Tests for User Story 4 (write first, see them fail)

- [X] T073 [P] [US4] Boundary tests in `services/school/tests/unit/test_excuse.py`: exactly 24 h, one minute less, and across both daylight saving changes; recorded excuse fixes excused/not excused, attended and cancelled_teacher still allowed (R16)
- [X] T074 [P] [US4] Integration tests in `services/school/tests/integration/test_marks.py`: per-student marks in a group, cancelled group lessons never moved are listed, teacher only own lessons, no mark before the lesson starts, audit entry on change
- [X] T075 [P] [US4] Playwright journey in `e2e/tests/us4-attendance.spec.ts` at phone width

### Implementation for User Story 4

- [X] T076 [US4] Create `excuse` (participant, received_at, in_time = starts_at − received_at ≥ 24 h) in `services/school/migrations/versions/school_attendance.py`
- [X] T077 [US4] Implement excuse and marking rules in `services/school/app/domain/attendance.py` (FR-020, FR-021)
- [X] T078 [US4] Implement `PUT /lessons/{id}/marks` and `POST /participants/{id}/excuse` in `services/school/app/api/attendance.py`; a teacher cancelling a lesson publishes `lessons_cancelled`
- [X] T079 [P] [US4] Build teacher marking and notes (under 30 seconds per lesson) in `web/src/features/teacher/marking/`
- [X] T080 [P] [US4] Build parent excuse and notes views in `web/src/features/parent/attendance/`
- [X] T081 [P] [US4] Build the office list of unmarked past lessons in `web/src/features/office/unmarked/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 7: User Story 5 - Book make-up lessons (Priority: P2)

**Goal**: Teachers offer times; parents book them for lessons that give the right.

**Independent Test**: Each kind of missed lesson gives or refuses the right as in FR-022.

### Tests for User Story 5 (write first, see them fail)

- [X] T082 [P] [US5] Tests of every rule under "Make-up rights are derived" in data-model.md in `services/school/tests/unit/test_makeup.py`, including: one excused make-up per course per term; teacher cancels the make-up, right returns; parent cancels at exactly 24 h (returned) and later (forfeited); a make-up lesson creates no right; end-of-term expiry only for teacher or school cancellations never made up
- [X] T083 [P] [US5] Integration tests in `services/school/tests/integration/test_makeup_booking.py`: two parents book one offer, one succeeds; blocked family refused also for a teacher-cancelled lesson, which still gets money back at term end; offer by teacher must pass FR-018; expiry job published once

### Implementation for User Story 5

- [X] T084 [US5] Create `makeup_offer` (state free, booked, withdrawn), `makeup_booking` (booked, held, returned, forfeited; one live booking per offer and per original) and `family_block` in `services/school/migrations/versions/school_makeup.py`
- [X] T085 [US5] Implement rights derivation in `services/school/app/domain/makeup.py` (FR-022, FR-024)
- [X] T086 [US5] Implement offers (teacher own, office) in `services/school/app/api/makeup_offers.py` (FR-023)
- [X] T087 [US5] Implement `/my/makeup-rights`, booking (same teacher and length, same term, ≥ 24 h ahead, not blocked) and cancel in `services/school/app/api/makeup_bookings.py`, publishing `makeup_booked`
- [X] T088 [US5] Implement the end-of-term job in `services/school/app/jobs/makeup_expiry.py`: after the last day and once the lessons are marked, publish `makeup_expired` once per enrolment with lesson ids
- [X] T089 [US5] Consume `family_block_changed` in `services/school/app/events/blocks.py`
- [X] T090 [P] [US5] Build teacher offer screens in `web/src/features/teacher/makeup/`
- [X] T091 [P] [US5] Build parent make-up booking with refusal reasons in `web/src/features/parent/makeup/`
- [X] T092 [P] [US5] Playwright journey in `e2e/tests/us5-makeup.spec.ts`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 8: User Story 7 - Receive messages (Priority: P2)

**Goal**: Parents get the right emails and SMS, choose them, and the office writes to groups. Done before US6 so invoices have a message path.

**Independent Test**: Each event produces the right files in the right language respecting preferences.

### Tests for User Story 7 (write first, see them fail)

- [X] T093 [P] [US7] Tests in `services/messages/tests/unit/test_preferences.py`: topics offer, cancellation_email, cancellation_sms, makeup_booked, announcement default on; invoice, reminder and sign-in cannot be off
- [X] T094 [P] [US7] Integration tests in `services/messages/tests/integration/test_notifications.py`: SMS only for same-day cancellation (Prague date); redelivery writes one file; failure stored and retried; service stopped then started loses nothing
- [X] T095 [P] [US7] Integration tests in `services/messages/tests/integration/test_announcements.py`: audiences teacher, course, school give exactly one email per family

### Implementation for User Story 7

- [X] T096 [US7] Create `preference`, `announcement` in `services/messages/migrations/versions/messages_prefs.py`
- [X] T097 [US7] Implement `SmsSender.send(key, to, text)` writing `outbox/sms/<date>_<key>.txt` in `services/messages/app/adapters/sms.py`
- [X] T098 [US7] Implement cancellation (email and same-day SMS) and make-up booked messages with cs/en templates in `services/messages/app/events/lessons.py` (FR-038)
- [X] T099 [US7] Implement `/my/preferences` in `services/messages/app/api/preferences.py` (FR-039)
- [X] T100 [US7] Implement audience resolution as request `songthrush.school.audience` in `services/school/app/events/audience.py`, and announcement preview and send (subject and body required in cs and en) in `services/messages/app/api/announcements.py` (FR-040)
- [X] T101 [US7] Implement `/messages?state`, retry, in `services/messages/app/api/messages.py`
- [X] T102 [P] [US7] Build parent message choices in `web/src/features/parent/preferences/`
- [X] T103 [P] [US7] Build office announcements and failed messages in `web/src/features/office/messages/`
- [X] T104 [P] [US7] Playwright journey in `e2e/tests/us7-messages.spec.ts` checking files in `outbox/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 9: User Story 8 - Continue to the next term (Priority: P2)

**Goal**: Students confirm and keep their time; others are released; students can leave.

**Independent Test**: One confirmed student keeps teacher and time; a lapsed place is free and the first waiting application shows.

### Tests for User Story 8 (write first, see them fail)

- [X] T105 [P] [US8] Integration tests in `services/school/tests/integration/test_continuation.py`: offered for term 1 → 2 and June → next September; held until the date; lapses after it; age range rechecked; confirmed enrolment creates lessons
- [X] T106 [P] [US8] Integration tests in `services/school/tests/integration/test_leave.py`: future lessons removed, place released, `enrolment_changed` carries state and whether any lesson of the term had taken place (FR-016)

### Implementation for User Story 8

- [X] T107 [US8] Implement opening confirmation with a date (copies enrolments as `awaiting_confirmation`, holding their time; confirm-by must be before the invoicing day, 14 days before term start; publishes `term_changed`) in `services/school/app/domain/continuation.py` (FR-014)
- [X] T108 [US8] Implement `/terms/{id}/confirmation`, confirm and leave endpoints in `services/school/app/api/continuation.py`
- [X] T109 [US8] Implement the lapse job in `services/school/app/jobs/lapse.py`
- [X] T110 [P] [US8] Build parent confirmation in `web/src/features/parent/confirmation/`
- [X] T111 [P] [US8] Build office confirmation overview and leave action (with confirmation dialog) in `web/src/features/office/continuation/`
- [X] T112 [P] [US8] Playwright journey in `e2e/tests/us8-continuation.spec.ts`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 10: User Story 6 - Invoice families and collect payment (Priority: P2)

**Goal**: Correct, gapless invoices; payment by bank file or test card; reminders.

**Independent Test**: The spec US6 scenarios 1 to 9 produce exactly the stated amounts and states.

### Tests for User Story 6 (write first, see them fail)

- [X] T113 [P] [US6] Tests in `services/billing/tests/unit/test_charges.py` for R8: due = `floor(P × k × d / N)`; ranking total `floor(P × k / N)`, ties eldest; 7 800 + 5 400 → 4 860; 7 800 × 13/19 → 5 336; sibling joining → credit 540 and total 7 260; re-run adds nothing; money back 7 800/20 discounted → 351; rent and deposit never discounted; after a credit note for leaving before the first lesson a re-run charges nothing for that enrolment and ranks siblings without it
- [X] T114 [P] [US6] Tests in `services/billing/tests/unit/test_credit.py`: total never below zero, rest carries forward, zero invoice is paid
- [X] T115 [P] [US6] Tests in `services/billing/tests/unit/test_bank_file.py` for every rule in contracts/bank-statement.md, using its example rows
- [X] T116 [P] [US6] Integration tests in `services/billing/tests/integration/test_numbering.py`: gapless under concurrent and interrupted runs, new series each year, credit notes `D2026-0001`; term run refused before the confirm-by date has passed; audit entries for invoices, credit notes, repayments and payments
- [X] T117 [P] [US6] Integration tests in `services/billing/tests/integration/test_payments.py`: reload counts nothing twice, card fail/cancel leaves unpaid, card then bank sends second to sort-out
- [X] T118 [P] [US6] Integration tests in `services/billing/tests/integration/test_overdue.py`: one reminder at due + 7; block at due + 30; unblock on payment

### Implementation for User Story 6

- [X] T119 [US6] Create `family_copy`, `student_copy`, `enrolment_copy` (`N`, `k` fixed at first charge), `number_counter`, `invoice`, `invoice_line` (course, adjustment, rent, deposit, credit_used), `credit_note` (with enrolment?), `credit_entry` (unique source key), `statement_import`, `statement_row` (`row_hash`; matched, to_sort, resolved), `card_payment`, `payment` in `services/billing/migrations/versions/billing_invoices.py`, with a database trigger refusing delete and any update of invoices other than state and reminded_at
- [X] T120 [US6] Consume `family_changed` and `enrolment_changed` in `services/billing/app/events/copies.py`
- [X] T121 [US6] Implement charge and discount calculation in `services/billing/app/domain/charges.py` (FR-027, FR-028)
- [X] T122 [US6] Implement the credit ledger in `services/billing/app/domain/credit.py` and consume `makeup_expired` in `services/billing/app/events/money_back.py` (FR-029, R9)
- [X] T123 [US6] Implement preview and resumable, idempotent invoice runs (one transaction per family; counter row locked; term run 14 days before term, due in 14 days; additional invoice for later starts; only active or confirmed enrolments; refuse the term run until confirm-by has passed; "already invoiced" subtracts credit notes (R8)) in `services/billing/app/domain/invoicing.py` and `app/api/invoices.py` (FR-025, FR-026); publish `invoice_issued` with enrolment ids
- [X] T124 [US6] Consume `invoice_issued` in `services/school/app/events/invoiced.py` to mark enrolments as invoiced (used by R8 calendar changes)
- [X] T125 [US6] Implement the invoice document (HTML with print style from the stored snapshot, cs/en, school details, variable symbol, no VAT) in `services/billing/app/api/documents.py` (FR-030, R14)
- [X] T126 [US6] Implement credit notes, the course-price correction for leaving before the first lesson (credit note naming the enrolment, due 0, siblings recalculated, any charge on an additional invoice), family credit and recorded repayments in `services/billing/app/api/corrections.py`
- [X] T127 [US6] Implement parsing and matching in `services/billing/app/domain/bank.py` and upload (storing `row_hash`), sort-out list and resolve in `services/billing/app/api/statements.py` (FR-032)
- [X] T128 [US6] Implement `CardProvider.start/status`, `FakeCardProvider` with a page marked as test (Pay, Fail, Cancel; no card data) and card payment endpoints in `services/billing/app/adapters/card.py` and `app/api/cards.py` (FR-031, FR-041)
- [X] T129 [US6] Implement reminders, `/unpaid`, `/money-to-repay` and `family_block_changed` in `services/billing/app/jobs/overdue.py` (FR-033)
- [X] T130 [US6] Add invoice and reminder emails (cannot be turned off) in `services/messages/app/events/billing.py`
- [X] T131 [P] [US6] Build office invoice run, invoices, corrections, bank upload, sort-out, unpaid and money-to-repay screens in `web/src/features/office/billing/`
- [X] T132 [P] [US6] Build parent invoices and card payment in `web/src/features/parent/invoices/`
- [X] T133 [P] [US6] Playwright journey in `e2e/tests/us6-billing.spec.ts`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 11: User Story 9 - Protect family data (Priority: P2)

**Goal**: Access is enforced everywhere; families download and are erased.

**Independent Test**: No cross-family or cross-teacher request succeeds; export is complete and only own; erasure keeps invoices.

### Tests for User Story 9 (write first, see them fail)

- [ ] T134 [P] [US9] Access tests calling every endpoint in contracts/http-api.md as the wrong family, wrong teacher and wrong role in `e2e/tests/us9-access.spec.ts`
- [X] T135 [P] [US9] Tests in `services/school/tests/integration/test_export_erasure.py`: export has data of all four services; erasure at one year, not a day earlier; unsuccessful applications deleted one year after closing; after erasure no name, email or phone of the family is left in any table except invoices, their snapshots and matched bank rows; streams have the age limits of R18; family with money owed either way is listed, not erased

### Implementation for User Story 9

- [X] T136 [P] [US9] Implement `songthrush.identity.export_family` and `family_erased` handling, and delete failed sign-in attempts after 1 day (R18), in `services/identity/app/events/privacy.py`
- [X] T137 [P] [US9] Implement `songthrush.billing.export_family` and `family_erased` handling (keep invoices, credit notes, snapshots, payments ten years, then remove), answer `family_balance`, and blank account name and message of unmatched bank rows after one year (R18), in `services/billing/app/events/privacy.py`
- [X] T138 [P] [US9] Implement `songthrush.messages.export_family` and `family_erased` handling including that family's outbox files in `services/messages/app/events/privacy.py`
- [X] T139 [US9] Implement `/my/export` (fails whole if a service does not answer) in `services/school/app/api/export.py`
- [X] T140 [US9] Implement `/families/{id}/leave`, the retention job and the money-owed list (billing balance by request-reply) in `services/school/app/jobs/erasure.py` (FR-044), keeping anonymous lesson rows and blanking lesson notes; delete unsuccessful applications one year after `closed_at`; money owed via request `songthrush.billing.family_balance`
- [X] T141 [US9] Implement photo consent endpoint (no answer is no) in `services/school/app/api/families.py` (FR-043)
- [X] T142 [P] [US9] Build parent consent and download in `web/src/features/parent/privacy/`
- [X] T143 [P] [US9] Build office family leaving and erasure list in `web/src/features/office/privacy/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 12: User Story 10 - Rent instruments (Priority: P3)

**Goal**: Instruments, rentals, returns, repair and deposits are recorded and charged.

**Independent Test**: Rent charges 900 + 2 000 once; a rented or repaired instrument is refused; good return shows the deposit to repay.

### Tests for User Story 10 (write first, see them fail)

- [X] T144 [P] [US10] Tests in `services/billing/tests/integration/test_rentals.py`: one open rental per instrument, rent once per rental per term and in full mid-term, deposit once per rental, no discount, repair refused

### Implementation for User Story 10

- [X] T145 [US10] Create `instrument` (number unique, type, size, condition, state available/rented/repair/retired) and `rental` (from, returned_on?, return_condition?, deposit_repaid_on?) in `services/billing/migrations/versions/billing_instruments.py`
- [X] T146 [US10] Implement rules in `services/billing/app/domain/rentals.py` and endpoints in `services/billing/app/api/instruments.py` (FR-034); add rentals to export and erasure in `services/billing/app/events/privacy.py`
- [X] T147 [US10] Add rent and deposit lines to the term or an additional invoice in `services/billing/app/domain/invoicing.py` (FR-035)
- [X] T148 [US10] Build instrument and rental screens in `web/src/features/office/instruments/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 13: User Story 11 - Close the month and pay teachers (Priority: P3)

**Goal**: A fully marked month closes, never changes, and yields the pay file.

**Independent Test**: Close is refused with an unmarked lesson; the file matches a hand count; later edits are refused.

### Tests for User Story 11 (write first, see them fail)

- [X] T149 [P] [US11] Tests in `services/billing/tests/unit/test_pay.py`: attended, excused, not excused, make-up and trial count, cancelled do not; group lesson once at group rate; rate valid on lesson date; round down per teacher and kind; audit entries for pay rate changes and month close
- [X] T150 [P] [US11] Integration tests in `services/billing/tests/integration/test_month_close.py` and `services/school/tests/integration/test_month_lock.py`: unmarked lessons listed; repeat freeze returns the same; every change to a locked month answers 423

### Implementation for User Story 11

- [X] T151 [US11] Create `month_lock` in `services/school/migrations/versions/school_month_lock.py` and `month_close`, `pay_line` (unique, immutable) in `services/billing/migrations/versions/billing_pay.py`
- [X] T152 [US11] Implement `songthrush.school.freeze_month` in `services/school/app/events/freeze.py` and refuse changes to lessons and marks in locked months in `services/school/app/domain/locks.py`, called by every writer
- [X] T153 [US11] Implement pay calculation in `services/billing/app/domain/pay.py` (FR-036)
- [X] T154 [US11] Implement `/months`, close and `pay.csv` (UTF-8 with BOM, `;`, per teacher individual and group hours and pay) in `services/billing/app/api/months.py` (FR-037)
- [X] T155 [US11] Build the month close screen with confirmation in `web/src/features/office/months/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 14: User Story 12 - See how the school is doing (Priority: P3)

**Goal**: The director sees the numbers of FR-042.

**Independent Test**: With known data every figure equals a hand count.

### Tests for User Story 12 (write first, see them fail)

- [X] T156 [P] [US12] Tests with a fixed data set in `services/school/tests/integration/test_reports.py`: students and waiting list per instrument and course, room use as booked hours over opening hours, lesson outcomes per course, teacher hours per month including months not yet closed
- [X] T157 [P] [US12] Tests in `services/billing/tests/integration/test_reports.py`: unpaid invoices and sum owed

### Implementation for User Story 12

- [X] T158 [P] [US12] Implement `/reports/students`, `/rooms`, `/lessons`, `/teacher-hours` in `services/school/app/api/reports.py`
- [X] T159 [P] [US12] Implement `/reports/unpaid` in `services/billing/app/api/reports.py`
- [X] T160 [US12] Build the director overview in `web/src/features/director/overview/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 15: User Story 13 - Run it, try it, and recover it (Priority: P3)

**Goal**: Sample data, nightly backup, one-command restore, README and deployment files. Sample data and backups may be pulled forward to just after US2.

**Independent Test**: From nothing: start, load sample data, back up, change, restore; issued invoices and their numbers survive.

### Tests for User Story 13 (write first, see them fail)

- [X] T161 [P] [US13] Test in `e2e/restore/test_restore.sh`: quickstart walk-through 14, including no message written twice (also on a later day), an erased family erased again, a month closed after the backup still closed with the same marks and pay, and a re-created invoice known to the school service
- [X] T162 [P] [US13] Test in `e2e/restore/test_sample_data.sh`: nothing loads by itself; second load refused

### Implementation for User Story 13

- [X] T163 [US13] Implement `sample-data` for school (2 buildings; main 8 rooms with 4 pianos of which 1 grand, 1 drum room, hall for 20; garden 3 rooms with 1 piano; opening hours of IDEA.md; 22 teachers; about 40 families; groups; a valid timetable) in `services/school/app/cli/sample_data.py`
- [X] T164 [US13] In `services/school/app/cli/sample_data.py` also add school year 2026/27: term 1 2026-09-01 to 2027-01-31, term 2 2027-02-01 to 2027-06-30; holidays 2026-09-28, 10-28, 11-17, 12-24, 12-25, 12-26, 2027-01-01, 03-26, 03-29, 05-01, 05-08; autumn 2026-10-29 and 30; Christmas 2026-12-23 to 2027-01-03; half-term 2027-01-29; spring 2027-03-08 to 12; Easter 2027-03-25
- [X] T165 [P] [US13] Implement sample staff accounts (passwords printed once) in `services/identity/app/cli/sample_data.py`
- [X] T166 [P] [US13] Implement the IDEA.md price table, made-up pay rates and school details, and about 40 instruments in `services/billing/app/cli/sample_data.py`
- [X] T167 [US13] Wire `./songthrush sample-data` in `songthrush`: refuses if school data exists, same fixed ids across services, no messages sent to sample families (FR-049)
- [X] T168 [US13] Write the invoice, credit note and month close (pay lines) journal before publishing or answering, re-create from it and publish `invoice_issued` again, in `services/billing/app/domain/journal.py`; write and re-apply the erased-family journal and the month journal (locked lessons and marks, ids only, written before answering `freeze_month`) in `services/school/app/domain/journal.py` (R11)
- [X] T169 [US13] Implement the backup container in `ops/backup/Dockerfile` and `ops/backup/backup.sh`: 02:00 Europe/Prague and on start if over 24 h old, pause, wait for pending 0, `pg_dump` four databases, resume even on failure, keep 30 days, write status, publish `backup_finished`; add it to `compose.yaml` (FR-048). Done without the event: messages reads the status file
- [X] T170 [US13] Implement `./songthrush backup`, `backups`, `restore` (typed confirmation, safety copy, stop, restore all four, empty streams, apply journals, start; refuse incomplete) in `ops/backup/restore.sh`
- [X] T171 [US13] Show last backup and failures at `/system-status` in `services/messages/app/api/system.py` and on the office home in `web/src/features/office/home/`
- [X] T172 [US13] Implement `./songthrush clock <time>` and `clock reset` in `songthrush`
- [X] T173 [P] [US13] Create Kustomize base and example overlay (Deployments, StatefulSets, Services, backup CronJob or Deployment, Secret template with placeholders only) in `deploy/k8s/`; check only with `kubectl kustomize`
- [X] T174 [US13] Write `README.md` for the office and a developer: start, first director, sample data, backups, restore step by step, yearly restore test, where messages appear, what is fake, what hosting still needs, copies of backups off the computer

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 16: User Story 14 - Plan concerts (Priority: P4)

**Goal**: Concerts book the hall and teachers and cancel clashing lessons. Start only when all other stories pass.

**Independent Test**: Confirming a clashing concert previews, then cancels by the school with make-up rights.

### Tests for User Story 14 (write first, see them fail)

- [X] T175 [P] [US14] Tests in `services/school/tests/integration/test_concerts.py`: hall and program teachers booked, preview lists clashes, confirm cancels as `cancelled_school`, no lesson can be booked into the booking afterwards

### Implementation for User Story 14

- [X] T176 [US14] Create `concert` (date, start, end, state draft/confirmed) and `concert_item` (order, student, piece, teacher) in `services/school/migrations/versions/school_concerts.py`
- [X] T177 [US14] Implement bookings in `services/school/app/domain/concerts.py`, include them in the clash rules in `services/school/app/domain/timetable.py`, and add program entries to export and erasure in `services/school/app/jobs/erasure.py`
- [X] T178 [US14] Implement `/concerts`, preview and confirm in `services/school/app/api/concerts.py` (FR-050), publishing `lessons_cancelled`
- [X] T179 [US14] Build concert planning in `web/src/features/office/concerts/`

**Checkpoint**: run `./songthrush test`, check the independent test, commit.

---

## Phase 17: Polish and verification

- [ ] T180 [P] Add a full-size data generator (280 students, 22 teachers, 11 rooms, a term of lessons) in `e2e/perf/generate.py` and check screens within 2 s (SC-008) and a term invoice run (SC-004) in `e2e/perf/check.spec.ts`
- [X] T181 [P] Check SC-005 with a generated statement of correct and wrong payments (at least 90 % of correct ones matched, all others listed) in `services/billing/tests/integration/test_match_rate.py`
- [X] T182 Write a timed trial sheet for the school (apply under 5 min, SC-001; excuse or book under 2 min, SC-002; mark under 30 s, SC-003; start with sample data under 30 min and restore under 15 min, SC-009) in `specs/001-songthrush-system/checklists/timed-trials.md`; record only times actually measured by a person
- [X] T183 [P] Check parent and teacher screens at phone width and both parent languages in `e2e/tests/phone-languages.spec.ts`
- [X] T184 [P] Review logs and the repository for personal data and secrets; add `e2e/tests/log-redaction.spec.ts`
- [X] T185 Review every constitution principle against the code and record the result in `specs/001-songthrush-system/checklists/constitution-review.md`
- [ ] T186 Start from a clean checkout and walk through all 17 rows of `specs/001-songthrush-system/quickstart.md`, recording results in `specs/001-songthrush-system/checklists/quickstart-results.md`

---

## Dependencies & Execution Order

### Phases

Setup → Foundational → stories → Polish. Story phases are ordered by priority, and within a
priority by what depends on what:

Order: US1, US3, US2, US4, US5, US7, US8, US6, US9, US10, US11, US12, US13, US14.

| Story | Needs |
|:--|:--|
| US1 | Foundational |
| US3 | US1 |
| US2 | US3 |
| US4 | US3 |
| US5 | US4 |
| US7 | US3, US5 |
| US8 | US2 |
| US6 | US5, US7, US8 |
| US9 | US6, US7 |
| US10 | US6, US9 |
| US11 | US5, and prices and rates from US1 |
| US12 | US4, US6 |
| US13 | US2 for sample data and backups; US6 and US9 for the journals |
| US14 | all others |

- US5 treats every family as unblocked until US6 publishes blocks.
- US3 and US2 publish events whose messages are completed in US7 (offer email is in US2).
- US9 export and erasure cover whatever exists when it is built.
- US10 and US14 add their own records to export and erasure.
- US12 needs US6 for unpaid amounts.
- US1 scenario 4 (lesson dates of a slot) and US3 scenario 5 (parents told) are checked in US3 and
  US7, where their screens and messages exist.
- Unlike the template's ideal, stories here are testable one by one but not buildable in any order.

### Within a story

Tests first and failing → migration and models → domain rules → endpoints and events → screens →
journey passes.

## Parallel Examples

```text
Foundational: the four service skeletons; clock, db, auth and web helpers.
US1: the three test files; then the three screen groups.
US3: the rule, race and cancellation tests; then office timetable and lesson list screens.
US2: unit and integration tests; then the three screen folders.
US4, US5: teacher screens alongside parent screens.
US6: the six test files; then office and parent billing screens.
US7, US8: parent screens alongside office screens.
US9: the identity, billing and messages privacy handlers.
US12: the two report APIs.   US13: identity and billing sample data, Kubernetes files.
US10, US11, US14: little parallel work; do in order.
```

## Implementation Strategy

- **First increment (MVP)**: Setup, Foundational, US1. It proves the architecture and sign-in.
- **First thing worth showing the office**: add US3 and US2 (and sample data from US13).
- **Then**: one story at a time in the order above; run the checks, show it, commit.
- **Before any real data**: US9 and US13 complete, restore proven, and the points in plan.md
  confirmed by the school.

