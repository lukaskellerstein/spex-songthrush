# The owners' decisions

These, with `IDEA.md`, are the specification.

- Technology: a web UI in React with TypeScript. Behind a gateway, four services in Python with FastAPI: identity (accounts, roles, sign-in), school (rooms, the school year, families, teachers, joining, timetable, lessons, attendance, make-up lessons, concerts), billing (invoices, payments, the bank import, instruments, teachers' pay) and messages (email, text messages, the parents' choices). Each service has its own PostgreSQL database, and no service reads another service's database. The services send events to each other through NATS. Each part runs in its own container: one docker compose up starts it all, and it has the files to deploy it to Kubernetes. Do not deploy it and do not start a cluster: the owners deploy it later.
- Card payments: no real provider and no real account. A fake card provider in test mode that runs offline, behind one interface, so a real one can replace it later.
- Email and text messages: no real mail server and no real text message service. Each message is written as a file into a local outbox folder, behind one interface for email and one for text messages.
- Where it runs: on the developer's computer, in Docker. A hosting account, a domain, and a real payment, mail or text message account are out of scope.
- VAT: our accountant says that we do not charge VAT. Invoices show no VAT.
- Signing in: parents sign in with a one-time link that we send to their email, with no password. Teachers, the office and the director sign in with an email and a password. The first director account is made with one command at setup. The director makes the office accounts, and the office makes the teacher accounts.
- The second-child discount: in a family, the child with the highest total for the term pays the full price. Every other child gets 10 % off their courses. Instrument rent gets no discount.
- Part terms and money back: one lesson is worth the term price divided by the number of lessons of that course in the term. A student who starts later pays for the lessons that are left. Money back is that value for each lesson. Amounts round down to whole CZK.
- Backups: every night, each database is copied to a backup folder, and copies are kept for 30 days. The office restores a backup with one command that the README explains.
- Sample data: one command loads made-up sample data for trying it out: the two buildings and 11 rooms of the idea, 22 teachers, about 40 families, the price table of the idea, and the school year 2026/27 (term 1: 1 September 2026 to 31 January 2027; term 2: 1 February to 30 June 2027; the Czech public holidays; autumn break 29 and 30 October 2026; Christmas break 23 December 2026 to 3 January 2027; half-term day 29 January 2027; spring break 8 to 12 March 2027; Easter break 25 March 2027). The sample data never loads by itself.

## Decided in conversation

- Money back that is not settled when a term's invoice goes out (a make-up can
  still take place) goes on the following invoice. A family with no following
  invoice appears on an office list and is paid by hand. In practice term 1
  money back reaches the September invoice.
- Unpaid invoices and the next term (owners): a family that has not paid 30 days
  after the due date cannot be offered a place for the next term, the office sees
  that in the list of students who go on, and paying restores everything at once.
- How that works (the developer's choice, for the owners to check): the student's
  usual time is held, not offered, until the confirmation date, then released.
  "Next term" means any term that has not started, so new offers, for example to
  a sibling, are refused too. A place already confirmed stays. The email that
  explains the hold always goes, whatever the parent's message choices.

## The summer course

The owners write: "In July we run a summer course: five mornings in a row, from
9:00 to 12:00, for children from 7 to 12 years, at most 12 children, in the hall.
Parents book a place and pay by card at once when they book, with no invoice. If
fewer than 6 children have booked a week before the start, we cancel the course
and the money goes back to the card. Parents get an email when they book and when
we cancel."

How that works (the developer's choice, for the owners to check):

- Anyone books on the website, without signing in. A known email address joins
  its family. The age is the age on the first day of the course.
- The director sets the first day and the price. No discounts.
- A place is held for 30 minutes while the parent pays, and is booked only once
  the money is in. Money that still arrives for a full or cancelled course goes
  back by itself, with an email.
- "A week before the start": for a course that starts on Monday 12 July, bookings
  made up to the end of Monday 5 July count. The system cancels by itself just
  after that. A course that goes ahead takes bookings until the day before it starts.
- A family with an unpaid invoice can still book, because it pays at once.
- The building opens for the course, although it is closed on weekday mornings.
- The two emails always go, whatever the parent's message choices.
