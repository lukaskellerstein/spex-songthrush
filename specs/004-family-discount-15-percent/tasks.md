# Tasks: Family Discount of 15 % Including Instrument Rent

**Input**: Design documents from `specs/004-family-discount-15-percent/`: [spec.md](./spec.md),
[plan.md](./plan.md), [research.md](./research.md) (R1–R9), [data-model.md](./data-model.md),
[contracts/http-api.md](./contracts/http-api.md), [quickstart.md](./quickstart.md)

**Tests**: required (constitution, Principle II). In each story write the tests first and see them
fail.

## Conventions (apply to every task)

- Follow the code that is already there: routers with `common.api.Tx` and `common.auth.require`,
  refusals with `common.web.conflict(code)`, audit with `shared.record(...)`, time only from
  `common.clock`.
- Money is whole CZK integers; each invoice line is rounded down once, after all calculation.
- Only billing and the office web change. Do not touch school, identity, messages or the summer
  course code.
- Never log names, emails or amounts with names. Audit entries hold ids and amounts only.
- Integration tests need `docker compose -p songthrush-test -f compose.test.yaml up -d --wait`.
- Every new screen text goes into both `web/src/i18n/cs.json` and `web/src/i18n/en.json`; every new
  refusal code gets a text in both.
- A sent invoice is never changed; do not add any code that edits an invoice or its snapshot.

## Phase 1: Setup

- [X] T001 Run `./songthrush test` and note the result in this file under "Baseline" before changing code, so that later failures can be told apart from old ones

## Phase 2: Foundational (blocks all stories)

- [X] T002 Add to `services/billing/app/db/models.py` the class `FamilyDiscount` (`__tablename__ = "family_discount"`; `id` uuid primary key default `new_id`; `school_year_id` uuid; `term_number` int with check `term_number IN (1, 2)`; `percent` int with check `percent >= 0 AND percent <= 100`; `covers_rent` bool default false; `UniqueConstraint("school_year_id", "term_number")`) and widen the `InvoiceLine` check on `kind` to `'course', 'adjustment', 'rent', 'rent_adjustment', 'deposit', 'credit_used'`
- [X] T003 Create `services/billing/migrations/versions/billing_discount.py` with `ops/make-migration.sh billing billing_discount` (down_revision `billing_summer`): create the table, replace the `kind` check constraint, and insert rows from existing `term_copy` rows for school year label `2026/27`: term 1 = 10, covers_rent false; term 2 = 15, covers_rent true (insert only where the term copy exists; do nothing otherwise); downgrade drops the table and restores the old check (depends on T002)
- [X] T004 [P] Add a `rule` helper to `services/billing/tests/conftest.py` that inserts a `FamilyDiscount` row for a term (default 10, covers_rent false), and call it wherever existing tests make term invoices so they keep passing once T011 refuses a term without a rule (depends on T002)
- [X] T005 Add the pure type `Rule(percent: int, covers_rent: bool)` and `rule_for(session, term) -> Rule` to `services/billing/app/domain/charges.py` (the type) and `services/billing/app/domain/invoicing.py` (the lookup by `term.school_year_id` and `term.number`); `rule_for` raises `conflict("discount_rule_missing", term=...)` when there is no row (depends on T002)

**Checkpoint**: billing migrates (`./songthrush test` still passes with the helper). Commit.

## Phase 3: User Story 1 - Further children pay 15 % on courses and rent (Priority: P1) 🎯 MVP

**Goal**: the term-2 invoice gives every further child 15 % off courses and rent; the first child
and the deposit are never discounted.

**Independent Test**: spec US1 scenarios 1–7: make the term-2 invoice for the two-child family with
a rental and check every line (7 800; 4 590; rent 765; total 13 155).

### Tests for User Story 1 (write first, see them fail)

- [X] T006 [P] [US1] Replace and extend `services/billing/tests/unit/test_charges.py` for `lines(charges, rule)`: 7 800 + 5 400 at 10 % gives 7 800 and 4 860 (term 1 unchanged); at 15 % gives 7 800 and 4 590; three children 7 800, 5 400, 3 000 give 7 800, 4 590, 2 550; 7 800 with n=19, k=13 at 15 % for a further child gives 4 536; a child with two courses has both discounted; a family of one is not discounted; ties go to the eldest; ranking uses undiscounted course totals
- [X] T007 [P] [US1] Create `services/billing/tests/unit/test_rent.py` for `rent_due(rule, further)`: 900 for the first child; 765 for a further child when `covers_rent`; 900 when the rule does not cover rent; the deposit constant stays 2 000 and no function discounts it
- [X] T008 [P] [US1] Create `services/billing/tests/integration/test_discount_invoicing.py`: the family of spec US1 scenario 1 invoiced in a term with rule 15 / covers rent has lines 7 800, 4 590 and `rent` 765 (13 155 together) and a `deposit` of 2 000, each discounted line holding `percent` 15 in the invoice snapshot; the deposit line is 2 000; a renting first child pays rent 900; a child with only a rental in a family where a sibling has a course gets rent 765; a renting child who is the only child with a charge pays 900

### Implementation for User Story 1

- [X] T009 [US1] In `services/billing/app/domain/charges.py` replace `(9 if discounted else 10) // (n * 10)` by `share(price, lessons, n, percent) = price * lessons * (100 - percent) // (n * 100)` with the percent applied only to further children; `discounted(charges)` takes the ranking totals with percent 0 and returns the further children; `lines(charges, rule)` and `money_back(price, *, n, lessons, percent)` take the rule or percent; `Line` gains `percent: int`; add `rent_due(rule, further)` = `RENT` or `RENT * (100 - percent) // 100` when `rule.covers_rent and further` (depends on T005, T006, T007)
- [X] T010 [US1] In `services/billing/app/domain/rentals.py` change `lines(session, term, family_id)` to take the rule and the set of further children; a `rent` line carries `amount = rent_due(...)`, `percent` and `student_id`; the `deposit` line is unchanged; update the module docstring ("Never discounted" becomes "The deposit is never discounted") (depends on T009)
- [X] T011 [US1] In `services/billing/app/domain/invoicing.py` `draft(...)`: load `rule_for(session, term)`, pass it to `charges.lines`, build the further-children set from courses plus rentals of the term (a child with only a rental ranks with total 0 when another child has a course; the only child with a charge is the first child), pass both to `rentals.lines`, and store `percent` on every discounted course and rent line dict; `run(...)` already calls `draft` for every family before sending, so `discount_rule_missing` refuses the whole run (depends on T009, T010)
- [X] T012 [US1] In `services/billing/app/domain/documents.py` replace the fixed "sourozenecká sleva 10 %" / "10 % sibling discount" by `{percent}` taken from `line.get("percent", 10)`, and show the same text after the rent label when a rent line has a `percent` above 0 (depends on T011)
- [ ] T013 [US1] Run T006–T008 until they pass; run `./songthrush test` for billing and fix regressions caused by the changed signatures in `services/billing/app/events/money_back.py` by passing `percent=rule_for(session, term).percent if copy.discounted else 0` (look the term up through `copy.term_id`) (depends on T011, T012)

**Checkpoint**: US1 works alone: term-2 invoice example gives 13 155 CZK. Commit.

## Phase 4: User Story 2 - What is sent, and earlier terms, stay as they are (Priority: P1)

**Goal**: no sent invoice changes; charges for term 1 keep 10 % on courses and no rent discount,
whenever they are made; term-2 invoices made in January already use 15 %.

**Independent Test**: spec US2 scenarios 1–5.

### Tests for User Story 2 (write first, see them fail)

- [X] T014 [P] [US2] Create `services/billing/tests/unit/test_documents.py`: an invoice whose snapshot lines have no `percent` (as every invoice sent today) renders "10 % sibling discount" and "sourozenecká sleva 10 %" and has the same HTML as before the change (store the expected text from the current output as a fixture); a line with `percent` 15 renders 15 in both languages
- [X] T015 [P] [US2] Extend `services/billing/tests/integration/test_discount_invoicing.py`: with the clock on 2027-02-10, a late charge for a term-1 enrolment uses 10 % and charges no rent discount; with the clock on 2027-01-18, the term-2 invoice already uses 15 % and rent 765; a sent term-2 invoice keeps its lines, total and snapshot after a later recalculation, and the difference appears only on a new invoice
- [X] T016 [P] [US2] Extend `services/billing/tests/integration/test_discount_invoicing.py`: money back for a term-1 lesson placed on the term-2 invoice is computed at 10 % (7 800, 20 lessons, discounted: 351), while a term-2 lesson at 15 % is 331
- [X] T017 [P] [US2] Create `services/billing/tests/integration/test_summer_unaffected.py`: two children of one family booking the summer course pay the same price each, and the term discount of the family is unchanged afterwards

### Implementation for User Story 2

- [X] T018 [US2] In `services/billing/app/events/money_back.py` look the rule up from the enrolment's own term (not today's date) for both invoiced and not-yet-invoiced enrolments; raise `LookupError` when it is missing (depends on T013)
- [X] T019 [US2] Check that `services/billing/app/domain/invoicing.py` never reads the clock to pick a rule: the rule comes from `term.school_year_id` and `term.number` of the charged enrolment's term in every code path (`draft`, `issue`, additional invoices for joiners, credit notes); fix any path that takes the term from the invoice date (depends on T011)
- [ ] T020 [US2] Run T014–T017 until they pass (depends on T018, T019)

**Checkpoint**: US1 and US2 pass; the old-invoice text test is green. Commit.

## Phase 5: User Story 3 - Changes during the term follow the new rule (Priority: P2)

**Goal**: when who is the first child changes, or a rental starts, the family is recalculated for
the term's rule; rent differences become `rent_adjustment` lines.

**Independent Test**: spec US3 scenarios 1–4.

### Tests for User Story 3 (write first, see them fail)

- [X] T021 [P] [US3] Extend `services/billing/tests/integration/test_discount_invoicing.py`: in term 2 a child invoiced 5 400 and then a sibling joining with 7 800 from the start gives an additional invoice with the first child's adjustment -810 and the sibling 7 800, 6 990 in all; a child with a sent rent line of 900 who becomes a further child gets a `rent_adjustment` of -135 and the instrument's rent lines for the term sum to 765; a further child who starts renting after the invoice was sent is charged 765; a further child who leaves before the first lesson is dropped from the ranking and the others are recalculated; running the recalculation twice adds nothing
- [X] T022 [P] [US3] Extend `services/billing/tests/unit/test_rent.py` with `rent_difference(due, invoiced)` cases: 0 when equal, negative when the child became a further child, positive when a further child became the first

### Implementation for User Story 3

- [X] T023 [US3] In `services/billing/app/domain/rentals.py` replace `_charged(...)` for rent by `rent_invoiced(session, rental_id, term_id)` = sum of `rent` and `rent_adjustment` lines of the rental on invoices of that term; `lines(...)` emits `rent` while nothing is invoiced and `rent_adjustment` (with `percent`) for `due - invoiced` when it is not zero; the `deposit` rule (`once per rental`) stays as it is (depends on T010)
- [X] T024 [US3] In `services/billing/app/domain/invoicing.py` make `issue(...)` store `rental_id` for `rent_adjustment` lines (it already does for `rental_id` of any line) and make the `announced` payload list them; confirm `invoiced_amount` for enrolments still sums only `course` and `adjustment` (depends on T023)
- [ ] T025 [US3] Run T021–T022 until they pass (depends on T023, T024)

**Checkpoint**: US1–US3 pass. Commit.

## Phase 6: User Story 4 - The office sees and sets the rule (Priority: P3)

**Goal**: the office sees each term's percentage and coverage; the director changes it until the
term is invoiced.

**Independent Test**: spec US4 scenarios 1–3 through the API and the screen.

### Tests for User Story 4 (write first, see them fail)

- [X] T026 [P] [US4] Create `services/billing/tests/integration/test_discounts.py`: `GET /family-discounts` returns every row with `locked`; the office may read but `PUT` is `403` for office, teacher and parent; the director sets a term not yet invoiced and an audit record with who, when and before/after is written; a term with an invoice answers `409 discount_term_invoiced` and changes nothing; an unknown term of the school year answers `409 unknown_term`; `percent` 101 and -1 and `term_number` 3 are refused with `422`; invoicing a term with no row answers `409 discount_rule_missing`
- [X] T027 [P] [US4] Create `e2e/tests/discount.spec.ts`: the director opens the discount panel, sees term 1 = 10 % courses and term 2 = 15 % courses and rent, changes term 2 to 20 % and back, and the locked term shows its reason; the office user sees the table without a form

### Implementation for User Story 4

- [X] T028 [US4] Create `services/billing/app/api/discounts.py` per [contracts/http-api.md](./contracts/http-api.md): `GET /family-discounts` (office and director read; each row with `locked` = an `Invoice` exists whose term has that school year and number) and `PUT /family-discounts` (director; `{school_year_id, term_number, percent 0..100, covers_rent}`; `unknown_term` when no `TermCopy` has that year and number; `discount_term_invoiced` when locked; audit through `shared.record(session, identity.account_id, "family_discount", row.id, before, after)`), and register the router in `services/billing/app/main.py`
- [X] T029 [US4] Add the "Sleva pro sourozence" panel to `web/src/features/office/billing/Billing.tsx` and its types to `web/src/features/office/billing/types.ts`: a table of terms with percent, covers rent and a lock mark; a form for the director only, disabled for a locked row with the refusal text; add all texts (including the codes `discount_term_invoiced`, `unknown_term`, `discount_rule_missing`) to `web/src/i18n/cs.json` and `web/src/i18n/en.json`
- [X] T030 [US4] Add the 2026/27 rules (term 1 = 10, no rent; term 2 = 15, rent) to `services/billing/app/cli/sample_data.py` after the prices, skipped when rows exist, and print one line saying so
- [ ] T031 [US4] Run T026–T027 until they pass (depends on T028, T029, T030)

**Checkpoint**: all four stories pass. Commit.

## Phase 7: Polish and cross-cutting

- [ ] T032 Walk through every row of [quickstart.md](./quickstart.md) against a running system with the test clock and write the results to `specs/004-family-discount-15-percent/checklists/quickstart-results.md`; fix any step that does not match
- [X] T033 [P] Update the old-rule texts the spec lists, with the owners' agreement noted in the commit message: `specs/001-songthrush-system/spec.md` (FR-027, FR-029, Story 6 scenarios 1, 7, 8: add "term 1" or a pointer to 004), `specs/003-summer-course/spec.md` (FR-007 and its decisions table: "the family discount"), and mark `IDEA.md` Money and `owner-decisions.md` "Second-child discount" with a line pointing to 004 (do not change the old numbers)
- [ ] T034 [P] Run `./songthrush test` (unit, integration, e2e) and the lint and type checks the project uses; record the results under "Results" in this file
- [ ] T035 Restore a backup in the test setup and check that `family_discount` rows come back (`e2e/restore`, Principle I)

## Dependencies and order

- Phase 2 blocks everything. T002 → T003, T004, T005.
- US1 first (MVP). US2 needs US1's code (T013) and mostly adds tests and checks. US3 needs T010 and T011. US4 only needs Phase 2 and can start in parallel with US1 after T005 (its refusal test for a missing rule needs T011).
- Within a story: tests first (all `[P]`), then the code in the order of the task numbers.

## Parallel examples

- After T005: T006, T007, T008 together; in parallel, T026, T027 and T028 (different files).
- After US1: T014, T015, T016, T017 together; T021 and T022 together.
- Polish: T033 and T034 together.

## Implementation strategy

1. Phases 1–2, then US1 alone: the term-2 invoice is right. This is the MVP and can be tried by
   the office with sample data.
2. US2 to prove old invoices and term-1 charges are unchanged, before real term-2 invoices (18 January 2027).
3. US3 for mid-term changes; US4 so the owners can check and change the setting without a developer.
4. Polish: quickstart walk-through, document updates, restore test.

## Baseline

Before any change (2026-12-09, no Docker on this machine): `ruff check` clean; `mypy` clean for
billing (39 files); billing unit tests 35 passed; web typecheck clean and 2 web tests passed.
Integration and e2e tests could not be run.

## Results

Run on 2026-12-09 after the change:

| Check | Result |
|:--|:--|
| `ruff check .` and `ruff format --check .` | pass |
| `mypy` for identity, school, billing (41 files), messages, `libs/common` | pass |
| unit tests: billing 60 passed (was 35), school 88, messages 12, root 12 | pass |
| web: typecheck, 2 tests | pass |
| `e2e` tests listed by Playwright (18, with the new `discount.spec.ts`) | parse; **not run** |
| billing integration tests (new `test_discount_invoicing.py`, `test_discounts.py`, `test_summer_unaffected.py` and the old ones) | **not run**: needs Docker, which is not available here |
| e2e journeys, quickstart walk-through (T032), restore test (T035) | **not run**: need Docker |

The unchecked tasks (T013, T020, T025, T031, T032, T034, T035) need the Docker stack. Run
`./songthrush test` on a machine that has it, and fix what it shows before this is merged.

## Where the work differs from the plan

- The rule lookup is in `services/billing/app/domain/discounts.py` (with `locked`), not in
  `invoicing.py`, so that the API and money back can use it without importing invoicing.
- The test helper for a term's rule is `Shop.rule` / `Shop.add_term` in
  `services/billing/tests/shop.py` (the shared fixture of the invoicing tests), not `conftest.py`.
- The panel is on the director's prices screen, `web/src/features/director/prices/Prices.tsx`, next
  to the prices, not in `Billing.tsx`.
- Existing e2e journeys that make invoices now set a rule first (`discountRule` in
  `e2e/tests/school.ts`), because a term without a rule is refused. The access matrix in
  `e2e/tests/us9-access.spec.ts` has the two new paths.
- The spec's first example said the invoice is 13 155 CZK; a new rental also charges the 2 000 CZK
  deposit, so that is 13 155 for courses and rent. The spec, quickstart and T008 now say so.
- T027 checks the screen for reading and changing a term that is not invoiced. The refusal for an
  invoiced term is checked by the API test only.
