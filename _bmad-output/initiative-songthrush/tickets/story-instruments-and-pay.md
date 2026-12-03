---
id: 6
type: story
title: "Instruments are rented and teachers are paid"
parent: initiative-songthrush
covers: [R6]
after: [5]
refined: true
hitl: false
risk: high
---

# Instruments are rented and teachers are paid

## Description

The office keeps the instrument stock, rentals, deposits and returns, with rent on the invoices; at month end it closes the month and downloads hours and pay.

## Requirements

1. **Stock** (R6)
   **Given** the office
   **When** it records instruments (own number, kind, violin size, condition, state: available, rented, in repair)
   **Then** an instrument rented or in repair cannot be rented, also under concurrency

2. **Rent and return** (R6)
   **Given** a student
   **When** the office rents an instrument for a term and later records its return and condition
   **Then** rent 900 and deposit 2000 once are invoiced per A9 and A4 with no discount; good condition lets the office record the deposit repaid; parent sees rentals

3. **Rates** (R6)
   **Given** the director
   **When** sets a teacher individual and group hourly rate from a date
   **Then** only the director can; office and director can view

4. **Close** (R6)
   **Given** a month that has ended
   **When** the office closes it
   **Then** refused with the unmarked lessons listed, else hours and pay per A10 are frozen; closing twice returns the same figures; later rate changes do not alter a closed month

5. **Download** (R6)
   **Given** a closed month
   **When** the office downloads
   **Then** CSV for the accountant with per-teacher hours and pay

## Boundaries

- Billing gets lessons only from school's internal close endpoint.

## References

- source — IDEA.md, sections: Instruments to rent, Teachers' pay (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From story 4: close a month through school POST /internal/months/{YYYY-MM}/close (service JWT; 409 month_unmarked with params.lessons, month_not_ended); the response lists every lesson with teacher_id, teacher_name, kind, minutes, status held/cancelled; school locks the month and the call repeats safely. error.month_unmarked and error.month_not_ended texts exist in web i18n.
- From story 5 (spine 'Invoices and payments'): rent and deposit lines go into billing's one invoice builder (app/invoicing._plan_family); it issues only when there is a new enrolment and the course part is above 0, so rentals need their own reason to issue and their own line kinds (database check on invoice_lines.kind); every money write takes payments.lock first.
