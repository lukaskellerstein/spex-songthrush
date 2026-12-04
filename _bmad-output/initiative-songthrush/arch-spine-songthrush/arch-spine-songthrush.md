---
title: Songthrush architecture spine
type: arch-spine
status: final
created: 2026-12-03
sources: [IDEA.md, _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md]
---

# Architecture spine

## Stack and layout

Python 3.13, FastAPI, SQLAlchemy 2 (sync, psycopg 3), Alembic, nats-py (JetStream), pytest. PostgreSQL 17. React 19 + TypeScript + Vite, react-router, plain CSS (no UI kit), Vitest. nginx for gateway and web.

```text
compose.yaml            # `name: songthrush`; everything starts with `docker compose up`
.env.example
libs/common/            # package songthrush_common: shared plumbing only, no domain rules
services/{identity,school,billing,messages}/   # app/, migrations/, tests/, Dockerfile, pyproject.toml
gateway/                # nginx.conf, Dockerfile
web/                    # React app, Dockerfile (static nginx)
ops/backup/             # backup + restore container
ops/seed/               # sample data, fed into the running containers
ops/e2e/                # end-to-end test runner
ops/nats/               # NATS server image and configuration
deploy/k8s/             # kustomize base
scripts/                # test.sh, backup.sh, restore.sh, sample-data.sh
compose.test.yaml       # throwaway test containers (AD-13)
constraints.txt         # pinned Python versions for every image
data/{outbox,backups}/  # bind-mounted, git-ignored
```

Docker build context is the repository root so services can install `libs/common`.

## Decisions

- **AD-1 Boundaries.** One database server container per service (`identity-db`, `school-db`, `billing-db`, `messages-db`), own credentials. No cross-database access, no shared domain models. A service learns about others' data from events (kept as local projections) or, only where listed under "Synchronous calls", an internal HTTP call.
- **AD-2 Gateway.** nginx. `/api/<service>/...` → that service (prefix stripped: services route from `/`); everything else → web. The only published port (`GATEWAY_PORT`, default 8080, bound to 127.0.0.1). `/internal/` paths are never routed from outside.
- **AD-3 Auth.** identity keeps server-side sessions behind an HttpOnly `SameSite=Lax` cookie `st_session` (Secure when `COOKIE_SECURE=true`). The gateway calls identity `/internal/auth` (nginx `auth_request`) for every API request; identity answers with header `X-Internal-Token`, a ≤60 s HS256 JWT `{sub, role, family_id?, name}` signed with `INTERNAL_TOKEN_SECRET` (empty for anonymous). The gateway overwrites any client-sent `X-Internal-Token`. Services verify it with `songthrush_common` dependencies `require(*roles)`. Roles: `parent`, `office`, `director`, `teacher`. Director may do everything office may. Every endpoint declares its roles and checks ownership (parent: own `family_id`; teacher: own students). Public endpoints are listed explicitly.
- **AD-4 CSRF.** Unsafe methods require header `X-Requested-With: songthrush` (common middleware). The card provider callback is the only exemption and is verified by its own signature.
- **AD-5 Events.** JetStream stream `SONGTHRUSH`, subjects `songthrush.<service>.<name>`. Envelope `{id (uuid), type, occurred_at, data}`. Publishing only through a **transactional outbox** table written in the same transaction as the change, drained by a background publisher with `Nats-Msg-Id`. Consuming only through durable consumers with an **inbox** table (event id) committed in the handler's transaction; failures are retried with backoff, never dropped. Projection events carry the **whole current state** of the thing plus a `version` (monotonic per entity) so replays and reordering are harmless.
- **AD-6 Ids and money.** UUID ids across services. Money is integer whole CZK, except bank-row amounts (`Decimal`, 2 places). Division rounds down. Times: timestamps stored UTC (`timestamptz`); school wall-clock rules use `Europe/Prague`. "Now" comes only from `songthrush_common.clock` (overridable in tests).
- **AD-7 Errors.** JSON `{"code": "snake_case", "message": "English for logs", "params": {}}` with 4xx. The web translates `code` (cs/en); a new code needs both translations.
- **AD-8 Timetable integrity.** school stores every lesson as a concrete dated row. All writes that occupy a teacher, room or student go through one function, which takes a transaction advisory lock and checks overlap, 30-minute travel, teacher availability and building hours (weekly lessons and offered make-up times), room equipment and capacity. Exclusion constraints back up overlap for teacher and room.
- **AD-9 Providers.** billing `CardProvider` (fake: hosted test page served by billing under `/api/billing/fakecard/`, HMAC-signed callback). messages `EmailSender` and `SmsSender` (file implementations writing one file per message into `/outbox/email/`, `/outbox/sms/`). Chosen by env var.
- **AD-10 Jobs.** Each service runs its own daily/periodic jobs in an in-process scheduler thread guarded by a Postgres advisory lock; every job is idempotent and also runnable by CLI (`python -m app.cli <job>`). Services run one replica.
- **AD-11 Web.** One SPA. Route areas by role: public (`/apply`, `/signin`), `/family`, `/teacher`, `/office`, `/director`. A typed fetch client adds the CSRF header. i18n via one dictionary per language; staff areas Czech only, parent and public areas cs/en with a switch. Usable on a phone. Forms show server errors in plain words; destructive actions ask first.
- **AD-12 Ops.** Containers run non-root where the image allows, have healthchecks and `restart: unless-stopped`; databases on named volumes. Secrets from env with development defaults so a clean checkout starts. `docker compose up` never loads sample data. Migrations run at service start.
- **AD-13 Tests.** `scripts/test.sh [identity|school|billing|messages|common|web|gateway|backup|e2e]` runs tests in containers against throwaway Postgres; no argument runs all unit/integration suites (also `backup`), not `e2e`. Domain rules are pure functions with direct tests; API tests cover role and ownership checks.

## Contract Index: events (publisher → consumers)

| Event | Data (all carry `version` where it is a projection) | Consumers |
|---|---|---|
| identity.account_changed | account_id, email, name, role, family_id?, active, version | school (teachers), billing (teachers' names), messages |
| identity.signin_link_requested | family_id, email, name, language, url, expires_at | messages |
| school.family_changed | family_id, name, parent_name, email, phone, language, address, status(active/left), version | identity (creates/updates parent account), billing, messages |
| school.family_erased | family_id | identity, billing, messages |
| school.enrolment_changed | end_date? (only on an ended placement: first day without lessons), enrolment_id, family_id, student_id, student_name, term_id, term_name, year_name, term_number(1/2), term_start, term_end, course_id, course_name, course_name_cs, course_name_en, kind(individual/group), instrument? (individual only), teacher_id, term_price (null while not set), lessons_total, lessons_billable, status(active/ended), version | billing, messages |
| school.refund_due | refund_id, lesson_id, family_id, student_name, course_name, course_name_cs, course_name_en, lesson_date, amount, term_id, enrolment_id | billing |
| school.term_changed | term_id, year_name, number(1/2), start, end, version (published when a year is saved and by `sync-lessons`, only when it differs from what was last published) | billing |
| school.place_offered | offer_id, family_id, student_name, course_name, teacher_name, weekday, time, start_date, room, building | messages |
| school.trial_invited | trial_id, family_id, student_name, course_name, teacher_name, starts_at, minutes, room, building | messages |
| school.lesson_cancelled | lesson_id, families[{family_id, student_name, course_name}], starts_at, teacher_name, same_day | messages |
| school.lesson_moved | lesson_id (the new lesson), families[{family_id, student_name, course_name}], old_starts_at, new_starts_at, room, building | messages |
| school.makeup_booked | family_id, student_name, teacher_name, starts_at, room, building | messages |
| school.lesson_restored | lesson_id, families[{family_id, student_name, course_name}], starts_at, teacher_name | messages |
| school.placement_changed | change(moved/ended), families[{family_id, student_name, course_name, end_date? (only when a move changed it)}], from (date), teacher_name, weekday, time, room, building | messages |
| school.reenrolment_opened | families[{family_id, student_name, course_name}], deadline (date) | messages |
| billing.invoice_issued | invoice_id, number, family_id, total, due_date, variable_symbol, term_name, account_name, account_number, lines[{kind(course/discount/money_back/rent/deposit), student_name, course_name (empty on discount; the instrument on rent and deposit), lesson_date (money_back only), amount (signed)}], card (bool; absent = true), school_address?, school_company_id? (only when set) | messages |
| billing.reminder_due | invoice_id, number, family_id, total, outstanding (decimal string), due_date, variable_symbol, account_name, account_number, card (bool; absent = true) | messages |
| billing.family_block_changed | family_id, blocked, version | school |

Values: ids are UUID strings, times ISO 8601 with offset, `weekday` 0 is Monday, `time` is `HH:MM` Prague wall-clock, `course_name` is in the family's language (the instrument's name when there is no course; on rent and deposit lines the instrument with size and number), `language` is `cs` or `en`, `family_id` of `identity.account_changed` is null for staff. identity names a parent account `parent_name` (else `name`), applies only a higher `version`, and keeps the account active when `status` is `left`.

## Synchronous calls (internal network, `/internal/...`, authorised by a service JWT `role=service`)

| Caller → callee | Purpose |
|---|---|
| gateway → identity `/internal/auth` | session check |
| billing → school `POST /internal/months/{YYYY-MM}/close` | atomically refuse if any lesson is unmarked, else lock the month and return its lessons (teacher, kind, minutes, status; shape under "Lessons"). Idempotent |
| billing → school `GET /internal/months/{YYYY-MM}` | the same refusals and shape as close, locks nothing |
| school → identity, billing, messages `GET /internal/families/{id}/export` | personal data download: each answers a JSON object of lists, one per kind of row, of that family only |

The exception to the service JWT is gateway → identity `/internal/auth`: it is public and authorised by the session cookie.

The build may add event fields; it must update this table when it does.

## Entity ownership

identity: accounts, sessions, sign-in links. school: school years, terms, breaks, buildings, rooms, courses and prices per school year, teachers, availability, families, students, applications, offers, enrolments, lessons, attendance, make-up offers and entitlements, concerts, month locks. billing: invoices, payments, bank rows, credits, instruments, rentals, teacher rates, closed months. messages: contacts, enrolments and teachers projections, preferences, sent log, bulk emails.

## Conventions (set by story 1)

**Service shape.** `services/<name>/app/{main,config,models,api,handlers,jobs,cli}.py`, rules as pure functions in `app/rules.py`, `migrations/{env.py,versions/NNNN_name.py}`, `tests/`. `app.main.build_app(settings=None)` is the uvicorn factory and calls `songthrush_common.app.create_app(settings, routers=, subscriptions=, jobs=, csrf_exempt=)`. Services route from `/`.

**songthrush_common** (shared plumbing, no domain rules):

- `config.Settings`: each service subclasses it and sets `service_name`. Fields come from the environment: `DATABASE_URL`, `NATS_URL`, `INTERNAL_TOKEN_SECRET`, `COOKIE_SECURE`, `PUBLIC_URL`, `MIGRATIONS_DIR`.
- `db`: `Base`, `UuidPk`, `Database(url).session()` (one transaction), `advisory_xact_lock`. In endpoints use `session: SessionDep`; it commits before the response is sent. A change that must be kept although the request is refused uses its own `request.app.state.db.session()` and raises after it.
- Migrations: revision `0001` calls `migrations.create_outbox_inbox(op)`, which is frozen. Migrations spell out their tables; they do not import models.
- `auth`: every endpoint depends on at least one of `require(*roles)` (returns `Principal(id, role, name, family_id)`; `"office"` admits the director), `require_service`, `public`; otherwise the app does not start. If it declares several, all of them apply. Ownership checks are the endpoint's job. Only API routes can be added (no mounts, no websockets); `/docs` and `/openapi.json` are off.
- `errors.ApiError(status, code, message, **params)`. Invalid input is `422 invalid_request` with `params.fields`, never echoing values. Codes already used: `not_signed_in`, `forbidden`, `csrf_header_missing`, `not_found`, `method_not_allowed`, `invalid_request`, `request_too_large`, `request_failed`, `internal_error`, `service_unavailable`, `service_timeout`, `invalid_credentials`, `too_many_attempts`, `link_invalid`, `email_taken`, `password_too_short`, `account_not_found`.
- `app.UNFINISHED_RESTORE`, `app.restore_unfinished(db)`: a database commented `songthrush:unfinished-restore` stops the service from starting (before migrations) and makes `/health` answer 503 `{"status":"restore_unfinished"}`. CLI commands still run.
- `outbox.publish(session, type, data)`; `consumer.Subscription(type, handler(session, envelope))`, at most one per event type in a service. A handler does not commit; raising rolls back and the event is redelivered (1 s doubling to 60 s, without limit). Effects outside the database must be safe to repeat (derive names or keys from `envelope.id`). The exception text is not logged.
- `scheduler.Job(name, fn(session), every=... | daily_at=...)` (`daily_at` is Prague time and runs once on a later start the same day). `python -m app.cli <job>` runs a job; `cli.Command` adds other commands.
- `client.ServiceClient(base_url, settings)` for `/internal/...` calls; the token names the caller by `settings.service_name`.
- `clock.now()` (UTC) and `clock.today()` (Prague) are the only "now"; no `datetime.now()` or SQL `now()`.
- `testing`: `fresh_database`, `clean_tables`, `headers(role, ...)`, `published`, `envelope`, `deliver`.

**Gateway.** `X-Internal-Token` and `X-Real-IP` are set by the gateway on every API request; rate limits use `X-Real-IP`. Its DNS resolver comes from the container's `/etc/resolv.conf`. Request bodies are limited to 5 MB, and an upstream may take `GATEWAY_READ_TIMEOUT` (default 60s) to answer. A new service needs an upstream in `gateway/templates/upstreams.conf.template` and a location in `gateway/nginx.conf`.

**Runtime.** `GET /health` (public, database only) is every service's healthcheck; a service starts and stays healthy without NATS. NATS runs from `ops/nats/` with JetStream on a volume, synced on every write; stream `SONGTHRUSH` has no limits. The bind mounts are `data/backups` → `/backups` in backup (see Operations) and `data/outbox` → `/outbox` in messages, which starts as root to own it and then drops to `app` (so use `docker compose exec -u app messages ...` for commands that write there).

**Identity.** `POST /me/password` `{current, password}` -> 204 (office, director, teacher; a parent 403): 422 `password_too_short`, 401 `invalid_credentials`, 429 `too_many_attempts`; failures count against the password sign-in limits of the account's email and the address; on success every session of the account ends and this browser gets a new one. Cookie sessions last 12 h (staff) and 30 days (parent), without extension. Rate limits count failed password attempts and accepted link requests in a sliding 15 minutes (a refused 429 request is not counted). The cleanup job also deletes sent `identity.signin_link_requested` outbox rows once their link has expired. Link `{PUBLIC_URL}/signin/link#token=...`; the page signs in on a button press. A link request for an address shared by several parent accounts sends one link per family. Roles manage: director → office, teacher; office → teacher.

**Messages.** `EmailSender.send(Email)` is idempotent by `Email.id`; the file sender writes `/outbox/email/<time>-<id>.eml`, UTF-8, 8bit. `SmsSender.send(Sms)` likewise, writing `/outbox/sms/<time>-<id>.txt` (`To: <number>`, a blank line, the text).

**Web menu** (`components/Layout`). An area gives flat links, or groups of them (the office): groups open one at a time, close on a link, Escape or a click outside, and below 62rem the whole menu is behind a "Menu" button. A new office page goes into a group. A teacher's `/teacher/year` reads `GET /years`.

**Web.** `web/src/{api,i18n,auth,components,areas/<area>}`. API calls go through `api/client.ts`. `i18n/cs.ts` defines the keys and `en.ts` must satisfy them by type; an error code is the key `error.<code>`. Staff areas are wrapped in `CzechOnly`; guards are `RequireRole`. A new screen is a route inside its area.

**Tests.** `compose.test.yaml` holds only `test-*` services on their own network, under the app's project name; never use `--remove-orphans`. Python tests create their database on the throwaway server. A new suite is a service there and a name in `scripts/test.sh`. The `gateway` suite (`gateway/tests/`) runs the real gateway image against a stub; a change to routing extends it.

## School setup (set by story 2)

**Entities** (`school`, migration `0002`): `school_years` (unique name; years never overlap, first day of term 1 to last day of term 2), `terms` (exactly two, `number` 1 and 2; ids survive editing), `breaks` (inside the year), `buildings` (unique name), `opening_hours` (at most one range per building and weekday), `rooms` (name unique in its building; `capacity`, `piano`, `grand_piano`, `drum_kit`, `hall`), `courses`, `prices` (one row per year and course, whole CZK; no row = not set), `teachers` (projection of `identity.account_changed` for role `teacher`, id = account id, by higher `version`; `instruments` are school's own), `availability` (teacher, building, weekday, from, to). Buildings and rooms are not deleted.

**Course catalogue** is reference data of the migration with fixed ids: 21 `individual` courses (instrument x 30/45/60 min) and 7 `group` courses (music theory 1-4 and Little Songbirds ages 4-6, 45 min; two ensembles, 60 min), each with `name_cs`, `name_en`. The office edits group courses only; their size limit and ages stay null ("not set") until entered. Instrument codes: `piano violin cello guitar flute drums singing`. Individual prices are written by length only, so all instruments of a length have the same price.

**Values.** Weekdays are 0 (Monday) to 6. School dates are `date`, times of day are whole-minute Prague wall-clock `time`, written `HH:MM`. Date ranges include both ends; time ranges are half open (touching ones do not overlap).

**Rules to reuse** (`services/school/app/rules.py`):

- Teaching dates are computed, never stored: Monday to Saturday, plus any other weekday on which some building opens, minus Czech public holidays (1.1, 1.5, 8.5, 5.7, 6.7, 28.9, 28.10, 17.11, 24-26.12, Good Friday, Easter Monday) and the year's breaks (`teaching_dates`). The dates of one weekly lesson: `lesson_dates(start, end, weekday, breaks)`.
- `within_hours` and `availability_problem`. Changing opening hours keeps availability; entries now outside are reported as `outside_hours` and cannot be saved again. Placing a lesson must check both the teacher's availability and the building's hours (AD-8).
- `room_suits(course, room)`: piano needs a piano or grand piano; drums need a drum kit; a group needs `capacity >= size_limit`, and a group without a size limit suits no room.

**Endpoints** (behind `/api/school`; "office" includes the director; parents have none):

| Endpoint | Roles |
|---|---|
| `GET /years` (terms with `teaching_dates`, `holidays`; breaks), `GET /buildings` (hours, rooms) | office, teacher |
| `POST /years`, `PUT /years/{id}` `{name, terms:[{start,end} x2]}`; `POST /years/{id}/breaks` `{name,start,end}`; `DELETE /years/{id}/breaks/{break_id}` | office |
| `POST /buildings` `{name}`, `PUT /buildings/{id}` `{name, hours:[{weekday,opens,closes}]}`; `POST /buildings/{id}/rooms`, `PUT /rooms/{id}` `{name,capacity,piano,grand_piano,drum_kit,hall}` | office |
| `GET /courses`; `PUT /courses/{id}` `{name_cs,name_en,minutes,size_limit,min_age,max_age}` (group only) | office |
| `GET /years/{id}/prices` | office |
| `PUT /years/{id}/prices` `{individual:{"30","45","60"}, groups:{course_id}}` (replaces all; null or missing = not set); `POST /years/{id}/prices/copy` (from the latest earlier priced year) | director |
| `GET /teachers`; `PUT /teachers/{id}/instruments` `{instruments:[]}` | office |
| `GET /teachers/me` | teacher |
| `PUT /teachers/{id}/availability` `{availability:[{building_id,weekday,from,to}]}` (replaces all) | office; teacher with own id |

**Codes:** `terms_invalid`, `break_invalid`, `hours_invalid`, `course_invalid`, `availability_outside_hours`, `availability_overlap` (422); `year_exists`, `year_overlap`, `name_taken`, `no_previous_prices` (409); `year_not_found`, `break_not_found`, `building_not_found`, `room_not_found`, `course_not_found`, `teacher_not_found` (404).

## Joining (set by story 3)

**Entities** (`school`, migration `0003`): `families` (name, parent_name, email lower-case and unique, phone, language, address, status active/left, left_at, version; a new family's name is parent_name), `students` (family, name, birth_date, adult_self, photo_consent default false), `applications` (student; `instrument` xor group `course_id`; optional minutes, days, times, experience; status new/waiting/offered/accepted/closed; `created_at` is the queue order), `trials` (application, date, time, minutes, teacher, room, cancelled), `class_groups` (group course, term, teacher, room, weekday, time, minutes), `offers` (application, course, term, group?, teacher, room, weekday, time, minutes, start_date, status open/accepted/declined/withdrawn, was_waiting; one open offer per application), `enrolments` (application, student, course, term, group?, teacher, room, weekday, time, minutes, start_date, status active/ended), `apply_attempts` (rate limit, forgotten by the job `forget-apply-attempts`).

**Placement** (`services/school/app/timetable.py`, AD-8): everything that occupies a teacher, room or student calls `place(session, needs, teacher_id, room_id, start, minutes, dates, ...)` before writing, in the same transaction. It takes the advisory lock `school:timetable`, then checks teacher (active, teaches the instrument), room (`rules.room_suits`), opening hours, availability (touching slots count as one), then overlap and the 30-minute building move (teacher and student), date by date. Its checks are pure (`placement_problem`, `clashes`, `first_clash`, `joined_group`). Changes of application, offer and family-left state take the same lock first (`timetable.lock`). What `_bookings` reads is listed under "Lessons".

**Occupancy.** See "Lessons". Members of one class group share its booking (no teacher or room clash among them; one student twice is `student_busy`). A trial for a group course at exactly that group's date, time, teacher and room joins it. An offer's term is the first term (of any year) ending on or after the start date. Offers do not expire (A17); accepting does not run placement again (it makes the lessons, which only skips a date that clashes).

**Rules.** Applications change: new/waiting -> trial (no state change), offered, closed; new/closed -> waiting; offered -> accepted, closed (declined), or back to new/waiting (withdrawn). Nothing is queued, offered, invited or added by the office for a family that has left; the public form still takes its application and changes nothing about the family. Whoever applies for themselves is at least 18. Marking left withdraws open offers, closes open applications, ends enrolments and cancels future trials. Each enrolment it ends gets an `end_date`: today, or tomorrow if today's lesson of it has started; an earlier one stays (`placement.first_day_without`). Migration `0008` gives ended enrolments of families still left (not erased) without one the Prague date of `left_at`.

**Endpoints** (behind `/api/school`; "office" includes the director; teachers have none):

| Endpoint | Roles |
|---|---|
| `GET /apply/options`, `POST /apply` (201 `{"status":"received"}` for new and known emails; at most 20 per `X-Real-IP` in 15 min) | public |
| `GET /family`, `PUT /family` `{parent_name,email,phone,language,address}`, `PUT /family/students/{id}` `{name,birth_date,photo_consent}`, `POST /family/offers/{id}/accept`, `.../decline` | parent, own `family_id` only |
| `GET /applications`; `POST /applications/{id}/trial` `{date,start,minutes,teacher_id,room_id}`; `POST /applications/{id}/offer` `{start_date, group_id}` or `{start_date,course_id,teacher_id,room_id,weekday,start}`; `POST /applications/{id}/queue`, `.../close`; `POST /offers/{id}/withdraw` | office |
| `GET /waiting-lists`; `GET /groups`; `POST /groups` `{course_id,term_id,teacher_id,room_id,weekday,start}`; `DELETE /groups/{id}` | office |
| `GET /families?q=`, `POST /families`, `GET`/`PUT /families/{id}`, `POST /families/{id}/students`, `PUT /students/{id}`, `POST /families/{id}/applications`, `POST /families/{id}/left`, `.../return` | office |

An application row's `enrolment` is the one of the latest term already started, else of the earliest to come; its `changing` is true while a past weekly time lasts beyond today and the start date (the time shown does not apply yet).

**Codes:** `not_teaching_day`, `date_in_past`, `outside_availability`, `outside_hours`, `room_not_suitable`, `teacher_not_suitable`, `start_date_invalid`, `course_mismatch`, `age_not_allowed` (422); `teacher_busy`, `room_busy`, `student_busy`, `application_state`, `group_full`, `group_in_use`, `offer_closed`, `family_email_taken`, `family_left` (409); `family_not_found`, `student_not_found`, `application_not_found`, `offer_not_found`, `group_not_found`, `term_not_found` (404); `too_many_attempts` (429).

**messages** (migration `0002`): `contacts` (family_id, email, parent's name, language, version), fed by `school.family_changed` (higher version only). A handler that needs a contact not yet there raises, so the event is retried.

## Lessons (set by story 4)

**Entities** (`school`, migration `0004`, extension `btree_gist`):

- `lessons`: one row per occupation (a group lesson is one row). `kind` individual/group, `origin` regular/makeup/moved, course, term, group?, enrolment? (individual), teacher, room, `date`, `starts_at`, `minutes`, `status` scheduled/cancelled, `cancelled_by` teacher/school/parent, `cancelled_at`, `source_lesson_id` (make-up: the missed lesson; moved: the cancelled one), `makeup_time_id`. Unique: regular per (enrolment, date) and (group, date); one `moved` per source; one scheduled `makeup` per source. Exclusion constraints: no overlap of scheduled lessons of one teacher or one room.
- `lesson_students` (lesson, student, enrolment, `mark` attended/excused/not_excused or null, `note`, `marked_by` parent/staff, `excused_at`). No lesson without a student. A lesson is marked when it is cancelled or every student has a mark.
- `makeup_times` (status open/booked/withdrawn), `refunds` (one per lesson), `month_locks` (`YYYY-MM`), `family_blocks` (projection of billing, newer `version` wins), `reenrolment_rounds` (next term, deadline), `confirmations` (enrolment, next term, next group?, status pending/confirmed/declined/expired, new enrolment?). `enrolments` gain `lessons_generated`, `event_version`, `published` (last event data).

**Occupancy** (`timetable._bookings`): scheduled lessons; class-group slots (as in force on each date, see "Placement changes") in weeks without a regular row of that group (a cancelled row frees the date); open offers; trials; open make-up times; pending confirmations until their deadline (individual: teacher, room, student; group: student). Pending ones are also seats of the next group. `timetable.place` checks a new time in full; `timetable.clashing_dates` only refuses clashes, for a time already held (lessons of an enrolment, joining a group lesson, restoring).

**Rules for later stories**

- Every lesson write runs under `timetable.lock` (taken before anything is read) and refuses or skips a date in a locked month (INV-3, A10).
- `lessons.cancel(session, lesson, by, note)` is the only way a lesson is cancelled (concerts use it). By teacher or school it publishes `school.lesson_cancelled` and withdraws a make-up time; by parent it reopens the time, without event.
- `lessons.sync(session, enrolment)` makes lessons and `school.enrolment_changed` match an enrolment; idempotent. Called by every change that touches them and by the hourly job `sync-lessons` (also at start: backfill). The first run makes all dates from the start date, later ones only dates not yet started; untouched future regular lessons on days that are no longer teaching days are removed (A15); an ended enrolment loses its future lessons that staff have not marked (a parent's excuse does not keep one), its make-up bookings and its pending confirmation. A week that has a regular lesson already gets no other; a clashing date is not dropped (see "Placement changes", clashes). The event is published only when its data differs. `lessons_total` counts the whole term's calendar, `lessons_billable` from the start date.
- "Started" and "24 hours before" compare real moments (`lesson_rules`).
- Make-up entitlements are derived, never stored: an individual regular lesson cancelled by teacher or school (each one), or marked `excused` (one booking per student, course and term). Not excused, group and make-up lessons give none. A make-up is at an open time of the enrolment's teacher with the same length, at least 24 h ahead, by the term's end; any mark of it uses the entitlement up. A booking whose source stops qualifying is cancelled by school if still ahead. A make-up of a lesson cancelled by teacher or school that is marked `excused` is `released`: it is no booking anywhere, so the entitlement returns (marking it used again cancels a second booking still ahead, else `makeup_booked`).
- Marking a cancelled lesson that has started restores it (one cancelled by the school only by the office, which publishes `school.lesson_restored`), unless it was made up, moved, paid back, its booking was the parent's cancellation, or the time is taken.
- Money back (job `refunds-due`, after the term; billing recomputes the amount from the invoice, see "Invoices and payments"): once per individual lesson cancelled by teacher or school with no make-up that took place: current price of year and course // lessons of the billed weekday (`billing_weekday`, else `weekday`) in the term. Nothing for lessons dated on or after the enrolment's `end_date`. Waits while the make-up is unmarked or the price is unset.
- A bulk cancellation cancels scheduled lessons of the days that staff have not marked (started ones only with `include_started`), cancels the trials not yet started and withdraws open make-up times; refused whole if a month in the range is closed.
- Only a cancelled group lesson is moved, once (to-move list: those of groups with members). A moved lesson and a new make-up time must be ahead, inside a term and on no holiday or break; adding a break withdraws the open make-up times in it.
- Re-enrolment: the previous term is the latest ending before the next starts. Opening (or moving the deadline, inclusive, before the term) makes a pending confirmation for every active enrolment of it, copying group slots; enrolments made during an open round get one too. Confirming makes an enrolment from the term's start, with lessons.

**Jobs:** `sync-lessons` (hourly), `expire-reenrolments` (00:05), `refunds-due` (02:00).

**Terms** (migration `0008`): `terms.event_version`, `published`; `lessons.publish_terms` says `school.term_changed`, from year create/update (under `timetable.lock`) and from `sync-lessons` (backfill).

**Month close** `GET /internal/months/{YYYY-MM}` (checks only) and `POST /internal/months/{YYYY-MM}/close` -> `{month, lessons:[{lesson_id, date, teacher_id, teacher_name, kind, minutes, status held|cancelled}]}`. 409 `month_not_ended`; 409 `month_unmarked` with `params.lessons[{lesson_id, date, start, teacher_id, teacher_name}]`; 422 `invalid_request` for a bad month.

**Endpoints** (behind `/api/school`; "office" includes the director; "teacher" means own only):

| Endpoint | Roles |
|---|---|
| `GET /lessons?from&to&teacher_id&room_id&building_id` (at most 400 days; a teacher from the current school year) | office, teacher |
| `GET /unmarked?teacher_id&room_id&building_id` -> `{total, weeks:[{week, count}]}` (`week` is the Monday, oldest first): started, scheduled lessons with a student without a mark, in months not locked; no lower date for the office, a teacher their own from the current school year | office, teacher |
| `PUT /lessons/{id}/marks` `{students:[{student_id,mark,note?}]}` | office, teacher |
| `POST /lessons/{id}/cancel` `{by: teacher\|school, note?}` (a teacher: started lesson, `by=teacher`) | office, teacher |
| `POST /cancellations` `{from,to,by,teacher_id?,include_started?}` (`by=teacher` needs `teacher_id`) -> `{cancelled,withdrawn,trials,started_skipped}` | office |
| `POST /lessons/{id}/excuse` `{student_id}` (the parent's excuse, same 24 h rule) | office |
| `GET /trials?from&to&teacher_id&room_id&building_id` (filters as for lessons) | office, teacher |
| `GET /attention` -> `{inactive_teacher[], clashes[]}` | office |
| `GET /lessons/to-move`; `POST /lessons/{id}/move` `{date,start,room_id}` | office |
| `GET /teaching/students` (name, parents' phone and email, notes) | teacher |
| `GET /makeup-times`, `POST /makeup-times` `{date,start,minutes,room_id,teacher_id?}`, `DELETE /makeup-times/{id}` | office, teacher |
| `GET /family/lessons` (`{blocked, lessons, entitlements with bookable times}`), `POST /family/lessons/{id}/excuse` `{student_id}`, `POST /family/makeups` `{lesson_id,makeup_time_id}`, `POST /family/makeups/{lesson_id}/cancel` | parent |
| `GET /family/reenrolments`, `POST /family/reenrolments/{enrolment_id}/confirm\|decline` | parent |
| `GET`/`PUT /reenrolments/{term_id}` `{deadline}` (answer has `notified_at`); `POST /reenrolments/{enrolment_id}/confirm\|decline` | office |
| `POST /reenrolments/{term_id}/notify` -> `{families}` | office |
| `POST /enrolments/{id}/change`, `POST /groups/{id}/change` `{from,teacher_id,room_id,weekday,start}` -> `{from,...}`; `POST /enrolments/{id}/end` `{from}` -> `{end_date,...}` | office |

**Codes:** `lesson_not_found`, `makeup_time_not_found`, `reenrolment_not_found` (404); `month_closed`, `lesson_not_started`, `lesson_started`, `already_excused`, `lesson_is_makeup`, `lesson_cancelled`, `makeup_booked`, `booking_cancelled`, `makeup_time_taken`, `too_late`, `no_entitlement`, `family_blocked`, `not_movable`, `reenrolment_closed`, `month_unmarked`, `month_not_ended` (409); `makeup_after_term`, `deadline_invalid`, `no_previous_term`, `range_invalid` (422).

## Placement changes and audit rules (audit batch A)

**Entities** (`school`, migration `0007`): `past_slots` (`enrolment_id` xor `group_id`, `until`, teacher, room, weekday, time), `lesson_clashes` (enrolment, date, code; once per enrolment and date), `enrolments.billing_weekday` (weekday billing counts on, set by the first change) and `end_date` (first day without lessons), `lessons.released` (unique make-up per source counts only unreleased scheduled ones), `reenrolment_rounds.notified_at`.

**Placement** (`app/placement.py`, under `timetable.lock`; slot rules pure in `lesson_rules`):

- The enrolment or group row holds the latest weekly time; the time of a date is the first `past_slots` row with `until` after it, else the row. A group member's time and history are the group's.
- A change keeps the enrolment id, price and counts. Effective date: `from`, if in that week neither the old nor the new day lies before it or has started, else the next Monday. Lessons ahead move within their week by updating their rows; cancelled ones stay. Billing counts and refunds stay on `billing_weekday`.
- With an `end_date`, a billing-weekday date of the term (from the start date) is billed if the lesson of its ISO week is before the `end_date`: the week's regular lesson where it stands (a change leaves a cancelled one on its old day), else by the weekly time in force (`lesson_rules.lesson_day`); without one nothing differs. A change keeps the lesson of the end date's week had exactly if it was (a week whose lesson is cancelled leaves the `end_date` alone): old day a teaching date, `effective <= old day < end_date <= new day` and the new day a teaching date of the term -> `end_date` = new day + 1; `effective <= new day < end_date <= old day` -> `end_date` = new day; else unchanged. A moved `end_date` is on the family's entry of `school.placement_changed`.
- A group change moves the group and its active members, is refused while it has an open offer or a trial ahead, and moves an unused next-term copy if free. Offers into a changed group start no earlier than its latest `until`.
- Ending sets `end_date` (`sync` removes later lessons nobody on the staff has marked); `status` turns `ended` once the date arrives; make-ups of earlier lessons stay; no money back (A6).
- Clashes: a regular date that clashes is made as a lesson cancelled by the school (families told) and recorded in `lesson_clashes`. A group member busy elsewhere while the group's lesson can take place is only recorded.
- Bulk cancellation and a new break cancel trials not yet started and publish `school.lesson_cancelled` (`lesson_id` = trial id).

**Edits of rooms, courses and opening hours** run inside `edits.guarded`: refused with `change_blocked` (`params.lessons[{kind lesson|trial|makeup_time|offer|group|concert, date, weekday, start, teacher, room, course}]`, at most 20, and `params.total`) if they newly break something booked ahead.

**Other rules:** re-enrolment checks the group's age range on the next term's first day; a trial into a group counts seats and that date's trials against min(size limit, room capacity); breaks of a year do not overlap; an accepted offer starts no earlier than today (tomorrow if today's lesson began).

**Codes:** `change_date_invalid` (422); `enrolment_not_found` (404); `enrolment_ended`, `enrolment_in_group`, `nothing_changes`, `no_lessons_left`, `group_has_offers`, `restore_office_only`, `change_blocked`, `break_overlap`, `no_recipients` (409).

## Invoices and payments (set by story 5)

**Modules** (`services/billing/app/`): `rules` (pure), `invoicing` (plan, preview, issue, documents, money back), `payments` (money lock, paid state, bank statement, reminders, block), `card` + `card_page` (provider), `api` (office), `bank_api`, `family_api`, `card_api`.

**Entities** (`billing`, migrations `0002` and `0005`): `terms` (projection of `school.term_changed`, higher `version`; no family data), `money_hold` (at most one row: since when), `enrolments.end_date`, `invoices.school_address` and `school_company_id` ('' when unset), `families`, `enrolments` (projections of school, higher `version` only; `year_name`, `term_number`, `course_name_cs/en` may be missing), `invoices` ((year, seq) and number unique; snapshot of family name, parent name, address, term names, school account), `invoice_lines` (kind course/discount/money_back/rent/deposit; `amount` signed whole CZK, their sum is the total; one course line per enrolment ever), `card_payments` (pending/declined/succeeded), `bank_rows` (state unmatched/matched/assigned/aside; unique `identity`), `payments` (source card/bank, amount `numeric(12,2)`, `undone_at`), `credits` (id = `refund_id`; unique `lesson_id`), `credit_uses` (on an invoice, or repaid when `invoice_id` is null), `reminders` (one per invoice), `family_blocks` (what was last published).

**Rules for later stories**

- Every write of invoices, payments, bank rows, credits and block state takes the advisory lock `billing:money` (`payments.lock`) before it reads anything.
- Invoices and lines are never updated or deleted (trigger `refuse_invoice_change`; the one exception is the ten-year purge, see "Numbers, personal data and concerts"). Numbers `YYYY-NNNN` of the issue year (Prague) are `max(seq)+1` under the lock, given in family-id order in one transaction; variable symbol = number without the dash; due = issue + 14 days.
- Paid is derived: the payments not undone add up to at least the total (a total of 0 is paid; more than the total is possible and shows). Undo sets `undone_at`.
- One invoice builder, `invoicing._plan_family`. An enrolment's charge is `term_price * lessons_billable // lessons_total` while uninvoiced and frozen once on a line. Chargeable while uninvoiced: active, or ended with an `end_date` and `lessons_billable` above 0. The child with the highest course total (tie: lowest student id) pays full; others `a - a*9//10` off each line. A new invoice holds the new course lines and each child's change of discount against the earlier invoices of the same family and term, and is made only if there is a new enrolment and that course part is above 0; then waiting credits go on it, oldest lesson first, never below 0. Rent and deposit lines have their own reason to issue (see "Instruments and pay").
- The terms billing knows are those of `terms` and of its enrolments (the projection wins for dates and names); preview and issue answer 404 `term_not_found` only for a term in neither.
- Money back: the credit is `term_price // lessons_total` of the course line of the event's `enrolment_id`; without such a line, the event's `amount`.
- Hold (after a restore): CLI `hold-reminders` sets `money_hold`. While it is set the `unpaid` job sends no reminder and nothing newly blocks a family (lifting a block still happens and is published). A successful bank file and `POST /hold/clear` remove it.
- Job `forget-bank-words` (daily 04:30): `account_name`, `message` and `note` are blanked on unmatched and aside rows uploaded more than `BANK_WORDS_KEEP_DAYS` ago and on rows paying an erased family's invoice; `assign` to such an invoice blanks at once.
- A family with a chargeable uninvoiced enrolment without a price (`price_not_set`) or without a family projection (`family_unknown`) is skipped whole and listed.
- Money that may have haléře (`paid`, `outstanding`, `owed`, bank amounts) is `Decimal` and a string with 2 places in JSON and events.
- Bank file: the file is the request body; UTF-8 (BOM allowed) else cp1250; header exactly `date;amount;currency;variable_symbol;account_name;message`; blank lines ignored; refused whole with the line (header = 1). A row is identified by its six normalised fields and its occurrence number among equal rows of the file. A row pays by itself only if CZK, its symbol equals an unpaid invoice's and the amount equals that invoice's full total.
- Card (AD-9): `app.state.card` (`CARD_PROVIDER` `fake` or `none`). With `none` it is null: pay answers 409 `card_unavailable`, the fake page and the callback 404 `payment_not_found`, the family's invoice says `card: false` and the events carry `card: false`. With `fake`: Pay reuses the invoice's unsucceeded card payment of the same amount. The fake page posts to itself; the provider then calls `CARD_CALLBACK_URL` with `{payment_id, status succeeded|declined, amount}` and `X-Card-Signature` (hex HMAC-SHA256 of the raw body, `CARD_CALLBACK_SECRET`), with no database transaction open. A success counts once, also if the invoice was paid meanwhile.
- Days: reminder from `due + 7`; unpaid list and block from `due + 30`. Job `unpaid` (daily 06:00, `python -m app.cli unpaid`) sends reminders and refreshes every block; each payment change refreshes that family's block at once. `family_block_changed` is published only on change, with a rising `version`.
- Settings: `SCHOOL_ACCOUNT_NAME`, `SCHOOL_ACCOUNT_NUMBER` (kept on each invoice), `CARD_PROVIDER`, `CARD_CALLBACK_SECRET`, `CARD_CALLBACK_URL`, `SCHOOL_ADDRESS`, `SCHOOL_COMPANY_ID` (kept on each invoice, printed when set), `BANK_WORDS_KEEP_DAYS` (365, at least 1).
- Web: `areas/billing/Document` renders an invoice in a given language (parent: the family's; office: Czech) and is what gets printed (`.no-print` and the header are hidden). An invoice of total 0 shows no payment block. `api()` sends a `file` untouched.

**Endpoints** (behind `/api/billing`; "office" includes the director; teachers have none):

| Endpoint | Roles |
|---|---|
| `GET /terms` (`{term_id, year_name, number, name_cs, name_en, start, end, issue_from}`; the terms billing knows, see above) | office |
| `GET /invoices/preview?term_id=`; `POST /invoices/issue` `{term_id}` -> `{issued, skipped}`; `GET /invoices`, `GET /invoices/{id}` | office |
| `POST /bank/files` (body `text/csv`) -> `{new, known, paid, unmatched}`; `GET /bank/rows`; `POST /bank/rows/{id}/assign` `{invoice_id}`, `.../aside` `{note}`, `.../undo` | office |
| `GET /unpaid`; `GET /credits` (each row has `next_invoice`: an invoice of some term is still to be made for the family, or would be but for missing data); `POST /credits/{id}/repaid` `{note?}` | office |
| `GET /hold` -> `{since}`; `POST /hold/clear` | office |
| `GET /family/invoices`, `GET /family/invoices/{id}` (with `card`), `POST /family/invoices/{id}/pay` -> `{url}` | parent, own `family_id` only |
| `GET /fakecard/{payment_id}` (HTML, cs/en), `POST /fakecard/{payment_id}` `{card_number}` | public |
| `POST /card/callback` (the only CSRF exemption; signature checked) | public |

**Codes:** `bank_file_invalid` with `params.line`, `card_number_unknown` (422); `card_unavailable`, `invoice_paid`, `bank_row_state`, `bank_row_not_assignable`, `credit_used`, `payment_outdated` (409); `invoice_not_found`, `bank_row_not_found`, `credit_not_found`, `payment_not_found`, `term_not_found` (404); `bad_signature` (403); `card_callback_failed` (502).

## Instruments and pay (set by story 6)

**Modules** (`services/billing/app/`): `instruments` (stock, rentals, returns, deposits, rental prices), `pay` (rates, month close, file), `instruments_api`, `pay_api`; their rules are in `rules`.

**Entities** (`billing`, migration `0003`): `instruments` (unique `number`; kind violin/cello/flute/guitar; `size` 1/4, 1/2, 3/4, 4/4 for violins only; state available/rented/repair, changed with the rental in one transaction), `rentals` (instrument, family, student, student name, the term rented for with its start and names, `rented_on`, `returned_on`, `returned_good`, `return_note`, `deposit_repaid_on/_note`; one open rental per instrument), `rental_prices` (one row, 900 / 2000 from the migration), `teachers` (projection of `identity.account_changed` for role `teacher`, higher `version`), `teacher_rates` (teacher, `valid_from`, individual and group CZK per hour), `closed_months` and `pay_rows` (teacher name, individual and group minutes, pay; a trigger refuses update and delete). `invoice_lines` gain `rental_id` (rent, deposit) and `rent_term_id` (rent); unique: one deposit line per rental, one rent line per rental and term.

**Rules**

- Every write of instruments, rentals, prices, rates, closed months and money takes `payments.lock` before it reads.
- A rental covers the term it was rented for, always, and a term starting on or after that one's start while it is open or was returned on or after that term's first day. Terms and dates are those billing knows (see "Invoices and payments").
- `invoicing._plan_family`: course and discount lines only under the course rule; rent (once per rental and term) and deposit (once; not if returned in good condition before it was billed) whenever due, also for a family without an enrolment in the term. No lines, no invoice; waiting credits come off the whole sum. A family skipped for price or unknown family is skipped whole. Prices are those of the moment of issue. Order: courses and discounts, rent and deposit, money back.
- Rent: an active enrolment of the student in a term not ended. A deposit is recorded as repaid only after a good return and once the invoice holding it is paid. Deposit state: not_billed, not_charged, unpaid, paid, to_repay, kept, repaid.
- Close: a stored month is returned without asking school. Else billing calls school with no transaction open, then locks, returns the stored month if another request won, and stores. Pay per teacher and month = floor(sum(minutes x hourly rate of the lesson's date and kind) / 60) over held lessons. Billing first asks `GET /internal/months/{m}` and checks the rates, and only then closes at school: a held lesson without a rate refuses the whole close (`rate_not_set`) and school's month is not locked. The check is repeated on what the close returns.
- File: CSV `;`, UTF-8 with BOM, header `měsíc;učitel;individuální hodiny;skupinové hodiny;hodiny celkem;odměna Kč`; hours with a decimal comma and two places, rounded down; a name starting `=`, `+`, `-` or `@` gets a leading `'`.
- Setting: `SCHOOL_URL` (default `http://school:8000`).

**Endpoints** (behind `/api/billing`; "office" includes the director; teachers have none):

| Endpoint | Roles |
|---|---|
| `GET /instruments`; `POST /instruments` `{number,kind,size?,condition}`; `PUT /instruments/{id}` `{number,kind,size?,condition,state? available\|repair}` | office |
| `GET /rentable` (terms not ended with their students); `POST /instruments/{id}/rent` `{student_id,term_id}` | office |
| `GET /rentals`; `POST /rentals/{id}/return` `{good,condition,repair,returned_on?}`; `POST /rentals/{id}/deposit-repaid` `{note?}`; `DELETE /rentals/{id}` (204; only a rental on no invoice line, under `payments.lock`; an open one frees the instrument). Rows of `GET /rentals` have `deletable` | office |
| `GET /rental-prices`; `GET /teacher-rates` | office |
| `PUT /rental-prices` `{rent,deposit}`; `PUT /teachers/{id}/rates` `{valid_from,individual,group}` (same date replaces) | director |
| `GET /months`; `POST /months/{YYYY-MM}/close`; `GET /months/{YYYY-MM}/pay.csv` | office |
| `GET /family/rentals` | parent, own `family_id` only |

**Codes:** `instrument_not_found`, `rental_not_found`, `teacher_not_found`, `month_not_closed` (404); `instrument_number_taken`, `instrument_rented`, `instrument_in_repair`, `student_not_enrolled`, `term_ended`, `family_left`, `rental_billed`, `rental_returned`, `rental_not_returned`, `deposit_not_returnable`, `deposit_not_paid`, `deposit_repaid`, `rate_not_set` (`params.teachers[{teacher_id,teacher_name}]`), `month_unmarked`, `month_not_ended` (409, school's, passed on); `return_date_invalid` (422); `service_unavailable` (503, school out of reach).

## Messages (set by story 7)

**Modules** (`services/messages/app/`): `rules` (pure: choices, expiry, recipients, formats, every text in cs and en), `handlers` (events), `delivery` (queue and send), `email`, `sms` (providers), `choices`, `api`.

**Entities** (`messages`, migrations `0003` and `0005`, which adds `enrolments.instrument` and `bulk_emails.instrument`): `contacts` gain `phone`, `family_name`, `status`; `enrolments` (projection of `school.enrolment_changed`: family, teacher, course, `course_name_cs`, `term_end`, status) and `teachers` (projection of `identity.account_changed` for role `teacher`: name), both by higher `version`; `switched_off` (family, channel, category; no row = on); `messages` (channel email/sms, kind, family (sign-in links from before story 8: none), name, address, subject, body, `created_at` = event time, `expires_at`, status queued/sent/expired, `attempts`, `next_attempt_at`, `sent_at`); `bulk_emails` (id chosen by the client, target, texts, sender, time, recipient count).

**Rules for later stories**

- Nothing is sent from a handler or an endpoint: a message is first a row (`delivery.queue`), with id = uuid5(event or bulk id, `<channel>:<family id>`), insert-or-nothing, so it is never queued or written twice. A new kind of message needs its text in `rules`, its kind in the web dictionaries and, only if A21 lists it, a switch in `rules.CHOICES`.
- Job `send` (every second, also `python -m app.cli send`) delivers up to 50 due rows, longest waiting first. A send that raises is logged by exception type only and tried again after 1, 2, 4 ... 60 s, without limit; a row past `expires_at` is given up (`expired`): sign-in links, and the same-day SMS, whose `expires_at` is the lesson's start.
- A sign-in link's body is erased once sent or expired, and the API never returns or searches it.
- Kinds: `signin_link`, `trial_invitation`, `place_offer`, `invoice`, `reminder`, `lesson_cancellation`, `lesson_moved`, `makeup_booking`, `announcement`, `placement_change`, `lesson_restored`, `reenrolment_opened`. Switchable (A21), checked when queueing: email `trial_invitation`, `place_offer`, `lesson_cancellation`, `lesson_moved`, `makeup_booking`, `announcement`; SMS `lesson_cancellation`. Everything else always goes.
- A handler whose family has no contact yet raises: the event is retried and nothing of it is queued. A lesson event makes one message per family, naming all its children. SMS only for a same-day cancellation, a family with a phone number and a lesson not yet started when the event is handled.
- An invoice email of total 0 says nothing is to be paid and gives no payment details; `card: false` drops the card sentence from invoice and reminder; the school's address and company number are added when the event has them.
- "The parents of": families with an active enrolment (of that teacher, course or instrument) in a term not ended, the family not left; each once.
- `contacts`, `enrolments`, `switched_off`, `messages` and the outbox files hold family data (erasure: "Numbers, personal data and concerts"). A sign-in row has the family of its event, but its id does not include it.
- Setting: `SMS_SENDER` (`file`).

**Endpoints** (behind `/api/messages`; "office" includes the director; teachers have none):

| Endpoint | Roles |
|---|---|
| `GET /bulk/targets` -> `{teachers:[{id,name}], courses:[{id,name}], instruments:[code]}` (those with current students) | office |
| `POST /bulk/preview` `{to: school\|teacher\|course\|instrument, target_id?, instrument?}` -> `{recipients, english, opted_out}` (`recipients` are those who would get it) | office |
| `POST /bulk` `{id, to, target_id?, instrument?, subject_cs, body_cs, subject_en?, body_en?}` -> `{recipients}`; the same `id` again changes nothing; subject at most 200, body 10000 characters; the email ends with a link to `/family/messages` | office |
| `GET /log?q=&offset=` -> `{items, more}`, newest first, 50 a page | office |
| `GET`/`PUT /family/preferences` `{email:{trial_invitation,place_offer,lesson_cancellation,lesson_moved,makeup_booking,announcement}, sms:{lesson_cancellation}}` | parent, own `family_id` only |

**Codes:** `no_recipients` (409); `english_text_missing` (422); `family_not_found` (404).

## Numbers, personal data and concerts (set by story 8)

**Numbers** are computed when asked, never stored. School `GET /numbers?term_id=&week=` (default: the current term, else the next, else the latest; the week of today) -> `{terms, term_id, week, instruments[{instrument, students, waiting}], groups[{course_id, name_cs, students, waiting}], rooms[{room_id, room, building, booked_minutes, open_minutes}], teachers[{teacher_id, name, minutes{"YYYY-MM"}}], lessons[{course, held, excused, not_excused, cancelled}]}`. Students: distinct, over the term's enrolments that are active or have a lesson row. Waiting: applications now waiting. Rooms: scheduled lessons, trials and planned concerts inside the building's hours, nothing open on a holiday or in a break. Teachers: started, scheduled lessons of the term's dates. `held` = a scheduled lesson with someone attended; `excused`/`not_excused` count student marks; `cancelled` = not by a parent. Billing `GET /numbers/unpaid` -> `{owed, invoices[{id, number, family_id, family_name, issued_on, due_on, total, outstanding}]}`: every unpaid invoice, however old.

**Export.** `GET /family/export` (school, parent; the family is the token's) -> a zip of `identity.json`, `school.json`, `billing.json`, `messages.json`; 503 `service_unavailable` if one service cannot answer (no partial file). Settings of school: `IDENTITY_URL`, `BILLING_URL`, `MESSAGES_URL`. Left out: password and token hashes, sign-in links and their texts, card payment ids, bank row hashes.

**Rules for later stories**

- Every table of a service is in `app/privacy.py` as `FAMILY_TABLES` (exported and erased) or `OTHER_TABLES`; a test fails on a table in neither. A new table with family data extends `export` and `erase`.
- A handler that writes family data drops events of an erased family: `songthrush_common.erasure.erased` (table `erased_families` in identity, billing, messages; it takes a per-family advisory lock); school marks `families.erased_at`.
- A new event that carries family data names it as `family_id` or `families[].family_id`: outbox clean-up and stream clearing find it by that.

**Erasure.** School job `erase-families` (daily 03:00) erases a family with status left whose `left_at` is a calendar year old (29 February: 1 March) and publishes `school.family_erased` once; a family that returned is not left. School keeps the family, student and enrolment rows blanked (student name `(smazáno)`, placeholder email), lessons, marks and refunds without notes; an erased family is 404 and in no list. identity, billing and messages consume the event idempotently:

- identity: the parent account with its sessions, links and rate events.
- billing: everything but invoices and lines (and their payments, reminders, rentals they refer to, open rentals, amounts of money back); names, messages and notes of its bank rows are blanked, as are those of a row uploaded later that by itself pays its invoice. An unmatched later row keeps its words for `BANK_WORDS_KEEP_DAYS` (its symbol may be another family's mistake); one assigned to an erased family's invoice is blanked at once. It gets no new invoice, reminder, block or money back. Job `purge-invoices` (daily 04:00) deletes an erased family's invoices issued more than ten years ago; the trigger allows a delete only under `songthrush.purge_before`.
- messages: contact, enrolments, choices, messages and their outbox files (`EmailSender.erase(id)`, `SmsSender.erase(id)`).
- every service: its outbox rows that name only that family; the family is taken out of shared ones (`outbox.forget_family`).
- Stream: school job `clear-stream` (daily 03:30) securely deletes every `SONGTHRUSH` message naming an erased family (not `school.family_erased`) and every expired sign-in link event. `families.stream_cleared_at` is set a day after erasure.

Backups age out within 30 days (A20, story 9). Teachers and staff are not erased.

**Concerts** (`school`, migration `0006`): `concerts` (date, start, minutes, hall, title, planned|cancelled), `concert_items` (position, student, piece, teacher), `concert_cancellations` (concert, lesson).

- A planned concert takes the hall, the program's teachers and its performers (30-minute building move included); a clashing lesson, a group lesson included, is cancelled whole. `timetable._bookings` counts it for one-off things only (trial, make-up time and booking, moved and restored lesson). Weekly offers, groups and re-enrolment ignore it; a lesson generated onto the evening is cancelled by school at once. Opening hours and availability are not asked of a concert.
- Planning is refused by another concert or a trial, and by a clashing lesson that has started. It cancels clashing scheduled lessons (hall, a program teacher or a performer) through `lessons.cancel(.., "school")` and withdraws clashing open make-up times; `cancel_lesson_ids` must equal what would be cancelled now.
- Cancelling a concert that has not begun frees the time; its lessons stay cancelled and are listed in the answer.

| Endpoint (behind `/api/school`) | Roles |
|---|---|
| `GET /numbers` | office |
| `GET /family/export`; `GET /family/concerts` (coming ones with an own child; whole program) | parent |
| `GET /concerts` (office: all, with photo consent and cancelled lessons; teacher: coming ones with own entries) | office, teacher |
| `POST /concerts/{id}/preview` `{items}`; `PUT /concerts/{id}` `{title,items,cancel_lesson_ids}` (planned, not started; date, time and hall stay; cancelled lessons stay cancelled) | office |
| `GET /concerts/options`; `POST /concerts/preview` `{date,start,minutes,room_id,items[{student_id,piece,teacher_id}]}` -> `{lessons, makeup_times}`; `POST /concerts` (the same and `title`, `cancel_lesson_ids`); `POST /concerts/{id}/cancel` | office |

**Codes:** `concert_not_found` (404); `concert_changed`, `concert_cancelled`, `lesson_started`, `family_left`, `room_busy`, `teacher_busy` (409); `room_not_suitable` (not a hall), `date_in_past`, `outside_hours` (past midnight), `teacher_not_suitable` (422).

## Operations (set by story 9)

**Backup** (`ops/backup/backup.py`, service `backup`; the one component allowed to read every database, and only to copy and restore it). Commands `serve` (the container), `run [--before-restore]`, `list`, `verify <name>`, `health`, `recover`, `restore-databases <name> [--saved <backup>]`, `restore-finished`, `erased-ids`, `erased-list`.

- A backup is `data/backups/YYYY-MM-DD_HH-MM-SS[-before-restore]/` (Prague): four `pg_dump -Fc` files and `manifest.json` (moment, kind, number of families, size and SHA-256 of each file). It is written as `.partial` and renamed only after every dump was read back completely. `.lock` keeps runs apart; leftovers are removed by the next run.
- Nightly at `BACKUP_AT` (default 01:30 Europe/Prague), at start if one was missed, every minute after a failure. Kept 30 days; the newest good one, and the newest one that is not `-before-restore`, are never removed. Unhealthy: last run failed, newest older than 26 h, directory not writable, or a restore unfinished. While `.unfinished-restore` exists only `run --before-restore` makes a backup, and nothing is removed.
- A new service database must be added to the tool, the restore and `deploy/k8s`.

**Restore** (`scripts/restore.sh <name> [--yes] [--without-saving]`): verify; stop everything but databases and NATS; save the current state; load each dump into `<db>_restore` and swap all four in by rename (swapped back if one fails); delete the stream; erase again the families erased since; hold reminders and new blocks (`billing` `hold-reminders`); `restore-finished`; start. Rules a change must keep:

- From before the first swap until `restore-finished`, `data/backups/.unfinished-restore` records the restore: no failure starts the services, and a second try keeps an existing `<db>_old` under a time-suffixed name. The tool also comments all live and `_restore` databases `songthrush:unfinished-restore` (the services cannot see the file); comments go when the file goes (a swap-back of a first try, or `restore-finished`, comments first).
- One restore at a time: `restore.sh` holds the directory `.restore.lock` (with its process id, git-ignored) and takes over a lock whose process is gone.
- Before the swap every `outbox` row is marked unpublished, so the stream is rebuilt from the restored state; consumers skip what their restored `inbox` holds. A handler must therefore stay idempotent by inbox, and a table of processed events must not be pruned independently of the outbox rows that fill it.
- identity forgets sessions, sign-in links and unpublished link events.
- `data/backups/erased-families.txt` (ids only) is the union of what the four databases know as erased; it is never aged out. `python -m app.cli erase-listed` (school, ids on stdin) erases them again whatever their restored status; `delete-stream` drops the stream and its consumers.

**Sample data** (`scripts/sample-data.sh`): `ops/seed/*.py` run inside the identity, school and billing containers through the services' own functions; school under a clock frozen in August 2026. No image holds it and nothing runs it by itself. It refuses a system with families, school setup, teachers or instruments of its own.

**Gateway.** `UPSTREAM_SUFFIX` (appended to service names; Kubernetes full names) and `TRUSTED_PROXIES` (one CIDR whose `X-Forwarded-For` gives the client address, hence `X-Real-IP`; default trusts nobody).

**End to end.** `compose.test.yaml` services `test-e2e-*` extend those of `compose.yaml` (own network under the app's names, throwaway storage); a new app service or variable needs nothing there unless it publishes a port or stores data, and a new service needs a `test-e2e-` twin. `ops/e2e/test_e2e.py` talks only to the gateway and reads the outbox files.

**Kubernetes** (`deploy/k8s`): rendered only, never applied. A variable added to a service in `compose.yaml` is added to its Deployment too; a new edge between services needs a NetworkPolicy.
