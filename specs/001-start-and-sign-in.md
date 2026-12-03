# 001 Start and sign-in

Epic: st-9p1

## Why
The school wants one system for parents, teachers and the office, and signing in must be easy for parents.

## What
- One `docker compose up` starts the web UI, the gateway, the services identity, school, billing and messages, one PostgreSQL database for each service, and NATS.
- Services send events to each other through NATS, and no service reads another service's database.
- Parents sign in with a one-time email link; staff sign in with email and password.
- The web UI is in Czech and English for parents, and in Czech for the office and the teachers.

## Not this
- A hosting account, a domain and a real mail account: out of scope.
- Kubernetes files and backups: 016.
- Text messages, message templates and parents' choices: 005.

## Acceptance
- A1 `docker compose up` on a clean checkout starts every part, and each reports healthy through the gateway.
- A2 An event that one service publishes reaches its subscriber once in effect, also when the subscriber was down at the time.
- A3 No service has the connection details of another service's database.
- A4 An email is written as a file in the local outbox folder, through one email interface.
- A5 One setup command makes the first director account, and resets its password when it exists.
- A6 Staff sign in with email and password; the director makes and resets office accounts, the office makes and resets teacher accounts.
- A7 A parent signs in with a link sent to their email; the link works once and for 15 minutes.
- A8 Each role sees only its own screens and gets a refusal from the API for the others; the director also sees all office screens.
- A9 Parent screens work in Czech and in English; office and teacher screens are in Czech.

## Your words
> IDEA.md lines 1-17, 184-187, 197-203
>
> Technology: a web UI in React with TypeScript. Behind a gateway, four services in Python with FastAPI: identity (accounts, roles, sign-in), school (rooms, the school year, families, teachers, joining, timetable, lessons, attendance, make-up lessons, concerts), billing (invoices, payments, the bank import, instruments, teachers' pay) and messages (email, text messages, the parents' choices). Each service has its own PostgreSQL database, and no service reads another service's database. The services send events to each other through NATS. Each part runs in its own container: one docker compose up starts it all, and it has the files to deploy it to Kubernetes. Do not deploy it and do not start a cluster: the owners deploy it later.
>
> Where it runs: on the developer's computer, in Docker. A hosting account, a domain, and a real payment, mail or text message account are out of scope.
>
> Signing in: parents sign in with a one-time link that we send to their email, with no password. Teachers, the office and the director sign in with an email and a password. The first director account is made with one command at setup. The director makes the office accounts, and the office makes the teacher accounts.
>
> Email and text messages: no real mail server and no real text message service. Each message is written as a file into a local outbox folder, behind one interface for email and one for text messages.

## Decisions
- D1 2026-12-03 Stack: React and TypeScript; a gateway; four FastAPI services; a PostgreSQL database per service; NATS; Docker Compose. (the owners' decision)
- D2 2026-12-03 Python tools: uv, pytest, ruff, mypy, SQLAlchemy, Alembic. (my pick, ok)
- D3 2026-12-03 Web tools: npm, Vite, Vitest, ESLint, tsc, Mantine; Playwright for full run-throughs. (my pick, ok)
- D4 2026-12-03 Nginx is the gateway; one database container per service; NATS JetStream so events survive a restart. (my pick, ok)
- D5 2026-12-03 A parent account has one sign-in email per family; the link works once, for 15 minutes. (my pick, ok)
- D6 2026-12-03 Parent accounts are made by the first application (006). (my pick, ok)
- D7 2026-12-03 Whoever makes a staff account sets the first password and can reset it; the setup command resets the director's. (my pick, ok)
- D8 2026-12-03 A parent session lasts 30 days, a staff session 12 hours. (my pick, added at writing)
- D9 2026-12-03 The director also sees all office screens. (my pick, ok)
- D10 2026-12-03 (build, st-z2u) now: all Python is one project `backend/` (package `songthrush`, one image, one module and one database with its own migrations per service); the UI is at http://localhost:8080, port set by `SONGTHRUSH_PORT`; `scripts/check.sh` runs every test, type check and lint · was: not said · why: simplest layout that fits
- D11 2026-12-03 (build, st-z2u) now: the database networks are not `internal: true`, and the gateway reads the DNS server address at start; each database is still on a network only its service joins · was: not said · why: the machine's Docker engine is Podman, where internal networks stop the published port from answering
- D12 2026-12-03 (build, st-ov2) now: a service publishes with `songthrush.common.events.publish(db, "songthrush.<…>", data)` in the same transaction as its change; a handler runs once per event and does not commit; events are kept 30 days · was: not said · why: simplest outbox that fits A2
- D13 2026-12-03 (build, st-vci) now: the session is the signed cookie `songthrush_session`; every service guards endpoints with `songthrush.common.auth.require(role, …)` (the director passes where office is allowed) and answers `GET /api/<service>/session`; the signing secret is made at first start in a shared volume · was: not said · why: a clean checkout needs no settings
- D14 2026-12-03 (build, st-vci) now: a staff password has at least 10 characters · was: not said · why: simplest safe rule
- D15 2026-12-03 (build, st-vci) now: there is one director account; the setup command with another email refuses and changes nothing · was: not said · why: A5 allows no second director
- D16 2026-12-03 (build, st-x8t) now: a parent account is made with `songthrush.identity.accounts.create_parent(db, email, name)` inside identity; nothing calls it yet; the link is `/signin?lang=<cs|en>#token=…` and signs in after a button press · was: not said · why: mail scanners that open links must not use them up
- D17 2026-12-03 (build, st-23e) now: a password reset or a closed account ends that account's sessions in every service (event `songthrush.identity.sessions_revoked`); a closed account cannot be reopened and its email stays taken · was: not said · why: simplest choice that is safe
- D18 2026-12-03 (build, st-c44) now: a signed-in screen is added in `web/src/screens.tsx` with its roles; texts are in `web/src/i18n/cs.json` and `en.json` · was: not said · why: one list drives menu and access

## Changes
