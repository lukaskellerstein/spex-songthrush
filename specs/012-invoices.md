# 012 Invoices

Epic: st-tyg

## Why
Invoices are written by hand today, and the accountant needs numbers with no gaps.

## What
- One invoice per family per term, made two weeks before the term, due in 14 days, in CZK, with no VAT.
- The child with the highest course total for the term pays full price; every other child gets a discount on courses and on the rent of their instrument: 15 % for terms that start on 2027-02-01 or later, 10 % on courses only (no rent discount) for earlier terms. The deposit never gets a discount. Invoices already sent stay as they are.
- A late starter pays for the lessons left: one lesson is the term price divided by the number of lessons of that course in the term. Amounts round down to whole CZK.
- Rent, deposit and money back for the last term's lessons are on the same invoice.
- Numbers go up with no gaps in each year (2026-0001).
- A new place or rental after the term invoice gets an extra invoice right away.
- A wrong invoice is cancelled with a correction document and a new one is issued.
- Money back with no next invoice, or bigger than it, goes to the office's to-pay-back list.
- A student who stops mid-term gets no automatic money back; the office can add an amount by hand with a reason.

## Not this
- Paying, bank import, reminders, the to-pay-back screen: 013.
- VAT: not charged.
- Summer courses keep no sibling discount: 019 D3.

## Acceptance
- A1 Billing makes one term invoice per family from places, prices, rentals and money back, dated two weeks before the term and due in 14 days, with no VAT.
- A2 The child with the highest total pays full price. Others get 15 % off courses and rent, none off the deposit, in terms starting on 2027-02-01 or later; earlier terms keep 10 % off courses and none off rent. Rounded down to whole CZK. A sent invoice is never recalculated.
- A3 A late starter pays the lesson value times the lessons left, and money back is the lesson value per lesson, both rounded down.
- A4 Rent, deposit and money back appear as their own lines; money back beyond the total goes to the to-pay-back list.
- A5 Issued numbers in a year have no gaps and no repeats, also when issuing fails or runs twice at once.
- A6 The office checks drafts and sends them; each family gets an email that its choices cannot switch off.
- A7 A parent sees and downloads the invoice as a PDF in Czech or English.
- A8 A later place or rental gets an extra invoice; a cancelled invoice gets a correction document and stays on record.
- A9 The office can add a money-back amount by hand with a reason.

## Your words
> VAT: our accountant says that we do not charge VAT. Invoices show no VAT.
>
> The second-child discount: in a family, the child with the highest total for the term pays the full price. Every other child gets 10 % off their courses. Instrument rent gets no discount.
>
> Part terms and money back: one lesson is worth the term price divided by the number of lessons of that course in the term. A student who starts later pays for the lessons that are left. Money back is that value for each lesson. Amounts round down to whole CZK.
>
> IDEA.md lines 69, 106-115, 181-182
>
> The owners write: "From the next term we change the family discount. Every child after the first gets 15 % off, and the discount now also covers instrument rent. Invoices that are already sent stay as they are."

## Decisions
- D14 2026-12-09 "The next term" is the first term that starts after today: term 2 of 2026/27, from 2027-02-01. (my pick, ok)
- D15 2026-12-09 "The first child" stays the child with the highest course total; the discount follows the child, so rent of the full-price child gets none. (my pick, ok)
- D16 2026-12-09 The deposit gets no discount; rent discount rounds down to whole CZK like D5. Drafts not yet sent use the new rule when prepared again. (my pick, ok)
- D1 2026-12-04 An extra invoice right away for a start or rental after the term invoice. (my pick, ok)
- D2 2026-12-04 Money back that no invoice can take goes to a to-pay-back list. (my pick, ok)
- D3 2026-12-04 No automatic money back for a student who stops; the owners should check this against their contract with parents. (my pick, ok)
- D4 2026-12-04 A wrong invoice is cancelled with a correction document; the owners should confirm this with their accountant. (my pick, ok)
- D5 2026-12-04 The discounted price rounds down to whole CZK. An issued invoice is not recalculated when a sibling joins or leaves. (my pick, ok)
- D6 2026-12-04 School name, ID number, address and bank account are made-up settings that the owners replace. (my pick, ok)
- D7 2026-12-04 The deposit is a separate invoice line. (my pick, ok)
- D8 2026-12-04 Correction documents have their own gapless series per year (S2026-0001), so invoice numbers and variable symbols stay unique. (my pick, added while writing; not on the screen you approved)
- D9 2026-12-04 On an extra invoice the discount is worked out from the family's term totals at that moment. (my pick, added while writing; not on the screen you approved)
- D10 2026-12-04 (build, st-tyg) now: a daily job prepares the drafts once, on a day from two weeks before the term to the day before it starts; the office can prepare them again at any time and sends them; the invoice date is the day it is sent · was: "made two weeks before the term" · why: the office checks drafts before sending
- D11 2026-12-04 (build, st-tyg) now: after a family's term invoice is issued, a new place or rental makes an extra invoice and sends it without a draft; after a cancellation the office prepares the new one itself · was: not said · why: "right away"
- D12 2026-12-04 (build, st-tyg) now: money back that is bigger than the invoice shows as a remainder line, the invoice total is 0 and it counts as paid; families with no place in the term get their money back moved to the to-pay-back list when the office sends all drafts of that term · was: not said · why: a total below zero cannot be invoiced
- D13 2026-12-04 (build, st-tyg) now: school details on invoices come from SCHOOL_NAME, SCHOOL_ID_NUMBER, SCHOOL_ADDRESS and SCHOOL_BANK_ACCOUNT of the billing service; PDFs use the DejaVu fonts kept in backend/billing/fonts · was: "made-up settings" · why: the owners replace them

## Changes
- 2026-12-09 Sibling discount 15 % for every child after the first, also on instrument rent (not the deposit), from the term starting 2027-02-01; sent invoices stay · "From the next term we change the family discount. Every child after the first gets 15 % off, and the discount now also covers instrument rent. Invoices that are already sent stay as they are." · st-tyg.1 st-tyg.2
