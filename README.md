# Songthrush

The system of the Songthrush music school: for parents, teachers, the office and
the director. What it should do is in [IDEA.md](IDEA.md) and
[docs/decisions.md](docs/decisions.md).

**It is ready to try, not yet to run the school with.** Email and text messages
are written to files, card payments are fake, and it runs on one computer. See
[Before real use](#before-real-use).

## Start

You need Docker (Docker Desktop is enough).

```sh
docker compose up -d        # or: ./songthrush up   (also rebuilds after changes)
./songthrush create-director you@example.com "Your Name"
```

Open <http://localhost:8080>. Another port: `SONGTHRUSH_PORT=9000 ./songthrush up`
(keep the variable set for the other commands too).

The director creates the office accounts, the office creates the teacher accounts
(**Účty**). Parents sign in with a link sent to their email; on this computer the
"email" is a file in `outbox/email/`, and text messages are in `outbox/sms/`.

## Try it with made-up data

```sh
./songthrush sample-data
```

Two buildings, 11 rooms, 22 teachers, 40 families, the price table and the
school year 2026/27. It prints the password of the made-up office and teacher
accounts, and refuses to load into a system that already has data. To start
again from nothing (**deletes everything**): `docker compose down -v`.

## Before the first term (in this order)

1. **Nastavení školy** (office): buildings, opening hours, rooms, group courses,
   the school year, then the breaks. Public holidays are added for you.
2. **Ceny a sazby** (director): the term prices of the new year, instrument rent
   and deposit, and each teacher's hourly rates.
3. **Účty** (office): teachers and the hours they can teach.
4. **Rozvrh**: group lessons. Individual lessons appear when a place is offered.

The seven instruments for individual lessons are there from the start.

## The office's regular jobs

| When | Where | What |
|---|---|---|
| New application | Přihlášky | trial lesson, then offer a place, or waiting list |
| Before a term | Rozvrh → Potvrzení | ask current students to confirm, with a date; **Kdo pokračuje** shows each answer |
| Before that date | Platby | load the latest bank file, so that families who have paid get their offer in time |
| Two weeks before a term | Faktury | check the list, send. Press again later for late joiners |
| Weekly | Platby | load the bank file, sort out the rest, look at unpaid and money back |
| Another time, teacher or group | Rodiny | "Změnit čas / učitele". Do not end the place and offer a new one: that bills again |
| Another instrument size | Nástroje | record the return first, then rent the new one (within 14 days) |
| Teacher ill | Lekce | cancel all their lessons for those days |
| Spring | Letní kurz | the director sets up the summer course (below) |
| After a month | Uzávěrka | close it, download the file for the accountant |
| Family leaves | Rodiny | "Rodina odchází"; data is deleted a year later |

The system does these by itself, once an hour: lapse unconfirmed places, reminders and the
blocks for unpaid invoices (below), money back after a term ends, cancelling a
summer course with too few children, deletion of departed families. A family counts as departed when you marked it so, or when it
has had no place and no open application (the waiting list is open).

## Unpaid invoices

30 days after the due date, until everything that old is paid, a family:

- cannot book make-up lessons;
- cannot be offered, accept or confirm a place in a term that has not started.
  Places in the running term are not affected, and a place already confirmed stays.

When you ask students to go on, a late family's usual time is held until the
confirmation date. The family gets an email saying why, and **Kdo pokračuje** shows
"nenabídnuto – neplatí". Paying by card, or loading or assigning the bank payment,
sends the offer. Unpaid at the date, the time is released like any unconfirmed one.

## Summer course

The director enters the first day, the hall and the price (**Letní kurz**), more
than a week ahead. Parents book on the website and pay by card at once, with no
invoice. A week before the start, with fewer than 6 paid places the course is
cancelled and the money goes back to the cards. The same page lists the children
and the parents' phones. The details are in [docs/decisions.md](docs/decisions.md).

Not in the system:

- Teachers of the course, and their pay.
- One family cancelling its own place, or the school cancelling the course for
  another reason than too few children. Return that money in the card provider.
- A list of the card money for the accountant. It has no invoice and no number.

The computer must be running around the check day. A check that is missed until
the course has started cancels nothing.

**Known weakness:** a place is held for 30 minutes while a parent pays, and booking
needs no account. Someone who keeps starting bookings without paying could make
the course look full, and it would then be cancelled. In the office list such
places show as "právě platí". Add a bot check before real use if that matters.

## Backups and restore

Every night at 02:00 all four databases are copied to `backups/`. If the computer
was off then, the copy is made when Songthrush next starts. Copies are kept for
30 days.

```sh
./songthrush backups               # list them
./songthrush backup                # make one now
./songthrush restore NAME          # put one back
```

Restore replaces **all** data with that copy. It first saves the present state as
`..._before-restore`. Afterwards:

- What was entered after the copy is gone. Enter it again.
- If invoices were **sent** after the copy, their numbers will be given out again.
  Tell the accountant before sending anything.
- Load the latest bank file again; payments already known are skipped.
- Summer course card payments made after the copy are gone from the system. Compare
  with the card provider.

Backups sit on the same computer as the data. **Copy the `backups` folder to
another place regularly**, or a broken or stolen computer loses everything. They
contain personal data, so protect that copy.

## Money back: when it arrives

Money for a lesson cancelled by the teacher or school is due only when the term
ends without a make-up. The invoice for term 2 goes out before term 1 ends, so
**term 1's money back appears on September's invoice**. A family that does not
continue is listed under **Platby → Peníze k vrácení**, to be paid by bank
transfer.

## Before real use

- Ask the accountant what record they need for summer course money, which has no
  invoice.
- With a real card provider: its webhook calls `captured` in
  `backend/st_billing/summer.py` for summer course payments. Test that money
  really goes back (`refund` in `backend/st_billing/cards.py`), and remove the two
  `fake-card` routes and pages.
- Replace the file outbox with a real mail and SMS service
  (`backend/st_messages/gateways.py`), and the fake card provider with a real one
  (`backend/st_billing/cards.py`).
- Set your bank account: `BANK_ACCOUNT=123456789/0100`. Invoices show a
  placeholder until then.
- Behind a proxy, set `TRUSTED_PROXY` (gateway) to its address, so that request
  limits count each visitor and not the proxy.
- Set `DB_PASSWORD` **before the first start**, serve over HTTPS, and set
  `COOKIE_SECURE=1` and `PUBLIC_URL`. By default it listens on this computer only.
- Have the accountant and a lawyer look at the invoice and the handling of
  personal data. The invoice has no supplier name, address or company number yet.
- The database tables are created on first start. There is **no migration tool
  yet**: add one before changing the data model of a system holding real data.

## Parts

```
gateway/        nginx: the only way in; asks identity who is calling
web/            React + TypeScript
backend/        Python + FastAPI: st_identity, st_school, st_billing, st_messages
                (st_common: events, shared plumbing); one PostgreSQL each
ops/backup/     nightly copy and restore
deploy/k8s/     files for Kubernetes (not deployed anywhere)
```

Services never call each other or read each other's database; they send events
through NATS. `./songthrush test` runs the tests (needs Docker, uv and npm).
