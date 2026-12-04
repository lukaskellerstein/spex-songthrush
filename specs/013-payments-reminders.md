# 013 Payments and reminders

Epic: st-eeg

## Why
The office checks payments each week and must see who has not paid.

## What
- Parents pay by bank transfer, with the invoice number without the dash as variable symbol, or online by card through a fake offline test provider behind one interface.
- The office loads the bank statement file. The right symbol and full amount mark the invoice paid; everything else goes to a list to sort by hand.
- 7 days after the due date the family gets a reminder. 30 days after, it is on the unpaid list and cannot book make-ups until it pays.
- The office sees what to pay back and marks it done.

## Not this
- A real card provider or account.

## Acceptance
- A1 A parent can pay an invoice by card with the fake provider, offline; success marks it paid, failure does not.
- A2 Loading a statement in the given format marks an invoice paid when symbol and full amount match.
- A3 Rows with no symbol, a wrong or partial amount, or an already paid invoice go to a list where the office assigns or closes them.
- A4 Loading the same file twice changes nothing.
- A5 7 days after the due date an unpaid invoice gets one reminder email.
- A6 30 days after the due date the family is on the unpaid list and cannot book make-ups until paid.
- A7 The office sees the to-pay-back list and marks items paid.

## Your words
> Card payments: no real provider and no real account. A fake card provider in test mode that runs offline, behind one interface, so a real one can replace it later.
>
> IDEA.md lines 114-129

## Decisions
- D1 2026-12-04 Fake card provider behind one interface. (the owners' words)
- D2 2026-12-04 Loading the same bank row twice does not count it twice. (my pick, ok)
- D3 2026-12-04 A row not in CZK goes to the hand-sorting list; card pays the full amount only. (my pick, added while writing; not on the screen you approved)
- D4 2026-12-04 If a paid invoice is cancelled, the paid money goes to the to-pay-back list. (my pick, added while writing; not on the screen you approved)
- D5 2026-12-04 (build, st-eeg) now: billing publishes family.blocked {id, blocked} when a family gets or loses an invoice 30 days overdue, at once after a payment and daily; school sets its Family.blocked from it · was: not said · why: school books make-ups
- D6 2026-12-04 (build, st-eeg) now: the office assigns bank rows to an invoice; the invoice is paid when the rows add up to its total, or at once with "settle"; more than the total goes to the to-pay-back list; rows are closed with a note · was: "assigns or closes them" · why: part payments come in several rows
- D7 2026-12-04 (build, st-eeg) now: a bank file with any bad line is refused whole; equal lines are told apart by their order in the file; outgoing and non-CZK rows go to the hand list · was: not said · why: simplest and safe to load twice
- D8 2026-12-04 (build, st-eeg) now: the web page reads the statement as UTF-8 text · was: not said · why: the example file is plain ASCII

## Changes
