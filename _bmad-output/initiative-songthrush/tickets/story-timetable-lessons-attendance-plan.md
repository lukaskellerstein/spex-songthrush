---
title: 'Every lesson of the term exists, is marked, and can be made up'
type: feature
ticket: '4'
created: '2026-12-03'
status: built
baseline_revision: 'c9bdbae4d3bce6137dc3fd91b4e995bbfad4841d'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-timetable-lessons-attendance.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** enrolments exist but no lesson does: nobody can see a timetable, mark attendance, excuse, make up, cancel, move or re-enrol, and billing has nothing to invoice or close.

**Approach:** Add dated lesson rows and everything that acts on them to `services/school`, behind the one timetable module, with office, teacher and family screens (story file requirements 1-10 and IDEA.md "The timetable", "Attendance and missed lessons", all binding).

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13, "Conventions", "School setup", "Joining" are binding; extensions go into the spine.
- Every write that occupies a teacher, room or student takes `timetable.lock` and goes through `timetable.py`. PostgreSQL exclusion constraints back up teacher and room overlap of scheduled lessons.
- Every lesson write (add, mark, note, excuse, cancel, move, book, delete) checks `month_locks` under that lock; a locked month never changes (INV-3, A10).
- Events go through the outbox in the same transaction. Money is whole CZK, rounded down.
- Parent: own family only (another's id → 404), never other students of a group. Teacher: own lessons and own students only, with name, parents' phone and email, notes, nothing else of the family (INV-4, A23).
- "24 h" and "started" compare real moments of Prague wall-clock times (DST-safe), from `clock`.
- Parent screens cs and en, staff screens Czech, phone-usable, destructive actions ask first, every new error code has both texts.

**Never:** concerts and their clashes, numbers, export, erasure (ticket 8); invoices, payments, pay, closed-month figures (5, 6); any email or SMS or change to `services/messages` (7); sample data, e2e suite (9). No change to identity or gateway routing.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Accept individual | open offer, later start | one lesson per teaching date start..term end, none on holiday/break; `school.enrolment_changed` with `lessons_total` (whole term) and `lessons_billable` (from start) | second/concurrent accept: 409 `offer_closed`, no duplicate |
| Accept group | two members | one lesson row per date, each member a student of it from their own start date | - |
| Backfill | active enrolment without lessons or event (pre-story-4); ended one | `sync-lessons` job creates all lessons from start date and publishes; ended: event only; second run changes and publishes nothing | a date that would clash is skipped and logged |
| Breaks change (A15) | add / delete break | untouched future regular lessons on free days removed, missing future ones added, counts republished; marked, cancelled, make-up, moved, past lessons unchanged | locked month untouched |
| Double booking | concurrent make-up bookings of one time; offer/group/move/make-up time over a lesson; direct overlapping insert | only one succeeds | 409 `makeup_time_taken` / `*_busy`; DB constraint rejects the insert |
| Views | office week by building/room/teacher; teacher; parent | as requirement 2 | teacher/parent see nothing of others; wrong role 403 |
| Mark | started lesson; own teacher or office; attended/excused/not_excused per student, note; or cancel as teacher | saved; parent reads mark and note; re-mark allowed | before start 409 `lesson_not_started`; other teacher 404 `lesson_not_found`; locked 409 `month_closed` |
| Restore | mark a cancelled started lesson | scheduled again if slot still free | make-up booked, moved, or refund issued: 409 `makeup_booked` |
| Excuse | future lesson, ≥ 24 h / < 24 h (exactly 24 h counts as in time) | mark `excused` / `not_excused`; teacher sees it | started: 409 `lesson_started`; twice: `already_excused`; make-up lesson ≥ 24 h: `lesson_is_makeup` |
| Teacher ill | teacher, from, to | all their scheduled, not staff-marked lessons cancelled by teacher; open make-up times in range withdrawn; one `school.lesson_cancelled` per lesson, `same_day` true only for today | locked month in range: 409 `month_closed`, nothing changes |
| School cancels | one lesson, or a date range for all | same with `cancelled_by=school` | teacher may cancel only own started lesson, as teacher: else 403/404/409 |
| Entitlement | excused ×2 same course and term; cancelled lessons; not excused; group | excused: one booking in total; cancelled: always, each; not excused and group: none | 409 `no_entitlement` |
| Book make-up | own child; open time of the enrolment's teacher, same length, ≥ 24 h ahead, by term end | make-up lesson, `school.makeup_booked`, marked like any lesson | 409 `too_late`, `makeup_time_taken`, `no_entitlement`, `family_blocked`, `student_busy`; 422 `makeup_after_term`, `room_not_suitable` |
| Booking undone | parent cancels ≥ 24 h before; teacher/school cancels it; it is marked | parent: entitlement back, time open again; teacher/school: entitlement back; marked (any) uses it up | parent < 24 h: 409 `too_late` |
| Block | `billing.family_block_changed` | blocked family cannot book; unblock restores | older version ignored |
| Money back | term ended; individual lesson cancelled by teacher/school without a make-up that took place | one `school.refund_due` = floor(price / lessons_total) | rerun nothing; unmarked make-up or unset price: wait; excused/not excused: none; group: none |
| Move group lesson | cancelled group lesson on the to-move list; new date, time, room | new lesson with same students, `school.lesson_moved`; leaves the list | not a cancelled group lesson or already moved: 409 `not_movable`; AD-8 codes; student clash |
| Open re-enrolment | next term, deadline | every active enrolment of the previous term is pending and its place held next term (group slot copied) | deadline past or not before term start: 422 `deadline_invalid`; no previous term: 422 `no_previous_term` |
| Confirm / pass | parent confirms by the date (inclusive), declines, or does nothing | confirmed: next-term enrolment, same teacher, time, room, with lessons and event; declined or passed: place free, can be offered to the waiting list | after date or decided: 409 `reenrolment_closed`; other family: 404 |
| Family left | office marks left | future unmarked lessons removed, future make-up bookings cancelled, pending re-enrolment declined, cancelled lessons kept (money back still due) | - |
| Month close | `POST /internal/months/{ym}/close` by a service | unmarked: refused, listed; else locked, returns every lesson of the month (teacher, kind, minutes, status `held`/`cancelled`); same answer again | 409 `month_unmarked`, `month_not_ended`; non-service 403; bad `ym` 422 |

</intent-contract>

## Code Map

- `services/school/app/timetable.py` -- `lock`, `place`, `_bookings`, `first_clash`, `weekly_dates`, `_group_shapes`. `_bookings` today expands class groups, open offers, active enrolments, trials.
- `services/school/app/{family_api.py:accept_offer, office_api.py:mark_left, delete_group, create_group}`, `api.py` (`add_break`, `delete_break`, `update_year`, `set_prices`, `copy_prices`, child edits in `family_api`/`office_api`) -- hooks for sync. `api.py` helpers `_found`, `_flush`, `Office`, `WallClock`.
- `services/school/app/joining.py` -- `starts_at`, `seats_taken`, `place_row`, `course_name`, `family_of`, `must_be_active`.
- `services/school/app/{models,main,jobs,handlers}.py`; `migrations/versions/0003_joining.py` is the migration pattern.
- `services/school/tests/conftest.py` -- `Town` fixture (NOW 2026-08-20, year 2026/27, no prices set, offer/answer helpers); `test_joining_access.py` is the route-by-role access pattern; existing tests must stay green.
- `libs/common/songthrush_common` -- `require`, `require_service`, `scheduler.Job` (an `every` job also runs at start), `outbox.publish`, `consumer.Subscription`, `testing`. No change expected.
- `web/src/` -- `App.tsx`, `areas/{office,teacher,family}/*Area.tsx`, `areas/family/FamilyPage.tsx`, `areas/joining/fields.tsx` (`useCourseName`), `components/{useLoad,useSubmit,ErrorMessage,Layout,format}`, `api/{client,joining}.ts`, `i18n/{cs,en}.ts`, `test/{server.tsx,joining.test.tsx}`.

## Tasks & Acceptance

**Execution:** (first slice: accept → lesson rows → parent sees them; then widen)
- [x] `services/school/migrations/versions/0004_lessons.py`, `app/models.py` -- tables and constraints of Design Notes
- [x] `services/school/app/timetable.py` -- occupancy from lesson rows, held make-up times and pending re-enrolments instead of enrolment expansion; `free_dates`; `place` takes several students and what to ignore
- [x] `services/school/app/lessons.py` -- sync (create, A15, ended, backfill, publish-if-changed), cancel (one reusable function, ticket 8 will call it), marks, month guard
- [x] `services/school/app/lesson_rules.py` (or `rules.py`) -- pure: excuse timing, entitlements, refund amount and due, month bounds
- [x] `services/school/app/{lessons_api,makeups,reenrolment}*.py`, `main.py` -- endpoints, events, internal close
- [x] `services/school/app/{jobs,handlers}.py` -- `sync-lessons` hourly, `refunds-due` and `expire-reenrolments` daily; block handler
- [x] hooks in accept, mark-left, break/year/price changes, child rename, group delete
- [x] `services/school/tests/` -- every matrix row; pure rules directly; DST case for 24 h; concurrency for accept and booking; each new route against anonymous, parent, other parent, teacher, other teacher, office, service
- [x] `web/src/` -- office timetable (week; building, room, teacher filters; mark, note, cancel, move), cancellation form, to-move list, re-enrolment; teacher week, students, make-up times; family lessons with notes, excuse, make-up book/cancel, re-enrolment; `i18n`; screen tests
- [x] arch spine -- "Lessons (set by story 4)": entities, occupancy, rules, endpoints, codes; Contract Index rows; update the "Occupancy" and "accepting checks nothing" lines of "Joining"
- [x] `tickets.py note` for entries 5, 6, 7, 8 -- what each must build on

**Acceptance Criteria:**
- Given an accepted place, when parent, teacher and office open their timetables, then each sees the dated lessons they may see and no holiday or break lesson.
- Given a teacher ill for two days, when the office cancels in one step, then the lessons show cancelled and the parent sees a make-up entitlement.
- Given a teacher-offered free time, when the parent books it, then the make-up lesson appears for parent and teacher and can be marked.
- Given an open re-enrolment, when the parent confirms, then next-term lessons appear with the same teacher, time and room.
- Given a database with story-3 enrolments, when the school service starts, then their lessons exist.

## Implementation Notes

Choices made where the plan was silent:
- New code `booking_cancelled`: a booking the parent cancelled cannot be restored by marking.
- A family that leaves has its make-up bookings cancelled as the parent would (no event, the time reopens).
- A bulk cancellation affects only lessons that exist then; a place accepted later gets scheduled lessons on those days.
- A date that would clash during sync is skipped and logged; the office is not told.
- A make-up time is not checked for instrument or room equipment until it is booked.
- A moved group lesson takes the cancelled lesson's students who are still active, plus members who started by the new date.
- A teacher sees lessons from the current school year onward.
- Ticket notes were added for entries 5, 6, 7 and 8.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 7 findings — high 0, medium 4, low 3, false 0, maybe-false 0
- findings:
  - `[medium]` `[patch]` A cancelled make-up could be restored after money back for its missed lesson — confirmed in `_restore`; a refund of the source lesson now refuses it (`makeup_booked`), tested.
  - `[medium]` `[patch]` A note typed for a student without a mark was dropped while the card said saved — confirmed in `LessonCard.tsx`; Save stays disabled with a hint, tested.
  - `[medium]` `[patch]` A group lesson could be moved outside every term — confirmed; moves and new make-up times need a date inside a term (`not_teaching_day`), tested. The remark that past-term lessons stay on the to-move list is how A13 reads: they wait until moved.
  - `[low]` `[patch]` Make-up times inside a new break stayed offered but could not be booked — confirmed; `add_break` withdraws them, tested.
  - `[medium]` `[patch]` A departed family's excused future lessons kept the weekly slot busy — confirmed in `_withdraw`; they are removed like unmarked ones, tested, spine updated.
  - `[low]` `[patch]` The booking error vanished when the refused time was the only one — confirmed in `MakeupCard`; the error is outside the conditional, tested.
  - `[low]` `[reject]` Pre-story-4 enrolments hold no time until the backfill commits, and one failure stops all — the job runs at once at start and takes the timetable lock before reading, so the window is momentary; no path that makes it raise was shown.

## Design Notes

**Tables** (migration `0004`; `CREATE EXTENSION IF NOT EXISTS btree_gist`):
- `lessons`: kind individual|group, origin regular|makeup|moved, course, term, group?, enrolment? (individual), teacher, room, date, starts_at, minutes, status scheduled|cancelled, cancelled_by teacher|school|parent, cancelled_at, source_lesson? (make-up: the missed one; moved: the cancelled one), makeup_time?. One row per occupation: a group lesson is one row. Unique (partial): regular per (enrolment, date) and per (group, date); one `moved` per source; one scheduled `makeup` per source. `EXCLUDE USING gist (teacher_id WITH =, tsrange(date + starts_at, date + starts_at + make_interval(mins => minutes)) WITH &&) WHERE (status = 'scheduled')`, same for room.
- `lesson_students` (lesson, student, enrolment, mark null|attended|excused|not_excused, note, marked_by parent|staff, excused_at). A lesson is marked if cancelled or every student has a mark. No lesson row without a student.
- `makeup_times` (teacher, room, date, start, minutes, status open|booked|withdrawn), `refunds` (unique lesson), `month_locks` (month `YYYY-MM`), `family_blocks` (family, blocked, version), `reenrolment_rounds` (next term, deadline), `confirmations` (enrolment, next term, next group?, status pending|confirmed|declined|expired, new enrolment?). `enrolments` gains: lessons-generated flag, event version, last published snapshot.

**Occupancy** = scheduled lessons; class-group slots on dates that have no regular row of that group (a cancelled row frees the date); open offers; trials; open make-up times; pending confirmations while the deadline has not passed (individual: weekly teacher/room/student; group: the student). Pending ones also count as seats in `seats_taken` of the next group. Cancelled lessons occupy nothing.

**Materialising** a time already held (enrolment, group) does not re-check availability, hours or room (setup edits never re-check); it only refuses clashes (`free_dates`). New times (make-up offer and booking, move, confirmation, copied group) use `place` in full; make-up offers and moves also need a future, teaching (non-holiday, non-break) date. A make-up offer has no course: check room suitability at booking.

**Sync** is idempotent and self-healing: call it for the touched enrolments in the request, and for all from the job. First generation covers all dates from start date; later ones only lessons not yet started. A group member also joins future `moved` lessons of the group from their start date. Removing a student deletes a lesson left empty.

**Entitlements are derived, not stored.** Source = individual regular lesson that is cancelled by teacher/school (always), or whose mark is `excused` (at most one active booking per student, course, term across excused sources). Active booking = a make-up lesson of that source that is scheduled. If a source stops qualifying (re-marked, restored), cancel its future booking (by school, with the event); a past one stays. A cancelled lesson beats a parent excuse. Make-up lessons and group lessons never are sources.

**Refund**: price = current `prices` row of the term's year and course; lessons_total = calendar count of that weekly time over the whole term.

**Cancellation.** A cancel publishes `school.lesson_cancelled {lesson_id, families:[{family_id, student_name, course_name}], starts_at, teacher_name, same_day}`; a parent cancelling a booking publishes nothing. Bulk cancel body `{from, to, by, teacher_id?}` (`by=teacher` requires teacher_id).

**Re-enrolment.** Previous term = latest term ending before the next one starts. Opening again moves the deadline of pending ones. A slot that clashes (taken before the round) is reported to the office and refuses at confirm. A copied group that cannot be placed leaves the confirmation without group (confirm retries). Enrolments accepted during an open round get a confirmation too. Office may confirm or decline for a parent. Confirming does not need the waiting-list application states.

**A10 and moves**: a cancelled group lesson in a locked month cannot be moved (shown as such on the list).

**Events**: `enrolment_changed` as in the Contract Index plus `version`; `term_price` null while unset (republished when set); published only when the payload differs. `makeup_booked`, `lesson_moved {lesson_id, families, old_starts_at, new_starts_at, room, building}`, `refund_due` as indexed. `billing.family_block_changed` carries `version`.

**Endpoints** (suggested; record the final table in the spine): `GET /lessons?from&to&teacher_id&room_id&building_id` (office; teacher own, current school year onward), `PUT /lessons/{id}/marks`, `POST /lessons/{id}/cancel`, `POST /cancellations`, `GET /lessons/to-move`, `POST /lessons/{id}/move`, `GET|POST /makeup-times`, `DELETE /makeup-times/{id}`, `GET /teaching/students`, `GET /family/lessons` (lessons, entitlements with bookable times, blocked), `POST /family/lessons/{id}/excuse`, `POST /family/makeups`, `POST /family/makeups/{id}/cancel`, `GET /family/reenrolments`, `POST /family/reenrolments/{enrolment_id}/{confirm|decline}`, `GET|PUT /reenrolments/{term_id}`, `POST /reenrolments/{enrolment_id}/{confirm|decline}`, `POST /internal/months/{ym}/close`.

New modules rather than growing `api.py`/`office_api.py`.

## Verification

**Commands:** (one at a time)
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy, migration applies on the existing volume
- walk script through the gateway, run inside a container of the project -- expected: accept a place, see dated lessons, excuse, book a make-up, cancel a teacher for two days, re-enrol; month close refuses and lists

## Auto Run Result

Status: built

**Summary.** Dated lessons for every enrolment (with backfill), staff and family timetables, marks and notes, excuses, cancellations (single and bulk), make-up times and bookings, money back due, group lesson moves, re-enrolment, and the month close for billing, with database exclusion constraints behind the clash checks.

**Files changed.**
- `services/school/app/{lessons,lesson_rules,makeups,reenrolment}.py` -- lesson sync, cancel, marks, month close; pure rules; make-ups and money back; re-enrolment.
- `services/school/app/{lessons_api,makeups_api,reenrolment_api}.py` -- endpoints.
- `services/school/app/timetable.py` -- occupancy from lesson rows, held make-up times and pending places.
- `services/school/app/{api,family_api,office_api,joining,handlers,jobs,main,models}.py`, `migrations/versions/0004_lessons.py` -- hooks, jobs, block handler, tables.
- `services/school/tests/` -- rule, lesson, make-up, re-enrolment and access tests.
- `web/src/` -- office timetable, cancellations, to-move list, re-enrolment; teacher week, students, make-up times; family lessons and re-enrolment; cs and en texts; screen tests.
- Architecture spine -- "Lessons (set by story 4)", Contract Index, "Joining" lines.
- `tickets/story-{invoices-and-payments,instruments-and-pay,messages,numbers-data-concerts}.md` -- one note each.

**Review (quick).** 7 findings: 6 patched (medium 4, low 2), 1 rejected (low: momentary window before the start-up backfill; reason in the triage log). 0 deferred.

**Follow-up review recommended:** yes. Patched: high 0, medium 4, low 2. Unverified risk: the patches themselves were not re-reviewed, in particular what removing a departed family's excused lessons does to its make-up links, and the new term bound on moves and make-up times; one single-lens pass over about 6000 changed lines of a high-risk story is also thin.

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 209, billing 1, messages 13, web 84 (with typecheck), gateway 7 -- all passed.
- `docker compose up -d --build --wait`: all healthy; then `docker compose down`. Migration 0004 had applied to the existing volume on the first start (reported by the implementer, with its two older enrolments backfilled).
- Walk through the gateway, run inside the `messages` container: accept, dated lessons for parent, teacher and office, excuse, make-up booking, two-day teacher cancellation, re-enrolment -- passed.
- Month close from the `billing` container: current month `month_not_ended`, bad month 422, 2026-11 closed twice with the same answer -- passed.

**Residual risks.**
- No browser was used: layout and phone use are unverified. No linter was run.
- Marking a started lesson restores it even if the school cancelled it, also by its teacher.
- If a departed family returns within the term, an excused make-up already taken for a removed lesson no longer counts against its one per course.
- Right after deployment, older enrolments occupy no time until `sync-lessons` has run once.
- Clashing dates skipped by sync are only logged (again each hour).
- A group lesson cancelled in a month that is then closed cannot be moved (A10 read literally); owners should confirm.
- Timetable lists query row by row; the hourly sync walks every enrolment under the global timetable lock.
- The `songthrush-bmad` volumes hold walk data: a locked 2026-11, one lesson moved there with SQL, and a reset password for `walk-director@school.test`.
- `README.md` was not updated.
- Subagents ran in the background: the host offers no blocking launch.
