---
title: 'The office and director set up the school'
type: feature
ticket: '2'
created: '2026-12-03'
status: built
baseline_revision: '47bcd8edec8b6d160cf7f366222b905531ada4bc'
route: 'full'
route_source: 'auto'
risk: 'medium'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-school-setup.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** school is an empty skeleton: no school year, rooms, courses, prices or teachers exist, so nothing can be applied for or scheduled.

**Approach:** Add setup data, rules, API and teacher projection to `services/school`, and its screens to the office, director and teacher areas of the web.

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and "Conventions (set by story 1)" are binding; extensions are written into the spine.
- Domain rules are pure functions in `services/school/app/rules.py` with direct tests; API tests cover roles and ownership.
- Only the director changes prices. Teachers and parents change nothing, except a teacher's own availability.
- Money is integer whole CZK. School dates and times are Prague wall-clock `date` / `time`.
- Piano needs a room with a piano or grand piano; drums only a room with a drum kit; a group needs capacity >= its size limit.
- Staff screens Czech, usable on a phone; destructive actions ask first; every new error code has cs and en text.

**Never:** families, applications, offers, waiting list, weekly slots of groups (ticket 3); lessons, enrolments, attendance, clash/travel checks, re-dating lessons after a calendar change (ticket 4); invoices, rates (5, 6); messages (7); concerts (8); sample data (9). No new events published. No invented size limits or age ranges.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| New year | name, two terms | saved; each term lists teaching dates | terms reversed, overlapping or year span > 400 days: 422 `terms_invalid`; name used: 409 `year_exists`; overlaps another year: 409 `year_overlap` |
| Free days | holidays, breaks | Mon-Sat dates (and other weekdays a building opens) minus 1.1, 1.5, 8.5, 5.7, 6.7, 28.9, 28.10, 17.11, 24-26.12, Good Friday, Easter Monday, and break days | break reversed or outside the year: 422 `break_invalid`; editing terms so a break falls outside: same |
| Building, room | hours per weekday; capacity, equipment | saved and editable | opens >= closes or weekday twice: 422 `hours_invalid`; duplicate building name, or room name in a building: 409 `name_taken`; capacity < 1: 422 `invalid_request` |
| Prices | director: three lengths and seven groups for a year | all 21 individual courses carry the price of their length; unset stays "not set" | office/teacher/parent: 403; price <= 0: 422 `invalid_request` |
| Copy prices | year with an earlier priced year | prices of the latest earlier priced year replace this year's | none earlier: 409 `no_previous_prices` |
| Group course | office sets names, duration, size limit, ages | saved | min age > max age: 422 `course_invalid`; individual course: 404 `course_not_found` |
| Teacher event | `identity.account_changed`, role teacher | profile created / updated by higher version; deactivated shows inactive | other roles, old or repeated version: ignored |
| Instruments | office sets a subset of the seven | saved | teacher: 403 |
| Availability | teacher (own) or office: building, weekday, from, to | whole list replaced | outside opening hours: 422 `availability_outside_hours`; overlap in same building and weekday: 422 `availability_overlap`; from >= to: 422 `hours_invalid`; another teacher: 403; no profile: 404 `teacher_not_found` |

</intent-contract>

## Code Map

- `services/school/app/{main,config,api,handlers,jobs,cli}.py` -- skeleton; `api.router` empty, `SUBSCRIPTIONS` empty. No jobs needed. `models.py` is only mentioned in the spine: create it (and `rules.py`).
- `services/school/migrations/versions/0001_initial.py` -- outbox/inbox, frozen; add `0002_setup.py` spelling out tables (no model imports).
- `services/school/tests/test_smoke.py` -- keep; follow `services/identity/tests/conftest.py` for fixtures (`testing.fresh_database`, `clean_tables`, `headers`, `envelope`, `deliver`). `clean_tables` truncates the seeded course catalogue too: fixtures must keep or restore it.
- `services/identity/app/{api,models,handlers}.py` -- patterns for routes (`require`, `SessionDep`, `ApiError`), models (`Base`, `UuidPk`), versioned handler. `services/identity/app/service.py::announce` is the event: `account_id,email,name,role,family_id,active,version`. Do not change identity.
- `libs/common/songthrush_common/` -- reuse as is; no change expected. `require("office")` admits director; `require("director")` does not admit office.
- `web/src/App.tsx`, `areas/{office,director,teacher}/*Area.tsx`, `components/{Layout,ErrorMessage,Welcome}.tsx`, `api/{client,identity}.ts`, `i18n/{cs,en}.ts`, `styles.css`, `areas/accounts/AccountsPage.tsx` (screen pattern), `test/server.tsx` + `accounts.test.tsx` (test pattern).
- `compose.yaml`, `compose.test.yaml`, `gateway/`, `scripts/test.sh` -- already cover school; no change.

## Tasks & Acceptance

**Execution:** (first slice: school year with teaching dates, migration to office screen, before widening)
- [x] `services/school/app/rules.py` -- holidays, Easter, teaching/lesson dates, term and break checks, hours and availability checks, room suitability -- pure, reused by tickets 3-4
- [x] `services/school/app/models.py`, `migrations/versions/0002_setup.py` -- years, terms, breaks, buildings, opening hours, rooms, courses (catalogue seeded), prices, teachers, availability
- [x] `services/school/app/api.py` -- endpoints of Design Notes
- [x] `services/school/app/handlers.py` -- teacher projection from `identity.account_changed`
- [x] `services/school/tests/` -- every matrix row; every unsafe route refused to anonymous, parent, teacher (own availability excepted); room suitability; D10 calendar as an example
- [x] `web/src/api/school.ts`, `areas/{year,buildings,courses,teachers}/`, area files, `i18n/{cs,en}.ts`, `styles.css` -- screens
- [x] `web/src/test/` -- screen tests: year entry and dates, building/room save, director prices and copy, office sees prices read-only, teacher availability, refusal shown in words
- [x] `_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md` -- add "School setup (set by story 2)": entities, endpoints, codes, rules later tickets reuse

**Acceptance Criteria:**
- Given the office in the browser, when it enters a school year with two terms and breaks, then each term shows every teaching date without holidays and breaks.
- Given the office, when it enters a building with opening hours and rooms with capacity and equipment, then they are listed and can be changed.
- Given the director, when prices are saved for a year, then the office sees them but cannot change them, and a new year can copy them.
- Given a teacher account created in identity on the running stack, when the event arrives, then the office sees the profile, sets instruments, and the teacher enters availability within opening hours.
- Given a teacher or parent, when they send any setup change through the gateway, then they get 403 `forbidden` (the teacher's own availability excepted).

## Implementation Notes

Choices made where the plan was silent:
- A group course with no size limit suits no room (`room_suits`).
- Catalogue Czech name of Little Songbirds is "Zpěváčci"; the office can rename it.
- Extra codes: `year_not_found`, `break_not_found`, `building_not_found`, `room_not_found`, `course_not_found`, `teacher_not_found`.
- `GET /teachers` marks each availability entry with `outside_hours`; times must be whole minutes.
- Names are unique as typed after trimming (case-sensitive).
- Web asks before deleting a break, copying prices and removing a saved availability time.
- The "nothing else here yet" line of the start page now shows in the family area only.
- One note for ticket 3 added with `tickets.py note` (room, hours and availability checks; unset group limits; group attributes not per year).

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 4 findings — high 0, medium 0, low 4, false 0, maybe-false 0
- findings:
  - `[low]` `[patch]` The 400-day limit accepted a 401-day year — confirmed: `terms_valid` compared a date difference although ranges include both ends. Days are now counted inclusively; boundary tests corrected.
  - `[low]` `[patch]` `error.hours_invalid` told a teacher a day may be entered only once — confirmed: availability returns the same code and allows several times a day. cs and en reworded.
  - `[low]` `[patch]` "Prices were copied" stayed after an edit or a failed save — confirmed: it hung on the copy counter. Now cleared on any edit or save; a test assertion added for the edit.
  - `[low]` `[patch]` `ranges_overlap` and `holidays_between` had no direct test — confirmed against `test_rules.py`. Direct tests added, with the shared-day and day-after cases.

## Design Notes

**API** (behind `/api/school`; "office" includes director). Read = office or teacher.
- `GET /years` (read; with terms, breaks, and per term `teaching_dates`, `holidays`), `POST /years`, `PUT /years/{id}` `{name, terms:[{start,end},{start,end}]}` (term ids stay), `POST /years/{id}/breaks` `{name,start,end}`, `DELETE /years/{id}/breaks/{break_id}` (office).
- `GET /buildings` (read; hours and rooms), `POST /buildings`, `PUT /buildings/{id}` `{name, hours:[{weekday 0=Mon,opens,closes}]}`, `POST /buildings/{id}/rooms`, `PUT /rooms/{id}` `{name,capacity,piano,grand_piano,drum_kit,hall}` (office). No delete.
- `GET /courses` (office), `PUT /courses/{id}` (office, group only).
- `GET /years/{id}/prices` (office), `PUT /years/{id}/prices` `{individual:{"30":n|null,"45":..,"60":..}, groups:{course_id:n|null}}` replaces all, `POST /years/{id}/prices/copy` (director).
- `GET /teachers` (office), `GET /teachers/me` (teacher), `PUT /teachers/{id}/instruments` (office), `PUT /teachers/{id}/availability` (office, or the teacher with own id).

**Data.** Course catalogue is reference data in the migration, not sample data: 21 individual (instrument x 30/45/60) and 7 groups (theory 1-4 45 min, Little Songbirds 45 min ages 4-6, two ensembles 60 min), each with `name_cs`, `name_en`; size limit and ages are null ("not set") until the office fills them, since IDEA.md gives none. Prices are one row per year and course; the API writes individual ones by length only. Teacher id = account id. Instrument codes: `piano violin cello guitar flute drums singing`.

**Calendar.** Teaching dates are computed, never stored. Exactly two terms per year.

**Hours shrinking.** Changing opening hours does not delete availability; the screens mark entries now outside, saving them again is refused, and ticket 3's placement checks both (AD-8).

## Verification

**Commands:**
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy
- curl walk through the gateway of the acceptance criteria -- expected: matrix behaviour

## Auto Run Result

Status: built

**Summary.** School setup in `school` and the web: school years with two terms, breaks and computed teaching dates; buildings with opening hours, rooms with equipment; the course catalogue with per-year prices (director only, copyable); teacher profiles from identity events, instruments and availability.

**Files changed.**
- `services/school/app/rules.py` -- calendar, holidays, hours, availability and room rules.
- `services/school/app/{models,api,handlers}.py`, `migrations/versions/0002_setup.py` -- tables with the seeded catalogue, endpoints, teacher projection.
- `services/school/tests/` -- rule, API, access and event tests.
- `web/src/areas/{year,buildings,courses,teachers}/`, `api/school.ts`, area files, `components/`, `i18n/`, `styles.css`, `test/school.test.tsx` -- screens and tests.
- Architecture spine -- "School setup (set by story 2)".
- `tickets/story-joining.md` -- one note for ticket 3.

**Review (quick).** 4 findings, all low, all patched (400-day limit off by one, misleading hours message, stale "prices copied" notice, two rules without direct tests). 0 deferred, 0 rejected.

**Follow-up review recommended:** no. Patched: high 0, medium 0, low 4.

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 70, billing 1, messages 8, web 55, gateway 7 -- all passed. An earlier run failed in school, billing and messages only because the container daemon stopped answering for some minutes.
- `docker compose up -d --build --wait` succeeded; then `docker compose down`.
- Scripted walk through the gateway: director, office and teacher; year, break, holidays, building, room, prices, teacher profile, instruments, availability; refusals 403 `forbidden`, 422 `availability_outside_hours`, 403 `csrf_header_missing`, 401.

**Residual risks.**
- No click-through of the flows in a real browser against the running stack; screen actions are tested in jsdom. The implementer took headless Chrome screenshots at 360 px (before the review patches), run outside the command sandbox although only docker commands were cleared for that.
- Teaching dates are shown on the office screen; the teacher area has no term-dates screen (the API allows teachers to read them).
- Group course size limit, duration and ages apply to all years.
- Overlapping breaks are accepted; dates have no sensible-range limit.
- A simultaneous opening-hours change and availability save are not serialised.
- Catalogue Czech name "Zpěváčci" for Little Songbirds is the build's choice.
- `README.md` still describes only the platform and sign-in.
- The `songthrush-bmad` volumes hold walk data, including extra director accounts `walk2-boss@walk.test` and `walk3-boss@walk.test` with passwords used in testing.
- Subagents ran in the background: the host offers no blocking launch.
