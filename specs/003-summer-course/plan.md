# Implementation Plan: Summer Course in July

**Branch**: `r7/speckit` | **Date**: 2026-12-07 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/003-summer-course/spec.md`

## Summary

The office publishes a five-morning course; anyone books a child and pays by card; a week before,
the course goes ahead or is cancelled and refunded. It is added to the four existing services:
school holds places and decides, billing moves money, messages writes the emails, identity signs
new parents in with one link. Reasons are in [research.md](./research.md).

### For the school, in plain words

- **Cost**: nothing new to run or pay for in this delivery.
- **Before real families can book** (spring 2027): hosting, an email service, and a card provider
  that can **refund to the same card** and never pay one refund twice. Ask for this when choosing.
- **What the office does**: creates the course, and looks at the "needs action" list. Cancelling and
  refunding happen by themselves.

## Technical Context

**Language/Version**: Python 3.13 (services); TypeScript 5.9 on Node 24 (web)

**Primary Dependencies**: as in 001; nothing new

**Storage**: the existing PostgreSQL databases (school, billing, identity), NATS, journal folder

**Testing**: pytest (unit and integration), Playwright, restore script

**Target Platform**: Docker Compose on one computer

**Project Type**: web application with four backend services

**Performance Goals**: decision within 15 minutes of its time (SC-003; the job runs every minute);
booking in under 3 minutes (SC-001)

**Constraints**: Europe/Prague time; exact money; Czech and English for parents; works on a phone;
no network at run time

**Scale/Scope**: one or a few courses a year, 12 places each; 19 requirements, 4 user stories

No item needs clarification.

## Constitution Check

*GATE: checked before research and again after design.*

| Principle | Gate | Before | After design |
|:--|:--|:--|:--|
| I. No lost data | Money records kept, audited, survive restore | Pass with risk | Pass with the risk accepted in 001 (up to a day of other work). Payments and refunds are journalled (S7) |
| II. Exact, tested rules | Boundaries tested; Prague time; price is data; ask, do not invent | Pass | Pass: three rules asked and answered; chosen defaults and open points listed for the school |
| III. Privacy | Access in services; export; erasure; only needed data; no card numbers | Pass | Pass: S8; public pages show no names |
| IV. Non-technical operation | All in the UI; failures visible; confirmations; simplest design | Pass | Pass: no new service; one addition justified below |
| V. Families' language | cs and en; easy sign-in; phone; message choices | Pass | Pass: one-link sign-in (S5), two new choices (S9) |

## Project Structure

### Documentation (this feature)

```text
specs/003-summer-course/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/{http-api,events}.md
└── tasks.md             # made by /speckit-tasks
```

### Source Code (repository root)

New files, and existing ones that change.

```text
services/school/
├── app/domain/summer.py            # new: the rules, pure
├── app/db/summer.py                # new: holds, bookings, decision, cancel
├── app/api/summer.py               # new
├── app/events/summer.py            # new: payments in, confirm_signup, summer_hold
├── app/jobs/summer.py              # new: decision, sign-up clean-up, leaving date
├── app/db/{models,timetable,concerts}.py, app/events/freeze.py, app/jobs/erasure.py,
│   app/api/{public,privacy}.py, app/cli/sample_data.py, app/main.py   # changed
└── migrations/versions/school_summer.py
services/billing/
├── app/api/summer.py, app/domain/summer.py, app/events/summer.py, app/jobs/summer.py   # new
├── app/adapters/card.py, app/api/cards.py, app/domain/journal.py, app/events/privacy.py,
│   app/db/models.py, app/main.py                                     # changed
└── migrations/versions/billing_summer.py
services/identity/   app/{api/auth,db/links,db/models,main}.py, events, migration   # changed
services/messages/   app/events/summer.py (new); templates, preferences, main       # changed
gateway/nginx.conf                  # rate limit for the public sign-up
web/src/features/{apply/Summer, parent/summer, office/summer, teacher/summer}; app routes; i18n
e2e/tests/summer.spec.ts; e2e/restore/test_restore.sh
README.md
```

**Structure Decision**: the layout of 001; summer code in its own files so that existing rules
change as little as possible.

## Build order

1. Office creates and publishes the course; hall and teacher are booked (US1).
2. Signed-in parent holds, pays, is booked, gets the email (US2).
3. Public sign-up with one link (US2, new families).
4. Decision, cancel, refunds, give up, failed refunds (US3 and US2 scenarios 10, 11).
5. Roster, money view, teacher view (US4).
6. Pay, erasure, export, restore, sample data, journeys.

Steps 1 and 2 can be tried by the office on their own. Do not publish a real course before step 4.

## Points for the school to confirm

None blocks building; each can be changed later.

1. The defaults in the spec ("Defaults chosen here"), and the two questions for the accountant.
2. The price is entered by the office or the director; `IDEA.md` says the director sets prices.
3. Teachers' weekly available hours are not checked for July (S6).
4. All five mornings are paid to the course's teacher. A substitute for a single morning cannot be
   recorded; the owners would need to ask for it.
5. Public holidays in July are warned about only if the office has entered them as closed days.
6. While their course is coming, families who only booked the summer course also get emails sent to
   the whole school (unless they turn announcements off).

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| Principle IV: three more direct questions (request-reply) between services, besides events | A place, a decision about money and a sign-in each need an answer at once | Events alone can oversell the last place, cancel a course that had 6, or send parents two links |
