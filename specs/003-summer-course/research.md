# Research and Design Decisions: Summer Course

Builds on [001 research](../001-songthrush-system/research.md). No new technology or library is
needed. Numbering is local to this feature (S1…).

## S1. Which service owns what

- **Decision**: `school` owns the course, its five mornings, the places and the bookings. `billing`
  owns card payments and refunds. `messages` writes the emails. `identity` signs visitors in.
- **Rationale**: the same split as today: school knows rooms, children and capacity; billing moves
  money.
- **Alternatives**: everything in school (would put money outside billing); a fifth service (more to
  run, against Principle IV).

## S2. Taking a place and paying for it

- **Decision**:
  1. school creates a **hold** for 15 minutes, under the timetable lock, after checking age,
     capacity and duplicates;
  2. billing starts a card payment and asks school for the hold (request-reply `summer_hold`:
     family, amount, expiry, snapshot);
  3. when the provider says `succeeded`, billing publishes `summer_paid`;
  4. school turns the hold into a booking and publishes `summer_booked`, or, if the course is
     cancelled or full by then, publishes `summer_refund_due`.
- A failed or abandoned payment publishes `summer_payment_failed`, which frees the place at once.
- A job in billing asks the provider about payments still `started`, so a parent who closes the
  browser after paying is not lost.
- **Rationale**: the hold is the only step that must be exact at once; the rest survives a service
  being down.
- **Alternatives**: counting only paid places (two parents pay for the last place); events only
  (the hold might not have reached billing when the parent clicks pay).

## S3. Deciding a week before

- **Decision**: a school job, every minute. For a published course whose decision time has passed it
  first asks billing which bookings were paid at or before that time (request-reply
  `summer_paid_before`; billing refreshes unfinished payments first). School applies those payments,
  leaves out places given up, and marks the course `going_ahead` (≥ minimum) or `cancelled`.
- If billing does not answer, nothing is decided and the job tries again; the office sees
  "decision pending".
- **Rationale**: a payment made at 8:59 must count even if its event is still on the way, and a
  system started late must decide the same way.
- **Alternatives**: counting school's own bookings only (can cancel a course that had 6).

## S4. Refunds happen once

- **Decision**: one refund row per payment (unique). A billing job calls
  `CardProvider.refund(key, provider_ref, amount)`; the key is the payment id, and the provider
  does nothing for a key it has already paid out. `failed` waits for the office (retry, or record
  repayment by hand). No answer stays `due` and is tried again.
- **Consequence for a real provider**: it must offer refunds to the original card with an
  idempotency key, and report when a payment succeeded. This belongs in the choice of provider.

## S5. Signing in a visitor with one link

- **Decision**: like a public application (001 R4): school stores an unconfirmed sign-up and
  publishes `summer_signup_submitted`; identity sends the link. When the link is used, identity asks
  school (request-reply `confirm_signup`) to find or create the family, makes the parent account if
  missing, and starts the session. If school does not answer, the link stays unused.
- **Rationale**: nothing is created for an unproven address, the screen answers the same for every
  address, and the parent gets one email, not two.
- **Alternatives**: reusing the application flow unchanged (needs a second sign-in link before
  paying); creating the family on submit (lets a stranger add data to a family).

## S6. The five mornings in the timetable

- **Decision**: a table of their own (`summer_session`), not `lesson`. The timetable's clash check
  reads them, confirming a concert over one is refused, and closing a month counts them.
- **Rationale**: a lesson needs a term, a course, participants and marks; the summer course has
  none of them, and marks would block closing July.
- **Alternatives**: lessons with an empty term (every report and rule would need an exception).
- Opening hours and teachers' weekly available hours are not checked: both describe term time.

## S7. Restoring a backup

- **Decision**: billing journals every successful payment with its refund state, beside the invoice
  journal. After a restore it puts missing rows back and publishes `summer_paid` (not refunded) or
  `summer_refunded` again. School re-creates a lost booking, and a lost new family and child, from
  the payment's snapshot. A `summer_refunded` with reason `course_cancelled` also marks the course
  cancelled again, so a cancellation made after the backup is not undone.
- A restored payment that school cannot place (its course was made after the backup) is listed for
  the office as "paid, no booking", with the parent's contact and a refund button. It is never
  refunded by itself.
- **Rationale**: FR-015; the invoice journal already works this way.

## S8. Personal data

- **Decision**: billing keeps a snapshot per payment (course, child's name and birth date, parent's
  name, email, phone, language). When the family is erased, birth date, email and phone are removed
  from the row and the journal; names and amounts stay ten years, as on invoices.
- A family that came only for a summer course (no enrolment, no application) gets its leaving date
  set by a job: the last day of its latest summer course, or the sign-up day if it never booked. The
  existing erasure then applies one year later. A new booking or application clears the date.
- A family with a refund not yet done counts as "money owed" and is not erased.

## S9. Messages

- **Decision**: two new choosable topics, `summer_booked` and `summer_cancelled`, on by default.
  Keys use the booking (booked, refused) and the course with the family (cancelled), so nothing is
  written twice.

## S10. Price

- **Decision**: the price is a field of the summer course, entered by office or director (FR-001).
  A booking stores the amount actually paid.
- **Alternative**: billing's price table, which is per school year and course of a term.
