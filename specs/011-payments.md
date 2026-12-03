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
- D5 2026-12-03 (build, st-ddk) now: an invoice has the state `paid` with `paid_on`, and `owed` in CZK; a paid invoice, or one with any money on it, cannot be cancelled (`already_paid`) · was: states sent and cancelled, any invoice not cancelled can be cancelled (st-bew, st-dpj) · why: cancelling would lose the money that came for it
- D6 2026-12-03 (build, st-ddk) now: the office loads the bank file as UTF-8 text (`POST /api/billing/bank-statements`); one wrong row refuses the whole file; a payment counts once by all its columns and its order among equal rows; it matches only an uncancelled invoice with nothing paid yet · was: not said · why: simplest way that holds A1 to A3
- D7 2026-12-03 (build, st-adc) now: the office assigns a payment to one or more invoices, which take what they still ask in the chosen order (any surplus is not tracked), or sets it aside; neither can be undone; an invoice is paid once its money reaches the total · was: not said · why: parts of an amount must add up
- D8 2026-12-03 (build, st-740) now: the card provider interface is `billing/cards.py` (`checkout`, and a router that passes the answer to `payments.card_result`), chosen in `billing/main.py`; a card pays all that the invoice still asks; the fake page marks it paid without money, also in the running system · was: not said · why: D3
- D9 2026-12-03 (build, st-q8b) now: each invoice gets its own reminder, with the amount still owed · was: one reminder for the family · why: a family can have several invoices with different due dates
- D10 2026-12-03 (build, st-8hq) now: billing tells school each family's oldest unpaid due date (`songthrush.billing.family_debt`); school refuses a make-up booking from 30 days after it (`unpaid_invoice`); a cancelled invoice's replacement has a new due date, so the block starts again from that · was: not said · why: the two services have separate databases
- D11 2026-12-03 (build, st-lcg) now: money back is listed per family at `GET /api/billing/money-back` once the family's leaving date has come, or a later term is invoiced and it has no course in the latest one; the billing facts also carry `sent` and `gone`; what is marked paid never goes on an invoice · was: money back with no next invoice stays only in `payers.facts` (st-kkp) · why: A7

## Changes
