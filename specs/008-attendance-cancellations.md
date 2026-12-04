# 008 Attendance and cancellations

Epic: st-3i0

## Why
This replaces the paper attendance book, and handles a lesson that does not take place.

## What
- The teacher marks each lesson attended, excused, not excused or cancelled by the teacher, and can write a note that parents read.
- A parent can excuse a child. At least 24 hours before the lesson it counts as excused, later as not excused.
- The teacher or office can cancel a lesson (by teacher or by school). The office cancels all lessons of an ill teacher for given days in one step.
- A cancelled group lesson is moved by the office to another date.

## Not this
- Make-up lessons and money back: 009.
- Messages about cancellations: 010.
- Closing a month: 014.

## Acceptance
- A1 A teacher can mark each student of their own lesson, and correct the mark.
- A2 A teacher can write a note for a student, and the parents can read it.
- A3 A parent's excuse 24 hours or more before the lesson is excused; a later one is not excused.
- A4 A lesson can be cancelled as by the teacher or by the school.
- A5 The office can cancel all lessons of one teacher for chosen days in one step.
- A6 The office can move a cancelled group lesson to another date and room that obeys the timetable rules.

## Your words
> IDEA.md lines 81-89, 101-102

## Decisions
- D1 2026-12-04 Marks can be corrected until the month is closed (014). (my pick, ok)
- D2 2026-12-04 In a group lesson each student is marked separately. (my pick, added while writing; not on the screen you approved)
- D3 2026-12-04 (build, st-3i0) now: school publishes lesson.saved (teacher, date, minutes, course kind, kind, status, marks = one per real student) or lesson.removed {id} after every change to a lesson; a lesson with nobody on it counts as removed · was: not said · why: pay and the director's numbers are built from these
- D4 2026-12-04 (build, st-3i0) now: a cancellation (also by the school) sends notify kind "cancellation" {student, course_cs, course_en, date, time, teacher, by} per student · was: not said · why: 010 turns these into messages
- D5 2026-12-04 (build, st-3i0) now: a cancellation made by mistake can be undone; a closed month (event month.closed {month}) refuses marks, cancels and moves; the office can mark too · was: not said · why: marks can be corrected
- D6 2026-12-04 (build, st-3i0) now: a lesson can be marked only from its start time; a parent excuses once, before the start · was: not said · why: simplest

## Changes
