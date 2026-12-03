---
id: 5
type: story
title: "Families are invoiced and payments are matched"
parent: initiative-songthrush
covers: [R5]
after: [4]
refined: true
hitl: false
risk: high
---

# Families are invoiced and payments are matched

## Description

The office issues the term invoices with discount, part terms and money back; parents pay by transfer or fake card; the bank file is loaded; reminders and the unpaid list work.

## Requirements

1. **Issue** (R5)
   **Given** enrolments from events
   **When** the office previews and issues invoices for a term
   **Then** one invoice per family with per-child course lines, D7 discount, D8 part-term amounts, waiting money back (A1), no VAT, number YYYY-NNNN gapless even under concurrency, variable symbol, due in 14 days; issuing again adds nothing; later changes follow A4

2. **Documents** (R5)
   **Given** an invoice
   **When** parent or office opens it
   **Then** a printable page in the family language (office Czech) with lines, total, due date, payment details (school account from config) and a QR-free plain variable symbol; `billing.invoice_issued` published

3. **Card** (R5)
   **Given** an unpaid invoice
   **When** the parent pays online
   **Then** the fake provider page (test cards for success and decline) completes it through a signed callback; paid once even if the callback repeats

4. **Bank import** (R5)
   **Given** the CSV of IDEA.md
   **When** the office uploads it
   **Then** exact symbol and full amount marks paid, everything else is listed unmatched per A7; re-upload counts nothing twice; a malformed file is rejected whole with the line number

5. **Sort by hand** (R5)
   **Given** an unmatched row
   **When** the office assigns it to an invoice or sets it aside
   **Then** invoice paid when assigned amounts reach the total; assignments can be undone

6. **Reminders and block** (R5)
   **Given** an unpaid invoice
   **When** 7 and 30 days after due pass
   **Then** one `billing.reminder_due`; unpaid list with amounts owed; `billing.family_block_changed` blocks and unblocks

7. **Money back overview** (R5)
   **Given** waiting money back
   **When** the office looks
   **Then** it can record a credit as repaid by transfer

8. **Access** (R5)
   **Given** a parent
   **When** they request another family invoice
   **Then** refused

## Boundaries

- Rental lines come in story 6, which adds to the same invoice builder.

## References

- source — IDEA.md, sections: Money, Messages, The director's numbers (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From story 4 (spine 'Lessons'): invoice from school.enrolment_changed (version, term_price null while unset, lessons_total vs lessons_billable, status ended); money back arrives as school.refund_due (once per lesson, refund_id); billing must publish billing.family_block_changed {family_id, blocked, version}, which school already consumes.
