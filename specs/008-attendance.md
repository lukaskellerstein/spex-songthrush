# 008 Attendance and cancellations

Epic: st-19g

## Why
The paper attendance book in every room goes away, and parents hear about notes and cancellations.

## What
- Teachers mark each lesson and write notes; parents excuse children.
- The office cancels an ill teacher's lessons in one step and moves group lessons.

## Not this
- Make-up lessons and money back: 009 and 010.

## Acceptance
- A1 A teacher marks each of their past lessons, per student: attended, excused, not excused or cancelled by the teacher, and can write a note.
- A2 Parents read the notes of their children; a teacher sees notes of their own students only.
- A3 An excuse at least 24 hours before the lesson counts as excused, a later one as not excused.
- A4 The office cancels all lessons of a teacher for chosen days in one step, as cancelled by the teacher.
- A5 The office moves a cancelled group lesson to another date that clashes with nothing.
- A6 When the teacher cancels a lesson parents get an email, and when it is cancelled on the same day also a text message.

## Your words
> IDEA.md lines 79-90, 101-102, 154-160, 177-178

## Decisions
- D1 2026-12-03 The 24-hour and same-day rules use Prague time. (my pick, ok)
- D2 2026-12-03 A mark can be changed until the month is closed (013). (my pick, added at writing)
- D3 2026-12-03 A lesson can also be cancelled by the school; it is kept apart from cancelled by the teacher and used by 017. (my pick, added at writing)
- D4 2026-12-03 (build, st-axg) now: a teacher marks a dated lesson once it has ended (`GET`/`PUT /api/school/my/lessons`), only lessons whose `teacher_id` is theirs; a lesson's `status` is `cancelled_teacher` exactly when every student's mark is, otherwise `planned`; a school-cancelled lesson cannot be marked · was: not said · why: one place says whether a lesson took place
- D5 2026-12-03 (build, st-3bh) now: the office cancels with `POST /api/school/cancellations` {teacher_id, first, last}: every planned lesson of that teacher in those days, past or marked too; each student gets the mark `cancelled_teacher`; trial lessons stay; there is no undo before the lesson ends · was: not said · why: simplest reading of A4
- D6 2026-12-03 (build, st-cc2) now: an excuse (`POST /api/school/my/lessons/<id>/excuse`) sets the mark `excused` or `not_excused` at once, with `lesson_students.excused_at`; it is refused once the lesson began and cannot be withdrawn; until the lesson begins such a mark does not hold the lesson where it is, so timetable changes still apply · was: a marked lesson stays as it is (st-xqf) · why: an excuse ahead must not freeze a lesson
- D7 2026-12-03 (build, st-00j) now: a parent's notes are `notes` for each child in `GET /api/school/my/timetable`; a teacher sees notes only on lessons they taught · was: not said · why: simplest way that holds A2
- D8 2026-12-03 (build, st-2aq) now: each student newly marked `cancelled_teacher`, by the office or the teacher, gets `lesson_cancelled`, plus `lesson_cancelled_sms` when that day is the lesson's date · was: not said · why: both ways are the teacher cancelling
- D9 2026-12-03 (build, st-ak3) now: moving (`POST /api/school/lessons/<id>/move`) changes the same row: `moved_from` keeps the first date, status is `planned`, marks are cleared, notes stay; only to another teaching day of the same term, same teacher; no message is sent · was: not said · why: the row already had `moved_from`
- D10 2026-12-03 (build, st-ak3) now: `planning.check` also counts planned moved and make-up lessons (dated, off their weekly time), and `planning._check_day` checks one date against lessons, held places and trials · was: only weekly lessons, held places and trials (st-ll8) · why: nothing may be planned on top of a moved lesson

## Changes
