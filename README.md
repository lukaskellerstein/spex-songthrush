# Songthrush

The system of Songthrush music school: families, joining, the timetable, attendance and make-up
lessons, invoices and payments, instruments, teachers' pay, messages and reports. Czech for the
school, Czech or English for parents. It runs on one computer with Docker.

The rules it follows are in `specs/001-songthrush-system/spec.md`.

## Start

You need Docker with Compose.

```sh
docker compose up -d --build        # the first time builds everything
./songthrush create-director you@school.example
```

Open <http://localhost:8080>. The director makes the office accounts, and the office makes the
teachers' accounts. Parents get no password: they ask for a sign-in link on the first page.

The passwords inside `compose.yaml` are for a computer that only you use. Set your own
(`POSTGRES_PASSWORD`, `IDENTITY_DB_PASSWORD`, `SCHOOL_DB_PASSWORD`, `BILLING_DB_PASSWORD`,
`MESSAGES_DB_PASSWORD`, `BACKUP_DB_PASSWORD`) before the first start anywhere else.

## What is pretend

- **Email and text messages** are not sent. Each one is written as a file into `outbox/email/` and
  `outbox/sms/`. A sign-in link is in the newest file for that address.
- **Card payments** go to a pretend provider page. No money moves.
- The system reads a **bank statement** file that you upload; it does not talk to a bank.

## Trying it out

```sh
./songthrush sample-data
```

Loads a made-up school (2 buildings, 11 rooms, 22 teachers, 40 families, the price table, the
school year 2026/27) and prints the staff sign-ins once. It refuses when the system already holds
school data. Never run it on the real system.

Before the first real invoice, the director enters the school's own details (name, address,
company number, bank account) under Prices.

## Summer course

The office creates it under **Letní kurz**: first day, teacher, price. The rest is filled in (five
days 9:00–12:00 in the hall, 7 to 12 years, at least 6 and at most 12 children). Publishing puts it
on `/summer` and books the hall and the teacher. Parents who are new to the school only give an
email address there.

A parent pays by card when booking; there is no invoice. A week before the first morning, at the
time the course starts, the system counts the paid places. With fewer than 6 it cancels the course,
sends the money back and emails the families. Until then a parent can give up a place and get all
of it back.

Look at **money that needs your action** (also shown on the first page): a refund that failed, or a
payment that has no place. Either try again, or return the money another way and record it.

The card provider is pretend. A real one must be able to return money to the card that paid.

## Backups

Every night at 02:00 the four databases are copied to `backups/copies/`, and also at start if the
last good copy is more than a day old. Writing pauses for a few seconds. Copies are kept 30 days.
The first page the office sees says when the last backup was made and warns when one failed.

```sh
./songthrush backup      # one copy now
./songthrush backups     # the copies, and whether each is complete
```

`backups/` is on the same computer. **A copy that only lives there is lost with the computer**:
copy the whole `backups/` folder to another place regularly. It holds personal data, so keep it
as carefully as the system itself.

### Restoring, step by step

1. Tell everybody to stop working in the system.
2. `./songthrush backups` and pick a copy marked `complete`.
3. `./songthrush restore 2026-10-02T020000` (your copy's name).
4. Type the name again to confirm.
5. The command first takes a safety copy of what is there now (its name ends in
   `-before-restore`), replaces all four databases, and starts the system.
6. It puts back what must never be lost, even if it happened after the copy: invoices and credit
   notes (same numbers), closed months with their marks and pay, and erased families.
7. Everything else entered after the copy is gone. Load the bank statements since then again, and
   enter the rest by hand.

If it stops with `RESTORE FAILED`, the system stays stopped; the message says what to do.

**Once a year, try a restore** on a second computer with a copy of `backups/`, and note how long
it took.

## For a developer

```
web/               React and TypeScript screens
gateway/           nginx: serves the screens, checks who is calling, forwards to a service
services/          identity, school, billing, messages: FastAPI, one PostgreSQL database each
libs/common/       what the services share
ops/               database set-up, backup and restore
deploy/k8s/        Kubernetes files (never applied by this project)
e2e/               browser journeys and restore tests
specs/             requirements, plan and contracts
```

Services tell each other things through NATS; none reads another's database.

```sh
uv sync && (cd web && npm ci)
./songthrush test unit          # no Docker needed
./songthrush test               # everything, with throw-away databases and browser journeys
sh e2e/restore/test_sample_data.sh
sh e2e/restore/test_restore.sh
```

### Moving the clock

For trying out what happens weeks later. Start with the test clock enabled:

```sh
SONGTHRUSH_TEST_CLOCK=1 docker compose up -d
./songthrush clock 2027-02-01T10:00
./songthrush clock reset
```

Never enable it on the real system.

## Hosting later

Not part of this project. `deploy/k8s/` holds a Kustomize base and an example overlay; look at
the result with `kubectl kustomize deploy/k8s/overlays/example`. They have never been applied to a
cluster. Hosting still needs: a domain and HTTPS in front of the gateway, a container registry
with the built images, real passwords, storage that several pods can write to for `backups` and
`keys`, a real card provider, email and text message services (one adapter each), and backup
copies kept somewhere else.
