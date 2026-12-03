---
id: 8
type: story
title: "The director sees the numbers, families control their data, and concerts are planned"
parent: initiative-songthrush
covers: [R8]
after: [7]
refined: true
hitl: false
risk: high
---

# The director sees the numbers, families control their data, and concerts are planned

## Description

Dashboards for the director, family data download and erasure, and concert planning that books hall and teachers and cancels clashing lessons.

## Requirements

1. **Numbers** (R8)
   **Given** the director (and office)
   **When** they open the numbers
   **Then** students per instrument and course per term, waiting list for each, weekly fill of each room (booked/open hours), teacher hours per month, unpaid invoices and total owed, per course lessons held, excused, not excused, cancelled

2. **Export** (R8)
   **Given** a signed-in parent
   **When** they download their data
   **Then** one file (zip of JSON) with everything identity, school, billing and messages keep about the family, and only theirs

3. **Erasure** (R8)
   **Given** a family marked left one year ago
   **When** the daily job runs
   **Then** personal data is erased in all four services and outbox files of that family; invoices stay ten years then go; `school.family_erased` is idempotent; a family that returned is not erased

4. **Concert** (R8)
   **Given** the office
   **When** it plans a concert (date, time, program: students, pieces, teachers)
   **Then** the hall and those teachers are booked under AD-8; clashing lessons are previewed then cancelled by the school, so make-up and refund rules apply and families are told; parents of performers and teachers see the program

5. **Cancel concert** (R8)
   **Given** a planned future concert
   **When** the office cancels it
   **Then** the bookings are released; lessons already cancelled stay cancelled and the office is told so

## Boundaries

- None beyond the initiative.

## References

- source — IDEA.md, sections: The director's numbers, Personal data, Later: concerts (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From ticket 1: family erasure must also cover identity (consume school.family_erased) and personal data kept in outbox rows and the unlimited SONGTHRUSH stream (sign-in link events carry email, name, url).
- From story 4: concerts cancel clashing lessons only through lessons.cancel (under timetable.lock), and concert hall and teacher time must be added to timetable._bookings; export and erasure must cover lesson_students (marks, notes), refunds, confirmations and family_blocks.
- From story 5: unpaid invoices and amounts owed are billing's payments.unpaid_invoices and unpaid_list (the list is only 30+ days late); billing export and erasure must cover families, enrolments, bank_rows, credits and card_payments, while invoices and lines are kept 10 years and a database trigger refuses their update and delete.
- From story 6: billing keeps rentals (family_id, student_id, student_name, return_note, deposit_repaid_note), rent/deposit invoice lines (rental_id), teachers, teacher_rates and closed_months/pay_rows (teacher names; update and delete refused by trigger); family export and erasure must cover rentals, and a rental referenced by invoice lines cannot simply be deleted; GET /months holds teacher minutes per closed month.
- From story 7: messages does not consume school.family_erased and has no export yet; its family data is in contacts, enrolments, switched_off and messages (name, address, subject, body), and in the files in data/outbox; bulk_emails keeps the office's texts only. Spine section 'Messages (set by story 7)'.
