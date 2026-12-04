# 005 Timetable

Epic: st-ctv

## Why
Each lesson has a fixed time, a teacher and a room, and nobody can be in two places at once.

## What
- A place is a student in a course with a teacher, a room and a weekly time, from a start date in a term.
- A teacher, a room or a student is never double-booked. A teacher needs 30 minutes between buildings. Lessons are only in the teacher's hours and the building's opening hours.
- Drums only in the drum room, piano only in a room with a piano; a group needs a room that holds it, stays within its size limit and age range.
- Every single lesson of the term follows from the weekly times, without holidays and breaks.

## Not this
- Offering a place to an applicant: 006.
- Cancelling and moving lessons: 008.

## Acceptance
- A1 The office can give a student a place with course, teacher, room, weekly time and start date.
- A2 A time that double-books a teacher, a room or a student is refused with the reason.
- A3 Drums outside the drum room, piano without a piano, a group over its room or size limit, or a child outside the age range is refused.
- A4 A time outside the teacher's hours or opening hours, or with under 30 minutes between buildings, is refused.
- A5 The lessons of a term can be listed one by one, with none on holidays or breaks, and a late starter has only those from the start date.
- A6 The office has a timetable by week, teacher and room.
- A7 Teachers see their own lessons and parents see their children's lessons.
- A8 The sample data command also makes places and a timetable that breaks no rule.

## Your words
> IDEA.md lines 46-47, 52-54, 71-80

## Decisions
- D1 2026-12-04 Sample data also gets places and a timetable. (my pick, ok)
- D2 2026-12-04 (build, st-ctv) now: school tables are slots (weekly time in one term), places (held|active|ended, end_date is the first day without lessons), lessons (regular|makeup|trial; planned|cancelled_teacher|cancelled_school) and lesson_students (mark, note, excused_at) · was: not said · why: every later lesson rule works on these
- D3 2026-12-04 (build, st-ctv) now: a group's lessons run the whole term and a student joins from a date; an individual time has lessons from its student's start date · was: not said · why: a group exists before it is full
- D4 2026-12-04 (build, st-ctv) now: school publishes place.saved with family, term, year, course names, price group, minutes, total_lessons (all the term has), lessons (the ones this place pays), dates and status; held places publish nothing · was: "publishes an event" · why: billing prices from this alone
- D5 2026-12-04 (build, st-ctv) now: a group holds at most min(size limit, room capacity) students; the teacher is not counted; age is taken on the start date · was: "holds the whole group" · why: simplest reading
- D6 2026-12-04 (build, st-ctv) now: removing or adding a holiday or break changes only lessons from today on that are not marked · was: "updates future unmarked lessons" · why: follows st-ctv

## Changes
