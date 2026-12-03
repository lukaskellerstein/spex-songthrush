# 004 Timetable

Epic: st-vqp

## Why
Every lesson needs a fixed time, teacher and room without clashes, and the school must know every single lesson of the term.

## What
- The office plans weekly lessons and group meetings under the room, hour, clash and travel rules.
- From the weekly plan, each dated lesson of the term exists.
- Teachers and parents see their own timetable.

## Not this
- Cancelling and moving lessons: 008.
- Make-up lessons: 009.
- Concerts: 017.

## Acceptance
- A1 A weekly lesson has a time, teacher and room, inside the teacher's hours for that building and the building's opening hours.
- A2 Drums go only in the drum room, piano only in a room with a piano, and a group only in a room that holds it, within its size limit and age range.
- A3 A teacher, room or student is never in two places at once, and a teacher gets at least 30 minutes between the two buildings.
- A4 Each weekly lesson gives one dated lesson for every teaching day of the term on its weekday, none on holidays or breaks.
- A5 A teacher sees only their own students: name, parents' phone and email.
- A6 A parent sees the lessons of their children in their language.
- A7 The sample data command adds a made-up timetable that follows every rule.

## Your words
> IDEA.md lines 39-47, 71-80, 177-178
>
> Sample data: one command loads made-up sample data for trying it out: the two buildings and 11 rooms of the idea, 22 teachers, about 40 families, the price table of the idea, and the school year 2026/27 (term 1: 1 September 2026 to 31 January 2027; term 2: 1 February to 30 June 2027; the Czech public holidays; autumn break 29 and 30 October 2026; Christmas break 23 December 2026 to 3 January 2027; half-term day 29 January 2027; spring break 8 to 12 March 2027; Easter break 25 March 2027). The sample data never loads by itself.

## Decisions
- D1 2026-12-03 A student's course is their place in a weekly individual lesson or group; the lesson data holds the states for marked, cancelled, moved and make-up lessons from the start. (my pick, added at writing)
- D2 2026-12-03 Times are Prague time. (my pick, ok)

## Changes
