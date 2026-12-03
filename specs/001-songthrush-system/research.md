# Research and Design Decisions

Technology fixed by the owners is in [owner-decisions.md](./owner-decisions.md) and is not
re-argued here. Versions were read from PyPI and npm on 2026-12-03.

## R1. Versions and tools

- **Decision**: Python 3.13; FastAPI 0.165, Pydantic 2.14, SQLAlchemy 2.1, Alembic 1.20,
  psycopg 3.3, nats-py 2.17, uvicorn 0.55, argon2-cffi 25.1; pytest 9, ruff, mypy. Node 24;
  React 19.3, React Router 8.5, TanStack Query 5, i18next, Vite 8.4, Vitest 5, Playwright 1.65,
  openapi-typescript 7.13. PostgreSQL 18, NATS 2 with JetStream, nginx stable.
- **TypeScript is pinned to 5.9**: openapi-typescript 7.13 declares `typescript ^5.x`, so
  TypeScript 7 is not used yet.
- **Rationale**: current releases; exact versions and image tags are locked when first installed.
- **Alternatives**: Django (not FastAPI); a component library for the UI (not needed for forms and
  tables, and one more thing to keep up to date).

## R2. Repository layout

- **Decision**: one repository; a `uv` workspace with four services and one shared library; `web/`;
  `deploy/`.
- **Rationale**: events and sign-in checks are written once.
- **Alternatives**: copied code per service (drifts); separate repositories (no one to run them).

## R3. Gateway and sign-in between services

- **Decision**: nginx serves the web UI and routes `/api/<service>/`. The browser holds an opaque,
  HttpOnly session cookie. For each request nginx asks identity (`auth_request`), which returns a
  60-second signed token (Ed25519) naming account, role, family or teacher. nginx forwards it and
  strips any such header sent by the client. Each service verifies it and applies its own access
  rules.
- **Rationale**: a disabled account stops at once; services trust no unsigned header.
- **Alternatives**: long-lived tokens in the browser (cannot be revoked); plain identity headers
  (spoofable inside the network).
- **Details**: cookie `SameSite=Lax`; writes also require a custom header against cross-site
  requests. Passwords: argon2id, at least 10 characters, growing delay after failures. Sign-in
  link: 15 minutes, single use, stored hashed; opening it shows a button, and only the button uses
  it, so mail scanners do not. Parent sessions 30 days, staff 12 hours.
- **Same person as staff and parent**: accounts are unique on (email, parent or staff).

## R4. Public application

- **Decision**: an application is held unconfirmed until the parent opens the link sent to the
  email. Then it joins the existing family with that email, or creates one. Unconfirmed
  applications are deleted after 7 days. The waiting list is ordered by the time of submission.
- **Rationale**: a stranger can neither add a child to a family nor learn who has an account.

## R5. Events between services

- **Decision**: NATS JetStream with a transactional outbox in each database and a table of
  processed event ids in each consumer. Two questions that need an immediate answer use NATS
  request-reply: closing a month, and collecting a data export.
- **Rationale**: nothing is lost while a service is down, and effects happen once.
- **Alternatives**: publishing directly after commit (loses events on a crash); HTTP calls between
  services (the owners chose NATS).

## R6. Preventing timetable clashes

- **Decision**: every timetable write takes one transaction-wide advisory lock, checks all rules,
  and writes. PostgreSQL exclusion constraints on teacher, room and student time ranges back this
  up. Offered places and trial lessons occupy their time like real ones.
- **Rationale**: two office users make contention irrelevant; the 30-minute travel rule cannot be
  expressed as a constraint alone.

## R7. Time

- **Decision**: lessons store local date and start time plus the UTC instant derived with
  `Europe/Prague`. "24 hours" compares instants. All code reads time from one clock, which a test
  setting can move; it is off unless explicitly enabled.
- **Rationale**: daylight saving is correct, and reminders and term ends can be tried without
  waiting.

## R8. Money

- **Decision**: `Decimal`/`numeric` and integers, never floats. For each enrolment and term billing
  stores price `P`, lessons in the term `N` and lessons charged `k`.
  - Due amount: `floor(P × k × d / N)`, where `d` is 0.9 for a discounted child, else 1.
  - A child's total for ranking: sum of `floor(P × k / N)` over their courses; ties: eldest.
  - An invoice line = due amount − what was already invoiced for that enrolment. This one rule
    covers the first invoice, late joiners and discount recalculation, and re-running it adds
    nothing.
  - Money back for `m` lessons of an enrolment: `floor(P × m × d / N)`.
- **Credits**: a per-family ledger. An invoice uses available credit; its total is never below
  zero; a zero invoice is paid at once.
- **Corrections**: a credit note with its own gapless series (`D2026-0001`) reduces the amount due
  of one invoice, or adds credit if that invoice is paid. "Full amount" means the amount due.
- **N is fixed** when the enrolment is first charged. A break added afterwards cancels the affected
  lessons "by the school", with the usual rights (FR-019).
- **Credit notes count**: "already invoiced" is invoice lines minus credit-note amounts for that
  enrolment. An enrolment ended before its first lesson of the term has due amount 0 and is left out
  of the discount ranking; any resulting charge to a sibling goes on an additional invoice.

## R9. When money back reaches the family

- **Decision**: follow FR-024 literally. After a term's last day and once its lessons are marked,
  school reports the lessons never made up; billing adds credit; the **next invoice issued after
  that** uses it.
- **Consequence**: term 2 is invoiced about 18 January, before term 1 ends on 31 January. Term 1
  money back therefore appears on the next August invoice, unless an extra invoice comes first.
  **Accepted by the owner on 2026-12-03** and stated in the spec as a departure from `IDEA.md`.

## R10. Gapless invoice numbers

- **Decision**: a counter row per year, locked and increased in the same transaction that creates
  the invoice. Issuing a term's invoices is one resumable run, one transaction per family.
- **Alternatives**: database sequences (leave gaps on rollback).

## R11. Backups and restore

- **Decision**: a `backup` container runs at 02:00 Prague time, and at start if the last good
  backup is over 24 hours old. It asks services to pause writes, waits until all events are
  delivered, dumps the four databases with `pg_dump`, resumes, and removes copies older than 30
  days. The pause lasts seconds. `./songthrush restore <date>` stops the services, restores all four
  databases together, empties the NATS streams, applies the journals below and starts again.
- **Journals** (files beside the backups, not inside the databases):
  - every issued invoice and credit note, written before it is announced, so restore re-creates
    them, their numbers are never reused, and `invoice_issued` is published again so the school
    service knows what is charged;
  - every month close: billing writes the pay lines, and school writes the locked lessons and marks
    (ids only, no names or notes) before answering, so restore re-creates both and the month stays
    closed and unchanged;
  - the ids of erased families, so restore erases them again.
- **No second sending**: outbox files are named by a fixed message key, and an existing file is
  not written again. A real sender must receive the same key.
- **Rationale**: restoring four databases from different moments would leave them disagreeing.
- **Note**: the backup job reads all four databases with a read-only role. It is an operations
  tool, not a service. Payments entered after the backup return by loading the bank file again;
  other work since then is lost.

## R12. One database server, four databases

- **Decision**: one PostgreSQL container holding four databases, each with its own user that cannot
  connect to the others.
- **Rationale**: meets "each service has its own database" with one thing to run.
- **Alternative**: four PostgreSQL containers; possible later by changing connection settings.
  **The owners should say if they meant four servers.**

## R13. Replaceable outside services

- **Decision**: `CardProvider`, `EmailSender`, `SmsSender` interfaces
  ([contracts/adapters.md](./contracts/adapters.md)). The test card page asks only "pay", "fail" or
  "cancel" and never a card number. Messages become `.eml` and `.txt` files in `./outbox`.

## R14. Invoices, languages, text

- **Decision**: an invoice is an HTML page with a print style, rendered from a stored snapshot in
  the parent's language. No PDF library. UI text in `cs` and `en` files; email and SMS templates in
  both. Office announcements are written in both languages. Teachers' notes are shown as written.
- **Needed from the school**: legal name, address, company id (IČO) and bank account for invoices.
  Sample data uses obviously made-up values; the director can edit them.

## R15. Bank file

- **Decision**: see [contracts/bank-statement.md](./contracts/bank-statement.md). The file has no
  transaction id, so identical rows are counted: a row is new only if the file holds more copies of
  it than are already stored.

## R16. Rules chosen in design (accepted by the owner, now in the spec)

- A recorded parent excuse fixes the mark as excused or not excused by its timing; the teacher can
  still mark "attended" or "cancelled by teacher". Without one, the teacher chooses any mark.
- A group trial is a visit to an existing group lesson. It needs a free place (FR-018) and holds
  it, and adds no pay.
- A cancelled group lesson never moved gives no money back; the office sees it on a list.
- A teacher's "own students" are those with a current or coming lesson with them.
- Teachers' pay is rounded down to whole CZK per teacher, month and kind of lesson. The owners'
  rounding rule was given for term prices and money back, so pay needs their agreement.

## R18. How long copies of personal data live

- **Events**: the NATS stream keeps messages at most 30 days; sign-in link events use a separate
  stream kept at most 1 hour. A consumer more than a day behind is shown to the office.
- **Sent outbox rows** are deleted after 7 days; failed sign-in attempts after 1 day.
- **Audit entries** hold ids, amounts and marks, never names, contacts or free-text notes.
- **Bank rows**: matched rows are kept with their invoice for ten years. Others lose account name
  and message after one year; a stored hash of the row still prevents counting it twice.
- **Rationale**: erasure (FR-044) is only true if copies expire too. Backups keep erased data for
  up to 30 days more.

## R17. Testing and deployment files

- **Decision**: rule logic in pure functions with unit tests; service tests against real
  PostgreSQL and NATS from a test compose file; Playwright tests of the main journeys against the
  whole system; a restore test. Kubernetes files use Kustomize and are checked only by rendering
  (`kubectl kustomize`), which needs no cluster. Nothing is deployed.
