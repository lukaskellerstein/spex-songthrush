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
- D3 2026-12-03 (build, st-geq) now: the timetable is in school: `weekly_lessons` (one school year and term each; an instrument or a group), `places` (student, `starts_on`), `lessons` (dated; status planned, cancelled_teacher or cancelled_school; `moved_from`, `makeup_for`) and `lesson_students` (mark, note); the office uses `/api/school/timetable`, and a refused change names the rule in `detail` · was: not said · why: simplest data that fits D1
- D4 2026-12-03 (build, st-geq) now: an instrument says which room its lessons need (`needs`: none, piano, drums), set by the office under courses; Klavír and Bicí are set by name · was: instruments do not say it (st-it9) · why: A2 needs it
- D5 2026-12-03 (build, st-geq) now: an individual lesson has exactly one student, a group may have none yet; the room must hold the students (the teacher is not counted); a student's age counts on the first day of the term; the teacher need not have the subject in their record · was: not said · why: simplest reading of A2
- D6 2026-12-03 (build, st-geq) now: the rules are checked when a weekly lesson is saved; a later change of hours, rooms, courses or birth dates does not check or change planned lessons · was: not said · why: simplest choice; follow-up filed for later
- D7 2026-12-03 (build, st-xqf) now: a group has a dated lesson on every teaching day of its term and a student is in those from `starts_on`; an individual lesson has dates only from its student's start; a new lesson starts with the term unless a date is given; a change of a lesson affects only dates from today, and a student added then starts today at the earliest · was: not said · why: past lessons stay as they happened
- D8 2026-12-03 (build, st-xqf) now: changing a school year's terms or breaks removes unmarked lessons on days without teaching and adds new teaching days from today; a weekly lesson can be removed only while none of its lessons is marked, noted, cancelled or moved · was: a school year change touches only the calendar (st-t4g) · why: A4 must still hold
- D9 2026-12-03 (build, st-po4) now: a teacher reads `/api/school/my/classes` (weekly lessons and students of terms that are not over), a parent `/api/school/my/timetable` (dated lessons from today); names of courses, rooms and buildings show as the office typed them, in both languages · was: not said · why: those names are the school's data
- D10 2026-12-03 (build, st-j3p) now: the sample timetable is term 1 of 2026/27 only, for sample teachers and families: one individual lesson for each sample student and each group course with up to 5 students · was: not said · why: term 2 stays free for confirming (007)

## Changes
