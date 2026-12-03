# 002 School setup

Epic: st-33g

## Why
Lessons, applications and invoices all rest on the rooms, the school year, the courses and the prices.

## What
- The office keeps buildings (opening hours) and rooms (piano, grand piano, drum room, size).
- The office keeps each school year: two terms, public holidays and breaks.
- The office keeps instruments and group courses (level, age range, size limit, length).
- The director sets the term prices for each school year (kept in billing).
- One command loads sample data; later specs add to it.

## Not this
- Weekly lessons and group meeting times: 004.
- Teachers and families: 003.
- Teachers' rates: 013.

## Acceptance
- A1 The office enters a building with its opening hours and rooms with their piano, grand piano, drum and size properties.
- A2 The office enters a school year with two terms and its breaks; Czech public holidays are filled in, and teaching days leave out both.
- A3 The office enters individual courses (7 instruments, 30, 45 or 60 minutes) and group courses with level, age range, size limit and length.
- A4 Only the director sets prices, per school year; changing one year changes no other year.
- A5 One command loads the 2 buildings, 11 rooms, price table and school year 2026/27 of the owners' decision, and nothing loads without it.

## Your words
> IDEA.md lines 19-54
>
> Sample data: one command loads made-up sample data for trying it out: the two buildings and 11 rooms of the idea, 22 teachers, about 40 families, the price table of the idea, and the school year 2026/27 (term 1: 1 September 2026 to 31 January 2027; term 2: 1 February to 30 June 2027; the Czech public holidays; autumn break 29 and 30 October 2026; Christmas break 23 December 2026 to 3 January 2027; half-term day 29 January 2027; spring break 8 to 12 March 2027; Easter break 25 March 2027). The sample data never loads by itself.

## Decisions
- D1 2026-12-03 School data lives in the school service; prices live in billing. (my pick, added at writing)
- D2 2026-12-03 Czech public holidays are computed by the system, Easter included; the office enters the breaks. (my pick, added at writing)
- D3 2026-12-03 Money is in CZK. (my pick, ok)
- D4 2026-12-03 (build, st-egk) now: a room's size is the number of people it holds; a room with a grand piano also counts as having a piano; weekdays are 0 (Monday) to 6, with at most one opening time span each · was: not said · why: simplest data that fits A1
- D5 2026-12-03 (build, st-egk) now: buildings, rooms, instruments and group courses can be added and changed, not deleted · was: not said · why: later specs will point at them
- D6 2026-12-03 (build, st-t4g) now: a school year is known by the calendar year it starts in (2026 is 2026/27), in school and billing; `GET /api/school/years/<year>` gives its holidays and teaching days · was: not said · why: the two services need one key without sharing a database
- D7 2026-12-03 (build, st-t4g) now: teaching days are all days of the two terms, weekends too, less public holidays and breaks; the buildings' opening hours say which weekdays have lessons · was: not said · why: the school teaches on Saturdays and the hours already say when
- D8 2026-12-03 (build, st-it9) now: an individual course is an instrument with a length of 30, 45 or 60 minutes (the same for every instrument); a group course has a kind (theory, songbirds, ensemble) that picks its price; instruments do not yet say whether they need a piano or the drum room · was: not said · why: matches the six rows of the price table; room rules belong to the timetable
- D9 2026-12-03 (build, st-a5z) now: prices are whole CZK at `/api/billing/prices/<year>` for the items individual-30, individual-45, individual-60, theory, songbirds, ensemble; the office can read them, only the director sets them · was: not said · why: simplest table that fits A4
- D10 2026-12-03 (build, st-b1p) now: the command is `scripts/load-sample-data.sh`, which runs `songthrush-sample` in each service of `songthrush.sample.SERVICES`; it also loads the 7 instruments and 7 group courses, adds only what is missing by name, and the room names, room sizes and group limits are made up · was: not said · why: one command over separate databases; later specs need the courses

## Changes
