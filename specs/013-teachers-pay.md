# 013 Teachers' pay

Epic: st-rn2

## Why
The accountant needs each teacher's hours and pay every month, and past months must stay fixed.

## What
- The director sets rates; the office closes months and downloads the file.

## Not this
- Paying the teachers: the accountant does it.

## Acceptance
- A1 Only the director sets each teacher's hourly rates, one for individual and one for group lessons.
- A2 Attended, excused, not excused, make-up and trial lessons count for pay, trial at the individual rate; cancelled lessons do not; pay rounds down per teacher per month.
- A3 A month can be closed only when it is over and every lesson of it is marked.
- A4 A closed month never changes, also when marks or rates are changed later.
- A5 The office downloads a file with each teacher's hours and pay for a closed month.

## Your words
> IDEA.md lines 142-152

## Decisions
- D1 2026-12-03 A teacher is paid for a free trial lesson at the individual rate. (answer 7A)
- D2 2026-12-03 Teachers' pay rounds down per teacher per month. (my pick, ok)
- D3 2026-12-03 The file is CSV; rates live in billing. (my pick, added at writing)
- D4 2026-12-03 (build, st-w2o) now: rates are whole CZK for an hour, both set together at `PUT /api/billing/rates/<teacher id>` and kept with their time (billing `teacher_rates`); a closed month takes the rates in force when it was closed · was: not said · why: simplest way that holds A4
- D5 2026-12-03 (build, st-bg0) now: a group lesson counts once when any student is attended, excused or not excused; a lesson with no students neither counts nor blocks closing; a parent's excuse is a mark · was: not said · why: simplest reading of A2 and A3
- D6 2026-12-03 (build, st-bg0) now: a trial lesson has no mark and counts once planned for a day of the month, whatever became of the application; a trial that has ended and is then planned again is kept (school `past_trials`) and still counts · was: a trial is only the one on the application (st-y07) · why: A2 needs the earlier one
- D7 2026-12-03 (build, st-vwy) now: school closes a month (`POST /api/school/months/<year>/<month>/close`, no way to reopen) and publishes `songthrush.school.month_closed` with each teacher's minutes; in a closed month marks and notes, cancellations and moving a lesson are refused (`month_closed`) · was: not said · why: A4
- D8 2026-12-03 (build, st-vwy) now: a month also closes while a teacher has no rates; its file is refused (`no_rate`) until the director sets them, and those first rates then stay · was: not said · why: school does not know the rates, which live in billing
- D9 2026-12-03 (build, st-9bp) now: the file is `GET /api/billing/pay/<year>/<month>`, UTF-8 with `;`: teacher, individual and group hours, both rates, pay in CZK; it lists only teachers with a lesson that counts · was: CSV (013 D3) · why: simplest columns that fit A5

## Changes
