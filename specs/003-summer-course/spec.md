# Feature Specification: Summer Course in July

**Feature Branch**: `r7/speckit`

**Created**: 2026-12-07

**Status**: Ready for planning (three rules answered by the user on 2026-12-07, see Decisions)

**Input**: User description: "The owners write: 'In July we run a summer course: five mornings in a
row, from 9:00 to 12:00, for children from 7 to 12 years, at most 12 children, in the hall. Parents
book a place and pay by card at once when they book, with no invoice. If fewer than 6 children have
booked a week before the start, we cancel the course and the money goes back to the card. Parents
get an email when they book and when we cancel.'"

This adds to the accepted [system specification](../001-songthrush-system/spec.md). Its rules stay
unless this document says otherwise.

**Words used here**: the **decision time** is 9:00 (Europe/Prague) on the seventh day before the
first morning. A **booking** is one child's place that has been paid for and not refunded.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - The office puts the summer course on sale (Priority: P1)

The office creates the course: its name and short description in Czech and English, the first day,
the price and the teacher. The times, ages, size limits and room are filled in as the owners
described them. When the office publishes it, parents can book.

**Why this priority**: nothing can be booked before the course exists.

**Independent Test**: create and publish a course for July and check what a parent sees.

**Acceptance Scenarios**:

1. **Given** a first day in July, **When** the office creates the course, **Then** it has five
   mornings on five days in a row, 9:00 to 12:00, in the hall, ages 7 to 12, at least 6 and at most
   12 children.
2. **Given** a course with no price or no teacher, **When** the office tries to publish it, **Then**
   it is refused and the missing item is named.
3. **Given** the hall or the teacher already booked on one of those mornings, **When** the office
   publishes, **Then** it is refused and the clash is named.
4. **Given** a published course, **When** a parent opens it, **Then** they see the dates, times,
   ages, price, free places, the decision time and the rule about cancelling, in Czech or English.

---

### User Story 2 - A parent books a place and pays (Priority: P1)

A parent chooses a child, pays the whole price by card and has the place. No invoice is made. An
email confirms the booking.

**Why this priority**: this is the main thing the owners asked for.

**Independent Test**: book one child with a successful payment and one with a failed payment; give up
one booking before the decision time and try another after it.

**Acceptance Scenarios**:

1. **Given** a free place and a child of a suitable age, **When** the parent pays successfully,
   **Then** the child is booked, the parent gets an email, and no invoice is made.
2. **Given** the same, **When** the payment fails or is abandoned, **Then** there is no booking, no
   email, and the place is free again.
3. **Given** a child who is 6 or 13 on the first morning, **When** the parent tries to book,
   **Then** it is refused with the reason before any payment.
4. **Given** a child who turns 7 on the first morning, or is still 12 on it, **When** the parent
   books, **Then** it is accepted.
5. **Given** 12 places taken, **When** another parent tries to book, **Then** the course shows as
   full and no money is taken.
6. **Given** one place left, **When** two parents try to book it at the same moment, **Then** only
   one of them can pay for it.
7. **Given** a child already booked, **When** the parent tries to book the same child again,
   **Then** it is refused.
8. **Given** a visitor new to the school, **When** they give their email, open the link, enter the
   child and pay, **Then** the child is booked and the parent can sign in later to see it.
9. **Given** a family with two children, **When** both are booked, **Then** each pays the full price.
10. **Given** a booked child before the decision time, **When** the parent gives up the place,
    **Then** the full amount goes back to the card and the place is free.
11. **Given** the decision time has passed, **When** the parent looks at the booking, **Then** they
    cannot give it up, and the screen says why.

---

### User Story 3 - Too few children: cancel and give the money back (Priority: P1)

At the decision time, a course with fewer than 6 children is cancelled. Every family gets its money
back to the card it paid with, and an email.

**Why this priority**: the owners asked for it, and it moves families' money.

**Independent Test**: let the decision time pass once with 5 bookings and once with 6.

**Acceptance Scenarios**:

1. **Given** 5 bookings, **When** the decision time comes, **Then** the course is cancelled, each
   booking is refunded in full to its card, each family gets an email, and the hall and the teacher
   are free again.
2. **Given** 6 bookings, **When** the decision time comes, **Then** the course goes ahead and
   nothing is refunded.
3. **Given** a cancelled course, **When** a parent tries to book, **Then** it is refused.
4. **Given** a refund that does not go through, **When** the office looks, **Then** it sees which
   family is still owed how much, can try again, or record that it repaid the money another way.
5. **Given** a family with two children booked, **When** the course is cancelled, **Then** both
   payments come back and the parent gets one email that names both children.

---

### User Story 4 - The office and the teacher follow the course (Priority: P2)

The office sees who is booked, what was paid and refunded, and how far the course is from 6
children. The teacher sees who is coming.

**Why this priority**: the school needs it to run the mornings and to answer parents.

**Independent Test**: with a few bookings, open the course as office, teacher and another parent.

**Acceptance Scenarios**:

1. **Given** bookings, **When** the office opens the course, **Then** it sees each child, age,
   parent contacts, amount, date of payment, and the number booked out of 6 and 12.
2. **Given** the same, **When** the teacher of the course opens it, **Then** they see each child's
   name and the parents' phone and email, and nothing about money.
3. **Given** another parent, **When** they open the course, **Then** they see the number of free
   places and nothing about other children.

### Edge Cases

- A parent is on the payment page at the decision time: a payment completed after it for a course
  that has been cancelled is refunded at once, and the parent is told the course is cancelled.
- The fifth and sixth child book just before the decision time: only paid bookings count.
- The course goes ahead and later drops below 6: it is not cancelled by the system.
- The course goes ahead and places are free: parents can still book until 9:00 on the first morning.
- A course published less than 7 days before it starts: the office is refused, because the decision
  time would already have passed.
- The system is not running at the decision time: it decides when it is back, by the bookings paid
  before the decision time.
- The office changes the price after some children are booked: they keep what they paid, and a
  refund is exactly what was paid.
- The office must cancel for another reason (for example an ill teacher): it can cancel at any time
  before the first morning, with the same refunds and email.
- Five days in a row that include a weekend or a public holiday (5 and 6 July are holidays): the
  office is warned before publishing and may go on.

## Requirements *(mandatory)*

### Functional Requirements

**The course**

- **FR-001**: The office MUST be able to create a summer course with a Czech and English name and
  description, first day, price in whole CZK and teacher, and publish it. It lasts five days in a
  row, 9:00 to 12:00, in the hall, for 7 to 12 years, with at least 6 and at most 12 children.
  These values are filled in as given and the office can change them before the first booking.
- **FR-002**: Publishing MUST book the hall and the teacher for the five mornings, and MUST be
  refused when either is already booked. The building's opening hours do not stop a summer course.

**Booking and paying**

- **FR-003**: Booking MUST be open to anyone, also families new to the school. A visitor first proves
  their email address by opening a link sent to it; only then do they enter a child and pay. A new
  address gets a family account; a known address uses its own family. The screen MUST NOT reveal
  whether an address is already known.
- **FR-004**: A child MUST be aged 7 to 12 on the first morning, both ages included.
- **FR-005**: The parent MUST pay the full price by card while booking. There is no bank transfer,
  no invoice and no paying later. The booking exists only once the payment has succeeded.
- **FR-006**: There MUST never be more than 12 bookings. While a parent is paying, the place is
  held for them for up to 15 minutes. No parent is charged for a place that is not there; a payment
  that arrives late for a full course is refunded at once and the parent is told.
- **FR-007**: Every child pays the same price. The family discount for further children of a family
  (10 % in term 1; 15 % from term 2, see [004](../004-family-discount-15-percent/spec.md))
  does not apply to the summer course, and a summer booking does not change the discount on term
  invoices.
- **FR-008**: Before the decision time a parent MUST be able to give up a booked place and get the
  full amount back to the card, after a confirmation that states the amount; the place is free
  again. From the decision time on, the parent cannot give up the booking in the system and no money
  comes back.

**Cancelling and refunds**

- **FR-009**: At the decision time the system MUST cancel a course with fewer than 6 bookings by
  itself. The office MUST see the number of bookings beforehand.
- **FR-010**: The office MUST be able to cancel a course at any time before the first morning, after
  a confirmation that states how many families will be refunded how much.
- **FR-011**: Cancelling MUST refund every booking in full to the card it was paid with, once only,
  with no action needed from the parent or, for FR-009, from the office.
- **FR-012**: A failed refund MUST be visible to the office until it is resolved.

**Messages**

- **FR-013**: The parent MUST get an email in Czech or English when a booking is paid (child, dates,
  times, place, amount paid, the cancelling rule) and when the course is cancelled (child, amount
  going back to the card).
- **FR-014**: A failed email MUST be visible to the office, like other messages.

**Records, access and personal data**

- **FR-015**: Every payment and refund MUST be recorded with the amount, the booking, the time and
  who or what caused it. These records MUST survive restoring an older backup, so that no money
  taken or returned is forgotten and nothing is refunded twice. Card numbers never reach the system.
- **FR-016**: Bookings MUST NOT create invoices, use invoice numbers, use up a family's credit, or
  appear in the list of unpaid invoices.
- **FR-017**: A parent MUST see only their own family's bookings. The office and director see all.
  The course's teacher sees the booked children's names and the parents' phone and email.
- **FR-018**: Summer bookings MUST be part of the family's data download and of the existing
  deletion rules: a family that only ever booked a summer course is deleted one year after that
  course. Concert photo consent is not asked for again if already answered; no answer is no.
- **FR-019**: The five mornings MUST count for the teacher's pay as group lessons (15 hours in all)
  and be part of closing July. A cancelled course counts nothing.

### Key Entities

- **Summer course**: name, five dates, times, room, teacher, ages, minimum, maximum, price; draft,
  published, cancelled or held.
- **Summer booking**: one child on one summer course; being paid, booked or refunded.
- **Card payment / refund**: money taken or returned for a booking, with its result.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A parent who is signed in books and pays for a child in under 3 minutes, on a phone.
- **SC-002**: No course ever has more than 12 booked children, and no child outside the ages.
- **SC-003**: Every course with fewer than 6 bookings is cancelled within 15 minutes of the decision
  time, with no action by the office.
- **SC-004**: After a cancellation, every CZK taken is either returned to the card or shown to the
  office as still owed.
- **SC-005**: The office knows at any moment who is coming and who has been refunded, without a
  list of its own.

## Assumptions

- The director or office enters the price; the owners gave none. It is data, like other prices.
- One teacher teaches the course. The owners named no helper.
- The course is a one-off outside the two terms. The office can create another one in a later year.
- No VAT, as for everything else.
- As in the rest of the system, card payment and refunds are a pretend test provider and emails are
  files in the outbox. **Real families cannot pay for the course until a real card provider, email
  service and hosting are in place**, which has to happen before booking opens in spring 2027.
- No attendance marks, make-up lessons, money back for a missed morning, waiting list, reminder
  email or text message for the summer course; none were asked for.
- No new director's report beyond what FR-019 and the course page show.

### Decisions (answered by the user on 2026-12-07)

| Question | Chosen | Not chosen |
|:--|:--|:--|
| Who can book | Anyone (FR-003) | Only families already in the school |
| A parent gives up a place | Full refund before the decision time, then nothing (FR-008) | Never refunded; the office decides |
| Family discount for a second child | No (FR-007) | Yes, between siblings on the course |

### Defaults chosen here (the owners should check them)

| Question | Chosen |
|:--|:--|
| When is "a week before the start"? | 9:00 on the seventh day before the first morning |
| Who cancels? | The system, by itself (FR-009) |
| Booking after the decision time | Open until the start, if the course goes ahead |
| A family with an invoice 30 days overdue | May book, because it pays at once |
| Can a parent turn these emails off? | They follow the parent's message choices, on by default |
| Teacher's pay | Group rate for the hours taught (FR-019) |

### Questions for the accountant

- Which document must a family get for a card payment when there is no invoice (for example a
  receipt)? This specification only sends the confirmation email.
- How long must the records of these payments and refunds be kept? Until answered, they are kept
  ten years, like invoices.

### Where this differs from IDEA.md (needs the owners' agreement)

- The main building is open from 13:00 on weekdays. The summer course uses the hall from 9:00.
- `IDEA.md` has lessons only in the two terms; this course is in July.
- `IDEA.md` has families paying by invoice, by bank transfer or card. Summer places are paid by
  card only, with no invoice.
