# 012 Invoices

Epic: st-tyg

## Why
Invoices are written by hand today, and the accountant needs numbers with no gaps.

## What
- One invoice per family per term, made two weeks before the term, due in 14 days, in CZK, with no VAT.
- The child with the highest course total for the term pays full price; every other child gets 10 % off courses. Rent gets no discount.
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

## Acceptance
- A1 Billing makes one term invoice per family from places, prices, rentals and money back, dated two weeks before the term and due in 14 days, with no VAT.
- A2 The child with the highest total pays full price, others get 10 % off courses, none off rent or deposit, rounded down to whole CZK.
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

## Decisions
- D1 2026-12-04 An extra invoice right away for a start or rental after the term invoice. (my pick, ok)
- D2 2026-12-04 Money back that no invoice can take goes to a to-pay-back list. (my pick, ok)
- D3 2026-12-04 No automatic money back for a student who stops; the owners should check this against their contract with parents. (my pick, ok)
- D4 2026-12-04 A wrong invoice is cancelled with a correction document; the owners should confirm this with their accountant. (my pick, ok)
- D5 2026-12-04 The discounted price rounds down to whole CZK. An issued invoice is not recalculated when a sibling joins or leaves. (my pick, ok)
- D6 2026-12-04 School name, ID number, address and bank account are made-up settings that the owners replace. (my pick, ok)
- D7 2026-12-04 The deposit is a separate invoice line. (my pick, ok)
- D8 2026-12-04 Correction documents have their own gapless series per year (S2026-0001), so invoice numbers and variable symbols stay unique. (my pick, added while writing; not on the screen you approved)
- D9 2026-12-04 On an extra invoice the discount is worked out from the family's term totals at that moment. (my pick, added while writing; not on the screen you approved)

## Changes
