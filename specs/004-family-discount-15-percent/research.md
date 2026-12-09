# Research: Family Discount of 15 % Including Instrument Rent

What the code does today (found in `services/billing/app`):

- `domain/charges.py` writes the discount as `price * lessons * (9 if discounted else 10) // (n * 10)`.
  The first child is the highest total with the eldest on a tie. Rent is not part of it.
- `domain/rentals.py` adds one `rent` line (900) and one `deposit` line (2 000) per rental that is
  not yet on an invoice; there is no recalculation and no link to who is the first child.
- `EnrolmentCopy.discounted` stores whether the enrolment was discounted when first invoiced; money
  back uses it (`events/money_back.py`).
- `domain/documents.py` hard-codes "10 % sibling discount" in both languages.
- Invoices keep a `snapshot` of their lines and are rendered from it.

## R1. Where the percentage lives

**Decision**: a table `family_discount` with one row per school year and term number: `percent`
(0 to 100) and `covers_rent`. The pure functions in `charges.py` receive the rule as an argument.

**Rationale**: the constitution (II) says rates are data the school can change; the owners have
already changed this rule once. A row per term lets term 1 stay at 10 % for ever.

**Alternatives**: a constant 15 with a date check (needs a developer next time); one global setting
(would change term 1 charges and corrections, against FR-006).

## R2. A term without a rule

**Decision**: making invoices for a term with no row is refused with `discount_rule_missing`. The
migration and the sample data fill in 2026/27: term 1 = 10 % courses, term 2 = 15 % courses and rent.

**Rationale**: a silent fallback to 10 % would produce wrong invoices that cannot be edited
afterwards (I). The constitution says a missing rule is asked, not invented.

**Alternatives**: fall back to 10 % (silent wrong money); fall back to the previous term's rule
(same risk); a hard-coded date (no screen to check).

**Cost**: tests that invoice need a rule row; one helper in the test setup does it.

## R3. Locking and audit

**Decision**: a rule can be set only while no invoice exists for that term (`discount_term_invoiced`
otherwise). Each change is written with who and when in the existing audit record (as `PUT /prices`).

**Rationale**: FR-007 and FR-012. The enrolment's stored `discounted` flag stays valid because the
percentage cannot change after the first invoice.

**Alternatives**: allow changes and recalculate everything (would create credits families did not
expect).

## R4. Invoice text and old invoices

**Decision**: each discounted line stores `percent` in its snapshot; the text shows
"{percent} % sibling discount / sourozenecká sleva {percent} %". Lines without `percent` (every
invoice already sent) show 10, which is what they were.

**Rationale**: SC-002; old invoices render exactly as before without touching them.

**Alternatives**: read the current rule when rendering (would rewrite history).

## R5. Rent

**Decision**: rent due for a rental in a term = 900, or `floor(900 * (100 - percent) / 100)` when
the rule covers rent and the renting child is a further child. Rent is invoiced as before (one
`rent` line); when the child's status later changes, the difference is a `rent_adjustment` line
(due minus what the rental's rent lines for that term already hold). The deposit code is untouched.

**Rationale**: reuses the "due less invoiced" principle that courses use (FR-027, FR-007); needs a
new line kind, so one check constraint changes.

**Alternatives**: put adjustments in `adjustment` (it is tied to an enrolment and summed per
enrolment); never adjust rent (would leave rent wrong after a sibling joins).

## R6. Who counts as a child with a charge

**Decision**: the ranking stays on course totals (rent does not count, FR-004). A child with only a
rental and no course in the term is a further child when another child of the family has a course;
if the renting child is the only child with a charge, it is the first child. Added to the spec as a
default.

**Rationale**: "every child after the first"; the spec had no case for a child with rent only.

## R7. Money back and earlier terms

**Decision**: money back uses the percentage of the enrolment's own term (looked up from its term),
so lessons of term 1 given back on a term-2 invoice stay at 10 %. Term-1 charges made after
1 February 2027 read the term-1 row.

**Rationale**: FR-006, FR-009. The rule belongs to the term of the charge, not to today.

## R8. Summer course

**Decision**: no change in code. Summer payments do not use the charge rules.

**Rationale**: FR-011. A test pins it: a family with two children booking the summer course pays
the same price for each, and the term discount is unchanged.

## R9. Rounding

**Decision**: one floor per line after all calculation, as in FR-028:
`price * lessons * (100 - percent) // (n * 100)`. Checked: 7 800 x 13 x 85 // 1 900 = 4 536;
7 800 x 1 x 85 // 2 000 = 331; 5 400 x 85 // 100 = 4 590; 900 x 85 // 100 = 765.
