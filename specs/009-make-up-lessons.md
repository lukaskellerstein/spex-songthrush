# 009 Make-up lessons

Epic: st-dc8

## Why
A missed individual lesson is made up under clear rules, without phone calls.

## What
- Teachers offer free times, and parents book make-up lessons for missed individual lessons.

## Not this
- The money back on the invoice: 010.
- Blocking families with unpaid invoices: 011.
- Group lessons have no make-up lessons.

## Acceptance
- A1 A lesson cancelled by the teacher or school always gives a right to a make-up; an excused one gives at most one per course per term; a not excused one and a group lesson give none.
- A2 A teacher offers free times for make-up lessons that clash with nothing.
- A3 A parent books only with the child's own teacher, at least 24 hours before, and within the same term.
- A4 A booking sends the parent an email.
- A5 A make-up lesson is marked like any other; one that the family misses or excuses uses up the right, one that the teacher cancels keeps it.
- A6 At the end of the term, each teacher-cancelled or school-cancelled individual lesson with no make-up that took place is recorded for money back.

## Your words
> IDEA.md lines 91-100

## Decisions
- D1 2026-12-03 A make-up lesson that the family misses or excuses is used up; if the teacher cancels it, the right stays. (my pick, ok)
- D2 2026-12-03 The teacher picks a room with each free time, and the room is held. (my pick, added at writing)
- D3 2026-12-03 (build, st-ms3) now: a right to a make-up is not stored, it follows from the marks (`school/makeups.rights`); a course, for the one excused make-up in a term, is the student's instrument, also across two weekly times · was: not said · why: moving a student to another time must not give a second one
- D4 2026-12-03 (build, st-bp8) now: a free time is a date, start, length of 30, 45 or 60 minutes and room (table `free_times`, `/api/school/my/free-times`); it holds teacher and room, and `planning.check` and `planning._check_day` count it; a calendar change removes those on days without teaching · was: `planning.check` counts lessons, held places and trials (st-ak3) · why: D2 holds the room
- D5 2026-12-03 (build, st-ntn) now: a booked make-up is a row in `lessons` with `makeup_for` = the missed lesson, and its free time is gone; it needs a free time of the same length as the missed lesson; the child's own teacher is who teaches them that instrument in that term now; a lesson with a make-up booked for it is not moved or removed by timetable or calendar changes · was: not said · why: simplest data that fits A3
- D6 2026-12-03 (build, st-yto) now: school runs `makeups.settle` every hour (`create_app(jobs=…)`); after a term's last day it records cancelled lessons with no make-up in table `money_back`, read at `GET /api/school/money-back`; a mark corrected later adds or takes back the record, with no regard yet to invoices; billing is not told · was: not said · why: 010 decides how the invoice takes them

## Changes
