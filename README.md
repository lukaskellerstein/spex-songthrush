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
staff are in Czech; the names below are what the menu says. Staff change their own password
on **Změna hesla** (they give the current one); that signs them out everywhere else.

The office's menu has five headings that open their pages. On a narrow screen (a phone) it
is all behind the **Menu** button.

| Heading | Pages |
|--|--|
| **Výuka** | Rozvrh, Rušení lekcí, K přesunu, Zápis na pololetí, Koncerty |
| **Žáci a rodiny** | Přihlášky, Čekací listiny, Skupiny, Rodiny |
| **Zprávy** | Zprávy, Odeslané zprávy |
| **Peníze** | Faktury, Banka, Neuhrazené, Vratky, Nástroje, Odměny učitelů, Sazby a nájemné |
| **Nastavení** | Školní rok, Budovy, Kurzy a ceny, Učitelé, Účty |

**Přehled**, **Čísla**, **Změna hesla** and, for the director, **Ředitel** are outside the
headings. The page names below are found under them.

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
- **Rodiny** (Families): contacts, children, marking a family as left. Marking it ends each
  of its places from that day (from the next day for a place whose lesson that day has
  already started). Lessons before that are still invoiced if they were not yet; no money
  back is given for lessons from that day on.
  The office also changes a place's weekly time, or ends the place, from a chosen date there.
  A change of weekday can move an end date already set by a few days, so that the last
  week's lesson is neither lost nor added; the e-mail to the family says the new date. That
  lesson can still fall away when the new day is a holiday or after the end of the term. A
  cancelled lesson of that week stays where it was, and so does the end date.

**Lessons**

- Teachers mark attendance in **Rozvrh** after each lesson. The office can too.
- **Rozvrh** shows one week. It can be narrowed to one day of the week and, for the office,
  to a teacher, building or room (on a phone behind **Filtry**). A lesson that has started
  and still lacks attendance says **Neoznačeno**. **Neoznačené lekce** above the timetable
  counts them and lists their weeks; choosing a week shows only its unmarked lessons. The
  office sees all of them, however old; a teacher their own of the current school year.
- A teacher's **Školní rok** shows the term dates, breaks and holidays of the current and
  coming school years, for reading only.
- **Rušení lekcí**: cancel several days at once (illness, closure). **K přesunu**: give
  cancelled group lessons a new date. Teachers offer make-up times in **Náhradní termíny**.
- **Zápis na pololetí**: asking families to confirm their place for the next term.

**Money**

- **Faktury**: choose the term and press **Vystavit faktury**. Check the preview first;
  an issued invoice cannot be taken back. A place that ended before it was invoiced is
  charged for the lessons before its end. A term nobody is enrolled in is listed too, so
  that an instrument rented on into it is invoiced. The school's address and company number
  are printed if set (see [Before real use](#before-real-use)). When money back covers the
  whole sum, the invoice and its e-mail ask for no payment. The list of issued invoices can be
  searched by number, family name (diacritics may be left out) or variable symbol, and
  narrowed to unpaid, overdue or paid ones.
- **Banka**: download the statement from the bank and press **Nahrát výpis**. The file is a
  CSV whose first line is exactly
  `date;amount;currency;variable_symbol;account_name;message`, with dates as `2026-09-30`.
  Payments that match no invoice are listed to be assigned by hand. A row that pays nothing
  (not assigned, or set aside) loses the payer's name, the message and the note 365 days
  after it was loaded (`BANK_WORDS_KEEP_DAYS`); so does a row paying an invoice of an erased
  family. The amount, date and variable symbol stay.
- **Neuhrazené**: unpaid invoices. Reminders go out by themselves. After a
  [restore](#restore) reminders and new blocks are on hold; a banner here and on **Banka**
  says so until a statement is loaded or the hold is lifted by its button.
- **Vratky**: money back for lessons never made up. It is taken off the family's next
  invoice made after it becomes due. Money for the first term is due only after 31 January,
  usually after the second term's invoice: the screen lists the families for whom no invoice
  is left to come, so that the office can repay them by transfer and record it.

**Renting an instrument** (**Nástroje**)

1. Add each instrument once, with its number, kind, size and condition.
2. **Zapůjčit**: choose the student and the term. Rent and deposit go on the invoice.
3. When it comes back, **Zaznamenat vrácení** with its condition; then record the deposit
   as returned once you have sent it.

A rental recorded by mistake can be deleted (**Smazat**) as long as it is on no invoice.

**Closing a month** (**Odměny učitelů**, Teachers' pay)

1. When the month is over, every lesson in it needs its attendance marked.
2. **Uzavřít měsíc**. If lessons are unmarked, they are listed; mark them and try again.
   If a teacher has no rate, nothing is closed or locked: the director sets the rate in
   **Sazby a nájemné**, then close again.
3. **Stáhnout pro účetní (CSV)** gives the file for the accountant.

A closed month cannot be changed. The page shows the newest closed month; older ones open
when clicked.

**Messages and the rest**

- **Zprávy**: an e-mail to the whole school, a teacher's families, a course, or the
  families of everyone who learns one instrument. **Odeslané zprávy** shows what was sent.
  Parents choose which notices they get, trial invitations and moved lessons included. The
  text message about a lesson cancelled on the same day is not sent once the lesson has
  started.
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
means the last backup failed, the newest one is more than 26 hours old, or a restore did not
finish (until it does, no backup is made and none is removed). The reason is in:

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
it printed: it says what state the data is in and what to do. A second restore started while
one is running is refused.

While a restore is unfinished the databases are marked: the four services refuse to start
and report unhealthy, and no backup is made. Run the restore again until it finishes; do
not start the system by hand.

If the present databases are too damaged to be saved first, and only then:

```sh
scripts/restore.sh 2026-12-03_19-12-04 --yes --without-saving
```

(`--yes` skips the question.)

**What a restore cannot undo.** Check these afterwards:

- Applications, marks, invoices and payments entered after the backup are gone.
- Invoices issued after the backup are gone, and **their numbers will be used again**. Look
  in `data/outbox/email/` for invoices that already went out.
- Payments made after the backup are missing. So that nobody is reminded or newly blocked
  from booking make-ups for them, **reminders and new blocks are on hold** after a restore.
  Load the latest bank statement in **Banka** (that lifts the hold; assign unmatched
  payments by hand), or lift the hold with the button there. A family already blocked in the
  backup stays blocked until its payment is in. Card payments are in no statement of their
  own: check them with the card provider.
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
- **Card payments are a test provider.** No money moves. `CARD_PROVIDER=none` removes card
  payment altogether.
- **The bank is a file you upload.** Nothing connects to a bank, and the file's format is
  the system's own (see above): a real bank's export may need converting.
- The default bank account on invoices is not a real account.
- No VAT.
- The Kubernetes files in [deploy/k8s](deploy/k8s/README.md) were never applied to a
  cluster.

## Before real use

Go through this list before the first real family. The settings go in `.env`
(see [.env.example](.env.example)); on Kubernetes in `deploy/k8s/secret.yaml`.

- [ ] **Card payments.** Set `CARD_PROVIDER=none` until a real provider has been chosen and
  built. The default, `fake`, lets a parent "pay" with a test card and no money moves.
- [ ] **Secrets**, your own, 32 random characters or more: `INTERNAL_TOKEN_SECRET` and
  `CARD_CALLBACK_SECRET`.
- [ ] **Database passwords** (`IDENTITY_DB_PASSWORD`, `SCHOOL_DB_PASSWORD`,
  `BILLING_DB_PASSWORD`, `MESSAGES_DB_PASSWORD`), set **before the first start**.
- [ ] **Bank account.** The default `SCHOOL_ACCOUNT_NUMBER` is a placeholder, not a real
  account. Set it before the first invoice: an issued invoice cannot be changed.
- [ ] **School details** on invoices: `SCHOOL_ACCOUNT_NAME` (the school's name),
  `SCHOOL_ADDRESS` and `SCHOOL_COMPANY_ID` (IČO). Also before the first invoice.
- [ ] **E-mail and text messages.** Nothing is sent: both only land as files in
  `data/outbox/`. Real senders must be chosen and built; without e-mail, parents cannot
  sign in.
- [ ] **Address and HTTPS.** As it is, the system answers only on the computer it runs on.
  For others you need a server, a domain and HTTPS in front of it, with `PUBLIC_URL`,
  `COOKIE_SECURE=true` and `TRUSTED_PROXIES` set to match.
- [ ] **Backups off the machine.** Arrange copies of `data/backups/` to another place,
  someone who looks at their health, and try a restore on a spare computer.
- [ ] **No sample data.** Start with an empty system, never one that had sample data.
- [ ] **The first director's password.** A long one of your own, not one from this page.
- [ ] **Legal checks** with an accountant and someone who knows the law: VAT (none is
  charged), what an invoice must show, how long records are kept, the teachers' pay file,
  and the handling of personal data, children's included. The answers the system assumes
  are listed in the
  [requirements](_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md) for
  the owners to confirm.
