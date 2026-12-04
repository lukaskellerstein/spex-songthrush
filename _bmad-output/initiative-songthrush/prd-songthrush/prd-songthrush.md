---
title: Songthrush school system
type: prd
status: final
created: 2026-12-03
sources: [IDEA.md]
---

# PRD: Songthrush

## Problem

A 280-student music school runs on spreadsheets, paper attendance books and hand-written invoices. Parents phone the office for everything. [IDEA.md](../../../IDEA.md) is the full statement of what the one system must do. **IDEA.md is binding in full**; this PRD adds only the owners' decisions and the answers to what both leave open.

## Users

Parent (family account; an adult student is a family of one), teacher, office (two non-technical people), director.

## Non-goals

No deployment, hosting account, domain, real payment / mail / SMS provider, VAT, or native mobile app.

## Owners' decisions (given 2026-12-03, binding)

- **D1 Technology:** React + TypeScript web UI; gateway; four Python FastAPI services: identity (accounts, roles, sign-in), school (rooms, school year, families, teachers, joining, timetable, lessons, attendance, make-ups, concerts), billing (invoices, payments, bank import, instruments, teachers' pay), messages (email, SMS, parents' choices). One PostgreSQL database per service; no service reads another's database; events over NATS. One container per part; `docker compose up` starts all; Kubernetes files provided, never deployed, no cluster started.
- **D2 Card payments:** fake provider in test mode, offline, behind one interface.
- **D3 Email and SMS:** each message is written as a file into a local outbox folder; one interface for email, one for SMS.
- **D4 Runs on** the developer's computer in Docker.
- **D5 VAT:** none; invoices show no VAT.
- **D6 Sign-in:** parents by one-time email link, no password. Teachers, office, director by email + password. First director by one command at setup. Director makes office accounts; office makes teacher accounts.
- **D7 Second child:** the child with the highest course total for the term pays full price; every other child gets 10 % off courses. No discount on instrument rent.
- **D8 Part terms and money back:** one lesson = term price / number of lessons of that course in the term. A later starter pays for lessons left. Money back is that value per lesson. Amounts round down to whole CZK.
- **D9 Backups:** nightly copy of each database to a backup folder, kept 30 days; the office restores with one command explained in the README.
- **D10 Sample data:** one command, never automatic: 2 buildings, 11 rooms, 22 teachers, ~40 families, IDEA.md price table, school year 2026/27 (term 1: 2026-09-01..2027-01-31; term 2: 2027-02-01..2027-06-30; Czech public holidays; breaks 2026-10-29..30, 2026-12-23..2027-01-03, 2027-01-29, 2027-03-08..12, 2027-03-25).

## Answers to open questions (made headless; owners should confirm)

### Money
- **A1 Money back timing.** A missed lesson's money back becomes due when its term has ended and no make-up took place. It goes as a negative line on the next invoice *created after that moment*. An invoice never goes below 0; the rest carries to the following invoice. The office sees all waiting money back and can record it as repaid by bank transfer (for families that leave).
- **A2 Money-back value** is term price / lesson count (D8 literally), not reduced by a second-child discount.
- **A3 Later start.** Line = floor(term price × lessons left / lessons in term). The discount is applied to that line, then floored again.
- **A4 After the term invoice exists**, anything new (a mid-term start, a new rental) goes on a further invoice for the same family and term. Its amount is (what the family should owe for the term, discount recomputed over all children) − (already invoiced), so the discount stays right.
- **A5 Issuing** is an office action with a preview; the screen shows the date two weeks before term start. Issue date = the day pressed; due = +14 days. Number = `YYYY-NNNN` of the issue year, gapless. Variable symbol = number without the dash. Invoices are never edited or deleted.
- **A6 Invoice-month changes** (holiday added after issue) do not change issued invoices. Ending an enrolment mid-term gives no automatic refund.
- **A7 Bank import** is idempotent: loading the same or an overlapping file never counts a row twice. Auto-paid only when the symbol matches an unpaid invoice and the amount equals its full total in CZK. Everything else goes to the unmatched list, where the office assigns it to an invoice (paid once assigned amounts reach the total) or sets it aside with a note.
- **A8 Unpaid.** A daily job: one reminder 7 days after the due date; 30 days after it the family is on the unpaid list and cannot book make-ups until nothing is that late.
- **A9 Rental** is per term, continues into the next term until returned, and appears as 900 CZK per term plus the 2 000 CZK deposit once. Return records condition; in good condition the office records the deposit as repaid. Prices (rent, deposit) are editable by the director.
- **A10 Pay.** Hours = lesson length. A group lesson counts once. A lesson counts unless cancelled. Rates are per teacher, in CZK per hour, with the date they apply from; pay per teacher per month rounds down to whole CZK. A month can be closed only after it has ended and every lesson in it is marked; afterwards no lesson dated in it can be added, moved, cancelled or re-marked. A close refused for a missing rate locks nothing (amended 2026-12-03, audit finding 16). Export: CSV (`;`, UTF-8 with BOM).

### Lessons
- **A11 Excuse** counts as excused when made ≥ 24 h before the lesson start (Europe/Prague). The teacher may still mark attended if the child came.
- **A12 Make-up** length equals the missed lesson's. A teacher offers free times (date, start, length, room) checked like any lesson. Excused entitlement: one per course per term. Cancelled-by-teacher/school entitlement: always. A booked make-up that the teacher or school cancels returns the entitlement. One that is attended or not excused uses it up; one that is excused uses it up too, except the make-up of a lesson cancelled by the teacher or school, which then returns the entitlement (amended 2026-12-03, audit finding 8). A parent can cancel a booking ≥ 24 h before, which returns the entitlement.
- **A13 Group lessons:** attendance is per student; there are no make-ups or money back. A cancelled group lesson waits on the office's "to move" list until moved to a new date.
- **A14 Re-enrolment.** The office opens confirmation for the next term with a date. Confirmed students keep teacher, time and room. After the date, unconfirmed places are freed.
- **A15 A change of holidays or breaks** after lessons exist removes untouched future lessons that now fall on a free day and adds missing ones; marked, cancelled and make-up lessons are never silently changed.

### Joining, accounts, data
- **A16 Apply** is public. The account of a family exists from the first application, so the parent can follow it. An application with a known family email is added to that family; the public form never changes existing family data and never reveals whether an email is known.
- **A17 Offer** holds the slot until accepted, declined or withdrawn by the office (no automatic expiry). Declining returns the application to closed; the office may reopen it to the waiting list.
- **A18 Links** are valid 30 minutes, single use; a parent session lasts 30 days, a staff session 12 hours. Passwords ≥ 10 characters; sign-in attempts are rate limited. Office/director set a new password for a staff member who forgot it.
- **A19 Photo consent** is per child, default "no".
- **A20 Erasure.** The office marks a family as left. One year later its personal data is deleted in all services; invoices, with the name on them, stay ten years. Backups age out within 30 days.
- **A21 Messages choices:** parents can switch off, per channel, place offers, lesson cancellations, make-up bookings and school announcements. Invoices, reminders and sign-in links always go. Trial invitations and moved-lesson emails can be switched off too (amended 2026-12-03, audit finding 18).
- **A22 Language:** each family has `cs` or `en`; parent screens and parent messages exist in both; staff screens are Czech only.
- **A23 Teacher visibility:** a teacher sees only students they have an active or upcoming lesson with (or taught in the current school year): name, parents' phone and email, notes.

### Concerts
- **A24** Two per year is the norm, not a limit. Planning one books the hall and each teacher in the program for its time; clashing lessons are previewed, then cancelled "by the school".

### Changes after the audit (2026-12-03; owners should confirm)
- **A25 Change of a placement** (teacher, room, weekly time) keeps the enrolment, price and lesson counts; course and length cannot change. An end date already set moves where needed, so that the lesson of its week is had under the new time exactly if it was under the old one, and the family is told the new date. If one of the two days of the chosen week has passed, it starts on the next Monday. A group changes for all members at once and not while it has an open offer or trial. The family is always told by email.
- **A26 Ending an enrolment** removes lessons from the date and cannot be taken back. Earlier lessons, their make-ups and money back stay; nothing is returned automatically.
- **A27 Clashing lesson dates** appear as lessons cancelled by the school. A group member who alone is busy elsewhere is only listed for the office.
- **A28 Bulk cancellation** leaves started lessons unless the office asks for them; it and a new break cancel trials not yet started.
- **A29 Restoring and re-enrolment mail** (a cancellation by the school taken back; a round opened) always goes; parents cannot switch it off.
- **A30 Concerts:** a group lesson that clashes for one performer is cancelled whole. Editing changes title and program, not date, time or hall.
- **A31 A teacher who left:** the office is shown their lessons ahead; a placement change also cancels (by the school) the family's make-up bookings with that teacher.
- **A32 Money back with no invoice to come** (money for term 1 is due after 31 January, usually after the term-2 invoice) stays waiting; the office sees those families and sums and may repay by transfer. A1 is unchanged.
- **A33 Card payments can be switched off** altogether; then nothing offers them.
- **A34 A rental recorded by mistake** can be deleted by the office while it is on no invoice.
- **A35 Bank rows that pay nothing** (unmatched or set aside), and rows paying an erased family's invoice, lose payer name, message and note: the former 365 days after upload (configurable), the latter by the next daily run, or at once when assigned.
- **A36 After a restore** reminders and new blocks are on hold until the office loads a statement or lifts the hold.
- **A37 A place that ended before its invoice** (ended by the office, or the family marked left) is charged for the lessons before its end: a billed week counts if its lesson, on the day then in force, is before the end. A family marked left ends its places that day, or the next day for a place whose lesson that day has started; as in A26, no money back is given for lessons dated from that day.
- **A38 Money back is computed from the invoice:** the invoiced term price divided by the invoiced number of lessons, whatever changed since. No second-child discount is taken off it (A2).
- **A39 A same-day cancellation SMS** is not sent once the lesson has started; the email still is.
- **A40 Bulk email to one instrument** reaches parents of current pupils of individual courses of that instrument, each family once; group courses have no instrument.
- **A41 Staff change their own password** by giving the current one; it signs them out elsewhere.
- **A42 The school's address and company number**, when set, are kept on each invoice as issued and printed with it. An invoice of zero total asks for no payment.

## Success measures (OKR)

- **OKR-1 (passable):** `docker compose up` on a clean checkout gives a working system; every flow in IDEA.md can be done in the web UI.
- **OKR-2 (good):** money rules, timetable clash rules and make-up rules are covered by automated tests.

## Invariants

- **INV-1** A teacher, room or student is never in two places at once; 30 minutes between buildings.
- **INV-2** Invoice numbers are gapless per year; invoices are immutable.
- **INV-3** A closed month never changes.
- **INV-4** A teacher sees only their own students; a parent only their own family.
- **INV-5** No data loss: committed changes and their events are durable; nightly backups.

## Epic map

One story each, in build order: platform and sign-in; school setup; joining; timetable and lessons; invoices and payments; instruments and pay; messages; director numbers, personal data and concerts; operations and handover.
