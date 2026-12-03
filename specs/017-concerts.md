# 017 Concerts

Epic: st-mpb

## Why
When everything else works, the school wants to plan its two student concerts a year in the system.

## What
- The office plans a concert with its program, which books the hall and the teachers.

## Not this
- Tickets or audience: not asked for.

## Acceptance
- A1 The office plans a concert with date, time and a program of students, pieces and teachers.
- A2 The concert books the hall and the teachers in the program for that evening, so nothing else can be put there.
- A3 Lessons that clash with a concert are cancelled by the school, parents are told, and the make-up rules apply.
- A4 Parents see the concerts their child plays in, and the program shows the child's photo answer to the office.

## Your words
> IDEA.md lines 189-195

## Decisions
- D1 2026-12-03 A concert may be outside the building's opening hours. (my pick, added at writing)
- D2 2026-12-03 Lessons clash when they use the hall or a program teacher during the concert, the 30-minute travel time included, or have a program student. (my pick, added at writing)
- D3 2026-12-03 (build, st-mzv) now: a concert is a date, start, end and one room as its hall, chosen by the office, with a program of {student, piece, teacher} (school `concerts`, `concert_items`; `/api/school/concerts`); it must be in the future and cannot be changed or removed; the program is part of the family's download and deletion · was: not said · why: simplest data that fits A1
- D4 2026-12-03 (build, st-7jt) now: `planning.check` and `planning._check_day` count concerts (hall, program teachers with travel time, program students); a weekly lesson whose time is kept, was held (offer, confirmation) or is a group that already meets is not refused, and its lesson on the concert day is cancelled by the school (`concerts.cancel_clashing`, also after a school year change) · was: a lesson in a booked slot is refused (st-7jt) · why: one evening must not block a whole term's time or a place that was held
- D5 2026-12-03 (build, st-7jt) now: saving a concert withdraws the free make-up times in the booked time, and is refused while a trial lesson (`trial_there`) or another concert is there · was: not said · why: nothing else can be there, and a trial has no cancellation
- D6 2026-12-03 (build, st-07z) now: a parent sees the concerts from today on that their child plays in, with only their own children's pieces (`/api/school/my/concerts`) · was: not said · why: other children's names are not the parent's data

## Changes
