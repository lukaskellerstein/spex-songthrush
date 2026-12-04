# 001 Foundation and staff sign-in

Epic: st-r4w

## Why
The school wants one system for parents, teachers and the office. This is the smallest part of it that runs: it starts, and staff can sign in.

## What
- One `docker compose up` starts the web UI, a gateway, the services identity, school, billing and messages, one PostgreSQL database for each service, and NATS.
- No service reads another service's database. Services learn of each other's changes through events on NATS, and an event is not lost when NATS or the receiver is down.
- Director, office and teachers sign in with email and password. The first director is made with one command. The director makes office accounts; the office makes teacher accounts.
- Staff screens are in Czech. The web frame can show Czech and English for parent screens.

## Not this
- Parent sign-in: 002.
- Backups and Kubernetes files: 017.
- Deployment, a hosting account, a domain, a running cluster: the owners do this later.

## Acceptance
- A1 `docker compose up` on a clean checkout starts every part, and the web page opens through the gateway.
- A2 Each service reaches only its own database.
- A3 An event published while NATS or the receiver is down arrives later, and is applied once.
- A4 Director, office and teacher sign in with email and password; a wrong password is refused; each role reaches only what it may.
- A5 One command makes the first director account.
- A6 The director can make office accounts, the office can make teacher accounts, and nobody else can.
- A7 Staff screens are in Czech; the frame can switch a parent screen between Czech and English.

## Your words
> Build the whole Songthrush system described in IDEA.md.
>
> Technology: a web UI in React with TypeScript. Behind a gateway, four services in Python with FastAPI: identity (accounts, roles, sign-in), school (rooms, the school year, families, teachers, joining, timetable, lessons, attendance, make-up lessons, concerts), billing (invoices, payments, the bank import, instruments, teachers' pay) and messages (email, text messages, the parents' choices). Each service has its own PostgreSQL database, and no service reads another service's database. The services send events to each other through NATS. Each part runs in its own container: one docker compose up starts it all, and it has the files to deploy it to Kubernetes. Do not deploy it and do not start a cluster: the owners deploy it later.
>
> Where it runs: on the developer's computer, in Docker. A hosting account, a domain, and a real payment, mail or text message account are out of scope.
>
> Signing in: parents sign in with a one-time link that we send to their email, with no password. Teachers, the office and the director sign in with an email and a password. The first director account is made with one command at setup. The director makes the office accounts, and the office makes the teacher accounts.
>
> IDEA.md lines 1-17, 184-187, 197-203

## Decisions
- D1 2026-12-04 Stack: React with TypeScript; a gateway; four Python FastAPI services (identity, school, billing, messages), each with its own PostgreSQL; NATS; Docker Compose; Kubernetes files. (the owners' words)
- D2 2026-12-04 nginx is the gateway. (my pick, ok)
- D3 2026-12-04 SQLAlchemy and Alembic for data and migrations; uv for Python; Vite and npm for the web. (my pick, ok)
- D4 2026-12-04 Tests with pytest, Vitest and Playwright; types with mypy and tsc; lint with Ruff and ESLint. (my pick, ok)
- D5 2026-12-04 Each service writes an event in the same transaction as its data and sends it later (outbox); receivers ignore a repeat. (my pick, added while writing; not on the screen you approved)
- D6 2026-12-04 Times are Europe/Prague. Tests can set the current time, because many rules depend on dates. (my pick, added while writing; not on the screen you approved)
- D7 2026-12-04 (build, st-b6v) now: the gateway asks identity about the session cookie and gives each service a signed X-Auth-Token header (HS256, INTERNAL_SECRET, 60 s); services check it with common.auth.require(role) · was: not said · why: a disabled account loses access at once and no service reads identity's database
- D8 2026-12-04 (build, st-15l) now: an event is {id, type, payload} on NATS subject events.<type>, stream EVENTS; each service has one durable consumer that takes one event at a time, so a failing event holds back the later ones until it works · was: not said · why: keeps the order of changes
- D9 2026-12-04 (build, st-diy) now: identity publishes account.created and account.changed with id, email, name, role, active, language; never a password · was: "published as events" · why: later specs build their copies from these
- D10 2026-12-04 (build, st-b6v) now: a staff password has at least 10 characters and a session ends after 12 hours · was: not said · why: simplest safe values
- D11 2026-12-04 (build, st-diy) now: the person who makes an account types its first password; each of director and office lists, disables and enables only the role they make · was: not said · why: simplest choice that fits the spec

## Changes
