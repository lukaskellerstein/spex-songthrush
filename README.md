# Songthrush

The system for the Songthrush music school: parents, teachers, the office and the director.

It runs on one computer, in Docker. No real email, text message or card payment is made.

## Set it up

You need Docker (Docker Desktop on a Mac or Windows).

```sh
docker compose up --build -d
```

Open <http://localhost:8080>. For another port, set `WEB_PORT`. To stop it:
`docker compose down` (the data stays). **Never** add `-v`: that deletes all data.

### The first director account

Make it once, after the first start. The command asks for a password (10 characters or more).

```sh
docker compose exec identity python -m identity.cli create-director --email you@example.org --name "Your Name"
```

The director signs in and makes the office accounts. The office makes the teacher accounts.

### Sample data, to try it out

Two buildings with 11 rooms, 22 teachers, 40 families, the price table, the school year
2026/27 with a timetable for term 1, and 40 instruments:

```sh
./scripts/sample-data.sh
```

It prints the password of the sample teachers. It never runs by itself. Do not run it on a
system that holds real data.

### Where messages go

Every email and text message is written as a file into the `outbox/` folder
(`outbox/email/*.eml`, `outbox/sms/*.txt`). On Linux, make the folder writable for the
container before the first start: `mkdir -p outbox && chmod 777 outbox`.

Parents sign in at <http://localhost:8080/parent> with a link sent to their email. The link
works once, for 30 minutes.

## The office's work

The office and teachers sign in on the first page. The screens are in Czech.

**Once before each school year**
1. *Školní rok*: the two terms, holidays and breaks.
2. *Kurzy a ceník*: courses; the director sets the prices.
3. *Učebny*, *Učitelé*: rooms and opening hours; teacher accounts, what and when they teach.
4. *Odměny učitelů*: the director sets each teacher's hourly rates.

**All the time**
- *Přihlášky*: new applications, trial lessons, offers and the waiting list.
- *Rodiny*, *Rozvrh*: families, students, weekly times, cancelling and moving lessons.
- *Nástroje*: lend an instrument, take it back, record the deposit paid back.
- *E-mail rodičům*: one email to a teacher's, a course's or all parents.
- *Koncerty*: plan a concert and its program (the photo yes or no stands beside each
  student), then confirm it. Lessons that clash are cancelled by the school.
- A teacher marks every lesson in *Moje lekce* and offers times in *Náhradní lekce*.

**Before each term**
1. *Další pololetí*: ask families whether they go on.
   A family with an invoice more than 30 days overdue is marked in the list. It cannot confirm,
   and you cannot offer or add it a place in a term that has not started, until it pays. Its
   time is kept only until the confirmation date, so load the bank statement just before it.
2. *Faktury*: two weeks before the term the drafts are ready. Check them, then
   *Odeslat všechny návrhy*. Money back for lessons not made up is recorded after a term ends,
   so send the February invoices after 31 January if it should be on them.

**Each week**
- *Platby*: load the bank statement; sort the rows that did not match; look at who has not
  paid; send back by bank what is on the to-return list and mark it.

**The summer course** (*Letní kurz*)
- The office sets up the course with its first day, a Monday in July, at least 8 days ahead.
  It runs Monday to Friday, 9:00 to 12:00, in the hall (the room that holds the most people).
  The director then sets the price; only with a price can parents book.
- Parents book and pay by card at <http://localhost:8080/parent/summer>, with no sign-in and
  no invoice. At most 12 children, from 7 to 12 years.
- With fewer than 6 paid bookings at the end of the day one week before the start, the system
  cancels the course by itself, sends the money back to the cards and emails the parents.
- To cancel one child (for example when ill), open the course and press
  *Zrušit a vrátit peníze*. If a card refund fails, it appears on the to-return list in *Platby*.
- For the accountant, download the file of payments and refunds on the same page.

**After each month**
- *Odměny učitelů*: close the month (every lesson must be marked) and download the file for
  the accountant. A closed month cannot be changed.

**When a family leaves**
- End the students' places in *Rozvrh*, then mark the date in *Rodiny*. One year later the
  family's data is deleted. Invoices stay ten years.

*Přehledy* shows students, rooms, teaching hours, unpaid invoices and lesson counts.

## Backups

Every night after 2:00 the four databases are copied into `backups/<date>/`. Copies older
than 30 days are removed. If the computer was off at night, the copy is made after it starts.

Look into the folder now and then: there should be a folder for last night.
One copy right now:

```sh
docker compose exec backup sh /backup/backup.sh once manual-copy
```

### Restore

This puts **everything** back to how it was on one night:

```sh
./scripts/restore.sh 2026-12-03
```

It says "Done" when the system answers again; give messages between its parts a minute
to catch up.

Run it without a date to see which nights you have. It asks you to type `yes`. Before it
changes anything it saves how things are now into `backups/before-restore-...`, so a wrong
choice can be undone with the same command.

**Know the limits.** The copies are on the same computer. A broken disk or a stolen computer
takes the data and the copies. Copy the `backups/` folder to another place regularly. Up to one
day of work can be lost. The `outbox/` folder is not part of the copies. The copies hold
personal data: keep them as safe as the system itself.

## Replace before real use

- **Secrets.** `compose.yaml` has passwords for your own computer only. Put your own in a
  `.env` file: `INTERNAL_SECRET` (32 characters or more), `IDENTITY_DB_PASSWORD`,
  `SCHOOL_DB_PASSWORD`, `BILLING_DB_PASSWORD`, `MESSAGES_DB_PASSWORD`. Set the database
  passwords before the first start.
- **The school's details on invoices:** `SCHOOL_NAME`, `SCHOOL_ID_NUMBER`, `SCHOOL_ADDRESS`,
  `SCHOOL_BANK_ACCOUNT`. Invoices show no VAT.
- **The privacy notice** is a placeholder (`web/src/locales/cs.json` and `en.json`,
  `parent.privacy.*`).
- **Email, text messages and cards** are stand-ins. A real provider replaces
  `backend/messages/transport.py` and `backend/billing/cards.py`.
- **HTTPS and the address:** set `PUBLIC_URL`, and `COOKIE_SECURE=true`.
- Ask your accountant about the correction documents for cancelled invoices, and check the
  rule that a student who stops gets no automatic money back against your contract.

## Kubernetes

`kubectl kustomize .` builds the files (see `kustomization.yaml` and `k8s/`). They have not
been run on a cluster. Before you deploy: build and publish the two images (`./backend`,
`./web`) and name them under `images`, replace every secret and the address, and add your
own ingress with HTTPS in front of the `gateway` service. `./scripts/check-k8s.sh` checks the
files against the Kubernetes schemas.

## For developers

`./scripts/check.sh` runs the tests, the type checks and the lint. It needs no Docker.
`cd web && npm run e2e` checks the started system in a browser
(first: `npx playwright install chromium`).
