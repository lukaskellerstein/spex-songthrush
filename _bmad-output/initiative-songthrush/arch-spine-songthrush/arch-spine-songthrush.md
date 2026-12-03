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
ops/seed/               # sample data command
deploy/k8s/             # kustomize base
scripts/                # test.sh and helpers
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
- **AD-13 Tests.** `scripts/test.sh [identity|school|billing|messages|common|web|e2e]` runs tests in containers against throwaway Postgres; no argument runs all unit/integration suites. Domain rules are pure functions with direct tests; API tests cover role and ownership checks.

## Contract Index: events (publisher → consumers)

| Event | Data (all carry `version` where it is a projection) | Consumers |
|---|---|---|
| identity.account_changed | account_id, email, name, role, family_id?, active | school (teachers), messages |
| identity.signin_link_requested | email, name, language, url, expires_at | messages |
| school.family_changed | family_id, name, parent_name, email, phone, language, address, status(active/left) | identity (creates/updates parent account), billing, messages |
| school.family_erased | family_id | identity, billing, messages |
| school.enrolment_changed | enrolment_id, family_id, student_id, student_name, term_id, term_name, term_start, term_end, course_id, course_name, kind(individual/group), teacher_id, term_price, lessons_total, lessons_billable, status(active/ended) | billing, messages |
| school.refund_due | refund_id, lesson_id, family_id, student_name, course_name, lesson_date, amount, term_id | billing |
| school.place_offered | family_id, student_name, course_name, teacher_name, weekday, time, room, building | messages |
| school.lesson_cancelled | lesson_id, family_ids with student_name, course_name, starts_at, teacher_name, same_day | messages |
| school.lesson_moved | lesson_id, family_ids with student_name, course_name, old_starts_at, new_starts_at, room | messages |
| school.makeup_booked | family_id, student_name, teacher_name, starts_at, room, building | messages |
| billing.invoice_issued | invoice_id, number, family_id, total, due_date, variable_symbol, lines[] | messages |
| billing.reminder_due | invoice_id, number, family_id, total, outstanding, due_date, variable_symbol | messages |
| billing.family_block_changed | family_id, blocked | school |

## Synchronous calls (internal network, `/internal/...`, authorised by a service JWT `role=service`)

| Caller → callee | Purpose |
|---|---|
| gateway → identity `/internal/auth` | session check |
| billing → school `POST /internal/months/{YYYY-MM}/close` | atomically refuse if any lesson is unmarked, else lock the month and return its lessons (teacher, kind, minutes, status). Idempotent |
| school → billing, messages, identity `GET /internal/families/{id}/export` | personal data download |

The build may add event fields; it must update this table when it does.

## Entity ownership

identity: accounts, sessions, sign-in links. school: school years, terms, breaks, buildings, rooms, courses and prices per school year, teachers, availability, families, students, applications, offers, enrolments, lessons, attendance, make-up offers and entitlements, concerts, month locks. billing: invoices, payments, bank rows, credits, instruments, rentals, teacher rates, closed months. messages: contacts projection, preferences, sent log, bulk emails.
