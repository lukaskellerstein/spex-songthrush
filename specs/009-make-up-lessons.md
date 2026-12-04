# 009 Make-up lessons

Epic: st-gi6

## Why
A missed individual lesson is made up or paid back, by clear rules.

## What
- Cancelled by the teacher or school: the student always gets a make-up. If none takes place by the end of the term, the family gets that lesson's money back on the next invoice.
- Excused: one make-up per course in each term, if a free time is there. No money back. Not excused: nothing.
- Teachers offer free times. A parent books with the child's own teacher at least 24 hours before. A make-up is marked like any lesson.
- If the teacher or school cancels a make-up, the right remains. If the parent misses or excuses a booked make-up, there is no second one.
- Group lessons have no make-ups. A cancelled group lesson that is never moved is paid back at term end.

## Not this
- The amount on the invoice: 012.
- Blocking booking for unpaid invoices: 013.

## Acceptance
- A1 Each lesson cancelled by teacher or school gives a right to a make-up.
- A2 An excused lesson gives a right only once per course per term; a not excused one gives none.
- A3 A teacher can offer free times that obey the timetable rules.
- A4 A parent can book a free time of the child's own teacher, 24 hours or more before it; the time cannot be booked twice.
- A5 A make-up is marked like any lesson, and the rules for a cancelled, missed or excused make-up hold.
- A6 At term end each unused teacher or school cancellation, and each unmoved cancelled group lesson, is recorded once as money back owed.

## Your words
> Part terms and money back: one lesson is worth the term price divided by the number of lessons of that course in the term. A student who starts later pays for the lessons that are left. Money back is that value for each lesson. Amounts round down to whole CZK.
>
> IDEA.md lines 91-102

## Decisions
- D1 2026-12-04 A cancelled make-up keeps the right; a missed or excused booked make-up gives no second one. (my pick, ok)
- D2 2026-12-04 A group lesson cancelled and never moved is paid back at term end. (my pick, ok)
- D3 2026-12-04 (build, st-gi6) now: a free make-up time needs opening hours, a fitting room and no clash, but not the teacher's usual teaching hours; a booking needs the same course, length, teacher and term as the missed lesson · was: not said · why: the teacher offers the time
- D4 2026-12-04 (build, st-gi6) now: school publishes moneyback.owed {id, family_id, student_id, place_id, lesson_id, term_id, lesson_date} once per lesson and student, the day after the term ends · was: "money back items" · why: billing works out the amount
- D5 2026-12-04 (build, st-gi6) now: term 1 money back is recorded after 31 January, so it cannot be on term 2 invoices sent two weeks before 1 February; it goes on the next invoice issued after it is recorded. The office can send the term 2 invoices after 31 January to have it on them. · was: "on the next invoice" · why: the dates leave no other way
- D6 2026-12-04 (build, st-gi6) now: a missed or excused booked make-up ends the right and no money back follows; a make-up booked but never marked is not paid back · was: not said · why: a make-up took place or was lost by the parent
- D7 2026-12-04 (build, st-gi6) now: money back is not recorded for a make-up right still booked at term end; a restore is refused once money back is recorded or a make-up is booked · was: not said · why: simplest

## Changes
