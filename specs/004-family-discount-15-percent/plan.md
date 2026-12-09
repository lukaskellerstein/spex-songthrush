# Implementation Plan: Family Discount of 15 % Including Instrument Rent

**Branch**: `r7/speckit` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-family-discount-15-percent/spec.md`

## Summary

Today the 10 % is written into the billing code as the numbers 9 and 10, rent is never discounted,
and the invoice text says "10 %". The plan turns the percentage and "does it cover rent" into
**data kept per term** (a new small table in billing), reads it where charges are made, and extends
the discount to rent. Term 1 keeps 10 % on courses; term 2 gets 15 % on courses and rent. Sent
invoices are never touched: they are rebuilt from their own stored copy, which already says what was
charged. No new service. Reasons are in [research.md](./research.md).

### For the school, in plain words

- **Cost**: nothing new to run or pay for.
- **Before the term-2 invoices (18 January 2027)**: the director opens the new discount screen and
  checks term 2 shows 15 % on courses and rent. The system **refuses to make invoices for a term
  without a rule**, so a forgotten setting cannot silently charge 10 %.
- **After invoices of a term are sent**: that term's discount cannot be changed any more.
- **What families see**: the invoice line says "15 % sibling discount", also on the rent line.

## Technical Context

**Language/Version**: Python 3.13 (services); TypeScript 5.9 on Node 24 (web)

**Primary Dependencies**: as in 001; nothing new

**Storage**: the existing billing PostgreSQL database; one new table, one changed check, no new
service

**Testing**: pytest (unit for the pure rules, integration for invoicing and the screen's API),
Playwright for the office screen

**Target Platform**: Docker Compose on one computer

**Project Type**: web application with four backend services; only billing and the office web change

**Performance Goals**: none new; one extra row read per invoice run

**Constraints**: exact integer money, rounding down per line; Czech and English invoices; Europe/Prague
dates; a sent invoice never changes

**Scale/Scope**: about 40 families, 2 terms a year, 13 requirements, 4 user stories

No item needs clarification.

## Constitution Check

*GATE: checked before research and again after design.*

| Principle | Gate | Before | After design |
|:--|:--|:--|:--|
| I. No lost data, no rewritten history | Sent invoices unchanged; changes audited | Pass | Pass: invoices render from their stored copy (R4); rule changes are audited and locked once the term is invoiced (R3) |
| II. Exact, tested rules | Boundaries tested; exact integers; rates are data; ask, do not invent | Pass with 4 defaults | Pass: percentage and rent coverage are data per term (R1); every example in the spec becomes a test (see quickstart); defaults listed for the owners |
| III. Privacy | No new personal data | Pass | Pass: the table holds no personal data |
| IV. Non-technical operation | In the UI; simplest design | Pass | Pass: one small screen; no new service; the missing-rule refusal is visible with its reason |
| V. Families' language | cs and en invoice text | Pass | Pass: the percentage is part of the text (R4) |

No violations; Complexity Tracking is empty.

## Project Structure

### Documentation (this feature)

```text
specs/004-family-discount-15-percent/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/http-api.md
├── checklists/requirements.md
└── tasks.md              # made by /speckit-tasks
```

### Source Code (repository root)

```text
services/billing/
├── app/
│   ├── domain/charges.py        # percent instead of 9/10; rent ranking; rent amount (pure)
│   ├── domain/rentals.py        # rent due per rental and term, less what was invoiced
│   ├── domain/discounts.py      # new: the term's rule, refused when missing; is the term locked
│   ├── domain/invoicing.py      # load the term's rule, pass it on
│   ├── domain/documents.py      # text takes the percentage from the line
│   ├── events/money_back.py     # percentage of the enrolment's own term
│   ├── api/discounts.py         # new: list and set the rule (director writes, office reads)
│   ├── db/models.py             # FamilyDiscount; rent_adjustment line kind
│   └── cli/sample_data.py       # rules for 2026/27
├── migrations/versions/billing_discount.py
└── tests/{unit,integration}/    # test_charges, test_rentals, test_discounts, test_documents
web/src/features/director/prices/ # a "Sourozenecká sleva" panel on the prices screen
```

**Structure Decision**: all changes are in billing and the office web. School, identity and
messages are not touched. The existing e2e journeys that make invoices set a rule first. The summer course is not touched: it never called the charge rules.

## Complexity Tracking

Empty: nothing in the Constitution Check needs an exception.
