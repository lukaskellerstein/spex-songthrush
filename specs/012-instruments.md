# 012 Instruments to rent

Epic: st-a7f

## Why
The school rents about 40 instruments and must know where each one is and in what state.

## What
- The office keeps instruments, rentals, returns, condition and deposits.

## Not this
- Rent discount: there is none.

## Acceptance
- A1 The office keeps each instrument with its own number, kind, violin size and condition, including in repair.
- A2 A student rents for a term; an instrument in repair or already rented is refused.
- A3 A return records the condition; in good condition the 2 000 CZK deposit is listed to pay back, otherwise the office enters how much to keep and why.
- A4 Rent of 900 CZK for each term (also when started mid-term) and the deposit once are on the invoice.

## Your words
> IDEA.md lines 112-113, 132-140

## Decisions
- D1 2026-12-03 A rental started mid-term costs the full 900 CZK. (answer 6A)
- D2 2026-12-03 For a damaged instrument the office enters how much of the deposit to keep, and why. (my pick, ok)
- D3 2026-12-03 Rent (900 CZK) and deposit (2 000 CZK) are billing settings, with no screen to change them. (my pick, added at writing)
- D4 2026-12-03 (build, st-f4o) now: the instruments to rent are in school, table `rental_instruments` (`/api/school/rental-instruments`): own number, kind (an instrument of the courses), violin size as typed, condition good, damaged or in_repair; only in_repair and already rented are refused; instruments and rentals are not deleted · was: not said · why: simplest data that fits A1
- D5 2026-12-03 (build, st-51k) now: a rental (table `rentals`, `/api/school/rentals`) starts with a term that is not over, also a coming one, and goes on until the instrument is returned; it is not renewed for each term · was: not said · why: simplest way that continues a rental into the next term
- D6 2026-12-03 (build, st-n40) now: the billing facts also carry `rentals` and `returns`; billing charges the first term of a rental always, with the deposit, and a later term when the instrument was not returned before its first day, as known when the invoice is made; invoice lines `rent` and `deposit` carry `rental_id`; the term button's family count includes renting families · was: 010 leaves the instrument lines to 012 · why: A4
- D7 2026-12-03 (build, st-if3) now: a return (`POST /api/school/rentals/<id>/return`) keeps 0 to 2 000 CZK with a reason unless the condition is good; deposits to pay back are at `GET /api/billing/deposits`, also unpaid or never invoiced ones (shown as such), and the office marks each sent (table `deposits_paid_back`); school tells billing of a return also when no term invoices were sent · was: not said · why: the office must see what to send and what was already sent

## Changes
