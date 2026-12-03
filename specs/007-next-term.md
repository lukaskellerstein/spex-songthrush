# 007 Confirm the next term

Epic: st-9op

## Why
Current students keep their time and teacher if they confirm by a date, otherwise the place goes to the waiting list.

## What
- Before each term the office asks current students to confirm by a date.

## Not this
- The invoice for the next term: 010.

## Acceptance
- A1 The office opens confirmation for the next term with a last date, and parents see which places they must confirm, or decline.
- A2 A place confirmed by the date has the same time and teacher in the next term.
- A3 After the date, an unconfirmed place is free, and the office sees who is first on its waiting list.

## Your words
> IDEA.md lines 66-68

## Decisions
- D1 2026-12-03 The office sets the date for each term; confirming is possible to the end of that day, Prague time. (my pick, added at writing)
- D2 2026-12-03 (build, st-ddw) now: confirmation is opened with `POST /api/school/confirmation` {last_date} for the next term that has not begun (the date is before its first day, and can change until it passes); asked are the places of the term before, of families not leaving before it starts, read live (tables `confirmation_rounds`, `confirmation_answers`); no message is sent to parents · was: not said · why: simplest reading of A1
- D3 2026-12-03 (build, st-75l) now: until the date ends, a place with no answer is held in the next term; `planning.check` and `planning._check_day` count these holds, and a group meeting with one cannot be moved or removed (`place_held`); `timetable.join` puts a student into a weekly time, for offers and confirmations · was: `planning.check` counts lessons, held places, trials and free times (st-bp8) · why: A2 needs the time to stay free
- D4 2026-12-03 (build, st-75l) now: confirming keeps the timetable rules, so a child outside a group's age range on the first day of the next term is refused; an answer cannot be changed by the parent · was: not said · why: 004 A2 holds for every term
- D5 2026-12-03 (build, st-5ht) now: the hourly school job `confirmation.release` records the unconfirmed places in `freed_places` after the date; a declined place is recorded at once · was: not said · why: the waiting list already shows freed places

## Changes
