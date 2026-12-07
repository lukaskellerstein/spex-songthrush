# Implementation Plan: No Next-Term Place While an Invoice Is Long Unpaid

**Branch**: `r7/speckit` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/002-unpaid-blocks-next-term/spec.md`

## Summary

A family with an invoice unpaid 30 days after its due date gets no place in a coming term. The
system already works out this moment to stop make-up booking, so the feature reuses it: school
refuses four actions for a blocked family, the office's next-term list and the parent's screens show
the overdue invoices that billing already lists, and payment lifts the block as it does today.
No new service, table, event or job. Reasons are in [research.md](./research.md).

### For the school, in plain words

- **Cost**: nothing new to pay for or to run.
- **"At once"** means within seconds of the system recording the payment. A bank transfer is
  recorded when the office loads the statement.
- **The 30th day** takes effect within a minute after midnight.

## Technical Context

**Language/Version**: Python 3.13 (services); TypeScript 5.9 (web)

**Primary Dependencies**: as in [001](../001-songthrush-system/plan.md): FastAPI, SQLAlchemy, NATS;
React, TanStack Query, i18next. Nothing added

**Storage**: PostgreSQL, existing tables only

**Testing**: pytest (school, billing), Vitest, Playwright

**Target Platform**: Linux containers under Docker; current desktop and phone browsers

**Project Type**: web application with four backend services

**Performance Goals**: payment takes effect within 1 minute (SC-003); screens within 2 seconds

**Constraints**: Europe/Prague dates; Czech and English for parents, Czech for staff; no service
reads another's database

**Scale/Scope**: about 280 students; 4 user stories, 10 requirements

**Timing**: confirmation for the term starting 1 February 2027 must close before 18 January 2027.
To apply to that term, the rule has to be in use before then.

## Constitution Check

*GATE: checked before research and again after design.*

| Principle | Gate | Before | After design |
|:--|:--|:--|:--|
| I. No lost data | No history rewritten | Pass | Pass: nothing is edited or deleted; the existing release of unconfirmed places is unchanged |
| II. Exact, tested rules | Boundary tests; Prague time; ask, do not invent | Open | **Pass on condition**: three rules were chosen by Claude, not the school (spec, Decisions). The school confirms them before real use. Boundaries tested: day 29 and 30, term's first day |
| III. Privacy | Enforced where served | Pass | Pass: parent gets own invoices only, teacher none; access journey extended |
| IV. Non-technical operation | In the UI; failures visible; simplest design | Pass | Pass: nothing to operate; a failing unpaid list is shown as an error |
| V. Families' language | cs and en; phone | Pass | Pass |

The spec's departures from `IDEA.md` still need the school's agreement (Governance).

## Project Structure

### Documentation (this feature)

```text
specs/002-unpaid-blocks-next-term/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/http-api.md
└── tasks.md             # made by /speckit-tasks
```

### Source Code (repository root)

```text
services/school/
├── app/domain/holds.py          # new: may a held-back family get a place in this term?
├── app/db/holds.py              # new: reads family_block, refuses with family_held_back
├── app/db/makeup.py             # is_blocked moves to holds
├── app/db/continuation.py       # guard in confirm
├── app/api/applications.py      # guard in offer and accept
├── app/api/timetable.py         # guard in direct enrol
└── tests/{unit,integration}/    # test_hold_rules.py, test_holds.py

services/billing/
├── app/api/invoices.py          # /unpaid also for a parent, own family
└── tests/integration/test_overdue.py   # day 29 / 30, parent scope

web/src/
├── components/                  # one overdue notice for the two parent screens
├── features/office/continuation/Continuation.tsx
├── features/parent/confirmation/Confirmation.tsx
├── features/parent/applications/MyApplications.tsx
└── i18n/{cs,en}.json

e2e/tests/us8-continuation.spec.ts, us9-access.spec.ts
specs/001-songthrush-system/contracts/http-api.md   # who may read /unpaid
```

**Structure Decision**: the existing layout. The rule stays a pure function in `domain/`, as in 001.

## Build order

1. The refusal in school, with tests (US1): the rule holds even before any screen changes.
2. Payment lifting it (US3) and the office's mark (US2).
3. The parent's notice, then new places (US4).
4. Browser journeys and the walk-through.

US1 must not be released without the parent's notice: a refused parent needs to know what to pay.

## Complexity Tracking

No violation added.
