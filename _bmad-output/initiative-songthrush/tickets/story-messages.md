---
id: 7
type: story
title: "Parents get the messages they chose and the office can write to them"
parent: initiative-songthrush
covers: [R7]
after: [6]
refined: true
hitl: false
risk: medium
---

# Parents get the messages they chose and the office can write to them

## Description

All notifications of IDEA.md are written to the outbox in the family language, parents choose, and the office sends bulk email.

## Requirements

1. **Notifications** (R7)
   **Given** the events of the architecture Contract Index
   **When** they arrive
   **Then** email files for place offered, trial invitation, invoice sent, payment reminder, teacher/school cancels a lesson, lesson moved, make-up booked; an SMS file too for a same-day cancellation; each in cs or en; never twice

2. **Choices** (R7)
   **Given** a signed-in parent
   **When** they change choices per A21
   **Then** they are honoured; invoices, reminders and sign-in links always go

3. **Bulk** (R7)
   **Given** the office
   **When** it writes to the parents of a teacher students, of a course, or the whole school
   **Then** recipients are previewed by count, each family gets one email, honoured per choices

4. **Log** (R7)
   **Given** the office
   **When** it opens the sent log
   **Then** it sees what went to whom and when

5. **Providers** (R7)
   **Given** the code
   **When** it is read
   **Then** EmailSender and SmsSender are single interfaces with file implementations; a failing send is retried

## Boundaries

- No real transport.

## References

- source — IDEA.md, sections: Messages, Languages (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From story 4: school already publishes lesson_cancelled {families[], starts_at, teacher_name, same_day}, lesson_moved {families[], old_starts_at, new_starts_at, room, building}, makeup_booked and refund_due (spine Contract Index); a parent cancelling a booking publishes nothing.
- From story 5: messages gets billing.invoice_issued (term_name and course names already in the family's language, lines with kind and signed amount) and billing.reminder_due (once per invoice; outstanding is a decimal string); both carry family_id, no address. Neither event carries the school account number: add it if the email shows how to pay.
- From story 6: billing.invoice_issued lines now have kind rent and deposit too (course_name is the instrument with size and number, in the family language); messages needs wording for them.
