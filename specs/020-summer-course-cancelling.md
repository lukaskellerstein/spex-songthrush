# 020 Summer course cancelling

Epic: st-sc0

## Why
A summer course with too few children does not run, and the parents must get their money back.

## What
- If fewer than 6 children have a paid booking at the end of the day one week before the start, the system cancels the course.
- The money of every booking goes back to the card, and the parents get an email.
- The office can cancel one child's booking, with a full refund.
- A refund that fails goes on the office's to-pay-back list (013).

## Not this
- Booking and paying: 019.
- Parents cancelling online, and part refunds: they ask the office.
- The office cancelling a whole course for another reason: not asked for.
- A real card provider or account.

## Acceptance
- A1 With 5 or fewer paid bookings at the end of the 7th day before the first day, the course is cancelled by itself, once, and cannot be booked; with 6 or more it is not.
- A2 A course that passed this check stays open for booking and is not cancelled later, also when a booking is cancelled.
- A3 Every paid booking of a cancelled course is refunded in full to the card, once, with the fake provider.
- A4 A payment that succeeds when the course is cancelled or no place is left is refunded in full.
- A5 Parents of a cancelled course get one email in their language that names the course and the amount going back; it cannot be switched off.
- A6 The office can cancel one booking: the money is refunded, the place is free again, and the parent gets an email.
- A7 A failed refund is on the to-pay-back list, where the office marks it paid.

## Your words
> The owners write: "[...] If fewer than 6 children have booked a week before the start, we cancel the course and the money goes back to the card. Parents get an email when they book and when we cancel."

## Decisions
- D1 2026-12-07 The system cancels by itself; the office does not confirm. (my pick, ok)
- D2 2026-12-07 A parent who wants to cancel asks the office, which cancels with a full refund or refuses. The owners should check this against their terms and consumer law. (my pick, ok)
- D3 2026-12-07 A course with 6 or more stays open until the day before the start and is not cancelled later. (my pick, ok)
- D4 2026-12-07 A failed refund goes on the to-pay-back list. (my pick, ok)
- D5 2026-12-07 Only paid bookings count; a place held during payment does not. (my pick, added while writing; not on the screen you approved)
- D6 2026-12-07 If the system was off at the time of the check, it cancels when it runs again. (my pick, added while writing; not on the screen you approved)
- D7 2026-12-07 (build, st-5oe) now: a payment that comes when the course is full is refunded with its own "course is full" email · was: not said · why: the cancellation email would be wrong
- D8 2026-12-07 (build, st-d3i) now: the office can cancel a paid booking at any time, also after the course has started · was: not said · why: the office decides each case

## Changes
