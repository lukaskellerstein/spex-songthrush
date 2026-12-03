# Implementation Plan: Songthrush School System

**Branch**: `whole/speckit` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-songthrush-system/spec.md`, with
[owner-decisions.md](./owner-decisions.md)

## Summary

One system for parents, teachers, the office and the director: joining, timetable, attendance,
make-up lessons, invoices and payments, instruments, pay, messages, reports and later concerts.
A React web UI behind an nginx gateway talks to four FastAPI services (identity, school, billing,
messages), each with its own database, exchanging events through NATS. Everything runs on one
computer with `docker compose up`. Decisions and reasons are in [research.md](./research.md).

### For the school, in plain words

- **Cost now**: nothing is paid for; it runs on one computer with free software.
- **Cost later**: hosting, a domain, a card payment provider, an email and a text message service,
  and someone technical to deploy it and keep it updated.
- **Consequence of the design**: several cooperating parts need more technical care than one
  program would. Updates and fault finding need a developer.
- **Not usable by families yet**: messages are files on the computer and card payments are tests.

## Technical Context

**Language/Version**: Python 3.13 (services); TypeScript 5.9 on Node 24 (web)

**Primary Dependencies**: FastAPI, Pydantic 2, SQLAlchemy 2.1, Alembic, psycopg 3, nats-py;
React 19, React Router, TanStack Query, i18next, Vite; nginx

**Storage**: PostgreSQL 18, four databases; NATS JetStream; folders `./backups` and `./outbox`

**Testing**: pytest, Vitest, Playwright; real PostgreSQL and NATS for service tests

**Target Platform**: Linux containers under Docker on the developer's computer (macOS); current
desktop and phone browsers; Kubernetes files provided, not applied

**Project Type**: web application with four backend services

**Performance Goals**: everyday screens within 2 seconds (SC-008); a term's invoice run for 280
students within a few minutes (SC-004)

**Constraints**: works with no outside accounts or network at run time; Europe/Prague time; exact
money; Czech and English for parents, Czech for staff

**Scale/Scope**: about 280 students, 22 teachers, 11 rooms, 2 buildings, 40 instruments; 14 user
stories, 50 requirements

No item needs clarification before design. Points for the school to confirm are listed below.

## Constitution Check

*GATE: checked before research and again after design.*

| Principle | Gate | Before | After design |
|:--|:--|:--|:--|
| I. No lost data | Automatic backups, tested restore, gapless numbers, closed months, audit | Pass with risk | Pass with risk: up to one day lost; same-computer copies (exception below). Journals protect invoices, month closes and erasures (R11) |
| II. Exact, tested rules | Pure rule code with boundary tests; exact money; Prague time; school data editable; ask, do not invent | Pass | Pass, with the confirmations below |
| III. Privacy | Access enforced in services; export; erasure; no real data in repo or logs | Pass | Pass: signed identity (R3); export and erasure cover all four services and outbox files |
| IV. Non-technical operation | Routine tasks in UI; failures visible; simplest design; confirmations | Violation | Justified below |
| V. Families' language | cs and en; easy sign-in; phone; message choices | Pass | Pass |

## Decisions and open points

Accepted by the owner on 2026-12-03 and written into the spec: when money back arrives (R9), breaks
added after invoicing (R8), the attendance, group and pay rounding rules (R16), make-ups while a
family is blocked, and how long unsuccessful applications are kept.

Still open:

1. One database server with four databases was chosen, not four servers (R12). Say if four were
   meant.
2. Invoice details of the school (name, address, IČO, bank account) are needed before real use.

## Project Structure

### Documentation (this feature)

```text
specs/001-songthrush-system/
├── spec.md
├── owner-decisions.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── events.md
│   ├── adapters.md
│   ├── bank-statement.md
│   └── commands.md
└── tasks.md             # made by /speckit-tasks
```

### Source Code (repository root)

```text
compose.yaml             # the whole system
compose.test.yaml        # PostgreSQL and NATS for tests
songthrush               # operator commands
README.md
pyproject.toml           # uv workspace

libs/common/             # clock, auth check, events, outbox/inbox, database, audit
services/
├── identity/
├── school/
├── billing/
└── messages/
    # each: Dockerfile, pyproject.toml, migrations/,
    #       app/{api,domain,db,events,jobs,cli}/, tests/{unit,integration}/

web/
├── src/{app,api,i18n,components,features/{auth,apply,parent,teacher,office,director}}/
└── tests/

e2e/                     # Playwright journeys
gateway/                 # nginx configuration
ops/backup/              # backup and restore
deploy/k8s/              # Kustomize base and an example overlay
outbox/  backups/        # created at run time, not committed
```

**Structure Decision**: one repository with the layout above. `domain/` holds rules as pure
functions with no database or network, so they can be tested exhaustively.

## Build order

1. Foundation: shared library, containers, gateway, events, sign-in (US1).
2. School data, joining, timetable (US1 to US3): the first thing the office can try.
3. Attendance, make-up, continuing (US4, US5, US8) and messages (US7).
4. Invoices and payments (US6), then data protection (US9).
5. Instruments, pay, reports (US10 to US12); sample data, backups, deployment files (US13).
6. Concerts (US14), last.

Backups and sample data are listed as US13 but are started early, because testing needs sample
data, and restore must be proven before real data.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principle IV "fewest services": four services, gateway, NATS | Owners' decision | One program with one database would be easier to run and keep consistent; the owners chose otherwise |
| Principle IV: restore, setup and sample data use a command line | Owners' decision (one command, in the README) | A restore button needs a running system, which may be what is broken |
| Kubernetes files besides compose | Owners' decision | Compose alone would be enough on one computer |
| Principle I "data MUST NOT be lost": up to one day can be lost, and copies share the computer | Owners decided nightly backups on the developer's computer; accepted 2026-12-03 | Continuous archiving to a second place loses almost nothing, but needs storage elsewhere, which is out of scope. Required again before real data |
