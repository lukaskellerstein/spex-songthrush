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

## Changes
