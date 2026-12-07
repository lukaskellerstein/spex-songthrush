# 019 Summer course booking

Epic: st-fms

## Why
The school runs a summer course for children in July. Parents book a place and pay for it at once.

## What
- A summer course is five mornings in a row, Monday to Friday in July, 9:00 to 12:00, in the hall, for children from 7 to 12, at most 12 of them.
- The office sets up the course; the director sets its price per child. With a price it is open for booking until the day before it starts.
- The hall is kept for those mornings, although the building is not open then.
- Anyone books on a public page in Czech or English, with no sign-in, and pays by card at once. There is no invoice.
- A paid booking sends an email with the child, the dates, the times and the amount paid. The parent sees the booking after signing in.
- The office sees the children, the parents' contacts, the payments and refunds, and downloads them as a file for the accountant.
- Booking data is part of the family's download and deletion.

## Not this
- Cancelling and money back: 020.
- An invoice or a numbered receipt: the owners want no invoice. Invoice numbers (012) are not touched.
- The sibling discount: each child pays the full price.
- Teachers of the course, their pay and attendance: not asked for; the office arranges them outside the system.
- A waiting list, text messages, health details of the child, and the director's numbers (015): not asked for.
- A real card provider or account.

## Acceptance
- A1 The office can set up a summer course with a first day that is a Monday in July; it then runs five days, 9:00 to 12:00, in the hall, with 12 places, for ages 7 to 12; a first day less than 8 days ahead is refused.
- A2 Only the director sets the price, in whole CZK; a course without a price cannot be booked.
- A3 Nothing else can book the hall during the course's mornings.
- A4 A visitor can book in Czech or English without signing in; it needs the child's name and birth date, the parent's name, email and phone, and the privacy acknowledgement.
- A5 A child who is not 7 to 12 on the first day, a child already booked on the course, or a booking after the day before the start is refused.
- A6 Never more than 12 children have a place, also when bookings arrive at once; a place is held for 15 minutes during payment and freed when the payment fails or is left.
- A7 The booking counts only when the card payment succeeds, offline with the fake provider; no invoice is made.
- A8 A paid booking sends one email in the family's language with child, dates, times and amount; it cannot be switched off.
- A9 The parent signs in with a one-time link and sees the booking; a booking with a known email is in that family.
- A10 The office sees each course's bookings with contacts and payments, and downloads payments and refunds as a CSV file.
- A11 The family's data download holds its summer bookings; a family known only from a summer course is deleted one year after the course, and payment records stay ten years.

## Your words
> The owners write: "In July we run a summer course: five mornings in a row, from 9:00 to 12:00, for children from 7 to 12 years, at most 12 children, in the hall. Parents book a place and pay by card at once when they book, with no invoice. [...] Parents get an email when they book and when we cancel."

## Decisions
- D1 2026-12-07 The repo's stack: school keeps courses and bookings, billing keeps card payments and refunds, joined by events. (my pick, ok)
- D2 2026-12-07 Anyone books, on a public page with no sign-in. (my pick, ok)
- D3 2026-12-07 No sibling discount. (my pick, ok)
- D4 2026-12-07 No invoice or receipt number: the email shows the amount and the accountant gets a CSV. The owners should confirm this with their accountant. (my pick, ok)
- D5 2026-12-07 Teachers of the course are not in the system. (my pick, ok)
- D6 2026-12-07 The director sets one price per child for each course, in whole CZK, with no VAT. (my pick, ok)
- D7 2026-12-07 The existing offline fake card provider, behind the same interface. (my pick, ok)
- D8 2026-12-07 The first day is a Monday in July; a public holiday does not move the course. (my pick, ok)
- D9 2026-12-07 The course is allowed outside the building's opening hours. (my pick, ok)
- D10 2026-12-07 Age is taken on the first day. (my pick, ok)
- D11 2026-12-07 A place is held for 15 minutes during payment. Limiting how often the public form is sent stays in st-1zh. (my pick, ok)
- D12 2026-12-07 No health details are asked. A booking with a known email joins that family. (my pick, ok)
- D13 2026-12-07 A family known only from a summer course is deleted one year after it; payment records stay ten years. (my pick, ok)
- D14 2026-12-07 A booking joins or makes a family only once it is paid; the data of an unpaid one is deleted after a day. (my pick, added while writing; not on the screen you approved)
- D15 2026-12-07 After the first booking the dates cannot change; a new price applies only to later bookings. (my pick, added while writing; not on the screen you approved)
- D16 2026-12-07 A family with an overdue invoice can book, because it pays at once. (my pick, added while writing; not on the screen you approved)
- D17 2026-12-07 A course must be set up at least 8 days before its start, so the one-week check (020) can run. (my pick, added while writing; not on the screen you approved)
- D18 2026-12-07 (build, st-kfu) now: the hall is the room that holds the most people; a summer course needs it to hold 12 · was: not said · why: rooms have no "hall" mark
- D19 2026-12-07 (build, st-kfu) now: every lesson booking and concert asks timetable.HELD_ROOMS and is refused with summer_course_then on a course morning in its room · was: not said · why: A3
- D20 2026-12-07 (build, st-lvp) now: school and billing talk through summer.held, summer.paid, summer.failed, summer.joined and summer.refund; billing keeps summer_payments under the booking id · was: not said · why: billing keeps card payments and cannot read school's data
- D21 2026-12-07 (build, st-3ip) now: the booking email goes only to the address that booked, and any email.requested template can use {url} · was: not said · why: one email for one booking
- D22 2026-12-07 (build, st-77i) now: a family is "known only from a summer course" when a booking made it and it has no application and no place · was: not said · why: a family the office added is not deleted for booking

## Changes
