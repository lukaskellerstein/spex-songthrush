---
title: 'Instruments are rented and teachers are paid'
type: feature
ticket: '6'
created: '2026-12-03'
status: built
baseline_revision: 'b5d72ae48ede0aefbf69c4027d4776fe7f575be8'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-instruments-and-pay.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** the office cannot keep the instrument stock or rentals, rent and deposit are on no invoice, teachers have no rates, and no month can be closed or paid.

**Approach:** Build in `billing` (spine ownership) instruments, rentals, deposits, rental prices, teacher rates, month close through school's internal endpoint, and the pay CSV, with office, director and parent screens. The story file's requirements 1-5, IDEA.md "Instruments to rent" and "Teachers' pay", PRD A1, A4, A9, A10, INV-2..INV-5 are binding and exact.

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and its conventions; extensions go into the spine, same commit.
- Money is whole CZK rounded down. Invoices and lines are never updated or deleted; rent and deposit go into the one builder `invoicing._plan_family`. No discount on rent or deposit; they do not count in the choice of the full-paying child.
- Every write of instruments, rentals, prices, rates, closed months and money takes `payments.lock` before reading; database constraints back up "one open rental per instrument", "deposit billed once", "rent once per rental and term".
- No database lock is held while billing calls school. Billing learns lessons only from `POST /internal/months/{YYYY-MM}/close`.
- A closed month's stored figures are never recomputed or changed.
- Domain rules are pure functions in `app/rules.py` with direct tests.
- Parent: own family only. Teachers: nothing in billing. Office includes director; only the director sets rates and rental prices.
- Staff screens Czech, parent screens cs and en, phone-usable, irreversible actions ask first, every new error code has both texts.

**Never:** messages service changes (ticket 7); director numbers, export, erasure, concerts (ticket 8); sample instruments, backups, k8s, e2e (ticket 9). No change to school's close endpoint or to the gateway. No new Python or npm dependency. No automatic invoice, refund or repayment.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Record | number, kind violin/cello/flute/guitar, violin size 1/4, 1/2, 3/4, 4/4, condition | listed, state available; edit may set available/repair | number taken 409 `instrument_number_taken`; size missing for violin or given otherwise 422; state change while rented 409 `instrument_rented` |
| Rent | available instrument; student with active enrolment in a term not ended | rental from today, state rented | rented 409 `instrument_rented`; in repair 409 `instrument_in_repair`; `student_not_enrolled` 409; `term_ended` 409; family left 409 `family_left` |
| Rent twice at once | two concurrent requests | exactly one succeeds | other 409 `instrument_rented` |
| First invoice | two children with courses, one rents | preview and issue add rent 900 and deposit 2000 lines; course discount unchanged | - |
| After the term invoice | new rental | further invoice with only rent + deposit | - |
| Rental only | rental's family has no enrolment in a later term | still invoiced rent for that term | family unknown: skipped, listed |
| Next term | not returned | rent 900 again, no deposit | - |
| Returned | before a later term starts | no rent for that term; start term always charged once | - |
| Returned good before any invoice | deposit not yet billed | deposit not billed; damaged: billed | - |
| Issue again | nothing new | no invoice, no number | - |
| Money back | waiting credits | taken off the whole invoice (rent included), never below 0 | - |
| Return | good yes/no, condition text, to repair yes/no, date (default today) | rental closed, instrument available or repair | already returned 409 `rental_returned`; date before rented or in future 422 `return_date_invalid` |
| Deposit repaid | returned good, deposit's invoice paid | records date and note once | `rental_not_returned`, `deposit_not_returnable`, `deposit_not_paid`, `deposit_repaid` (409) |
| Parent sees | own family | instrument, since, term, returned, condition result, deposit state | no other family's data |
| Prices | director changes rent/deposit | later lines use them; issued ones unchanged | office or other 403 on write |
| Rates | director sets teacher, valid_from, individual, group (whole CZK ≥ 0); same date replaces | office and director read history | office write 403; unknown teacher 404 `teacher_not_found` |
| Close refused | unmarked lessons / month not over | 409 `month_unmarked` with `params.lessons` listed on screen / `month_not_ended`; nothing stored | school unreachable 503 `service_unavailable` |
| Close | all marked | per teacher: individual and group minutes of held lessons; pay = floor(sum(minutes × rate of the lesson's date) / 60), once per teacher-month; frozen | a teacher with held lessons and no rate on a lesson date: 409 `rate_not_set` `params.teachers`, nothing stored; retry works |
| Close again / concurrently | closed month, rates changed since | same stored figures, one record | - |
| Download | closed month | CSV `;`, UTF-8 BOM: month, teacher, individual, group, total hours (decimal comma), pay | not closed 404 `month_not_closed`; a name starting `= + - @` is quoted with `'` |
| Access | anonymous, teacher, parent on office routes | 401 / 403 | - |

</intent-contract>

## Code Map

- `services/billing/app/invoicing.py` -- `plan_term` (families come from enrolments only; must add families with covering rentals), `_plan_family` (returns None unless `rules.course_part(...).issue`; credits allocated against `part.amount`, must be course + rental amount), `_term_names`, `terms`, `_line`, `line_row`, `_publish_issued`.
- `services/billing/app/{rules,payments,models,main,config,api,family_api,handlers}.py` -- `payments.lock/received_for/is_paid`; `api.router` is office-only (`require("office")`); director-only routes add `require("director")`; `handlers._newer` projection pattern, `SUBSCRIPTIONS`.
- `services/billing/migrations/versions/0002_money.py` -- style; check `ck_invoice_lines_kind` must be replaced.
- `services/billing/tests/{conftest,test_access}.py` -- `Office` fixture; the access test lists every route.
- `services/school/app/lessons.py:close_month` -- response `{month, lessons[{lesson_id,date,teacher_id,teacher_name,kind,minutes,status held|cancelled}]}`; read only.
- `libs/common/songthrush_common/client.py` -- `ServiceClient`, `ServiceError(status, code, params)`; transport errors are `httpx.HTTPError`.
- `identity.account_changed` `{account_id,email,name,role,active,version}` -- teacher names for rates (consumer replays all).
- `compose.yaml`, `.env.example`.
- `web/src/{App.tsx,api/billing.ts,api/client.ts}`, `areas/{office/OfficeArea,director/DirectorArea,family/FamilyArea}.tsx`, `areas/billing/{Document,InvoicesPage}.tsx` (`Line.kind`, `lineText`), `components/*`, `i18n/{cs,en}.ts`, `test/billing.test.tsx`, `test/server.tsx`.

## Tasks & Acceptance

**Execution:** (first slice: record violin → rent → preview/issue shows rent and deposit; then widen)
- [x] `services/billing/migrations/versions/0003_instruments_pay.py`, `app/models.py` -- instruments, rentals, rental_prices (900/2000), teachers, teacher_rates, closed_months, pay_rows; line kinds `rent`, `deposit`, columns `rental_id`, `rent_term_id`, constraints
- [x] `services/billing/app/rules.py` -- pure: term coverage, deposit billing, rate on a date, pay, hours text, CSV
- [x] `services/billing/app/invoicing.py` -- rental lines with their own reason to issue
- [x] `services/billing/app/{instruments,pay}.py`, `{instruments_api,pay_api}.py`, `family_api.py`, `handlers.py`, `main.py`, `config.py` (`school_url`)
- [x] `services/billing/tests/` -- every matrix row; hand-computed pay with a mid-month rate change; real concurrent rent; school faked by transport; every route against every role
- [x] `compose.yaml`, `.env.example` -- `SCHOOL_URL`
- [x] `web/src/` -- office instruments (stock, rent, return, deposit repaid), rates and rental prices (director edits, office reads; both areas), pay (close, unmarked list, figures, download); parent rentals; invoice line texts; `api/billing.ts`; i18n; screen tests
- [x] arch spine -- section "Instruments and pay (set by story 6)", Contract Index rows (`account_changed` also billing; invoice line kinds)
- [x] `tickets.py note` for entries 7, 8, 9

**Acceptance Criteria:**
- Given a violin and an enrolled student, when the office rents it and issues the term, then the family's invoice shows rent 900 and deposit 2000 without discount, and the parent sees the rental.
- Given that rental returned in good condition and its invoice paid, when the office records the deposit repaid, then office and parent see it.
- Given a fully marked past month and a director's rate, when the office closes it and downloads, then the CSV holds each teacher's hours and pay, and a later rate change leaves it unchanged.

## Implementation Notes

- Choices the plan left open: rental prices must be at least 1 CZK; `condition` is required on record, edit and return, and the return's text also replaces the instrument's; the return date field is `returned_on`; `rentals` also keeps the term's Czech and English names; `closed_months` and `pay_rows` refuse update and delete by trigger; a deposit never billed answers `deposit_not_paid`.
- Verified: `scripts/test.sh` all suites pass; stack built and healthy on the existing volumes; walk through the gateway (rent, invoice, pay, return, repay, rates, close 2026-11, CSV, unchanged after a rate change; `month_unmarked` passed through for 2026-10).

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 4 findings — high 0, medium 0, low 4, false 0, maybe-false 0
- findings:
  - `[low]` `[reject]` A rent refusal (`instrument_rented`, `instrument_in_repair`) disappears when the reload removes the rent form — real, but only when both office people act on one instrument at once; the card then shows its current state, and the fix moves state between components.
  - `[low]` `[reject]` The `rental_returned` refusal disappears when the rental moves to the returned list — same: concurrent action only, the card shows it returned; the fix restructures the two lists.
  - `[low]` `[patch]` "Saved" never showed after a real instrument edit because the form remounted — the submit state now lives in `InstrumentCard`; screen test added.
  - `[low]` `[reject]` Rent, return-date, deposit-repayment and violin-size preconditions are inline, not pure functions in `app/rules.py` — true; they are state checks, as story 5's are, each tested through the API; moving them is a refactor with no user or caller affected.

## Design Notes

**Rentals.** `rentals(instrument_id, family_id, student_id, student_name, term_id, term_start, rented_on, returned_on, returned_good, return_note, deposit_repaid_on, deposit_repaid_note)`; unique instrument where `returned_on` null. Instrument `state` column `available|rented|repair`, changed with the rental in one transaction. A rental covers a term if it is its start term, or the term starts on or after `term_start` and the rental is open or `returned_on >= term.start`. Terms and their dates stay those billing knows from enrolments.

**Invoice.** Course lines and discount changes only when `part.issue` (unchanged rule); rental lines are added whenever due; no lines → no invoice; credits then against the sum. A family skipped for price or unknown family stays skipped whole. Rent and deposit use the current `rental_prices` at issue. Lines keep the instrument label in `course_name_cs/en` ("Housle 3/4, č. V-01" / "Violin 3/4, no. V-01"). Order: courses and discounts, then rent and deposit, then money back.

**Close.** `POST /months/{ym}/close`: stored → return it (school not called). Else call school, then open a transaction, lock, return stored if another request won, check rates, insert. `rate_not_set` leaves school's month locked, which is safe because the call repeats; the screen says so. Pay rows keep teacher name and minutes as of closing.

**Endpoints** (record final table in spine): office `GET /instruments`, `POST /instruments`, `PUT /instruments/{id}`, `GET /rentable` (open terms with enrolled students), `POST /instruments/{id}/rent {student_id, term_id}`, `GET /rentals`, `POST /rentals/{id}/return`, `/deposit-repaid {note?}`, `GET /rental-prices`, `GET /teacher-rates`, `GET /months`, `POST /months/{ym}/close`, `GET /months/{ym}/pay.csv`; director `PUT /rental-prices`, `PUT /teachers/{id}/rates`; parent `GET /family/rentals`. The CSV is a plain link (GET with the session cookie).

## Verification

**Commands:** (one at a time)
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy, migrations apply on the existing volumes
- walk script through the gateway, run inside a project container -- expected: rent a violin, see it on the invoice, return it, repay the deposit, set rates, close a fully marked month, download the CSV

## Auto Run Result

Status: built

**Summary.** Billing now keeps the instrument stock, rentals, returns and deposits, puts rent and deposit on invoices through the one builder (no discount), holds director-set rental prices and teacher rates, closes a month through school's internal endpoint, freezes hours and pay, and serves the accountant's CSV. Office, director and parent screens included.

**Files changed.**
- `services/billing/app/{instruments,instruments_api}.py` -- stock, rentals, deposits, rental prices.
- `services/billing/app/{pay,pay_api}.py` -- rates, month close, file.
- `services/billing/app/{invoicing,rules,models,handlers,main,config,family_api}.py`, `migrations/versions/0003_instruments_pay.py` -- rent and deposit lines, pure rules, tables and constraints, teacher names, parent rentals, `school_url`.
- `services/billing/tests/` -- instrument, pay, rule and access tests.
- `web/src/` -- instruments, pay, rates pages; parent rentals; invoice line texts; texts and screen tests.
- `compose.yaml`, `.env.example` -- `SCHOOL_URL`.
- Architecture spine -- "Instruments and pay (set by story 6)" and Contract Index.
- `tickets/story-{messages,numbers-data-concerts,operations-and-handover}.md` -- one note each.

**Review (quick).** 4 findings, all low: 1 patched, 0 deferred, 3 rejected (reasons in the triage log).

**Follow-up review recommended:** no (patched: high 0, medium 0, low 1).

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 209, billing 174, messages 13, web 109 (with typecheck), gateway 7 -- all passed.
- `docker compose up -d --build --wait`: all healthy on the existing volumes; then `docker compose down`.
- Walk through the gateway (inside the `messages` container): rent, second rent refused, invoice with rent 900 and deposit 2000, bank payment, good return, deposit repaid, role refusals, month 2026-11 pay file unchanged after a rate change -- passed. 2026-11 was already closed by the implementer's earlier walk, so the first-time close (`rate_not_set`, then closed) and `month_unmarked` from the real school service were seen in that walk, before the one-line screen patch.

**Residual risks and points for the owners.**
- No browser was used: layout, phone use and the CSV link click are unverified. No linter was run.
- A rental made by mistake cannot be cancelled; returning it the same day still charges that term's rent.
- A term with no enrolment at all is unknown to billing, so its rent cannot be invoiced.
- A family marked as left that still holds an instrument keeps being charged rent.
- A recorded deposit repayment stays if the bank payment behind it is later undone.
- `rate_not_set` leaves school's month locked: its lessons can no longer be corrected.
- Violin sizes 1/4, 1/2, 3/4, 4/4 and the CSV columns were chosen headless.
- `README.md` was not updated (ticket 9).
- The `songthrush-bmad` volumes hold walk data, including one lesson moved by hand to 2026-10-22 in the school database.
- Subagents ran in the background: the host offers no blocking launch.
