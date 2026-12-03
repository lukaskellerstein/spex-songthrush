---
id: 4
type: story
title: "Every lesson of the term exists, is marked, and can be made up"
parent: initiative-songthrush
covers: [R4]
after: [3]
refined: true
hitl: false
risk: high
---

# Every lesson of the term exists, is marked, and can be made up

## Description

Enrolments produce dated lessons; teachers mark and note them; parents read, excuse and book make-ups; the office cancels for illness, moves group lessons and runs re-enrolment.

## Requirements

1. **Lessons** (R4)
   **Given** an accepted enrolment, individual or group
   **When** it is saved
   **Then** a lesson exists for every teaching date from the start date to term end, none on holidays or breaks; AD-8 and PRD A15 hold; concurrent requests cannot double book; `school.enrolment_changed` carries lessons_total and lessons_billable

2. **Timetable views** (R4)
   **Given** office, teacher, parent
   **When** they open the timetable
   **Then** office sees week by building/room and teacher; teacher sees own lessons and own students with parents phone and email only (INV-4); parent sees own children

3. **Marking** (R4)
   **Given** a lesson that has started
   **When** its teacher (or office) marks each student attended, excused, not excused, or cancels it as teacher, with a note
   **Then** parents read the note; marks drive the make-up rules; a lesson in a closed month cannot be changed (month_locks table)

4. **Excuse** (R4)
   **Given** a future lesson
   **When** the parent excuses the child
   **Then** >= 24 h before counts as excused, later as not excused, and the teacher sees it

5. **Teacher ill** (R4)
   **Given** the office picks a teacher and dates
   **When** it cancels in one step
   **Then** all those lessons are cancelled by the teacher, make-up entitlements arise, `school.lesson_cancelled` is published with same_day set correctly; the school can likewise cancel lessons

6. **Make-up** (R4)
   **Given** an entitlement per IDEA.md and A12
   **When** the teacher has offered free times and the parent books one >= 24 h ahead with the child own teacher
   **Then** a make-up lesson is created and marked like any other; one excused make-up per course per term; blocked families (billing.family_block_changed) cannot book

7. **Money back due** (R4)
   **Given** a term has ended and a cancelled-by-teacher/school individual lesson had no make-up taking place
   **When** the daily job runs
   **Then** one `school.refund_due` per such lesson with floor(term price / lessons in term), never twice

8. **Group moves** (R4)
   **Given** a cancelled group lesson
   **When** the office moves it
   **Then** it gets a new date, time and room that pass AD-8, and families are told via `school.lesson_moved`

9. **Re-enrolment** (R4)
   **Given** the office opens confirmation for the next term with a date
   **When** parents confirm or the date passes
   **Then** confirmed keep teacher, time and room with next-term lessons; unconfirmed places free up for the waiting list

10. **Month close endpoint** (R4)
   **Given** billing calls `POST /internal/months/{ym}/close`
   **When** any lesson of the month is unmarked, or not
   **Then** it refuses listing them, or locks the month and returns its lessons; idempotent

## Boundaries

- Concert clashes are story 8. Pay and invoices are billing.

## References

- source — IDEA.md, sections: The timetable, Attendance and missed lessons, Joining the school, Money (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From ticket 3: enrolments exist without lessons or school.enrolment_changed (also those made before story 4, so backfill; 'ended' ones come from a family marked left, which published only school.family_changed); lessons must go through school timetable.place and replace the on-the-fly expansion in timetable._bookings (class_groups, open offers, active enrolments, trials); setup edits (breaks, hours, availability, rooms, teachers) do not re-check what is already placed; a group slot cannot be edited, and a group slot, offer or enrolment lasts one term.
