# 003 School setup

Epic: st-al3

## Why
Timetables and invoices need to know the rooms, the school year, the courses with their prices, and the teachers.

## What
- Buildings and rooms with what each has (piano, grand piano, drums, how many it holds) and opening hours; travel time between buildings is 30 minutes.
- School years with two terms, public holidays and school breaks that the office enters.
- Courses: individual instruments with 30, 45 or 60 minutes, and group courses with length, size limit and age range. The director sets prices for each school year.
- Teachers with what they teach, which can differ in building, and the hours they can teach in each building. The teacher enters the hours; the office can change them.

## Not this
- Rules about who may be where at what time: 005.
- Teachers' rates: 014.
- Sample data: 004.

## Acceptance
- A1 The office can keep buildings, rooms with their equipment and capacity, and opening hours.
- A2 The office can enter a school year: two terms, public holidays and breaks.
- A3 The office can keep the courses; a group course has a size limit and an age range.
- A4 The director sets the price of each course and lesson length for each school year; a new year does not change an old one.
- A5 The office can keep teachers and what they teach.
- A6 A teacher can enter the hours they can teach for each building, inside opening hours; the office can change them.

## Your words
> IDEA.md lines 19-54, 77-78

## Decisions
- D1 2026-12-04 Prices are in CZK, whole crowns, set per school year by the director. (my pick, ok)
- D2 2026-12-04 Teachers enter their own hours and the office can change them. (my pick, ok)
- D3 2026-12-04 Courses and prices are owned by the school service and sent to billing as events. (my pick, added while writing; not on the screen you approved)
- D4 2026-12-04 (build, st-al3) now: a new school year is filled with the Czech public holidays by itself; the office adds the breaks and can delete a holiday · was: "the office can enter holidays and breaks" · why: no one has to type them each year
- D5 2026-12-04 (build, st-al3) now: office and director both keep rooms, years, courses and teachers; only the director sets prices · was: "the office can" · why: the director sees everything and needs no second account
- D6 2026-12-04 (build, st-al3) now: a price belongs to (school year, price group, minutes); all individual lessons share the group "individual", group courses can share a group (theory levels, ensembles) · was: "price of each course and lesson length" · why: matches the idea's price table
- D7 2026-12-04 (build, st-al3) now: school publishes year.saved, course.saved, price.saved · was: not said · why: billing builds its copy from these

## Changes
