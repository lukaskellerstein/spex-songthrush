# Research: No Next-Term Place While an Invoice Is Long Unpaid

No item of the technical context was unknown. These are the design choices, checked against the
code as it is.

## R1. How school knows that a family is held back

**Decision**: use the existing `family_block` copy in school, which billing keeps up to date with
`billing.family_block_changed` and which already stops make-up booking.

**Rationale**: billing's rule (an invoice still `issued`, `due_on` at least 30 days ago) is exactly
FR-001. Payment, hand matching and credit notes already lift the block in the same transaction.
Families already overdue are already in the copy, so no data has to be moved. Confirming keeps
working when billing is down.

**Limits, accepted**:

- A family becomes held back when billing's overdue job next runs, up to 1 minute after midnight in
  Prague. A confirmation in that minute is accepted and, by FR-008, kept.
- If billing is down on the 30th day, the family is not held back until billing returns.
- After a payment the copy follows within seconds (SC-003 allows 1 minute).

**Alternatives considered**:

- *Ask billing at each confirmation (request and reply)*: exact to the second, but a parent cannot
  confirm while billing is down, and make-up booking and places would follow two mechanisms.
- *Copy invoices into school*: a second place that decides what is overdue.

## R2. Invoice details in the office's list

**Decision**: the browser reads `GET /enrolments` from school and `GET /unpaid` from billing, and
matches them by `family_id`.

**Rationale**: both exist and return what is needed. `GET /unpaid` lists exactly the invoices that
cause the hold, with number, amount owed and due date. School stores and serves no money data, so a
teacher cannot reach any through it.

**Alternatives considered**: school asking billing and adding the details to `GET /enrolments`
(puts billing data into an answer that parents and the school service share, and makes the list
depend on a request between services); adding invoice details to the block event (copies money data
and goes stale on a part payment).

If billing does not answer, the screen shows the error: an unmarked list must not look like a list
with nobody held back.

## R3. What the parent sees

**Decision**: `GET /unpaid` also answers a parent, with that family's invoices only. The
confirmation and application screens show a notice with number, amount, due date, variable symbol
and a link to the invoice document, which carries the bank account.

**Rationale**: the 30-day rule stays on the server. The same fields are already given to the parent
by `GET /invoices`.

**Alternatives considered**: filtering `GET /invoices` in the browser (repeats the rule, with the
browser's clock).

The confirm and accept buttons stay enabled and the server refuses, so screen and server cannot
disagree about who may do what.

## R4. Where the refusal is

Every way a student gets a place, found in the code:

| Way | Where | Refused when held back |
|:--|:--|:--|
| Parent or office confirms | `POST /enrolments/{id}/confirm` | always |
| Office offers to an applicant | `POST /applications/{id}/offer` | term not started |
| Parent accepts an offer | `POST /offers/{id}/accept` | term not started |
| Office enrols directly | `POST /enrolments` | term not started |
| Opening confirmation | `POST /terms/{id}/confirmation` | never: it reserves (FR-007) |
| Change of time, teacher or room | `PATCH /enrolments/{id}` | never: not a new place |
| Trial lesson | `POST /applications/{id}/trial` | never: not a place |

**Decision**: one guard, called by the first four. Direct enrolment is included: without it the
office could give the place the rule refuses, against FR-003.

**Alternatives considered**: a check inside `enrol_individual` and `enrol_group` (would also stop
the reservations of FR-007, and would miss confirm and accept).

A term has **started** from its first day. An application belongs to a family through the parent's
email address, which `applications.confirm` already does.

## R5. Release at the confirm-by date

**Decision**: no change. The `lapse` job releases every unconfirmed place after the date, which is
FR-007. A place already confirmed is untouched by any hold, which is FR-008.
