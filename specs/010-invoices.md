# 010 Invoices

Epic: st-z9g

## Why
Invoices are written by hand today, and the accountant needs numbers with no gaps.

## What
- One invoice per family per term, with part terms, the sibling discount, money back and no VAT.
- Charges that come later go on a further invoice.
- Parents see their invoices in their language.

## Not this
- VAT: none is charged.
- Paying and reminders: 011.
- Instrument lines are filled by 012.

## Acceptance
- A1 Invoice numbers go up with no gaps in each year (for example 2026-0001), also when two are made at once; the first number can be set.
- A2 The child with the highest course total of the term pays full price, every other child 10 % less; rent gets no discount.
- A3 A student starting later pays term price divided by the course's lessons in the term, times the lessons left, rounded down to whole CZK.
- A4 The office prepares and sends term invoices with one button, two weeks before the term, due in 14 days; each family gets one, with an email.
- A5 A new charge after the term invoice was sent makes a further invoice at once; a sent invoice never changes.
- A6 Money back from the last term and from cancelled group lessons never moved is on the next invoice, at the discounted value the family paid, rounded down per lesson.
- A7 A parent sees each invoice and downloads it as a PDF in Czech or English, with no VAT.
- A8 The office marks a wrong invoice as cancelled; it keeps its number and a new one is issued.
- A9 A student who stops in the middle of a term gets no money back for the remaining lessons.

## Your words
> IDEA.md lines 101-115
>
> VAT: our accountant says that we do not charge VAT. Invoices show no VAT.
>
> The second-child discount: in a family, the child with the highest total for the term pays the full price. Every other child gets 10 % off their courses. Instrument rent gets no discount.
>
> Part terms and money back: one lesson is worth the term price divided by the number of lessons of that course in the term. A student who starts later pays for the lessons that are left. Money back is that value for each lesson. Amounts round down to whole CZK.

## Decisions
- D1 2026-12-03 Money back for a discounted child is the discounted value. (answer 1A)
- D2 2026-12-03 A new charge after the term invoice goes on a further invoice at once. (answer 2A)
- D3 2026-12-03 A student who stops mid-term gets no money back for the remaining lessons. (answer 4A)
- D4 2026-12-03 A group lesson cancelled and never moved gives money back at the end of the term. (answer 5A)
- D5 2026-12-03 Amounts round down on each invoice line; money back rounds down per lesson. (my pick, ok)
- D6 2026-12-03 A lesson's value uses the number of dates of that student's or group's weekly time in the term. (my pick, ok)
- D7 2026-12-03 A later sibling discount applies only to new charges. (my pick, ok)
- D8 2026-12-03 A wrong invoice is cancelled, keeps its number, and a new one is issued; the accountant should check this. (my pick, ok)
- D9 2026-12-03 The first invoice number can be set, to continue after this year's handwritten ones. (my pick, ok)
- D10 2026-12-03 The office presses a button to send term invoices. (my pick, ok)
- D11 2026-12-03 School name, address, company number and bank account are made-up settings until real ones are entered. (my pick, ok)
- D12 2026-12-03 (build, st-bew) now: school and billing talk by events: school sends `songthrush.school.billing_facts` (a family's courses in invoiced terms and its money back) and billing invoices what is new; invoices are in billing (`invoices`, `invoice_lines` with kinds course, discount, rent, deposit, money_back; states sent, cancelled; total in whole CZK), read at `/api/billing/invoices` and `/api/billing/my/invoices`; numbers count by the year of issue · was: not said · why: the two services have separate databases
- D13 2026-12-03 (build, st-rkl) now: the office sends a term with `POST /api/school/term-invoices`, from 14 days before it until it ends; school then tells billing of changes at once for timetable changes and hourly for the rest; a term invoiced by hand must not be sent · was: not said · why: D10 with "two weeks before the term"
- D14 2026-12-03 (build, st-rkl) now: a family with a course whose price is not set gets that term's invoice when the director sets it (`GET /api/billing/waiting-for-price`) · was: not said · why: billing cannot invoice without a price
- D15 2026-12-03 (build, st-wrh) now: a course is charged once for each student, instrument or group course, and term; a changed time or length, or coming back after stopping, makes no new charge; moving to another group course charges the new one with nothing back for the old · was: not said · why: simplest reading of A5, A9 and D7
- D16 2026-12-03 (build, st-wrh) now: the child with the highest course total of the term, counting what is invoiced, pays full price for the new charges; equal totals: the child added first · was: not said · why: A2 with D7
- D17 2026-12-03 (build, st-kkp) now: school sends money back itself in the billing facts (`GET /api/school/money-back` still lists only individual lessons); a lesson with no invoice line in this system has no value; money back that would take an invoice below zero, or has no next invoice, stays only in billing's `payers.facts` (money back not yet on a `money_back` line of a valid invoice) · was: billing is not told (st-yto) · why: A6
- D18 2026-12-03 (build, st-dpj) now: cancelling an invoice makes the new one at once from the timetable as it is then, with the prices as they are then, so a course the student has left is not on it · was: not said · why: a wrong invoice is usually wrong because the data was
- D19 2026-12-03 (build, st-hgi) now: the PDF is written by `billing/pdf.py` in the reader's own Helvetica, with no embedded font and no PDF library; letters outside Czech and its neighbours lose their accents · was: not said · why: adding a PDF library and font package was not permitted in the build session

## Changes
