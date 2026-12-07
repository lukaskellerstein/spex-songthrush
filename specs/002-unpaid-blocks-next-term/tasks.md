---
description: "Tasks for: no next-term place while an invoice is long unpaid"
---

# Tasks: No Next-Term Place While an Invoice Is Long Unpaid

**Input**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/http-api.md](./contracts/http-api.md),
[quickstart.md](./quickstart.md)

**Tests**: included. The constitution (II) requires automated tests with their boundaries for every
school rule. Write each story's tests first and see them fail, except where a task says that they
should pass.

**Before running tests** (other checkouts on this computer use the default names and ports):

```sh
export COMPOSE_PROJECT_NAME=songthrush-002 E2E_PORT=48320 TEST_PG_PORT=56433 TEST_NATS_PORT=56223
docker compose -p songthrush-002-test -f compose.test.yaml up -d --wait   # for service tests
```

Service tests run from the service's folder, for example
`(cd services/school && uv run pytest -q tests/integration/test_holds.py)`.

**Words**: "held back" in the spec is `blocked` in the code (`family_block`). The refusal code is
`409 family_held_back`. No new table, migration, event or job is wanted.

## Phase 1: Setup

- [X] T001 Run `./songthrush test unit`, start the test stack and run `uv run pytest -q` in `services/school/` and `services/billing/`; note any failure that exists before this feature, so that it is not taken for a new one

## Phase 2: Foundational (blocks all stories)

- [X] T002 [P] Write `services/school/tests/unit/test_hold_rules.py` for `no_new_place(blocked: bool, term_first_day: date, today: date) -> bool`: true only if `blocked` and `term_first_day > today`; cases: not blocked; blocked with first day tomorrow (true), today (false, the term has started) and yesterday (false)
- [X] T003 Create `services/school/app/domain/holds.py` with `no_new_place` as in T002: a pure function, no database or clock
- [X] T004 Create `services/school/app/db/holds.py`: move `is_blocked(session, family_id)` there from `app/db/makeup.py` (a family with no `FamilyBlock` row is not blocked); add `refuse(session, family_id)` raising `conflict("family_held_back")` if blocked, and `refuse_new_place(session, family_id, term: Term)` raising the same if `no_new_place(is_blocked(...), term.first_day, clock.today())`; update the two callers, `services/school/app/db/makeup.py` and `services/school/app/api/makeup.py` (make-up booking keeps its code `family_blocked`)
- [X] T005 [P] Add `errors.family_held_back` to `web/src/i18n/cs.json` and `web/src/i18n/en.json`, read by parents and staff. en: "The family has an invoice unpaid 30 days after its due date. No place in a coming term can be given until it is paid." cs: "Rodina má fakturu nezaplacenou 30 dní po splatnosti. Dokud nebude zaplacena, nelze přidělit místo v dalším pololetí."

**Checkpoint**: unit tests and the existing make-up tests pass.

## Phase 3: User Story 1 - A held-back family gets no place for the next term (P1) 🎯 MVP

**Goal**: neither parent nor office can confirm a student of a held-back family, and the parent reads
why and what to pay.

**Independent Test**: two families with a child studying now, one 30 days overdue; open
confirmation; try to confirm both, as parent and as office.

### Tests

- [X] T006 [P] [US1] Write `services/school/tests/integration/test_holds.py`, building on `Case` in `test_continuation.py`. Hold a family with `testing.deliver(db, shared, blocks.family_block_changed, "family_block_changed", {"family_id": ..., "blocked": True})`. Assert: opening confirmation still reserves the held-back child's place (`awaiting_confirmation`); parent and office confirm get `409 family_held_back` and the state is unchanged; a second child of the same family is refused too; the other family confirms; another parent still gets `404`; a child confirmed before the hold stays `active`; after the confirm-by date `continuation.lapse` makes the held-back place `lapsed`
- [X] T007 [P] [US1] Extend `services/billing/tests/integration/test_overdue.py`: at due + 29 days `GET /unpaid` is empty and no `family_block_changed` is published; at due + 30 it lists the invoice; a part payment (assigned by hand through `POST /statement-rows/{id}/resolve`, as in `test_payments.py`) keeps it listed with the lower `owed` and publishes no unblock; a parent of that family gets it, a parent of another family gets `[]`, a teacher gets `403`

### Implementation

- [X] T008 [US1] In `confirm` in `services/school/app/db/continuation.py` call `holds.refuse(session, student.family_id)` after the `cannot_change` and `confirmation_closed` checks and before changing the state; it applies to parent and office alike, whatever the term's dates
- [X] T009 [US1] In `services/billing/app/api/invoices.py` let `GET /unpaid` use `reader` (office, parent) and filter by `identity.family_id` for a parent, as `GET /invoices` does; the condition (`state == "issued"`, `due_on <= today - BLOCK_AFTER`) and the answer's shape stay
- [X] T010 [US1] In `e2e/tests/us9-access.spec.ts` change `["GET", "billing/unpaid", ["office"]]` to `["office", "parent"]`, and where the test checks one parent against another family's data, assert that `billing/unpaid` returns no row with the other family's `family_id`
- [X] T011 [US1] Create `web/src/components/HeldBack.tsx`, a notice for parents: reads `useGet<Invoice[]>("billing", "/unpaid")` (type in `web/src/features/office/billing/types.ts`); renders nothing when empty; otherwise a `role="alert"` block with `errors.family_held_back` and, per invoice, number (link to `/api/billing/invoices/{id}/document?lang=cs|en`, which shows the bank account), `owed` in Kč, `due_on` and `variable_symbol`; shows `ErrorText` if the request fails. Reuse the labels under `billing` in `web/src/i18n/{cs,en}.json`; add any missing one to both files
- [X] T012 [US1] Show `<HeldBack />` above the table in `web/src/features/parent/confirmation/Confirmation.tsx`; keep the confirm button enabled (the server refuses, and `ErrorText` shows why)
- [X] T013 [US1] Add a second journey to `e2e/tests/us8-continuation.spec.ts` for a family that is held back. Reuse the next term (`number: 2` in `school/terms`) if the first journey made it, else create it, because terms may not overlap. Make two families with a child in the running term, open confirmation with `isoDay(80)`, issue the term invoices (school details, a price for every course, wait for the preview: as in `us6-billing.spec.ts`), pay one family by statement file, then `setClock` to `isoDay(45)` and poll `billing/unpaid` as office until the other is listed. As that parent at phone width (`page.setViewportSize({ width: 390, height: 844 })`), see the notice with the invoice number, click confirm and see the `family_held_back` text; the child stays `awaiting_confirmation`. The existing `test.afterEach` resets the clock

**Checkpoint**: T006 and T007 pass; the rule holds and the parent knows what to pay.

## Phase 4: User Story 2 - The office sees who is held back (P1)

**Goal**: the next-term list marks each student of a held-back family with the overdue invoices.

**Independent Test**: open the list with one held-back and one paid-up family and compare.

- [X] T014 [US2] Extend the journey of T013 in `e2e/tests/us8-continuation.spec.ts`: as office, in the next-term list, the held-back student's row shows the invoice number, amount owed and due date, and the paid-up student's row shows none
- [X] T015 [US2] In `web/src/features/office/continuation/Continuation.tsx` add `family_id` to the `Enrolment` type, read `useGet<Invoice[]>("billing", "/unpaid")`, and add a column that, for every row (any state, also `lapsed`) whose `family_id` has invoices, shows one line per invoice: number, `owed` in Kč, due date. Show the query's error with `ErrorText`: a failed request must not look like nobody being held back
- [X] T016 [US2] Add the column heading to `web/src/i18n/cs.json` and `web/src/i18n/en.json` as `continuation.unpaid` (cs "Nezaplaceno", en "Unpaid")

**Checkpoint**: the office sees who is held back without opening another screen.

## Phase 5: User Story 3 - Paying puts everything back (P1)

**Goal**: any way of settling the invoice lifts the hold with no further step. The code for this
exists (`accounts.settle_state` and `refresh_block`); these tasks prove it.

**Independent Test**: hold a family back, settle in each way, confirm straight afterwards.

- [X] T017 [P] [US3] In `services/billing/tests/integration/test_overdue.py` add, each from a blocked family: card payment (helper flow in `test_payments.py`), assignment by hand, and a credit note for the whole amount (`POST /invoices/{id}/credit-notes`) each publish `family_block_changed` with `blocked: False` and empty `GET /unpaid`; with two overdue invoices, paying one publishes nothing and the other stays listed. These should pass at once (the statement-file case already does); if one fails, fix `services/billing/app/domain/accounts.py`
- [X] T018 [P] [US3] In `services/school/tests/integration/test_holds.py` add: after a delivered `blocked: False` the same parent confirms successfully; if the confirm-by date passed while held and the place `lapsed`, unblocking does not bring it back
- [X] T019 [US3] Extend the journey of T014 in `e2e/tests/us8-continuation.spec.ts`: the parent pays by card from the invoices screen, and within 60 seconds (poll) can confirm; as office the mark is gone

**Checkpoint**: the three P1 stories work together; this is what the owners asked for.

## Phase 6: User Story 4 - No new place for the next term either (P2)

**Goal**: a held-back family is not offered, cannot accept, and is not directly enrolled into a term
that has not started.

**Independent Test**: for a held-back family try offer, accept and direct enrolment in a coming term,
then unblock and try again.

### Tests

- [X] T020 [US4] In `services/school/tests/integration/test_holds.py` add, creating confirmed applications as `test_joining.py` does (the family is found by the parent's email): offer into a term not started gets `409 family_held_back`, with the application's state, position on the waiting list and trial lesson unchanged, no enrolment and no `place_offered` event; accept of an offer made before the hold is refused and the offer stays `offered`; `POST /enrolments` into a term not started is refused, for an individual lesson and for a group; after unblocking all three succeed; offer and direct enrolment into a running term (`School(client, first=monday(0))`) succeed while held back; a trial lesson can still be booked

### Implementation

- [X] T021 [US4] In `services/school/app/api/applications.py`: in `offer`, once `term` is known and before any enrolment is made, call `holds.refuse_new_place(session, student.family_id, term)`; in `accept`, call it with the enrolment's term before `move_to` (the request transaction rolls back everything on refusal)
- [X] T022 [US4] In `enrol` in `services/school/app/api/timetable.py` call `holds.refuse_new_place` with the student's family and the term (`group.term_id` for a group, else `body.term_id`) before enrolling. Do not add the check to `app/db/timetable.py`: opening confirmation must keep reserving places (FR-007)
- [X] T023 [US4] Show `<HeldBack />` in `web/src/features/parent/applications/MyApplications.tsx` only while an application is `offered`; check that `web/src/features/office/applications/Applications.tsx` and `web/src/features/office/timetable/Timetable.tsx` show the error after a refused offer or enrolment, and add `ErrorText` where they do not

**Checkpoint**: no route gives a held-back family a place in a coming term.

## Phase 7: Polish

- [X] T024 [P] Update `specs/001-songthrush-system/contracts/http-api.md` (`GET /unpaid` also for a parent, own family) and add to `specs/001-songthrush-system/data-model.md` that a blocked family also gets no place in a coming term, with a link to this feature
- [X] T025 Run `./songthrush test` (unit, service, web and browser journeys) and fix what fails
- [X] T026 Go through the walk-through in `specs/002-unpaid-blocks-next-term/quickstart.md` on a system with the test clock, record the result of each row in that file, and then remove the stacks this feature started

## Dependencies & Execution Order

```text
T001 → Phase 2 → US1 ─┬→ US2 → US3
                      └→ US4          → Polish
```

- **US1** needs Phase 2 only.
- **US2** needs US1's journey (T013) for its test; its screen change needs nothing from US1 but the
  existing `/unpaid`.
- **US3** needs US1; T019 also needs US2's mark.
- **US4** needs Phase 2, and `HeldBack.tsx` (T011) for T023. T020 shares `test_holds.py` with T006
  and T018.

### Parallel opportunities

| Where | Together |
|:--|:--|
| Phase 2 | T002, T005 |
| US1 | T006 (school) and T007 (billing) |
| US3 | T017 (billing) and T018 (school) |
| After US1 | the school work of US4 (T020 to T022) beside the web work of US2 (T015, T016) |

Journey tasks (T013, T014, T019) share one file and run in order.

## Implementation Strategy

1. **MVP**: Phases 1 to 3. The rule holds and the parent is told what to pay.
2. **First release to the office**: add US2 and US3. The owners asked for the mark and for "back to
   normal at once", so do not hand over US1 alone.
3. Then US4, then Polish. Until US4 is done a held-back family can still get a new place.

## Notes

- Commit only as the user directs; never push.
- Before real use, the owners confirm the three Decisions and the departures from `IDEA.md` in
  [spec.md](./spec.md). This is not a coding task.
- To count for the term starting 1 February 2027, the work must be in use before that term's
  confirm-by date, which is before 18 January 2027.
