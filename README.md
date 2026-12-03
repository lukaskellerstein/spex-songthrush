# Songthrush

The system of the Songthrush music school: applications, timetable, lessons and attendance,
invoices and payments, instrument rental, teachers' pay, messages to parents and concerts.

This page is for the people who run it. What it has to do is in [IDEA.md](IDEA.md); how it
is built is in
[the architecture spine](_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md).

**It is not ready for real families yet.** Read [What is not real](#what-is-not-real) and
[Before real use](#before-real-use) first.

All commands below are typed in a terminal, in the folder that holds this file. The
computer needs Docker with Compose (for example Docker Desktop), and Docker must be running.

## Start

```sh
docker compose up -d --build --wait
```

The first start takes several minutes. When the command returns, open
<http://localhost:8080> in a browser. The same command starts the system again later.

No configuration file is needed. To change a setting (for example `GATEWAY_PORT`, if port
8080 is taken), copy [.env.example](.env.example) to a file named `.env`, change the line
and start again. The built-in passwords and secrets are for trying it on one computer only.

To see whether everything is well:

```sh
docker compose ps
```

Every part should say `healthy`.

## The first director

Once, after the first start. Use your own address and a password of at least 10 characters:

```sh
docker compose exec identity python -m app.cli create-director --email boss@example.com --password 'choose a long password'
```

If the director forgets the password, set a new one:

```sh
docker compose exec identity python -m app.cli create-director --email boss@example.com --password 'another long password' --force
```

## Daily work

Office, director and teachers sign in with e-mail and password. Parents have no password:
on the sign-in page they ask for a link, and it comes to them by e-mail. The screens for
staff are in Czech; the names below are what the menu says.

**Setting up (once, and each school year)**

1. **Účty** (Accounts): the director makes accounts for the office; the office makes them
   for teachers.
2. **Školní rok** (School year): the year, its two terms and the holidays.
3. **Budovy** (Buildings): buildings, opening hours, rooms and what is in them.
4. **Kurzy a ceny** (Courses and prices): group courses; the director sets the prices.
5. **Učitelé** (Teachers): which instruments each one teaches; teachers (or the office)
   say when they can teach.
6. **Sazby a nájemné** (Rates and rent): the director sets each teacher's hourly rates and
   the rent and deposit for instruments.

**Joining**

- **Přihláška** is the public application form; its entries appear in **Přihlášky**.
  There the office invites to a trial lesson, offers a place or puts the child on a waiting
  list (**Čekací listiny**). Group times are made on **Skupiny**.
- The parent accepts the offer after signing in. The lessons then appear in **Rozvrh**.
- **Rodiny** (Families): contacts, children, marking a family as left.

**Lessons**

- Teachers mark attendance in **Rozvrh** after each lesson. The office can too.
- **Rušení lekcí**: cancel several days at once (illness, closure). **K přesunu**: give
  cancelled group lessons a new date. Teachers offer make-up times in **Náhradní termíny**.
- **Zápis na pololetí**: asking families to confirm their place for the next term.

**Money**

- **Faktury**: choose the term and press **Vystavit faktury**. Check the preview first;
  an issued invoice cannot be taken back.
- **Banka**: download the statement from the bank and press **Nahrát výpis**. The file is a
  CSV whose first line is exactly
  `date;amount;currency;variable_symbol;account_name;message`, with dates as `2026-09-30`.
  Payments that match no invoice are listed to be assigned by hand.
- **Neuhrazené**: unpaid invoices. Reminders go out by themselves.
- **Vratky**: money to be given back.

**Renting an instrument** (**Nástroje**)

1. Add each instrument once, with its number, kind, size and condition.
2. **Zapůjčit**: choose the student and the term. Rent and deposit go on the invoice.
3. When it comes back, **Zaznamenat vrácení** with its condition; then record the deposit
   as returned once you have sent it.

**Closing a month** (**Odměny učitelů**, Teachers' pay)

1. When the month is over, every lesson in it needs its attendance marked.
2. **Uzavřít měsíc**. If lessons are unmarked, they are listed; mark them and try again.
   If a teacher has no rate, the director sets it in **Sazby a nájemné**, then close again.
3. **Stáhnout pro účetní (CSV)** gives the file for the accountant.

A closed month cannot be changed.

**Messages and the rest**

- **Zprávy**: an e-mail to the whole school, a teacher's families or a course.
  **Odeslané zprávy** shows what was sent.
- **Koncerty**: concerts. **Čísla**: numbers about the school.

## Sample data

To try the system with a made-up school (2 buildings, 11 rooms, 22 teachers, 40 families,
the price table, the school year 2026/27 and a filled timetable):

```sh
scripts/sample-data.sh
```

It takes about a minute and prints the accounts and the password to sign in with. It works
only on a system with no families, no school set up and no teachers (a director may
exist), and otherwise changes nothing. **Never use it on the real system.** To return to an empty
system after trying, see [Throwing everything away](#throwing-everything-away).

## Backups

A backup of all four databases is made **every night at 01:30** into `data/backups/`, one
folder per backup, named by date and time. If the computer was off then, one is made at the
next start. Each is read back before it counts. Backups older than 30 days are removed;
the newest good one is always kept.

To make one now (the system must be running):

```sh
scripts/backup.sh
```

**Check now and then** that `docker compose ps` says `healthy` for `backup`. `unhealthy`
means the last backup failed or the newest one is more than 26 hours old. The reason is in:

```sh
docker compose logs backup
```

**A backup on the same computer is lost with the computer.** Copy `data/backups/`
somewhere else regularly (an external disk, another place). Two rules for those copies,
because they hold personal data: delete copied backups older than 30 days, and always keep
the file `erased-families.txt` with them (it lists, by number only, families that must stay
erased). A backup also does not contain `data/outbox/` or your `.env` file; copy `.env`
somewhere safe.

## Restore

Restoring puts all four databases back to a backup. **Everything entered after that backup
is gone.** List the backups:

```sh
scripts/restore.sh
```

Restore one, using a name from the list:

```sh
scripts/restore.sh 2026-12-03_19-12-04
```

It checks the backup, asks you to type `yes`, stops the system, saves the present state as
a backup ending `-before-restore` (so you can go back), restores, and starts again. A
damaged backup is refused before anything is touched. If it stops with an error, read what
it printed: it says what state the data is in and what to do. Do not run two restores at
once.

If the present databases are too damaged to be saved first, and only then:

```sh
scripts/restore.sh 2026-12-03_19-12-04 --yes --without-saving
```

(`--yes` skips the question.)

**What a restore cannot undo.** Check these afterwards:

- Applications, marks, invoices and payments entered after the backup are gone.
- Invoices issued after the backup are gone, and **their numbers will be used again**. Look
  in `data/outbox/email/` for invoices that already went out.
- A family who paid after the backup **may already have been sent a reminder**, or be blocked
  from booking make-ups: the daily check of unpaid invoices runs from 06:00 as soon as the
  system is up, possibly before you can do anything. Load the latest bank statement **at
  once** (a payment that matches its invoice lifts the block; assign unmatched ones in
  **Banka**), then look in `data/outbox/email/` and tell those families.
- Messages that were sent stay sent; ones still waiting at the time of the backup are sent
  again.
- Message files of anything sent after the backup stay in `data/outbox/`, and erasing that
  family later will not remove them. Delete them by hand.
- Accounts blocked and passwords changed after the backup are as they were before.
- Everyone has to sign in again.

Families erased after the backup was made are erased again automatically.

## Stop

```sh
docker compose down
```

The data stays. Start again with the command under [Start](#start).

### Throwing everything away

This deletes **all data in the databases**, with no way back except a backup:

```sh
docker compose down -v
```

The folders `data/outbox/` and `data/backups/` stay; delete them yourself if wanted.

## Tests

```sh
scripts/test.sh            # all suites except the end-to-end one
scripts/test.sh identity   # one of: common identity school billing messages web gateway backup
scripts/test.sh e2e        # the whole path from application to month close
```

Tests run in containers with their own throwaway databases and leave a running system and
its data alone. Run one at a time.

## What is not real

- **E-mail and text messages are not sent.** Each is written as a file in
  `data/outbox/email/` or `data/outbox/sms/`. Parents' sign-in links arrive there.
- **Card payments are a test provider.** No money moves.
- **The bank is a file you upload.** Nothing connects to a bank, and the file's format is
  the system's own (see above): a real bank's export may need converting.
- The default bank account on invoices is not a real account.
- No VAT.
- The Kubernetes files in [deploy/k8s](deploy/k8s/README.md) were never applied to a
  cluster.

## Before real use

- Choose and build a real **e-mail** sender and **text message** provider, and a **card**
  provider (or leave cards out). Without e-mail, parents cannot sign in.
- Check with an accountant: VAT, what an invoice must show, how long to keep it, and the
  teachers' pay file. Check the handling of personal data, children's included, with
  someone who knows the law. The answers the system assumes are listed in the
  [requirements](_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md) for
  the owners to confirm.
- In `.env`, **before the first start** with real data: your own `INTERNAL_TOKEN_SECRET`,
  `CARD_CALLBACK_SECRET` and database passwords, the school's `SCHOOL_ACCOUNT_NAME` and
  `SCHOOL_ACCOUNT_NUMBER`.
- Decide where it runs. As it is, it answers only on the computer it runs on. For others to
  reach it you need a server, a domain and HTTPS in front of it, with `PUBLIC_URL`,
  `COOKIE_SECURE=true` and `TRUSTED_PROXIES` set to match.
- Arrange copies of the backups to another place, someone who looks at their health, and
  try a restore on a spare computer.
- Start with an empty system, never one that had sample data.
