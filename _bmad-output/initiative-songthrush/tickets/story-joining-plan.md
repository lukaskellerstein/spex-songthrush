---
title: 'A family applies, tries a lesson and gets a place'
type: feature
ticket: '3'
created: '2026-12-03'
status: built
baseline_revision: '0b0aa0235605a616c5d1b90f088deeca640e2567'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-joining.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** school knows rooms, courses and teachers but no families: nobody can apply, be invited, get a place or wait for one.

**Approach:** Add families, students, applications, trials, group slots, offers, enrolments and the waiting list to `services/school` with one clash-checking timetable module, the trial email to `messages`, and the public, family and office screens to the web (story file requirements 1-7, all binding).

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13, "Conventions" and "School setup" are binding; extensions are written into the spine.
- Every write that occupies a teacher, room or student goes through one function in `services/school/app/timetable.py`: advisory transaction lock, then overlap, 30-minute building move (teacher and student), teacher availability, opening hours, room suitability. Its checks are pure and directly tested; story 4 reuses it for lessons.
- A parent reads and changes only rows of their own `family_id` (INV-4); another family's id gives 404. Teachers get 403 on everything here.
- The public apply answer is identical for a new and a known email, and never changes existing family or student data (A16).
- Every family create/change publishes `school.family_changed` with the whole state and a higher `version`, in the same transaction.
- Parent and public screens cs and en; staff screens Czech; usable on a phone; destructive actions ask first; every new error code has both texts.

**Never:** lessons, attendance, `school.enrolment_changed`, re-enrolment, make-ups, teacher timetable views (ticket 4); billing (5, 6); emails other than the trial invitation, message preferences (7: `school.place_offered` is only published); data export, erasure, concerts, numbers (8); sample data, e2e suite (9). No changes to identity or the gateway.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Apply, new email | anonymous; child or self; instrument xor group | family, student, application stored; `family_changed` | missing/invalid field, both or neither target: 422 `invalid_request`; unknown or individual course id: 404 `course_not_found` |
| Apply, known email (any case) | other contacts or consent sent | application added to that family; same child (name + birth date) reused unchanged, else new child; same 201 body | no event if the family is unchanged |
| Apply flood | > 20 accepted from one `X-Real-IP` in 15 min | refused | 429 `too_many_attempts` |
| Trial | office: date, time, minutes, teacher, room | stored, shown to parent, `school.trial_invited`; a new invitation replaces the old; messages writes one cs/en email | placement codes below; holiday or break: 422 `not_teaching_day`; past: 422 `date_in_past` |
| Offer, individual | course of the applied instrument, teacher, weekday, time, room, start date | open offer holds the slot on every lesson date from start to term end; `school.place_offered`; application `offered` | placement codes; no term/lesson dates or start before today: 422 `start_date_invalid`; other instrument: 422 `course_mismatch`; second open offer or accepted application: 409 `application_state` |
| Offer, group | application for that course; a group slot | same; age on start date within range; open offers + active enrolments < size limit | 409 `group_full`; 422 `age_not_allowed`; `course_mismatch` |
| Placement refusals | any trial, group slot, offer | nothing stored | 422 `outside_availability`, `outside_hours`, `room_not_suitable`, `teacher_not_suitable` (inactive, or lacks the instrument); 409 `teacher_busy`, `room_busy`, `student_busy` (overlap, or < 30 min between buildings) |
| Accept | parent, open offer | enrolment from the offer's start date; application `accepted` | not open (twice, withdrawn): 409 `offer_closed`; other family: 404 `offer_not_found` |
| Decline / withdraw | parent declines; office withdraws | slot free again; decline closes the application; withdraw returns it to `new`/`waiting` | not open: 409 `offer_closed` |
| Waiting list | office queues a `new` or `closed` application | list per instrument or group course ordered by application time, first marked; group slots show free places | other states: 409 `application_state` |
| Group slot | office: group course, term, teacher, room, weekday, time | clash-checked, holds teacher and room for the term | unset size limit: `room_not_suitable`; delete with any offer/enrolment: 409 `group_in_use` |
| Parent edits | contacts, language, child name/birth date/consent | saved; `family_changed` for family fields | email of another family: 409 `family_email_taken` |
| Mark left / return | office | left: open offers withdrawn, open applications closed, enrolments ended, future trials cancelled; return: active again | `family_changed` both times |

</intent-contract>

## Code Map

- `services/school/app/rules.py` -- reuse `lesson_dates`, `public_holidays`, `within_hours`, `room_suits` (needs `kind, instrument, size_limit`), `INSTRUMENTS`, `LESSON_MINUTES`; add pure family/age/email rules here.
- `services/school/app/{models,api}.py` -- patterns (`Office`, `_found`, `_flush`, `WallClock`, `Name`, `_hours_by_building`). `api.py` is ~600 lines: put new endpoints in new router modules and register them in `main.build_app`.
- `services/school/app/handlers.py` -- teachers projection (name, active, instruments); `Availability`, `OpeningHours` tables.
- `services/school/migrations/versions/0002_setup.py` -- add `0003_joining.py` the same way. `tests/conftest.py` -- `School` helper, catalogue restore.
- `services/identity/app/{handlers,rules}.py` -- READ ONLY: consumer of `school.family_changed` (`family_id, name, parent_name, email, language, version`); mirror `is_email`/`normalise_email` in school. `ratelimit.py` is the rate-limit pattern.
- `services/messages/app/{handlers,rules,models,email}.py`, `tests/` -- add `contacts` table (migration `0002`) fed by `school.family_changed` (higher version only), and `school.trial_invited` handler; a missing contact raises so it is retried; `Email.id = envelope.id`.
- `libs/common/songthrush_common/` -- reuse (`require`, `public`, `SessionDep`, `advisory_xact_lock`, `outbox.publish`, `clock`, `testing`); no change expected.
- `web/src/App.tsx`, `areas/{public,family,office}/`, `api/school.ts`, `i18n/{cs,en}.ts`, `components/{useLoad,useSubmit,ErrorMessage,Layout,format}`, `test/{server.tsx,school.test.tsx}`.

## Tasks & Acceptance

**Execution:** (first slice: public apply to office list, migration to screen, then widen)
- [x] `services/school/migrations/versions/0003_joining.py`, `app/models.py` -- families, students, applications, trials, class_groups, offers, enrolments, apply attempts
- [x] `services/school/app/timetable.py` -- the one clash/placement module
- [x] `services/school/app/rules.py` -- age, email, application target rules
- [x] `services/school/app/{apply,family,office}_api.py` (or similar), `main.py` -- endpoints and events
- [x] `services/school/tests/` -- every matrix row; term-wide clash, 30-minute and concurrent-offer cases; access: every new endpoint against anonymous, parent, other parent, teacher
- [x] `services/messages/` -- contacts projection, trial email cs/en, tests (never twice, retried without contact)
- [x] `web/src/` -- `/apply`; family page; office applications (trial, offer, queue, close, withdraw), waiting lists, groups, families (search, add, edit, child, application, left/return); `i18n`; screen tests
- [x] arch spine -- "Joining (set by story 3)": entities, timetable function, endpoints, codes; Contract Index adds `school.trial_invited` and new fields, messages as consumer
- [x] `tickets.py note` for entry 4 -- what lessons/enrolment events must build on

**Acceptance Criteria:**
- Given a visitor in Czech or English, when they apply on `/apply` for a child or themselves, then they see a confirmation, and on the running stack they can request a sign-in link and sign in to their family.
- Given a new application, when the office invites to a trial, then the parent sees it in the family area and one email file in their language appears in the outbox.
- Given an open offer, when the parent accepts, then the family area shows the place from the start date; when they decline, the same slot can be offered to another family.
- Given a full group, when the office queues two applications, then the waiting list shows them in application order, and after a place frees the office sees who is first.
- Given a signed-in parent, when they open the family area, then they see and can edit only their own contacts, language, children, consent, and see their applications and offers.
- Given the office, when it searches families, adds one by hand or marks one left, then the list and detail show it.

## Implementation Notes

Choices made where the plan was silent:
- Whoever applies for themselves must be 18 or older (422 `invalid_request`, field `birth_date`).
- The office cannot invite, offer, queue or add an application for a family that has left: 409 `family_left` (new code, cs and en). The public form still takes its application.
- Trials are for `new` or `waiting` applications; close is for `new` or `waiting` (an open offer is withdrawn first).
- A trial joins a group only if the application is for that group's course.
- A group slot is checked on the lesson dates from today to term end (none left: `start_date_invalid`); a group offer's term must be the group's (`start_date_invalid`).
- A new trial cancels earlier trials still ahead; past ones stay recorded.
- Availability slots that touch count as one.
- Extra codes beside the matrix: `family_not_found`, `student_not_found`, `application_not_found`, `group_not_found`, `term_not_found`.
- Family search ignores case and accents. Apply attempts are deleted by an hourly job.
- Endpoints live in `apply_api.py`, `family_api.py`, `office_api.py`, with `forms.py` and `joining.py`; the web client is `api/joining.ts`.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 5 findings — high 0, medium 0, low 5, false 0, maybe-false 0
- findings:
  - `[low]` `[patch]` Applied and left dates could show a day early — confirmed: UTC moments were cut with `slice(0, 10)`. Added `formatMomentDate` (Europe/Prague) and used it in both places.
  - `[low]` `[reject]` The 18-year rule for "applying for oneself" is checked only on the public form — true, but the office or parent would have to enter a child's birth date for an adult on purpose or by typo, no behaviour depends on it, and the fix adds guards to three endpoints.
  - `[low]` `[patch]` A child could be added to a family that left — confirmed: `add_child` lacked `must_be_active` although the spine forbids it. Added the call, hid the form, asserted the refusal.
  - `[low]` `[patch]` A signed-in parent was told after applying to request a sign-in link — confirmed in `ApplyPage.tsx`. New text `apply.sentSignedIn` (cs, en).
  - `[low]` `[patch]` The family page kept old free-place counts after an offer, withdrawal or leaving — confirmed: only the detail was reloaded. It now reloads the setup data too.

## Design Notes

**Entities.** `families` (name, parent_name, email lower-case and unique, phone, language, address, status active/left, left_at, version; a new family's name = parent_name). `students` (family, name, birth_date, adult_self, photo_consent default false). `applications` (student, `instrument` xor `course_id` (group), optional `minutes`, `days` weekdays, `times` text, `experience` text, status `new|waiting|offered|accepted|closed`, created_at; queue order = created_at). `trials` (application, date, start, minutes, teacher, room, cancelled). `class_groups` (group course, term, teacher, room, weekday, start, minutes copied from the course). `offers` (application, course, term, group?, teacher, room, weekday, start, minutes, start_date, status `open|accepted|declined|withdrawn`, whether the application was waiting). `enrolments` (application, student, course, term, group?, teacher, room, weekday, start, minutes, start_date, status `active|ended`).

**Occupancy.** No lesson rows yet: class groups, open offers, active enrolments and trials are expanded to dated bookings (`rules.lesson_dates` from start date to term end, minus breaks) and compared by date; ranges half open. Members of one class group share its booking, so no teacher/room clash among themselves, but one student twice is `student_busy`. A trial exactly matching a group's date, time, teacher and room joins that group. The offer's term is the first term (of any year) ending on or after the start date.

**Offers** do not expire (A17). Accept does not re-check: the offer has held the slot.

**Events.** `school.place_offered` adds `offer_id, start_date`; `school.trial_invited` `{trial_id, family_id, student_name, course_name, teacher_name, starts_at, minutes, room, building}`; `course_name` is in the family's language (instrument name when no course).

**Public endpoints:** `GET /apply/options`, `POST /apply` only.

## Verification

**Commands:**
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy
- walk script through the gateway, run inside a container of project `songthrush-bmad` -- expected: apply, sign in by emailed link, trial email file, offer, accept, full group queue

## Auto Run Result

Status: built

**Summary.** Public application on `/apply` (cs/en); families, children, trials, group slots, offers, enrolments and the waiting list in `school`; one placement and clash module; the trial email in `messages`; family area and office screens.

**Files changed.**
- `services/school/app/timetable.py` -- the one placement and clash module (AD-8).
- `services/school/app/{apply_api,family_api,office_api,forms,joining}.py` -- public, parent and office endpoints and what they share.
- `services/school/app/{models,rules,jobs,main}.py`, `migrations/versions/0003_joining.py` -- tables, family rules, cleanup of apply attempts.
- `services/school/tests/` -- apply, families, placing, timetable and access tests.
- `services/messages/` -- contacts projection (migration `0002`), trial email in cs and en, tests.
- `web/src/` -- apply page, family page, office screens under `areas/joining/`, `api/joining.ts`, texts, screen tests.
- Architecture spine -- "Joining (set by story 3)" and the Contract Index.
- `tickets/story-timetable-lessons-attendance.md` -- one note for ticket 4.

**Review (quick).** 5 findings, all low. 4 patched (dates in Prague time, child added to a left family, confirmation text for a signed-in parent, stale group counts). 1 rejected: the 18-year rule is not enforced outside the public form (needs a deliberate or mistyped birth date, nothing depends on it, the fix adds guards in three places). 0 deferred.

**Follow-up review recommended:** no. Patched: high 0, medium 0, low 4.

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 134, billing 1, messages 13, web 72 (with typecheck), gateway 7 -- all passed.
- `docker compose up -d --build --wait`: all healthy; then `docker compose down`.
- Walk script through the gateway, run inside the `messages` container: apply, sign in by emailed link, one trial email each in cs and en, offer, clash refusal, decline, accept, full group, queue order, freed place, parent edits, office search and add by hand, teacher refused -- all passed. Logs of school, messages and identity showed no errors.

**Choices for the owners to confirm.**
- Applying for oneself needs an age of 18.
- The office cannot invite, offer, queue or add anything for a family that has left; the public form still accepts its application.
- A new family's name is the parent's name; a parent cannot take another family's email.

**Residual risks.**
- No browser was used: layout and phone use are unverified; screens are tested in jsdom only, and the stack walk used the API.
- The four review patches have no new web tests (the left-family refusal has an API test).
- A trial that joins a full group does not re-check room capacity.
- Later changes to breaks, opening hours, availability, rooms or teachers do not re-check what is already placed.
- A scheduled trial counts as the student's own booking, so an offer for the same time from that day is refused.
- No database exclusion constraint backs the clash check yet; it relies on the advisory lock (lessons arrive in ticket 4).
- `school.place_offered` is published only; its email is ticket 7.
- `README.md` was not updated.
- The `songthrush-bmad` volumes hold walk data, including `walk-director@school.test` with a test password; walk emails are in the git-ignored `data/outbox/`.
- Sandbox: the implementer reported that some of its unsandboxed commands were more than a bare docker or `test.sh` call (`export` lines, a loop, output filtering and redirects, a script fed on stdin), and that one `docker compose ls` listed other projects' names. It reported touching none of them.
- Subagents ran in the background: the host offers no blocking launch.
