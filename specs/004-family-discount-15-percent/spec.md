# Feature Specification: Family Discount of 15 % Including Instrument Rent

**Feature Branch**: `r7/speckit`

**Created**: 2026-12-09

**Status**: Draft (ready for planning; the defaults at the end should be checked by the owners)

**Input**: User description: "The owners write: 'From the next term we change the family discount.
Every child after the first gets 15 % off, and the discount now also covers instrument rent.
Invoices that are already sent stay as they are.'"

This changes a rule of the accepted [system specification](../001-songthrush-system/spec.md)
(FR-027 and FR-029). Everything else in it stays unless this document says otherwise.

**Words used here**: the **first child** of a family is the child with the highest course total for
the term; if two children have the same total, the eldest (as FR-027 of the system specification
says today). A **further child** is every other child of the family. The **new rule** is this
document; the **old rule** is 10 % on courses only. The **term of a charge** is the term the charge
is for, not the day the invoice is made.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Further children pay 15 % on courses and rent (Priority: P1)

From the next term (term 2 of 2026/27, starting 1 February 2027), the term invoice of a family gives
every further child 15 % off their courses and 15 % off the rent of their instrument. The first
child pays full price, as before.

**Why this priority**: it is the whole change, and it decides what every family with more than one
child pays.

**Independent Test**: make the term-2 invoice for a family with two children, one of them renting
an instrument, and check every line.

**Acceptance Scenarios**:

1. **Given** a first child with a 7 800 CZK course and a further child with a 5 400 CZK course and a
   rented instrument (900 CZK), **When** the term-2 invoice is made, **Then** the first child pays
   7 800, the further child pays 4 590 for the course and 765 for the rent: 13 155 CZK for
   courses and rent. If the rental is new, the deposit of 2 000 CZK is charged on top (scenario 4).
2. **Given** a family with three children with courses of 7 800, 5 400 and 3 000 CZK, **When** the
   term-2 invoice is made, **Then** they pay 7 800, 4 590 and 2 550 CZK.
3. **Given** a first child who rents an instrument, **When** the invoice is made, **Then** the rent
   is 900 CZK, not discounted.
4. **Given** a further child with a deposit due for a rental, **When** the invoice is made, **Then**
   the deposit is 2 000 CZK, not discounted.
5. **Given** a further child who joins a 7 800 CZK course with 13 of 19 lessons left, **When** the
   invoice is made, **Then** the course is 4 536 CZK (the part-term price at 15 % off, rounded down
   to whole CZK).
6. **Given** a family with one child, **When** the invoice is made, **Then** nothing is discounted.
7. **Given** a child with two courses, **When** the child is a further child, **Then** both courses
   get 15 % off.

---

### User Story 2 - What is already sent, and earlier terms, stay as they are (Priority: P1)

No invoice that has been sent changes. The 15 % applies to charges for the next term and later
terms; the 10 % stays for the charges of every earlier term, also when they are made or corrected
later.

**Why this priority**: sent invoices cannot be edited (the constitution and FR-026), and the
families must be able to trust the amounts they were sent.

**Independent Test**: take a sent term-1 invoice and a term-2 invoice made after the change; check
that the first is untouched and the second uses 15 %.

**Acceptance Scenarios**:

1. **Given** a sent invoice for term 1, **When** the new rule starts, **Then** its amounts, lines
   and number are unchanged.
2. **Given** a term-1 course of a further child, **When** a charge or correction for term 1 is made
   after 1 February 2027 (for example a late joiner in January invoiced later), **Then** it uses
   10 % and no discount on rent, because the charge is for term 1.
3. **Given** the term-2 invoices are made on 18 January 2027, before term 2 starts, **When** they
   are made, **Then** they already use 15 % and the discounted rent, because the term of the charge
   is term 2.
4. **Given** a family with a term-2 invoice already sent, **When** the new rule is in force,
   **Then** the sent invoice is not changed; any later difference appears as a credit or charge on a
   new invoice (FR-027).
5. **Given** money back for lessons of term 1 (FR-029), **When** it is put on the term-2 invoice,
   **Then** it is still calculated from the 10 % price the family paid for term 1.

---

### User Story 3 - Changes during the term follow the new rule (Priority: P2)

When a later change in term 2 alters who is the first child, or a rental starts or ends, the family
discount is recalculated for the whole family under the new rule. Lessons given back as money are
worth what was paid.

**Why this priority**: the same situations occur every term (a sibling joins, a child leaves, an
instrument is rented late), and wrong credits would be found only on the next invoice.

**Independent Test**: in term 2, invoice one child, then add a sibling with a higher total and
check the additional invoice; then give back one lesson of a discounted child.

**Acceptance Scenarios**:

1. **Given** a child already invoiced 5 400 CZK in term 2, **When** a sibling joins with a total of
   7 800 CZK from the start of the term, **Then** the sibling pays full price and the additional
   invoice credits 810 CZK for the first child (5 400 becomes 4 590), 6 990 CZK in all.
2. **Given** a further child who starts renting an instrument after the term invoice was sent,
   **When** the rent is invoiced, **Then** it is 765 CZK.
3. **Given** a discounted child in a 7 800 CZK course with 20 lessons, **When** one lesson is due as
   money back, **Then** the credit is 331 CZK (6 630 CZK ÷ 20, rounded down).
4. **Given** a further child who leaves before the first lesson of term 2, **When** the family is
   recalculated, **Then** the remaining children are ranked without that child and discounted at
   15 %.

---

### User Story 4 - The office can see and set the rule without a developer (Priority: P3)

The office sees which percentage and which charges (courses, rent) the family discount covers in
each term, and can change them for a term that has not been invoiced yet.

**Why this priority**: the constitution says that prices and rates are data that the school can
change; the owners have changed this rule once and may do so again.

**Independent Test**: open the discount setting, check that term 1 shows 10 % on courses only and
term 2 shows 15 % on courses and rent, and that a term already invoiced cannot be changed.

**Acceptance Scenarios**:

1. **Given** the office, **When** it opens the family discount, **Then** it sees each term with its
   percentage and what it covers.
2. **Given** a term whose invoices have been sent, **When** the office tries to change its
   discount, **Then** it is refused and the reason is shown.
3. **Given** a term not yet invoiced, **When** the office changes the percentage, **Then** only
   invoices made after that use the new value.

---

### Edge Cases

- A family where the child with the highest course total does not rent, and a further child does:
  the further child's rent is discounted; the first child's total for ranking is courses only.
- A child with only a rental and no course, in a family where another child has a course: a further
  child, so its rent gets the discount. If it is the only child with a charge, it is the first child.
- Two children with the same course total: the eldest is the first child, as today.
- A rent line has a part that is not whole CZK after the discount: it is rounded down to whole CZK
  per line, as for courses (FR-028). 900 CZK gives exactly 765.
- A child is the first child on one invoice and a further child after a recalculation: the sent
  invoice stays; the difference is a credit or charge on the new invoice.
- The summer course: no family discount at any percentage (FR-007 of the summer-course
  specification), and it never changes the discount on term invoices.
- A rental that starts in term 1 and goes on: rent is charged per term, so term 1 rent is
  undiscounted and term 2 rent is discounted for a further child.
- The percentage is changed again later: only terms not yet invoiced change.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: For every term that starts on or after 1 February 2027, every further child of a
  family MUST get 15 % off their courses on the term invoice. The first child pays full price.
- **FR-002**: For the same terms, every further child MUST also get 15 % off the rent of their
  instrument. Rent of the first child is not discounted.
- **FR-003**: The deposit for an instrument MUST NOT be discounted, for any child.
- **FR-004**: The first child MUST be decided as today: the highest course total for the term, and
  the eldest when totals are equal. Rent does not count in this total.
- **FR-005**: Each invoice line MUST be rounded down to whole CZK after all calculation, including
  the discount (FR-028 of the system specification).
- **FR-006**: The discount percentage and what it covers MUST belong to the term of the charge. A
  charge or correction for term 1 MUST use 10 % on courses and no discount on rent, whenever it is
  made.
- **FR-007**: A sent invoice MUST NOT change. When a later change alters the discount, the
  difference MUST appear as a credit or charge on a new invoice (FR-026, FR-027).
- **FR-008**: When a later change in a term alters who is the first child, or a rental starts or
  ends, the discount MUST be recalculated for the whole family under the rule of that term.
- **FR-009**: Money back for a lesson MUST be calculated from the price the family paid for that
  term, with the discount of that term (FR-029). Lessons of term 1 given back on a term-2 invoice
  use the 10 % price.
- **FR-010**: The invoice MUST show the discounted amount of each discounted line, also for rent,
  in Czech and in English.
- **FR-011**: The family discount MUST NOT apply to the summer course.
- **FR-012**: The office MUST be able to see the percentage and the covered charges for each term,
  and to change them only for a term whose invoices have not been sent. The change MUST record who
  made it and when.
- **FR-013**: Before the new rule starts, nothing MUST change for any family: the 10 % on courses
  only stays in force for all terms before 1 February 2027.

### Key Entities

- **Family discount rule**: for one term, the percentage and whether it covers courses, rent, or
  both. Term 1: 10 %, courses. Term 2 and later: 15 %, courses and rent.
- **Invoice line**: a course, rent, deposit or credit, with its full price, the discount applied and
  the amount charged.
- **Family ranking**: for one term, which child is the first child and which are further children.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: For every worked example in this document, the invoice amounts match to the CZK.
- **SC-002**: After the new rule starts, 100 % of the invoices that were sent before it are
  byte-for-byte and amount-for-amount unchanged.
- **SC-003**: No charge for term 1 uses 15 %, and no charge for term 2 uses 10 %, however late it is
  made.
- **SC-004**: The office can answer "what discount does a family get in this term?" from one screen
  in under 1 minute, without a developer.
- **SC-005**: The owners can change the percentage for a future term in under 2 minutes.

## Assumptions

- "The next term" is term 2 of 2026/27, starting 1 February 2027. Term 1 invoices have been sent
  and stay on the old rule.
- "The first child" keeps its meaning from the old rule (highest course total, eldest on a tie).
  The owners did not say they were changing it.
- "Every child after the first" means every other child in the family, as under the old rule, not
  only the second.
- Rent is discounted per term for a further child in the term, whether the rental started earlier or
  in that term.
- The deposit is a refundable amount held by the school, not a price, so it stays undiscounted. The
  owners spoke only of rent.
- The rent price (900 CZK) and the deposit (2 000 CZK) do not change.
- No new data is collected, and nobody outside the office sees anything new.

### Defaults chosen here (the owners should check them)

| Question | Default | Other reading |
|:--|:--|:--|
| Who is "the first" child | Highest course total, eldest on a tie (as today) | Eldest child, or the child who joined first |
| Does rent count towards who is first | No, courses only | Courses and rent together |
| Is the deposit discounted | No | Yes |
| A child with only a rental | A further child if another child has a course | Never discounted |
| Which term a charge belongs to | The term the charge is for | The day the invoice is made |

### Where this differs from earlier documents (the owners' texts to update)

- The system specification, FR-027 and FR-029, and Story 6 scenarios 1, 7 and 8, describe 10 % and
  "rent and deposit are never discounted". They stay true for term 1 only.
- `IDEA.md` (Money, "10 % off their courses") and `owner-decisions.md` ("Second-child discount")
  name the old rule.
- The summer-course specification, FR-007 and its decisions table, names "the 10 % discount"; the
  meaning (no family discount on the summer course) does not change.
