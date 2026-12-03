# Songthrush

One system for the parents, the teachers and the office of Songthrush music school.
It runs on your own computer, in Docker (Docker or Podman, with Compose).

## Before you begin

You need one computer that stays with the school, and on it:

- **Docker** (Docker Desktop, or Podman Desktop with Compose), installed and running.
- This folder of files.
- The **terminal**: the window where you type commands. On a Mac it is the app "Terminal".

Type every command below in the terminal, inside this folder, and press Enter. To get
there, type `cd ` (with the space), drag the folder into the terminal and press Enter.

## Start it

```bash
docker compose up --detach --build --wait
```

The first time takes several minutes. When the command ends without an error, open
<http://localhost:8080> in the web browser. To use another port, set `SONGTHRUSH_PORT`.

The system starts again by itself after the computer restarts, once Docker is running.

Stop it with `docker compose down`. The data stays. **Never add `--volumes`** unless you
mean to delete all the school's data.

Set it up in this order:

1. Make the director account (below).
2. The director makes the office accounts, and the office makes the teacher accounts.
3. The office enters the buildings and rooms, the school year and the courses.
4. The director sets the prices.
5. The office adds the families, or lets them apply.

## The first director account

```bash
docker compose exec identity songthrush-director --email you@example.com --name "Your Name"
```

It asks for a password of at least 10 characters. Run the same command again to reset
the director's password.

## Signing in

- **Staff** sign in at <http://localhost:8080/staff> with an email and a password.
- The **director** makes the office accounts. The **office** makes the teacher accounts.
  Whoever makes an account sets the first password and can set a new one. A new password,
  or closing the account, signs that person out everywhere. A closed account cannot be
  opened again.
- **Parents** sign in at <http://localhost:8080> with a link sent to their email. It works
  once, for 15 minutes. A parent account is made when the office adds the family, or by the
  first application to the school.

## School setup

- The **office** keeps the buildings (opening hours) and rooms, the school years (two
  terms and the breaks; Czech public holidays are filled in) and the courses.
- The **director** sets the term prices for each school year, under "Ceník", after the
  office has entered that year.
- Buildings, rooms and courses can be changed, not deleted. For each instrument, say
  whether it needs a room with a piano or the drum room.

## Families and teachers

- The **office** adds each family under "Rodiny": the sign-in email, phone, language and
  students (an adult student is a family with one student). A family that leaves gets a
  date under "Odešli dne". A changed email signs the parent out everywhere.
- **Parents** see their family and say yes or no to concert photos. The answer is no
  until someone says yes.
- A teacher appears under "Učitelé" once the office has made the account. The office
  fills in phone and subjects there.
- **Teachers** enter the hours they can teach in each building under "Moje hodiny". The
  office can change them.

## Personal data

- A **parent** downloads everything the school keeps about their family under "Rodina": a
  ZIP file with data files and the invoice PDFs.
- The **office** sees each child's photo answer beside the name under "Rodiny".
- When a family leaves, the office fills in "Odešli dne" under "Rodiny"; emptying the
  field undoes it. The family signs in and gets messages until its last course ends.
  After that it cannot sign in, so it should download its data before.
- 365 days after the leaving date, the family's data is deleted by itself. This cannot be
  undone. So is the data of someone who applied and never joined, 365 days after their
  last application, also if they are still on the waiting list.
- Invoices stay, with the names on them, until the tenth calendar year after the year of
  issue is over. Pay back any money or deposit you owe a family within the year: once the
  family is deleted, it is no longer listed. A rented instrument that was never returned
  shows as free again.

## Timetable

- The **office** plans the weekly lessons of each term under "Rozvrh": course, teacher,
  room, day, time and students. A lesson that breaks a rule is refused with the reason
  (opening and teaching hours, drum room, piano, group size and age, clashes, 30 minutes
  between buildings).
- The dated lessons of the term follow by themselves, without holidays and breaks, also
  when the office later changes the breaks.
- Give a student a start date when they join after the term began. A change of a lesson
  applies from today; past lessons stay.
- The rules are checked when a lesson is saved. After changing hours, rooms or courses,
  look through the planned lessons.
- **Teachers** see their week and their students' contacts under "Můj rozvrh".
  **Parents** see their children's coming lessons under "Rozvrh" ("Lessons").

## Attendance and cancellations

- **Teachers** mark each lesson after it ends under "Docházka": for each student attended,
  excused, not excused or cancelled by the teacher, with a note such as the homework.
- **Parents** see the notes under "Rozvrh" ("Lessons") and can excuse a child from a
  coming lesson there. At least 24 hours before, it counts as excused; later, as not
  excused. An excuse cannot be taken back.
- When a teacher is ill, the **office** cancels all their lessons for those days under
  "Zrušené hodiny". Parents get an email, and also a text message when the lesson is that
  day. A cancellation cannot be undone for a lesson that has not taken place yet.
- A cancelled group lesson can be moved there to another teaching day of its term, with
  the same teacher. Moving it sends no message.
- Trial lessons are not cancelled by this; plan them again under "Přihlášky".

## Make-up lessons

- A missed individual lesson gets a make-up lesson when the teacher or school cancelled it,
  and once for each course in a term when it was excused. Not excused and group lessons get
  none.
- **Teachers** offer free times with a room under "Náhradní termíny" and see there which
  are booked. A free time holds the teacher and the room.
- **Parents** book under "Náhradní hodiny" ("Make-up lessons"): with the child's own
  teacher, a time as long as the missed lesson, in the same term, at least 24 hours before.
  They get an email. A booking cannot be undone.
- A make-up lesson is marked like any other. If the family misses or excuses it, it is
  used up; if the teacher cancels it, it can be booked again.
- After a term ends, the cancelled lessons that were not made up are recorded for money
  back.

## Concerts

- The **office** plans a concert under "Koncerty": date, start and end, the hall, and the
  program (student, piece, teacher). It may be outside the opening hours.
- The concert books the hall, and the teachers and students of the program. Lessons that
  clash with it, also with 30 minutes between buildings, are cancelled by the school: the
  parents are told and the make-up rules apply. Free make-up times then are withdrawn.
- A trial lesson at that time has to be planned again before the concert can be saved.
- A saved concert cannot be changed or removed, so check it before saving.
- The office sees each child's photo answer in the program. **Parents** see the concerts
  their child plays in under "Koncerty" ("Concerts").

## Joining the school

- A **parent** applies without signing in, at <http://localhost:8080/apply> ("Přihláška do
  školy"). The privacy notice there is a placeholder: the school must supply the text
  (`apply.notice` in `web/src/i18n/`) before the form is used for real.
- The **office** works under "Přihlášky". Each course has a waiting list, first come,
  first served; when a place becomes free, the list says so and who is first.
- The office can invite a child to a free trial lesson (30 minutes) and offer a place
  (teacher, weekly time, room, optionally a start date). Both are checked for clashes and
  the parent gets an email.
- An offered place is held until the parent answers. It does not expire; the office can
  withdraw it, and can reopen a declined application.
- **Parents** accept or decline under "Nabídky" ("Offers"). Accepting puts the student in
  the timetable from the start date.

## Confirming the next term

- Before a term starts, the **office** opens confirmation under "Další pololetí" with a
  last date (confirming is possible to the end of that day). It can change the date until
  it passes. Enter the school year of the next term first.
- No message goes out by itself: tell the parents under "Napsat rodičům".
- **Parents** confirm or decline each place under "Potvrzení míst" ("Confirm places"). A
  confirmed place is in the next term's timetable with the same time and teacher. A group
  place is refused if the child is outside the group's age range in that term.
- Until the date, a place with no answer is held. After it, or when declined, it is free:
  the page and the waiting list say who is first.

## Invoices

- Before the first invoices, the **office** sets under "Faktury" the school's name, address,
  company number and bank account (made up until then) and, to go on after handwritten
  invoices, the next number of the year. The number can be changed only while the year has
  no invoice.
- The **director** sets the prices of the school year. A family whose course has no price
  gets its invoice as soon as the price is set; "Faktury" says which prices are missing.
- The **office** sends the term invoices with one button, from 14 days before the term.
  Each family gets one, due in 14 days, with an email. Press it only for a term that was
  not invoiced by hand.
- A course added after that makes a further invoice at once. Give a student who joins
  late a start date in "Rozvrh"; without one, a new lesson is charged for the whole term. Stopping a course gives no
  money back. Changing the time or length of a course makes no new charge; to correct a
  sent invoice, cancel it.
- A cancelled invoice keeps its number. A new one is made at once from the timetable as it
  is then. Ask the accountant whether this way of correcting is right.
- Money back for lessons of a finished term comes off the family's next invoice, only for
  courses that were invoiced here.
- **Parents** see their invoices under "Faktury" ("Invoices") and download them as PDF.
  Invoices show no VAT.

## Payments

- Once a week the **office** downloads the bank statement and loads it under "Platby" (a
  UTF-8 file with the columns `date;amount;currency;variable_symbol;account_name;message`).
  The right variable symbol and the full amount mark the invoice paid. Loading a file
  again counts nothing twice.
- Every other payment is on a list. Assign it to one or more invoices, or set it aside
  (this cannot be undone). An invoice is paid once the assigned money reaches its total.
  An invoice with money on it cannot be cancelled.
- **Parents** can pay by card. **This is a test page only: it takes no money, and a parent
  who chooses success gets the invoice marked paid.** Do not use the system for real
  families before a real card provider replaces it (`backend/songthrush/billing/cards.py`).
- 7 days after the due date the family gets one reminder. After 30 days the invoice is on
  the unpaid list, and the family cannot book make-up lessons until it pays.
- Money back for a family that gets no next invoice is listed under "Platby". Send it from
  the bank, then press "Odesláno z banky". A family is listed once it has a leaving date
  that has come, or once the next term's invoices are out without a course for it.

## Instruments to rent

- The **office** keeps each instrument under "Půjčovna nástrojů": its own number, kind,
  violin size and condition. Add the kind under "Kurzy" first.
- There it rents an instrument to a student from a term on. The rental goes on until the
  instrument is returned. An instrument in repair or already rented is refused.
- Rent is 900 CZK for each term, also when it starts mid-term, with no sibling discount.
  The deposit of 2 000 CZK is charged once. Both go on the family's invoice: with the term
  invoices, or at once when the term's invoices are already out. A rental cannot be
  removed.
- A later term is charged when the instrument is still out as its invoices are made. If it
  comes back before that term begins, cancel the sent invoice to drop the rent (only while it
  is unpaid).
- At a return the office records the condition. If it is not good, it enters how much of
  the deposit to keep, and why.
- The deposits to pay back are listed under "Platby", with whether the family paid them.
  Send the money from the bank, then press "Odesláno z banky".

## Teachers' pay

- The **director** sets each teacher's rate for one hour of individual and of group lessons,
  under "Sazby učitelů".
- When a month is over and every lesson of it is marked, the **office** closes it under
  "Mzdy učitelů". This cannot be undone: its marks and cancellations can no longer change.
- The office then downloads the month's file (CSV) with each teacher's hours and pay for
  the accountant. Later changes of rates leave it as it is. If a teacher had no rates yet,
  the file waits until the director sets them.
- Attended, excused, not excused, make-up and trial lessons count; cancelled ones do not.
  A trial lesson counts even though nobody marks it, so plan a trial that cannot take
  place to another date **before** its day.

## The school's numbers

The **director** and the **office** see under "Čísla školy":

- students of each instrument and group course in a term, and who waits for it now (the
  waiting list has no term, so it is the same beside every term);
- what became of each course's lessons in the term (took place, excused, not excused,
  cancelled);
- how full each room is in a week: planned lessons and trials against the opening hours;
- each teacher's hours in a month, counted as for pay, from the lessons that have ended and
  are marked;
- every invoice that still asks for money, also one not yet due, and the total owed.

## Messages

- The **office** writes one email under "Napsat rodičům": to the parents of one teacher's
  students, of one course, or of the whole school. Each family gets it once. Families that
  left, and parents who turned office email off, get none. For a teacher or a course, only
  terms that are not over count.
- **Parents** choose their messages under "Zprávy" ("Messages"). Invoices, reminders and
  sign-in links are always sent.
- Automatic messages are in the language of the family.

## Sample data

To try the system with made-up data, with the system running:

```bash
scripts/load-sample-data.sh
```

It loads the two buildings and 11 rooms, the instruments and group courses, the school
year 2026/27 and its prices, 22 teachers, 40 families and a timetable for term 1, all made up. It adds only what
is missing, so it is safe to run again. The sample teachers
(`teacher01@example.com` …) have no password until the office sets one; the sample
parents (`family01@example.com` …) sign in with a link from `outbox/email/`.
Nothing loads it by itself.

## Daily running

**Every day**

- Check that the system opens in the browser.
- Under "Přihlášky" look for new applications and answers.
- Cancel the lessons of an ill teacher under "Zrušené hodiny".

**Every week**

- Load the bank statement under "Platby" and sort the payments left over.
- Send the money back that is listed there.
- Look that there is a backup from last night (see "Backups"), and copy the `backups`
  folder to another device.

**Every month**

- Remind teachers to mark their lessons, then close the month under "Mzdy učitelů" and
  send the file to the accountant.

**Every term**

- Open confirmation of the next term under "Další pololetí" and tell the parents.
- Send the term invoices under "Faktury".

**Every summer**

- Enter the new school year, and the director sets its prices.

## Backups

Every night at 02:00 (Prague time) each of the four databases is copied into the folder
`backups`, into a folder named after the day, such as `backups/2026-12-03`. If the computer
is off or asleep then, the copy is made as soon as it runs again. Copies are kept for 30
days.

- **Copy the `backups` folder to another device** regularly, for example a USB drive kept
  somewhere else. The system does not do this, and a broken disk takes the data and the
  copies on it together.
- The copies hold personal data: keep them as safely as the system itself. A family
  deleted from the system stays in older copies for up to 30 days.
- A copy does not hold the files in `outbox/`.

To make a copy now, for example before a big change:

```bash
docker compose exec backup backup.sh
```

If a nightly copy fails, `docker compose ps` shows `backup` as `unhealthy`.

### Restore a backup

To see which backups there are:

```bash
scripts/restore.sh
```

To restore one, give its name, here the copy of 3 December 2026:

```bash
scripts/restore.sh 2026-12-03
```

It asks you to type `yes`. Then it stops the system for a few minutes, puts **all** the
data back as it was in that copy, and starts the system again.

- Everything entered after the copy was made is gone. A night's copy can lose up to a day
  of work: enter it again, for example by loading the bank statement again.
- Passwords and closed accounts go back too. Close again what was closed since.
- Messages sent after the copy may be sent a second time, such as payment reminders.
- Just before it restores, it saves the data as it is now in a folder named
  `before-restore-…`. If you restored the wrong one, restore that folder.

## When something is wrong

- **The page does not open:** check that Docker is running, then run
  `docker compose up --detach --wait`.
- **To see which part is not working** (each should say `healthy`):

```bash
docker compose ps
```

- **To see what a part wrote**, here billing, and send it to whoever helps you (it can
  hold personal data):

```bash
docker compose logs --tail 100 billing
```

- **The data is damaged or something was deleted by mistake:** restore a backup (above).

## Email and text messages

No real email or text message is sent. Each one is a file in `outbox/email/` or
`outbox/sms/`.

## Working on the code

You need [uv](https://docs.astral.sh/uv/) and Node.js.

```bash
scripts/check.sh              # all tests, type checks and lints
scripts/check.sh --no-docker  # without the tests that start the whole system
cd web && npm run dev         # web UI with live reload, against the running system
```

- `backend/songthrush/` — one folder for each service, and `common/` for what they share.
  Each service has its own database and its own migrations.
- `web/` — the React UI. Signed-in screens are listed in `web/src/screens.tsx`; texts are
  in `web/src/i18n/`.
- `gateway/` — the Nginx gateway. `compose.yaml` starts everything.
- `backup/` — the nightly copies and the restore.
- `deploy/` — the Kubernetes files, for the owners who deploy later (`deploy/README.md`).
  Check them with `scripts/check-kubernetes.sh`; no cluster is needed.
