# 014 Teachers' pay

Epic: st-66c

## Why
Teachers are paid by the hour taught, and the accountant needs the figures each month.

## What
- Each teacher has one hourly rate for individual and one for group lessons, set by the director.
- Attended, excused, not excused and make-up lessons count. A lesson the teacher cancelled does not. A free trial lesson counts.
- The office closes a month only when every lesson is marked, then downloads hours and pay per teacher. A closed month never changes.

## Not this
- Paying the teachers: done outside the system.

## Acceptance
- A1 The director sets both rates for each teacher.
- A2 Hours and pay count attended, excused, not excused, make-up and trial lessons, and no cancelled ones.
- A3 A month with an unmarked lesson cannot be closed, and the office sees which lessons.
- A4 A closed month can be downloaded as a file with each teacher's hours and pay.
- A5 Marks and rates changed later do not change a closed month.

## Your words
> IDEA.md lines 142-150

## Decisions
- D1 2026-12-04 A teacher is paid for a free trial lesson at the individual or group rate. (my pick, ok)
- D2 2026-12-04 A lesson cancelled by the school does not count, because the idea counts lessons where the teacher was there. The owners should check this. (my pick, added while writing; not on the screen you approved)
- D3 2026-12-04 A group lesson counts once, however many students. Pay rounds down to whole CZK per teacher and month. The download is CSV. (my pick, added while writing; not on the screen you approved)
- D4 2026-12-04 (build, st-66c) now: a lesson counts for pay and for "marked" from billing's copy of lesson.saved: not cancelled, every student marked; a month can be closed from its last day and only when every teacher with hours has rates · was: not said · why: a month with open lessons or no rate cannot be paid
- D5 2026-12-04 (build, st-66c) now: billing publishes month.closed {month}; school then refuses to change marks, cancel or move lessons of that month · was: "closed month never changes" · why: marks live in school

## Changes
