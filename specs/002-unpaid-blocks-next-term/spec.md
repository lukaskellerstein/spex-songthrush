# Feature Specification: No Next-Term Place While an Invoice Is Long Unpaid

**Feature Branch**: `r7/speckit`

**Created**: 2026-12-07

**Status**: Draft, ready for planning (three rules chosen by delegation, see Decisions)

**Input**: User description: "The owners write: 'We want to stop chasing unpaid invoices by hand. From
now on, a family that has not paid 30 days after the due date cannot be offered a place for the next
term, and the office sees that in the list of students who go on. When the family pays, everything
goes back to normal at once.'"

This adds to the accepted [system specification](../001-songthrush-system/spec.md). Its rules stay
unless this document says otherwise.

**Words used here**: a family is **held back** while at least one of its invoices still has money
owing 30 days or more after its due date. This is the same moment at which the family already loses
make-up booking (FR-033 of the system specification).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A held-back family gets no place for the next term (Priority: P1)

Nobody has to remember who owes money. While a family is held back, its children cannot get a place
for the next term, neither by the parent confirming nor by the office doing it for them.

**Why this priority**: this is the rule the owners asked for; it replaces the chasing.

**Independent Test**: take two families with a child studying now, one of them with an invoice 30
days past due; open confirmation and try to confirm both children, as parent and as office.

**Acceptance Scenarios**:

1. **Given** an unpaid invoice due on 1 September, **When** the parent confirms a child on 30
   September, **Then** the confirmation is accepted.
2. **Given** the same invoice, **When** the parent tries to confirm on 1 October or later, **Then**
   it is refused, and the parent reads why and which invoice to pay, in Czech or English.
3. **Given** a held-back family, **When** the office tries to confirm the child on its behalf,
   **Then** it is refused with the reason.
4. **Given** a family with two children and one overdue invoice, **When** either child is to be
   confirmed, **Then** both are refused.
5. **Given** a family whose invoice has been paid only in part, **When** 30 days have passed since
   the due date, **Then** the family is held back.
6. **Given** a held-back family that has not paid, **When** the confirm-by date has passed, **Then**
   the place is released and the office sees who is first on the waiting list.
7. **Given** a child already confirmed for the next term, **When** the family becomes held back
   afterwards, **Then** the child keeps the place.

---

### User Story 2 - The office sees who is held back (Priority: P1)

In the list of students who go on to the next term, the office sees at a glance which students are
held back, and why.

**Why this priority**: the owners asked for it, and without it a refused or missing confirmation
looks like a mistake.

**Independent Test**: open the list with one held-back and one paid-up family and compare.

**Acceptance Scenarios**:

1. **Given** a held-back family, **When** the office opens the list, **Then** each of its students
   is marked as held back because of an unpaid invoice, with the invoice number, the amount still
   owed and the due date.
2. **Given** a family with nothing 30 days overdue, **When** the office opens the list, **Then** its
   students carry no mark.
3. **Given** a teacher, **When** they use the system, **Then** they see nothing about any family's
   payments.

---

### User Story 3 - Paying puts everything back (Priority: P1)

As soon as the system knows that the money has arrived, the family is treated like any other. Nobody
has to unblock it.

**Why this priority**: the owners asked for it; a family that has paid must never stay refused.

**Independent Test**: hold a family back, record its payment in each of the ways the system knows,
and confirm the child straight afterwards.

**Acceptance Scenarios**:

1. **Given** a held-back family before the confirm-by date, **When** it pays by card, **Then** the
   mark disappears and the child can be confirmed at once.
2. **Given** a held-back family, **When** the office loads a bank statement with the payment, or
   settles it from the list of payments to sort out, **Then** the same happens.
3. **Given** a held-back family, **When** the office corrects the invoice so that nothing is owed
   any more, **Then** the same happens.
4. **Given** a family with two overdue invoices, **When** it pays one of them, **Then** it stays
   held back until the other is paid too.

---

### User Story 4 - No new place for the next term either (Priority: P2)

A held-back family cannot get round the rule through a new application, for example for a sibling.

**Why this priority**: the owners' words cover any place for the next term; this is expected to be
rarer than continuing students.

**Independent Test**: for a held-back family, try to offer and to accept a new place in a term that
has not started, then pay and try again.

**Acceptance Scenarios**:

1. **Given** a held-back family with an application, **When** the office tries to offer a place in a
   term that has not started, **Then** it is refused with the reason, and the application keeps its
   position on the waiting list.
2. **Given** a place offered before the family became held back, **When** the parent tries to accept
   it, **Then** it is refused with the reason, and the offer stays until answered or withdrawn.
3. **Given** either refusal, **When** the family pays, **Then** the offer or acceptance works at
   once.
4. **Given** a held-back family, **When** the office offers a place in the term now running, **Then**
   this rule does not stop it.

### Edge Cases

- The family reaches the 30th day after confirmation was opened but before the parent confirms: from
  that day confirmation is refused.
- The family pays on the confirm-by date: the child can still be confirmed that day.
- The family pays by bank transfer before the confirm-by date, but the statement is loaded after it:
  the place has been released by then (see Risks).
- The family pays after its place has been released: it is no longer held back, but a place already
  given to someone else is not taken away; the office handles the child like any other who wants a
  place.
- Invoices already more than 30 days overdue on the day this starts: the family is held back from
  that day.
- Confirmation for the next term is already open on the day this starts: unconfirmed students of
  held-back families can no longer be confirmed.
- The family has paid by bank transfer but the statement is not loaded yet: the system does not know
  of the payment, so the family is still held back until the office loads it.
- The system cannot yet tell whether a payment has taken effect (a part of it is briefly
  unavailable): the change follows by itself once it returns, with no action by anyone.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A family MUST be held back from the 30th day after the due date of any of its invoices
  on which money is still owed, counted in Europe/Prague dates. A part payment does not end it.
- **FR-002**: The rule MUST cover the whole family: every one of its students.
- **FR-003**: While a family is held back, neither the parent nor the office MUST be able to confirm
  any of its students for the next term. There is no way to make an exception, other than the
  invoice being paid or corrected.
- **FR-004**: A parent who cannot confirm for this reason MUST see why and which invoice to pay,
  with its payment details, in Czech or English.
- **FR-005**: The office's list of students who go on MUST mark every student of a held-back family,
  with the invoice number, amount owed and due date. Only the office and the director see this.
- **FR-006**: The hold MUST end by itself as soon as no invoice of the family has money owing 30 days
  or more after its due date, however that happens (card, bank statement, settled by hand,
  correction). No other step by the office or the parent is needed, apart from the parent's normal
  confirmation.
- **FR-007**: A held-back family's next-term place is reserved until the confirm-by date, like
  anyone's. If it is not confirmed by then, it MUST be released to the waiting list as usual. The
  student stays visible in the office's list as released, marked while the family is held back.
- **FR-008**: A place already confirmed MUST stay confirmed when the family becomes held back later.
  The office's list marks the student all the same.
- **FR-009**: While a family is held back, a new place in a term that has not started MUST NOT be
  offered to it or accepted by it. The office and the parent see the reason. The application keeps
  its position on the waiting list.
- **FR-010**: Everything else about a held-back family stays as it is: lessons of the current term,
  invoices, the payment reminder, the list of unpaid invoices and the make-up booking block.

### Key Entities

- **Family hold**: whether a family is held back, and the overdue invoices that cause it. It follows
  from the invoices; nobody enters or removes it.
- **Next-term place**: a student's same teacher and weekly time in the coming term, waiting for
  confirmation, confirmed or released.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: While a family is held back, none of its students is confirmed, offered or accepted for
  a term that has not started, by anyone.
- **SC-002**: The office tells who in the list of students who go on is held back without opening
  any other screen.
- **SC-003**: Within 1 minute of the system recording the payment, the family can confirm and the
  mark is gone, with no action by the office.
- **SC-004**: The office spends no time keeping its own list of families who may not go on.

## Assumptions

- "30 days after the due date" starts on the same day as the existing make-up booking block.
- "Pays" means that the system has recorded the full amount owed. Bank transfers are known only when
  the office loads the statement (weekly today), so "at once" means at once after that.
- "The next term" is the term after the current one, as opened for confirmation by the office.
- No new email or text message is added. The existing reminder 7 days after the due date stays; the
  parent learns of the hold when looking at confirmation. The owners may want the confirm-by date or
  the reminder to mention it; that is not part of this.
- "Stop chasing by hand" is met by the rule itself; no further automatic reminders are asked for.
- A new application belongs to a held-back family when it uses a parent email address of that
  family.

### Decisions (chosen by Claude on 2026-12-07, when asked to decide)

The owners have not confirmed these; any of them can be changed before planning.

| Question | Chosen | Not chosen |
|:--|:--|:--|
| Still unpaid at the confirm-by date | Place released as usual (FR-007) | Kept until the office decides; a fixed extra time |
| Held back after confirming | Place kept (FR-008) | Suspended, and lost if unpaid on invoicing day |
| New places, for example for a sibling | Blocked too (FR-009) | Only continuing students affected |

### Risks

- A family that pays by bank transfer shortly before the confirm-by date can lose its place, because
  the statement is loaded only weekly. The office can reduce this by loading the statement on the
  confirm-by date, early enough for the parent to still confirm.
- A family can confirm early and then not pay; it keeps the place (FR-008).

### Where this differs from IDEA.md (needs the owners' agreement)

- `IDEA.md` says a student who confirms by the date keeps the same time and teacher. A held-back
  family now cannot confirm until it has paid.
- `IDEA.md` says the waiting list is first come, first served. A held-back family's application is
  now passed over while the family owes.
- `IDEA.md` gives two consequences of 30 days without payment (the unpaid list and no make-up
  booking). This adds a third.
