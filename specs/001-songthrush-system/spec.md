# Feature Specification: Songthrush School System

**Feature Branch**: `whole/speckit`

**Created**: 2026-12-03

**Status**: Accepted (owner, 2026-12-03, including the recommendations made after analysis)

**Input**: User description: "Build the whole Songthrush system described in IDEA.md", with the
owners' decisions recorded in full in [owner-decisions.md](./owner-decisions.md). `IDEA.md` is part
of this input.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Set up the school and sign in (Priority: P1)

The director and the office set up the school: accounts, buildings, rooms, the school year with
its terms and breaks, courses, prices, teachers, their pay rates and the hours they can teach.
Everyone can then sign in and see what their role allows.

**Why this priority**: nothing else works without people, rooms, dates and prices.

**Independent Test**: from an empty system, create the first director, then an office account, a
teacher account and the school's data; each person signs in and sees only what their role allows.

**Acceptance Scenarios**:

1. **Given** a new system, **When** the setup command for the first director is run, **Then** the
   director can sign in with email and password.
2. **Given** a signed-in director, **When** they create an office account, and that office user
   creates a teacher account, **Then** both can sign in with email and password.
3. **Given** a parent with a family account, **When** they ask for a sign-in link and open it,
   **Then** they are signed in without a password, and the same link does not work again.
4. **Given** a school year with two terms, public holidays and breaks, **When** the office views a
   weekly lesson slot, **Then** its lesson dates contain no holiday or break day.

---

### User Story 2 - Apply, try, and get a place (Priority: P1)

A parent applies on the website for a child. The office invites the child to a free trial lesson
and then offers a place with a teacher, a weekly time and a room. The parent accepts or declines.
When no place is free, the application waits in a queue.

**Why this priority**: this is how students enter the school.

**Independent Test**: submit an application, run it through trial, offer and acceptance, and check
that the student appears in the timetable; submit one for a full group and check the waiting list.

**Acceptance Scenarios**:

1. **Given** a visitor with no account, **When** they apply for a child with an instrument, suitable
   days and times and previous experience, **Then** the office sees the application and the parent
   can sign in to follow it.
2. **Given** an application, **When** the office offers a place, **Then** the parent gets an email
   and can accept or decline it; on acceptance the weekly lesson exists in the timetable.
3. **Given** a group that is at its size limit, **When** another child applies, **Then** the
   application joins that group's waiting list in order of arrival.
4. **Given** a waiting list with two applications, **When** a place becomes free, **Then** the
   office sees which application is first.

---

### User Story 3 - Plan the timetable (Priority: P1)

The office gives each lesson a fixed weekly time, a teacher and a room. The system refuses anything
impossible and knows every single lesson of the term.

**Why this priority**: attendance, invoices and pay are all calculated from the lessons.

**Independent Test**: enter lessons that break each rule and see them refused with the reason;
enter valid ones and list every dated lesson of the term.

**Acceptance Scenarios**:

1. **Given** a teacher with a lesson at 15:00, **When** the office books the same teacher, room or
   student at an overlapping time, **Then** it is refused and the clash is named.
2. **Given** a teacher whose lesson in the main building ends at 15:00, **When** the office books
   them in the garden house before 15:30 that day, **Then** it is refused.
3. **Given** a drum or piano lesson, **When** the office picks a room that is not the drum room or
   has no piano respectively, **Then** it is refused.
4. **Given** a time outside the teacher's stated hours or the building's opening hours, **When**
   the office books it, **Then** it is refused.
5. **Given** an ill teacher, **When** the office cancels all their lessons for chosen days in one
   step, **Then** every affected lesson is cancelled and every affected parent is told.

---

### User Story 4 - Mark attendance and read notes (Priority: P2)

A teacher marks each lesson and can write a note, such as homework. A parent can excuse a child in
advance and reads the notes.

**Why this priority**: it replaces the paper books and drives make-up lessons and pay.

**Independent Test**: excuse one lesson early and one late, mark a week of lessons, and check what
the parent and the office see.

**Acceptance Scenarios**:

1. **Given** a lesson on Friday at 15:00, **When** the parent excuses the child on Thursday at 15:00
   or earlier, **Then** it counts as excused.
2. **Given** the same lesson, **When** the parent excuses on Thursday at 15:01, **Then** it counts
   as not excused.
3. **Given** a lesson that has taken place, **When** the teacher marks it and adds a note, **Then**
   the parent can read the mark and the note.
4. **Given** a group lesson, **When** the teacher marks it, **Then** each student has their own
   attendance mark.

---

### User Story 5 - Book make-up lessons (Priority: P2)

Teachers offer free times. A parent books one with the child's own teacher for a missed individual
lesson that gives the right to it.

**Why this priority**: it is a main reason parents phone the office today.

**Independent Test**: create missed lessons of each kind and check which of them can be made up.

**Acceptance Scenarios**:

1. **Given** a lesson cancelled by the teacher or the school, **When** the parent opens make-up
   lessons, **Then** they can book an offered time of that teacher at least 24 hours ahead.
2. **Given** one excused make-up already used for a course this term, **When** the child is excused
   again, **Then** no further make-up is offered for that excuse.
3. **Given** a not excused lesson or a group lesson, **When** the parent looks, **Then** there is no
   make-up right.
4. **Given** a family with an invoice more than 30 days past due, **When** they try to book,
   **Then** it is refused with the reason until the invoice is paid.

---

### User Story 6 - Invoice families and collect payment (Priority: P2)

*Scenarios 1, 7 and 8 use the 10 % of term 1; from term 2 see
[004](../004-family-discount-15-percent/spec.md).*

The office sends each family one invoice per term. Families pay by bank transfer or by card. The
office loads the bank statement weekly and sorts out what does not match.

**Why this priority**: the school's income depends on it, and hand-written invoices cost the most
office time.

**Independent Test**: invoice a family with two children, pay one invoice by statement file and one
by card, and load a file with wrong payments.

**Acceptance Scenarios**:

1. **Given** a child with a 7 800 CZK course and a sibling with a 5 400 CZK course, **When** the
   term invoice is made, **Then** the first pays 7 800 and the second 4 860 CZK.
2. **Given** a 7 800 CZK course with 19 lessons in the term, **When** a student starts with 13
   lessons left, **Then** the course is charged as 5 336 CZK.
3. **Given** an unpaid invoice 2026-0012 for 7 800 CZK, **When** a statement is loaded with a
   payment of 7 800.00 CZK and variable symbol 20260012, **Then** the invoice is marked paid.
4. **Given** a payment with no symbol, a wrong amount or a part of the amount, **When** it is
   loaded, **Then** it appears on the list to sort out and no invoice is marked paid.
5. **Given** a statement already loaded, **When** it is loaded again, **Then** nothing is counted
   twice.
6. **Given** an invoice 7 days past due, **Then** the family gets one reminder; 30 days past due,
   it appears on the unpaid list.
7. **Given** a child already invoiced 5 400 CZK, **When** a sibling joins mid-term with a total of
   7 800 CZK, **Then** the sibling pays full price and the additional invoice credits 540 CZK,
   7 260 CZK in all.
8. **Given** a discounted child in a 7 800 CZK course with 20 lessons, **When** one lesson is due
   as money back, **Then** the credit is 351 CZK.
9. **Given** a term that has started, **When** a student leaves, **Then** the term price stays
   owed and the future lessons are removed.

---

### User Story 7 - Receive messages (Priority: P2)

Parents are told by email, and for same-day cancellations also by text message. They choose what
they get. The office can write to groups of parents.

**Why this priority**: offers, invoices and cancellations are useless if parents do not learn of
them.

**Independent Test**: trigger each event and check the messages produced, in the right language
and respecting the parent's choices.

**Acceptance Scenarios**:

1. **Given** a lesson cancelled on its own day, **When** it is cancelled, **Then** the parents get
   an email and a text message, unless they turned these off.
2. **Given** a parent who turned off optional messages, **When** an invoice is sent or a reminder
   is due, **Then** they still get it.
3. **Given** the office writes to the parents of one teacher's students, of one course, or of the
   whole school, **When** it sends, **Then** exactly those families get one email each.

---

### User Story 8 - Continue to the next term (Priority: P2)

Before each term, current students confirm that they go on and keep their time and teacher.

**Why this priority**: it decides who is invoiced and which places are free.

**Independent Test**: open confirmation with a date, confirm one student, let another lapse.

**Acceptance Scenarios**:

1. **Given** an open confirmation, **When** the parent confirms by the date, **Then** the student
   keeps the same teacher and weekly time in the next term.
2. **Given** a student who has not confirmed, **When** the date passes, **Then** the place is free
   and the office sees who is first on the waiting list.

---

### User Story 9 - Protect family data (Priority: P2)

Families control their data: they see only their own, can download it, say yes or no to concert
photos, and it is deleted after they leave.

**Why this priority**: it is a legal duty and most students are children.

**Independent Test**: try to reach another family's data in each role, download a family's data,
and run deletion for a family that left more than a year ago.

**Acceptance Scenarios**:

1. **Given** a teacher, **When** they try to see a student who is not theirs, **Then** it is
   refused.
2. **Given** a parent, **When** they download their data, **Then** they get everything kept about
   their family and nothing about others.
3. **Given** a family that left more than a year ago, **Then** its data is deleted and its invoices
   remain until they are ten years old.

---

### User Story 10 - Rent instruments (Priority: P3)

The office records the school's instruments, rentals, returns, condition and deposits.

**Why this priority**: it matters for about 40 instruments and can follow the core flows.

**Independent Test**: rent, return and repair an instrument and check the invoice and deposit.

**Acceptance Scenarios**:

1. **Given** a free instrument, **When** it is rented for a term, **Then** 900 CZK rent, and a
   2 000 CZK deposit if not already held for this rental, are charged.
2. **Given** an instrument in repair or already rented, **When** the office tries to rent it,
   **Then** it is refused.
3. **Given** a return in good condition, **When** the office records it, **Then** the deposit is
   shown as to be repaid, and the office records when it was repaid.

---

### User Story 11 - Close the month and pay teachers (Priority: P3)

The office closes each month and downloads hours and pay per teacher for the accountant.

**Why this priority**: it depends on attendance being in use.

**Independent Test**: mark a month of lessons, close it, download the file, then try to change it.

**Acceptance Scenarios**:

1. **Given** a month with an unmarked lesson, **When** the office tries to close it, **Then** it is
   refused and the unmarked lessons are listed.
2. **Given** a fully marked month, **When** it is closed, **Then** the file shows each teacher's
   individual and group hours and pay, without lessons the teacher cancelled.
3. **Given** a closed month, **When** anyone tries to change its marks, rates or results, **Then**
   it is refused.

---

### User Story 12 - See how the school is doing (Priority: P3)

The director sees the school's numbers.

**Why this priority**: useful once the data exists.

**Independent Test**: with sample data, compare each figure with a hand count.

**Acceptance Scenarios**:

1. **Given** a term with data, **When** the director opens the overview, **Then** they see students
   and waiting list per instrument and course, room use per week, teacher hours per month, unpaid
   invoices with the amount owed, and lesson outcomes per course.

---

### User Story 13 - Run it, try it, and recover it (Priority: P3)

A developer starts the whole system on one computer and can load sample data. The office restores a
backup when something goes wrong.

**Why this priority**: needed to hand the system over, after there is something to run.

**Independent Test**: start from nothing, load sample data, take a backup, change data, restore.

**Acceptance Scenarios**:

1. **Given** a computer with the required container software, **When** one start command is run,
   **Then** the whole system works there with no outside accounts.
2. **Given** a running system, **When** it is only started, **Then** no sample data appears; **When**
   the sample data command is run, **Then** it does.
3. **Given** last night's backup, **When** the office runs the documented restore command, **Then**
   the data is as it was at the time of that backup.

---

### User Story 14 - Plan concerts (Priority: P4)

The office plans the two yearly concerts with their programs. `IDEA.md` places this after
everything else works.

**Why this priority**: explicitly later.

**Independent Test**: create a concert that clashes with lessons and check bookings and rights.

**Acceptance Scenarios**:

1. **Given** a concert with a program of students, pieces and teachers, **When** it is confirmed,
   **Then** the hall and those teachers are booked for that evening.
2. **Given** lessons that clash with it, **When** it is confirmed, **Then** the office sees them
   first, and they are then cancelled by the school with the usual make-up and money rules.

### Edge Cases

- Two people book the same room, teacher or make-up time at the same moment: only one succeeds.
- A break, holiday or opening hour changes after the timetable exists: the office sees every lesson
  affected before confirming; past lessons do not change.
- A daylight saving change falls between an excuse and its lesson: 24 real hours are counted.
- Invoicing stops halfway: running it again completes it with no duplicate invoice and no gap in
  numbers.
- Money back is larger than the new charges: the invoice total is zero and the rest carries forward.
- A family with money owed to it has no next invoice: it appears on the office's list to repay.
- A booked make-up lesson is cancelled by the teacher: the make-up right returns.
- A parent cancels a booked make-up at least 24 hours ahead: the time is free again and the right
  returns. Later than that, the right is used up.
- A card payment fails or is abandoned: the invoice stays unpaid. A card and a bank payment arrive
  for the same invoice: the second goes to the list to sort out.
- An email address is used to ask for a sign-in link but has no account: the screen says the same
  thing as for a known address.
- A message cannot be written out: the office sees it and can send it again.
- A part of the system is briefly unavailable: nothing already accepted is lost, and the resulting
  messages and charges happen once when it returns.
- An older backup is restored after invoices were sent: their numbers are never given out again,
  and messages already sent are not sent a second time.
- A backup older than a family's deletion is restored: the deletion is applied again.

## Requirements *(mandatory)*

### Functional Requirements

**Accounts and access**

- **FR-001**: System MUST have the roles parent, teacher, office and director. The director can do
  everything the office can.
- **FR-002**: Parents MUST sign in with a one-time link sent to their email, with no password. A
  link works once and expires after 15 minutes.
- **FR-003**: Teachers, office and director MUST sign in with email and password. Repeated wrong
  attempts MUST be slowed or blocked.
- **FR-004**: The first director account MUST be created by one command at setup. The director
  creates office accounts; the office creates teacher accounts. Whoever creates an account can
  reset its password and disable it; the same setup command can reset the director.
- **FR-005**: One family has one account with one or more students; an adult student is a family of
  one. A family MAY have two parent email addresses, each able to sign in to that account.
- **FR-006**: A parent MUST see only their own family. A teacher MUST see only their own students:
  name, the parents' phone and email, and the notes. Office and director see everything.

**School set-up**

- **FR-007**: Office MUST maintain buildings, opening hours, rooms with their equipment (piano,
  grand piano, drums) and capacity, school years, two terms per year, public holidays and breaks.
- **FR-008**: System MUST support individual lessons (piano, violin, cello, guitar, flute, drums,
  singing; 30, 45 or 60 minutes, weekly) and group courses (music theory 1 to 4, Little Songbirds,
  two ensembles; weekly, with size limit and age range, age taken on the first day of the term).
- **FR-009**: The director MUST set prices per school year and each teacher's hourly rate for
  individual and for group lessons. Changes MUST NOT alter sent invoices or closed months.
- **FR-010**: Teachers' available hours MUST be recorded per building.

**Joining and continuing**

- **FR-011**: Anyone MUST be able to apply on the website with child, course or instrument, suitable
  days and times, and what the child already plays.
- **FR-012**: Office MUST be able to schedule a free trial lesson and offer a place (teacher, weekly
  time, room). The parent accepts or declines. An offered place is held until answered or withdrawn
  by the office; a declined offer closes the application.
- **FR-013**: When no place is free, applications MUST wait in a list per instrument or group, in
  order of arrival, and the office MUST see who is first when a place becomes free.
- **FR-014**: Before each term, office MUST set a confirm-by date. Students who confirm keep teacher
  and time; places of those who do not are released after the date.
- **FR-015**: A student MUST be able to start in the middle of a term.
- **FR-016**: A student leaving in the middle of a term MUST have their future lessons removed and
  the place released. Once the term has started, the term price stays owed: nothing is returned or
  dropped for the lessons left. Money back already due for lessons cancelled by the teacher or
  school still applies.

**Timetable**

- **FR-017**: Each weekly lesson MUST have a time, teacher and room, and from it every dated lesson
  of the term, excluding holidays and breaks.
- **FR-018**: System MUST refuse: a teacher, room or student in two places at once; less than 30
  minutes between a teacher's lessons in different buildings; times outside the teacher's hours for
  that building or the building's opening hours; drums outside the drum room; piano in a room
  without a piano; a room too small for the group's size limit; a group over its limit or a student
  outside its age range.
- **FR-019**: Office MUST be able to cancel all of a teacher's lessons for chosen days in one step,
  and to move a cancelled group lesson to another date, subject to FR-018. Office MUST also be able
  to cancel single lessons on behalf of the school. A break or holiday added after an enrolment has
  been invoiced cancels the affected lessons by the school; before that, they are simply not held.

**Attendance and make-up lessons**

- **FR-020**: After each lesson the teacher MUST mark attended, excused, not excused or cancelled by
  the teacher, per student, and MAY write a note that the parent reads. Lessons cancelled by the
  school are recorded as such. A recorded
  parent excuse fixes the mark as excused or not excused by its timing; the teacher can still mark
  attended or cancelled by the teacher. Without one, the teacher chooses any mark.
- **FR-021**: A parent MUST be able to excuse a child. At least 24 hours before the start it counts
  as excused, later as not excused.
- **FR-022**: A missed individual lesson cancelled by teacher or school MUST give a make-up right.
  An excused one MUST give at most one make-up per course per term, if a free time exists, with no
  money back. A not excused one gives neither. Group lessons give no make-up.
- **FR-023**: Teachers MUST be able to offer make-up times in a room, subject to FR-018. A parent
  books one with the child's own teacher, of the same length, within the same term, at least 24
  hours ahead. Make-up lessons are marked like other lessons.
- **FR-024**: If a lesson cancelled by teacher or school has had no make-up by the end of the term,
  its value MUST be credited on the family's next invoice. A make-up that was held, or missed
  without timely excuse, counts as taken place. The next invoice
  means the first one issued after the term has ended and its lessons are marked. A cancelled group
  lesson that is never moved gives no money back; the office sees it on a list.

**Invoices and payments**

- **FR-025**: Office MUST review and send one invoice per family per term, 14 days before the term
  starts, due in 14 days. A student who joins after that is charged on an additional invoice, due in
  14 days. The confirm-by
  date (FR-014) MUST fall before the invoicing day, and the term invoices cannot be sent before it
  has passed.
- **FR-026**: Invoice numbers MUST be year of issue and a sequence with no gaps (2026-0001). Sent
  invoices are never edited or deleted; corrections are new, traceable records.
- **FR-027**: *(From term 2 of 2026/27 the percentage and the rent rule are those of
  [004](../004-family-discount-15-percent/spec.md); the text below is the rule of term 1.)* In a
  family, the child with the highest course total for the term pays full price and
  every other child gets 10 % off their courses. Rent and deposit are never discounted. When a later
  change alters who has the highest total, the discount MUST be recalculated for the whole family.
  Sent invoices stay unchanged; the difference appears as a credit or charge on the new invoice.
  A mid-term joiner's total is what they are charged for that term.
- **FR-028**: One lesson is worth the term price divided by the number of lessons of that student's
  course slot in the term. A later start is charged for the lessons left. Each invoice line is
  rounded down to whole CZK after all calculation. No VAT is charged or shown.
- **FR-029**: Money back is the value of each such lesson. For a child with the family discount of
  the term (10 % in term 1, see [004](../004-family-discount-15-percent/spec.md) for later terms) it is
  calculated from the discounted price the family paid, as it stands after any
  recalculation under FR-027.
- **FR-030**: Invoices MUST include courses, instrument rent and deposit, and credits from the last
  term, and be available to the parent in Czech or English.
- **FR-031**: Parents MUST be able to pay by bank transfer (variable symbol = invoice number without
  the dash) or by card. In this delivery card payment is a clearly marked offline test payment that
  moves no money.
- **FR-032**: Office MUST be able to load the bank statement file (`date;amount;currency;`
  `variable_symbol;account_name;message`). Only a CZK payment with the right symbol and the full
  amount marks an invoice paid; every other payment goes to a list the office resolves by hand,
  recording what was done. Reloading MUST NOT count a payment twice; an unreadable file is refused
  as a whole with the reason.
- **FR-033**: System MUST send one reminder 7 days after the due date, list invoices unpaid 30 days
  after it, and block that family from booking make-up lessons until it pays. The block covers every
  make-up, also for lessons the teacher or school cancelled; money back under FR-024 still applies
  to those never made up.

**Instruments**

- **FR-034**: Office MUST record each instrument with its number, type and size, each rental, return
  and condition, and instruments in repair, which cannot be rented.
- **FR-035**: Rent is 900 CZK per term, charged in full whenever the rental starts. A 2 000 CZK
  deposit is charged once for as long as the rental continues, and is shown for repayment when the
  instrument returns in good condition.

**Teachers' pay**

- **FR-036**: Lessons marked attended, excused or not excused, including make-up and trial lessons,
  count for pay; lessons cancelled by teacher or school do not. A group lesson counts once, at the
  group rate. Pay is rounded down to whole CZK per teacher,
  month and kind of lesson. A group trial visit adds no pay and needs a free place.
- **FR-037**: Office MUST be able to close a month only when every lesson in it is marked, and
  download hours and pay per teacher as a file. A closed month never changes.

**Messages**

- **FR-038**: Parents MUST get an email when a place is offered, an invoice is sent, a payment
  reminder is due, the teacher or school cancels a lesson, and a make-up lesson is booked; for a
  same-day cancellation also a text message.
- **FR-039**: Parents MUST choose which messages they get. Invoices, reminders and sign-in links are
  always sent.
- **FR-040**: Office MUST be able to write one email to the parents of one teacher's students, of
  one course, or of the whole school.
- **FR-041**: In this delivery every email and text message MUST be written as a file to a local
  outbox, nothing is sent outside the computer, and a real sending service can replace this later
  without changing the rest of the system. The same applies to the card payment.

**Reports, personal data, language**

- **FR-042**: Director MUST see students and waiting list per instrument and course per term; use of
  each room per week; teacher hours per month; unpaid invoices and the sum owed; and per course the
  lessons held, excused, not excused and cancelled.
- **FR-043**: Parents MUST say yes or no to concert photos per child (no answer is no), and download
  all data kept about the family.
- **FR-044**: Office records when a family leaves. One year later its data MUST be deleted, except
  invoices, kept ten years. A family with money owed either way is shown to the office first. An
  application that did not lead to joining is deleted one year after it is closed. Bank statement
  rows not matched to an invoice lose the account name and message after one year.
- **FR-045**: Everything parents see MUST be in Czech and English by their choice; office, director
  and teacher screens in Czech. Parent and teacher tasks MUST work on a phone.
- **FR-046**: Changes to money, attendance and pay records MUST record who and when.

**Running, backups, sample data**

- **FR-047**: The whole system MUST start with one command on one computer, and include what the
  owners need to deploy it later. Deploying it is out of scope.
- **FR-048**: All data MUST be backed up every night and copies kept 30 days. Office MUST be able to
  restore with one command explained in the README. A failed backup MUST be visible to the office.
- **FR-049**: One command MUST load made-up sample data as listed in
  [owner-decisions.md](./owner-decisions.md). It never loads by itself.

**Concerts (later)**

- **FR-050**: Office MUST be able to plan concerts with date, time and a program of students, pieces
  and teachers; the hall and those teachers are booked, and clashing lessons are cancelled by the
  school after the office confirms.

### Key Entities

- **Account**: a person who signs in, with a role and a language.
- **Family**: parent contacts, students, message choices, leaving date.
- **Student**: belongs to a family; age, photo consent.
- **Teacher**: available hours per building, two pay rates.
- **Building / Room**: opening hours; equipment and capacity.
- **School year / Term / Break**: dates that decide which lessons exist.
- **Course**: individual instrument and length, or group with size and age limits; price per year.
- **Application**: a wish to join; trial, offer, waiting list position.
- **Enrolment**: a student in a course for a term, with teacher and weekly slot.
- **Lesson**: one dated meeting, regular, trial or make-up; attendance mark and note per student.
- **Make-up right / offered time**: which missed lesson may be replaced, and when.
- **Invoice / Invoice line / Credit**: what a family owes or is owed.
- **Payment / Statement entry**: money received and how it was matched.
- **Instrument / Rental**: number, condition, deposit.
- **Month close**: frozen hours and pay.
- **Message**: what was sent, to whom, in which language.
- **Concert**: program and bookings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A parent completes an application in under 5 minutes, on a phone.
- **SC-002**: A parent signs in, excuses a child or books a make-up lesson in under 2 minutes
  without calling the office.
- **SC-003**: A teacher marks a lesson and writes a note in under 30 seconds.
- **SC-004**: The office prepares and sends a term's invoices for 280 students in under 30 minutes.
- **SC-005**: At least 90 % of statement payments with a correct symbol and amount need no hand
  work; 100 % of the others appear on the list.
- **SC-006**: The timetable never contains a clash or rule breach listed in FR-018.
- **SC-007**: Every amount on invoices and teachers' pay matches a hand calculation by these rules.
- **SC-008**: With the school's full size (280 students, 22 teachers, 11 rooms, a term of lessons)
  everyday screens appear within 2 seconds.
- **SC-009**: A person following the README starts the system with sample data in under 30 minutes,
  and restores a backup in under 15 minutes.
- **SC-010**: No test of another family's or another teacher's data succeeds.

## Assumptions

Chosen where `IDEA.md` and the owners did not say. The owner accepted these on 2026-12-03.

- A student who leaves after the invoice is sent but before their first lesson of the term does not
  owe the course price; the office corrects it with a new record (FR-016, FR-026).
- Between children with equal totals, the eldest pays full price (FR-027).
- The trial lesson is free for the family and paid to the teacher (FR-036).
- Rent is not reduced for a rental that starts mid-term (FR-035).
- "The number of lessons of that course in the term" is counted for the student's own weekly slot,
  because holidays hit weekdays differently (FR-028). A full term always costs the term price.
- The 30-minute travel rule applies to teachers, as `IDEA.md` states, not to students.
- A payment larger than the invoice goes to the list like any other wrong amount.
- Deposits and money owed to families are repaid by the office outside the system and recorded.
- The bank file is UTF-8 text in the shape shown in `IDEA.md`.
- Running on the developer's computer with test payment and outbox messages is the whole delivery;
  real families cannot use it until the owners host it and connect real services.

### Where this differs from IDEA.md or leaves risk (accepted by the owner, 2026-12-03)

- **Extra invoices**: `IDEA.md` says one invoice per family per term; mid-term starts and rentals
  need an additional one (FR-025).
- **Money back arrives later than "the same invoice"**: `IDEA.md` puts money back for last term's
  lessons on the term invoice. Term 2 is invoiced before term 1 ends, so term 1 money back appears
  on the next invoice issued after that, usually in August (FR-024).
- **"The student always gets a make-up lesson"**: not while the family is blocked for an invoice
  30 days overdue (FR-033); the money back still applies.
- **"We must never lose data"**: nightly backups mean that up to one day of work can be lost if the
  computer fails, and backups on the same computer do not survive loss of that computer. Before real
  use, the owners need copies stored elsewhere.
- **No real messages or card payments** yet (FR-031, FR-041).
