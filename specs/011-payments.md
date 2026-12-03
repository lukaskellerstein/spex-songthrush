# 011 Payments

Epic: st-9c3

## Why
The office checks payments by hand today.

## What
- Invoices are paid by bank transfer or card; the system reminds and lists late ones.
- Money owed back to a leaving family is paid by the office from a list.

## Not this
- A real card provider or account: out of scope.
- Deposits paid back: 012.

## Acceptance
- A1 Loading a bank file in the format of IDEA.md marks an invoice paid when the variable symbol and full amount match.
- A2 Every other payment is on a list that the office sorts by hand.
- A3 Loading the same file twice counts nothing twice.
- A4 A parent pays by card on a fake offline page where success or failure can be chosen, behind one card provider interface.
- A5 7 days after the due date the family gets one reminder.
- A6 30 days after the due date the invoice is on the unpaid list and the family cannot book make-up lessons until it pays.
- A7 Money back for a family with no next invoice is on a list, and the office marks each as paid by bank.

## Your words
> IDEA.md lines 114-130
>
> Card payments: no real provider and no real account. A fake card provider in test mode that runs offline, behind one interface, so a real one can replace it later.

## Decisions
- D1 2026-12-03 Money back with no next invoice is paid by the office from a list. (answer 3A)
- D2 2026-12-03 Loading the same bank file twice counts nothing twice. (my pick, ok)
- D3 2026-12-03 The fake card page lets the user choose success or failure. (my pick, ok)
- D4 2026-12-03 Reminders go automatically. (my pick, ok)

## Changes
