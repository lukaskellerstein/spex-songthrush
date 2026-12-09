# Data Model: Family Discount

Adds to [001](../001-songthrush-system/data-model.md) and [003](../003-summer-course/data-model.md).
Whole CZK. Billing database only.

## billing

| Entity | Fields | Rules |
|:--|:--|:--|
| family_discount (new) | id, school_year_id, term_number (1 or 2), percent (0 to 100), covers_rent | one row per school year and term (unique); set by the director; refused once an invoice exists for the term |
| invoice_line (changed) | kind adds `rent_adjustment` | the check on `kind` is widened; nothing else changes |
| enrolment_copy.discounted | unchanged | still "was discounted at the first invoice"; the percentage comes from the term's row |

Snapshot lines of new invoices gain `percent` (on discounted course, adjustment, rent and
rent-adjustment lines). Old snapshots have none and mean 10.

### Values at the start

| School year | Term | percent | covers_rent |
|:--|:--|:--|:--|
| 2026/27 | 1 | 10 | no |
| 2026/27 | 2 | 15 | yes |

Added by the migration for the terms that billing already knows, and by `sample-data`. A term that
arrives later has no row until the director sets it.

### Rules (pure functions, `domain/charges.py`)

- `share(price, lessons, n, percent) = price * lessons * (100 - percent) // (n * 100)`.
- `ranking total` = sum of `share(..., percent=0)` over the child's charged courses.
- `first` = highest ranking total; tie: eldest, then id. Children with only a rental rank with
  total 0 (R6).
- `further` = every other child with a charge in the term.
- Course due = `share(...)` with the term's percent for a further child, 0 for the first child.
- Rent due = `RENT` for the first child or when `covers_rent` is false; otherwise
  `RENT * (100 - percent) // 100`.
- Line = due minus invoiced (courses: per enrolment; rent: per rental and term, rent and
  `rent_adjustment` lines together).
- Deposit: never discounted.

### Rule lookup

`rule_for(term)` = row for (term.school_year_id, term.number); none → `discount_rule_missing` when
invoicing; money back for an enrolment not yet invoiced uses the same lookup and refuses the same way.
