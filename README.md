# Songthrush

The system of the Songthrush music school: for parents, teachers, the office and the
director. What it does is described in [IDEA.md](IDEA.md).

## Start it

You need Docker (Docker Desktop on a Mac or Windows). In this folder:

```sh
docker compose up -d --build
```

Then open <http://localhost:8080>. It is reachable from this computer only.
`docker compose down` stops it; the data stays.

The same commands, and the others below, are also in the helper script `./songthrush`
(run it without arguments for the list).

## Try it with made-up data

On a new, empty system:

```sh
./songthrush sample-data
```

It makes the two buildings and 11 rooms, 22 teachers, 40 families, the price table and
the school year 2026/27, and prints one password for all the sample staff accounts:

| Who | Sign in with |
|:--|:--|
| Director | `reditel@songthrush.example` |
| Office | `kancelar1@songthrush.example`, `kancelar2@songthrush.example` |
| Teachers | `ucitel01@songthrush.example` … `ucitel22@songthrush.example` |
| A parent | `rodina01@priklad.example` … `rodina40@priklad.example`, by email link |

The sample data never loads by itself, and the command refuses if there is school data
already. To throw everything away and start again (this deletes all data):
`docker compose down -v`.

## Set up the real school

1. The first director account, once:
   `./songthrush create-director reditel@vase-skola.cz "Jméno Příjmení"`
2. The director signs in, makes the two office accounts, and sets the prices for the
   school year and later each teacher's hourly rates.
3. The office enters the buildings and rooms, the two terms and the breaks (Czech public
   holidays are already known), makes the teacher accounts, enters what each teacher
   teaches and when, and makes the group courses and their weekly times.

Parents sign in at <http://localhost:8080/signin> with a link sent to their email. Teachers,
the office and the director sign in at <http://localhost:8080/staff> with email and password.
A forgotten staff password: the director resets the office's, the office resets the
teachers', and for the director run `./songthrush reset-password <email>`.

### The school's details on invoices

Put them in a file named `.env` in this folder, then run `docker compose up -d`:

```sh
SCHOOL_NAME=Songthrush, hudební škola
SCHOOL_ADDRESS=Ulice 1, 602 00 Brno
SCHOOL_COMPANY_ID=12345678
SCHOOL_BANK_ACCOUNT=123456789/0100
```

Until then invoices carry a placeholder bank account. Invoices show no VAT.
`SONGTHRUSH_PORT` changes the port.

## Emails, text messages and card payments are not real yet

- Every email is written as a file into `outbox/email/`, every text message into
  `outbox/sms/`. **Nothing is sent.** A parent's sign-in link is in the newest file in
  `outbox/email/`.
- Card payment is a **test mode**: a page with "Pay" and "Decline" buttons. No money
  moves: "Pay" marks the invoice or the summer course place as paid, and money "returned to
  the card" is only noted. Do not put this in front of real families until a real provider
  has replaced it.

Each is behind one interface, so a real service replaces one file:
`backend/messages/messages_app/channels.py` and `backend/billing/billing_app/cards.py`
(a real card provider also needs a route that receives its confirmations).

## The summer course

1. The office makes it under "Letní kurz": only the first day is entered, at least 8 days
   ahead. This takes the hall for five mornings.
2. The director sets the price there. From then on parents can book in their portal.
3. A week before the start the system decides by itself. With fewer than 6 paid places it
   cancels the course, returns the money and sends the emails.

The office can also cancel the course before it starts (a wrong date, an ill teacher), with
the same refunds and emails. A refund that the card provider refuses shows as
"ČEKÁ NA VRÁCENÍ" and is tried again every day.

## Backups

Every night at 02:00 each of the four databases is copied into `backups/<date_time>/`,
and copies are kept for 30 days. If the computer was off at night, the copy is made when
it starts. A copy now: `./songthrush backup`.

**The `backups` folder is on the same computer as the data.** A broken or stolen disk
takes both. Copy the folder somewhere else regularly (an external disk, another
computer). Work done after the last copy cannot be brought back.

### Restoring a backup

```sh
./songthrush restore 2026-12-03_020000
```

Run `./songthrush restore` without a name to see the list. It asks you to type `yes`,
stops the system, saves a safety copy of the present data (named `…-before-restore`),
puts all four databases back as they were, and starts again. Everything entered after
that backup is gone; to undo the restore, restore the `before-restore` copy.

**Česky:** v této složce spusťte `./songthrush restore` – vypíše seznam záloh. Potom
`./songthrush restore <název zálohy>` a napište `yes`. Vše zapsané po vybrané záloze se
ztratí; současný stav se předtím sám uloží jako záloha s koncovkou `before-restore`.

Files already in `outbox/` are not touched by a restore. A family whose data was deleted
and comes back with an old backup is deleted again by the next daily run.

## What happens by itself

Once a day: the decision about the summer course, payment reminders (7 days after the due date), the list of unpaid invoices and
the block on make-up bookings and on places for
the next term (30 days), places not confirmed by the date are released,
and families that left a year ago are deleted (invoices stay for ten years).
`./songthrush daily` runs it now.

The office does the rest by hand: issuing the term's invoices (the screen suggests the
date two weeks before the term), loading the bank statement, asking students whether they
go on, and closing a month for teachers' pay.

## How some rules are applied — please check these

Where the idea left room, the system does this:

- **Money back for first-term lessons arrives in September.** It is due only if no
  make-up lesson took place by the end of the term, and the second term's invoice goes
  out before the first term ends. The office sees the amounts under "money back owed" and
  can pay them by hand instead.
- Money back is the **list price** of one lesson, also for a child who had the 10 %
  discount.
- The number of lessons in a term differs by weekday (for example 18 on Fridays, 20 on
  Tuesdays in the first term of 2026/27), so the value of one lesson differs too.
- With the discount, the amount to pay rounds down (the discount rounds up).
- **Family discount.** A term is billed by the rule of its start date
  (`money.FAMILY_DISCOUNT_15_FROM`, 1 February 2027, the second term of 2026/27): from
  then 15 % off for every child but the first, on courses **and instrument rent**; before
  that 10 % on courses only. The "first" child is the one with the highest total for the
  term (courses plus rent), as before. The deposit gets no discount, as it is paid back.
  Invoices already sent are never recalculated; their discount lines say 10 % as before.
- Instrument rent is charged for every term while the instrument is out, in full, until
  its return is recorded.
- A student who stops in the middle of a term gets no money back automatically.
- "The next term" is any term that has not started. A family with an invoice 30 days
  overdue is still asked whether it goes on, and its place is kept until the date, but
  neither the parent nor the office can confirm it before the invoice is paid. Unpaid by
  the date, the place goes to the waiting list. A place confirmed or offered before the
  30th day stays, and such an offer can still be accepted. A mid-term start in the
  running term is not blocked.
- Reminders and the 30-day block know only the payments loaded so far. **Load the bank
  statement every week**, or a family that has paid can get a reminder.
- **Summer course.** Only children in a family account the school already has can be
  booked. The age counts on the first day. The five days follow each other as calendar
  days, so choose the first day with weekends and 5–6 July in mind.
- The decision is made when the day one week before the start begins, so a booking must be
  paid by the evening before. A course that goes ahead takes bookings up to the day before
  it starts and is not cancelled by itself later.
- A place is held for 30 minutes while the parent pays. Money that arrives after the place
  is gone goes back to the card.
- The summer course gives no sibling discount, is open also to a family with an overdue
  invoice, and does not count for teachers' pay. Its emails cannot be switched off.
- A parent cannot cancel one booking, and the office has no button to refund one child.
- Excusing a make-up lesson does not give another one.
- A free trial lesson counts for the teacher's pay.
- An application sent with the email of an existing family is added to that family once
  the office acts on it. The public form does not check that the sender owns the address,
  so look before you offer a place.
- A wrong invoice is cancelled, not deleted: it keeps its number, and its items can be
  billed again. An invoice with a payment on it cannot be cancelled.

## How it is built

| Part | What it does |
|:--|:--|
| `gateway` | nginx: the web UI (`web/`, React and TypeScript) and the way to the services |
| `identity` | accounts, roles, sign-in |
| `school` | rooms, school year, families, teachers, joining, timetable, lessons, attendance, make-ups, concerts |
| `billing` | prices, invoices, payments, bank import, instruments, teachers' pay |
| `messages` | email, text messages, the parents' choices |
| `*-db` | one PostgreSQL for each service; only that service and the backup can reach it |
| `nats` | events between the services |
| `backup` | the nightly copies |

The services are Python with FastAPI and never read each other's databases. Each keeps
the copy it needs from the others' events. An event is saved in the sender's database in
the same transaction as the change and delivered through NATS at least once; receivers
ignore repeats. So a screen may lag a second or two behind another service. If handling
an event keeps failing, the receiver retries it and handles nothing newer until it
succeeds; look for `ERROR` in `docker compose logs`.

## Deploying to Kubernetes

The files are in `deploy/`. They have been rendered with `kubectl kustomize` but
**never applied to a cluster**.

1. `docker compose build`, then tag and push the five `songthrush-*` images to your
   registry.
2. In `deploy/kustomization.yaml` set the image names, `BASE_URL` and the school's
   details. In `deploy/k8s/gateway.yaml` set the host name and TLS.
3. `cp deploy/secrets.env.example deploy/secrets.env` and fill it in. Keep it private.
4. `kubectl apply -k deploy`
5. `kubectl -n songthrush exec -it deploy/identity -- python -m identity_app.cli create-director --email … --name …`

Backups run as a CronJob into the `backups` volume; copy them out of the cluster.
Restore: `deploy/restore-k8s.sh` (without a name it lists the backups). NetworkPolicies
need a network plugin that enforces them. Before real use: HTTPS, real mail, SMS and card
providers (in the cluster the "outbox" is only a volume).

## Development

```sh
# Rules and cross-service flows, in-process, no Docker needed
cd backend && uv run --no-project --python 3.13 --with-requirements requirements-dev.txt pytest

# The whole system in Docker, as a separate project that leaves your data alone
e2e/run.sh

# The web UI with live reload against a running system
cd web && npm install && npm run dev
```

A change of a database model needs a new Alembic revision in that service's
`migrations/versions`; services apply new revisions when they start.
