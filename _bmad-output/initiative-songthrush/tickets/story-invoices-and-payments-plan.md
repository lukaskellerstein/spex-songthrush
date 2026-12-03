---
title: 'Families are invoiced and payments are matched'
type: feature
ticket: '5'
created: '2026-12-03'
status: built
baseline_revision: '2107d73519696b8559d0926db6144fb204d051d2'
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
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-invoices-and-payments.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** `services/billing` is an empty skeleton: nobody is invoiced, can pay, or is reminded, school's money-back events go nowhere and nothing publishes the family block school waits for.

**Approach:** Build invoicing, card and bank payments, reminders, block and money back in billing from school's events, with office and parent screens (story file requirements 1-8 and IDEA.md "Money", PRD D2, D5, D7, D8, A1-A8, INV-2, INV-4, all binding and exact).

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and its conventions are binding; extensions go into the spine, in the same commit.
- Money is whole CZK rounded down; bank amounts and sums of them are `Decimal` (2 places), never float.
- Invoices and their lines are never updated or deleted (database trigger); numbers `YYYY-NNNN` of the issue year are gapless, also under concurrency and after a failed issue; variable symbol = number without the dash.
- Every write of invoices, payments, bank rows, credits and block state takes one advisory lock `billing:money` before reading anything.
- Domain rules are pure functions in `app/rules.py` with direct tests.
- Parent: own family only (another's id → 404). Teachers: nothing. Office includes director.
- Parent screens cs and en, staff screens Czech, phone-usable, destructive or irreversible actions ask first, every new error code has both texts.

**Never:** VAT or any VAT text; QR code; rental, deposits, teacher rates, month close (ticket 6, which adds lines to this builder); any email/SMS or change to `services/messages` (ticket 7); export, erasure, director numbers (ticket 8); sample data, e2e (ticket 9). No real provider. No new Python or npm dependency. No gateway change.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| One invoice | two children, several courses each | one invoice per family and term; course line per enrolment per child; child with highest pre-discount course total pays full, others 10 % off each line, floored per line (D7); tie → lowest student_id pays full | - |
| Later start | price 5400, billable 7 of 19 | line floor(5400*7/19)=1989; discounted floor(1989*9/10)=1790 (A3) | - |
| Preview | term chosen | same lines and totals as issue would make, writes nothing, shows "two weeks before term start" date; families that cannot be invoiced listed with reason | price unset or family not yet known: that family skipped whole |
| Issue | button pressed | issue date today (Prague), due +14 days, gapless number in family-id-stable order, VS, snapshot of name, address, school account; `billing.invoice_issued` per invoice | failure rolls back all |
| Issue again | nothing new | no invoice, no number used, no event | - |
| Concurrent issue | two requests, same or different terms | no duplicate invoice, numbers contiguous | - |
| Further invoice | after first: mid-term start, new course, new sibling (who may become the full payer) | new invoice = should-owe (discount recomputed over all) − already invoiced; per child discount line holds the change, may be positive | amount ≤ 0: no invoice |
| Frozen | after invoice: price changed, holiday added (counts change), enrolment ended | already invoiced enrolments keep their invoiced amount and stay owed; no refund, no repricing (A6) | ended and never invoiced: not billed |
| Money back | `school.refund_due` (A2 amount as sent) | waits; negative line on the next invoice created afterwards, oldest first, never below 0, rest carries; a family with only credits gets no invoice | redelivery or same lesson twice: counted once |
| Repaid | office records a waiting credit as repaid by transfer | remaining amount marked repaid with date and note; never used again | already used up: 409 `credit_used` |
| Documents | parent / office opens invoice | printable page: family language / Czech; number, dates, lines, total, due date, school account, variable symbol as text; no VAT, no QR | other family's id: 404 `invoice_not_found` |
| Card | unpaid invoice, pay online | fake page; 4242 4242 4242 4242 succeeds, 4000 0000 0000 0002 declines (invoice stays unpaid, may retry) via HMAC-signed callback; amount = outstanding | already paid: 409 `invoice_paid`; bad signature 403; repeated callback counted once; unknown card number: no callback |
| Bank auto | row CZK, VS equals unpaid invoice's, amount equals its full total | paid | - |
| Bank other | no/wrong VS, wrong or partial amount, other currency, outgoing (negative), second payment of a paid invoice | listed unmatched | - |
| Re-upload | same or overlapping file | each row counted once; two identical rows inside one file are two payments | - |
| Malformed | bad header, field count, date, amount, currency, VS, undecodable | nothing stored | 422 `bank_file_invalid` `params.line` |
| By hand | unmatched row assigned / set aside with note / undone | paid once assigned amounts ≥ total; undo makes invoice unpaid again and row unmatched | not unmatched: 409 `bank_row_state`; non-CZK or ≤ 0: 409 `bank_row_not_assignable`; paid invoice: 409 `invoice_paid`; empty note 422 |
| Reminder | unpaid, today ≥ due+7 | exactly one `billing.reminder_due` ever; due+6 none | paid before: none |
| Unpaid and block | today ≥ due+30 | family on unpaid list with amounts owed; `billing.family_block_changed` blocked=true; unblocked as soon as nothing is that late (payment of any kind); undo blocks again; version rises; published only on change | - |
| Access | anonymous, teacher, parent on office routes; parent on other family | 401 / 403 / 404 | - |

</intent-contract>

## Code Map

- `services/billing/` -- skeleton: `app/{api,config,models,handlers,jobs,cli,main}.py`, migration `0001`, `tests/test_smoke.py`, Dockerfile copies `app`, `migrations`, `tests`. No `rules.py` yet. `create_app(..., csrf_exempt=)`.
- `libs/common/songthrush_common/` -- `auth.require/public`, `db.{Base,UuidPk,SessionDep,advisory_xact_lock}`, `errors.ApiError`, `outbox.publish`, `consumer.Subscription`, `scheduler.Job(daily_at=)`, `clock`, `testing`; `httpx` available. No change expected.
- `services/school/app/lessons.py:_publish_if_changed` -- builds `school.enrolment_changed` (family-language `term_name`, `course_name`; published only when state differs, so new fields reach old enrolments through the `sync-lessons` job).
- `services/school/app/makeups.py:refunds_due` -- builds `school.refund_due`. `joining.course_name`. `joining.publish_family` = `school.family_changed`. `handlers.family_block_changed` already consumes `{family_id, blocked, version}`.
- `services/school/tests/conftest.py`, `services/messages/app/handlers.py` -- fixture and newer-version projection patterns.
- `compose.yaml` (billing env), `.env.example`.
- `web/src/` -- `App.tsx`, `areas/office/OfficeArea.tsx`, `areas/family/{FamilyArea,LessonsPage}.tsx`, `api/client.ts` (JSON bodies only), `api/lessons.ts`, `components/{useLoad,useSubmit,ErrorMessage,format,Layout}`, `i18n/{index.tsx,cs,en}.ts` (`translate(language, key)` renders in a fixed language), `styles.css`, `test/{server.tsx,lessons.test.tsx}`.

## Tasks & Acceptance

**Execution:** (first slice: events → preview → issue → parent sees invoice → card pays it; then widen)
- [x] `services/school/app/{lessons,makeups}.py`, tests -- add `course_name_cs`, `course_name_en`, `year_name`, `term_number` to `enrolment_changed`; `course_name_cs`, `course_name_en` to `refund_due`
- [x] `services/billing/migrations/versions/0002_money.py`, `app/models.py` -- projections, invoices, lines, payments, card payments, bank rows, credits, reminders, family blocks; constraints and immutability trigger
- [x] `services/billing/app/rules.py` -- pure: proration, discount, further-invoice delta, credit allocation, numbering, CSV parse and row identity, match, reminder and block dates, signature
- [x] `services/billing/app/{handlers,invoicing,payments,card,jobs,api*,config,main,cli}.py` -- as Design Notes
- [x] `services/billing/tests/` -- every matrix row; hand-computed money examples; real concurrent issue; trigger refuses update/delete; every route against anonymous, parent, other parent, teacher, office, director
- [x] `compose.yaml`, `.env.example` -- school account and card settings with dev defaults
- [x] `web/src/` -- office: invoices (term, preview, issue, list with state, document), bank (upload, unmatched, assign, set aside, undo), unpaid list, money back; family: invoice list, document, pay; print CSS; `api/billing.ts`; i18n; screen tests
- [x] arch spine -- "Invoices and payments (set by story 5)": entities, rules, endpoints, codes; Contract Index event fields
- [x] `tickets.py note` for entries 6, 7, 8

**Acceptance Criteria:**
- Given accepted places for two children of one family, when the office previews and issues the term, then one invoice with per-child lines and the sibling discount appears for office and parent.
- Given an unpaid invoice, when the parent pays with the success test card on the fake page, then it shows paid.
- Given the IDEA.md CSV shape with one exact and one symbol-less row, when uploaded twice, then one invoice is paid, one row is unmatched, and the second upload adds nothing.
- Given an invoice 30 days past due, when the daily job runs, then the unpaid list shows the amount owed and school refuses that family's make-up booking until it is paid.

## Implementation Notes

Choices made where the plan was silent:
- New codes beyond the matrix: `payment_not_found`, `payment_outdated`, `card_number_unknown`, `card_callback_failed`, `bad_signature`, `credit_not_found`, `bank_row_not_found`.
- Undo also takes back an automatic match, and a setting aside.
- A row that equals the full total of a partly paid invoice still pays it by itself (the invoice then shows overpaid), as "amount equals its full total" reads.
- A bank symbol is compared exactly: leading zeros are not stripped.
- A family with nothing left to bill is not listed as skipped, even if its price or projection is missing.
- The printed document follows the family's current language; name, address, term names and account are the snapshot of the issue day.
- The default school account (`1000000001/0100`) is a placeholder, not a real account.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 4 findings — high 0, medium 1, low 3, false 0, maybe-false 0
- findings:
  - `[medium]` `[patch]` An overpaid invoice was not shown on any screen — confirmed: `paid` was never rendered; the document (family language / Czech) and the office list now show the excess, computed without floating point, tested.
  - `[low]` `[reject]` A refusal message is lost when the card moves to the other list — real, but only when both office people handle the same item at once; the card then shows its current state, and the fix is a restructuring of two lists.
  - `[low]` `[patch]` The English card page formatted money the Czech way — confirmed; `card_page._money` now follows the language, tested.
  - `[low]` `[reject]` `terms()` and student names take the highest `version` across different enrolments — real only while school's republished events of one change are partly consumed (moments); a fix needs a new ordering field.

## Design Notes

**Projections** (billing): `families` from `school.family_changed`; `enrolments` from `school.enrolment_changed` (higher `version` only; tolerate missing new fields); `credits` from `school.refund_due` (unique `refund_id` and `lesson_id`).

**Invoice computation** (one family, one term). Gross of an enrolment: if it already has a course line, that frozen amount; else `term_price * lessons_billable // lessons_total`, only for status active, total > 0, gross > 0. An active uninvoiced enrolment with price null → skip family (`price_not_set`); family projection missing → `family_unknown`. A child's total = sum of gross; highest pays full. A line's discount = `gross - gross*9//10`. Per child: `discount_change = child discount now - discount already given` (sum of earlier discount lines, as positive). Invoice course part = new gross lines − discount changes; invariant: course+discount lines over all invoices of family+term = what the family should owe. Issue only if there is a new enrolment and course part > 0. Then credits: `min(remaining, what is left of the invoice)` oldest `lesson_date` first, each a negative `money_back` line with a `credit_uses` row. Total may become 0 (such an invoice is paid at once).

**Tables:** `invoices` (year, seq unique together; number unique; variable_symbol; family_id; term_id; issued_on; due_on; total >= 0; snapshot of family name, parent name, address, term names, school account). `invoice_lines` (position, kind course|discount|money_back, student, enrolment_id unique among course lines, names in cs and family language/en, lesson_date, term_price, lessons_total, lessons_billable, amount signed; sum = total). `seq = max+1` under the money lock; no counter outside the transaction. Paid is derived: sum of not-undone `payments` (source card|bank, bank_row or card_payment, amount Numeric(12,2)) ≥ total. Undo sets `undone_at`, never deletes. `credit_uses` (credit, invoice or repaid, amount, note, date).

**Card** (AD-9, `CARD_PROVIDER=fake`): `CardProvider` interface. `POST /family/invoices/{id}/pay` → `{url}`; reuses the invoice's unsucceeded card payment of the same amount, so one cannot be charged twice. `GET /fakecard/{payment_id}` (public HTML, cs/en, escaped; inline `fetch` with the CSRF header) → `POST /fakecard/{payment_id}` (public) checks the payment is still current, then the provider POSTs `{payment_id,status,amount}` with `X-Card-Signature` (HMAC-SHA256 of the raw body, `CARD_CALLBACK_SECRET`) to `CARD_CALLBACK_URL` (default `http://127.0.0.1:8000/card/callback`; tests inject the sender). `POST /card/callback` public, the only CSRF exemption; success is recorded once per card payment, also if the invoice got paid meanwhile (money was taken; shows as overpaid). The page links back to `/family/invoices/{invoice_id}`. No database transaction is held while the provider calls back.

**Bank:** `POST /bank/files` takes the raw file as the request body (`text/csv`); decode UTF-8 (BOM ok), else cp1250. Header exactly `date;amount;currency;variable_symbol;account_name;message`; ISO date; amount with `.` and at most 2 decimals; 3-letter currency; VS empty or up to 10 digits; blank lines ignored; line number counts the header as 1. Row identity = hash of the six normalised fields plus its occurrence number within the file. Rows are matched in file order. Result: counts of new, already known, paid, unmatched.

**Days:** reminder from `due_on + 7`, unpaid list and block from `due_on + 30`. Job `unpaid` (daily 06:00, also CLI) sends reminders and refreshes every block; each payment change refreshes that family's block at once.

**Events:** `invoice_issued {invoice_id, number, family_id, total, due_date, variable_symbol, term_name, lines[{kind, student_name, course_name, lesson_date, amount}]}` (family language); `reminder_due` as indexed, `outstanding` a decimal string; `family_block_changed {family_id, blocked, version}`.

**Endpoints** (suggested; record the final table in the spine): office `GET /terms`, `GET /invoices/preview?term_id=`, `POST /invoices/issue {term_id}`, `GET /invoices`, `GET /invoices/{id}`, `POST /bank/files`, `GET /bank/rows`, `POST /bank/rows/{id}/assign {invoice_id}`, `/aside {note}`, `/undo`, `GET /unpaid`, `GET /credits`, `POST /credits/{id}/repaid {note?}`; parent `GET /family/invoices`, `/{id}`, `POST /{id}/pay`. `GET /terms` gives each term's start, end, year, number and `start - 14 days`.

Split modules by concern rather than one large `api.py`.

## Verification

**Commands:** (one at a time)
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy, migrations apply on the existing volumes
- walk script through the gateway, run inside a project container -- expected: issue a two-child family, pay by card, load a bank file twice, age one past due (clock moved inside the billing container) and see reminder, unpaid list and school's block

## Auto Run Result

Status: built

**Summary.** Billing now invoices families from school's events (D7 discount, D8/A3 part terms, A4 further invoices, A1 money back, gapless immutable numbers), takes card payments through a fake provider with a signed callback, loads the bank file, supports sorting by hand and undo, sends reminders, publishes the family block, and records money repaid. Office and parent screens included.

**Files changed.**
- `services/billing/app/{rules,invoicing,payments}.py` -- pure money rules; invoices and money back; payments, bank file, reminders, block.
- `services/billing/app/{card,card_page,card_api,api,bank_api,family_api}.py` -- card provider and endpoints.
- `services/billing/app/{models,handlers,jobs,main,config}.py`, `migrations/versions/0002_money.py` -- tables, immutability trigger, projections, daily job, settings.
- `services/billing/tests/` -- rule, invoice, payment and access tests.
- `services/school/app/{lessons,makeups}.py` and tests -- extra event fields (Czech and English course names, year name, term number).
- `web/src/` -- office invoices, bank, unpaid, money back; parent invoices, printable document, payment; texts and screen tests.
- `compose.yaml`, `.env.example` -- school account and card settings.
- Architecture spine -- "Invoices and payments (set by story 5)" and Contract Index rows.
- `tickets/story-{instruments-and-pay,messages,numbers-data-concerts}.md` -- one note each.

**Review (quick).** 4 findings: 2 patched (medium 1, low 1), 0 deferred, 2 rejected (both low; reasons in the triage log).

**Follow-up review recommended:** no (patched: high 0, medium 1, low 1).

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 209, billing 98, messages 13, web 97 (with typecheck), gateway 7 -- all passed.
- `docker compose up -d --build --wait`: all healthy on the existing volumes; then `docker compose down`.
- Walk through the gateway (inside the `messages` container): two-child family invoiced with the sibling discount, numbers gapless, second issue added nothing, access refusals, card declined then paid, bank file loaded twice, malformed file refused with its line -- passed.
- Clock moved inside the `billing` container: no reminder at due+6, one at due+7, unpaid list and block at due+30; school refused the make-up booking and allowed it after card payment -- passed.

**Residual risks and points for the owners.**
- No browser was used: layout, the printed page and the click-through to the card page and back are unverified. No linter was run.
- The school account `1000000001/0100` is a placeholder, and `CARD_CALLBACK_SECRET` has a public development default on a public callback: both must be set before real use.
- An enrolment that ended before it was ever invoiced is not billed, also if lessons had taken place.
- One bank row can be assigned to one invoice only; a single transfer for two invoices cannot be split.
- A row equal to the full total of a partly paid invoice pays it and overpays it (A7 read literally); the variable symbol is compared exactly, so leading zeros leave a row unmatched.
- A further invoice is made only when its course part is above 0, so waiting money back stays until then or is repaid by hand.
- `README.md` was not updated.
- The `songthrush-bmad` volumes hold walk data, including reminders and blocks made with a moved clock.
- Subagents ran in the background: the host offers no blocking launch.

