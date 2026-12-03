# 014 Director's numbers

Epic: st-5ej

## Why
The director wants to see how the school is doing.

## What
- The director and the office see counts of students, rooms, hours, unpaid money and lesson outcomes.

## Not this
- Export of these numbers: not asked for.

## Acceptance
- A1 Students and waiting list size per instrument and per course, for each term.
- A2 How full each room is in the week, as booked time against opening hours.
- A3 The hours of each teacher in each month.
- A4 The unpaid invoices and the total owed.
- A5 For each course, how many lessons took place, were excused, not excused or cancelled.

## Your words
> IDEA.md lines 165-173

## Decisions
- D1 2026-12-03 The director and the office see these screens. (my pick, added at writing)
- D2 2026-12-03 (build, st-5p0) now: the waiting list size is the list as it is now, shown the same beside every term; students of a term are distinct students with a place, without families that left by its first day (`/api/school/numbers/students/<year>/<term>`) · was: "for each term" (014 A1) · why: the waiting list has no term and its past sizes are not kept
- D3 2026-12-03 (build, st-qse) now: room use is for one calendar week: planned lessons and trials inside the building's opening hours, against all its weekly opening hours, holidays too; held places, free times and replaced trials do not count · was: not said · why: simplest reading of A2
- D4 2026-12-03 (build, st-4iv) now: teacher hours count by the pay rule only the lessons that have ended, and show how many of them are unmarked; closing a month is unchanged · was: not said · why: hours must match pay, also before a month is closed
- D5 2026-12-03 (build, st-4iv) now: the director's numbers list every sent invoice that still asks for money, also one not yet due (`GET /api/billing/owed`); the unpaid list of 011 stays the 30-day one · was: not said · why: "how much is owed" is all of it
- D6 2026-12-03 (build, st-uxd) now: outcomes are by course and term; a lesson counts once: cancelled (at once, also ahead), else after it ends and all are marked: took place if anyone attended, else not excused if anyone was, else excused · was: not said · why: each lesson in one outcome

## Changes
