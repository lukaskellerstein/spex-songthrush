---
title: 'Fix audit batch B: billing, messages, identity, operations'
type: bugfix
ticket: ''
created: '2026-12-03'
status: built
baseline_revision: '6168a73d8302bf2959dad50c3a1a36b1f92b442f'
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
  - '{project-root}/_bmad-output/initiative-songthrush/audit-2026-12-03.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized', 'multiple-goals']
deferred: []
---

<intent-contract>

## Intent

**Problem:** The independent audit (`audit-2026-12-03.md`) found billing, message, identity and operations faults: findings 2, 7, 11, 14, 15, 16, 18, 19 (messages part), 21, 22, 23, 24, 28, 29, S1, S2, S4.

**Approach:** One remediation of all of them, each with the "Required fix" of the audit table, with web screens where an office, parent or staff action is needed, at least one test per finding, a go-live list in README and README true for every changed behaviour.

## Boundaries & Constraints

**Always:**
- IDEA.md is binding. All listed findings are built or, for S2 and S4 (suspicions), verified by a test first, fixed only if real, and reported as real or not.
- Money rules stay: PRD A1 (finding 2: money back goes on the next invoice created after it is due; invoices are not changed) and A2 (finding 22: no second-child discount taken off money back). Issued invoices are immutable.
- New schema comes as new migrations (school `0008`, billing `0005`, messages `0005`) that upgrade a database with data.
- Spine conventions (AD-5 outbox/inbox, AD-6 clock, AD-7 codes with cs and en texts, privacy table sets, `payments.lock`). Update the spine in the same commit where a contract changes; new product choices go to the PRD section "Changes after the audit" from A32.
- Parent-visible texts and messages in cs and en; staff screens Czech (`en.ts` still has every key). A variable added to compose.yaml is added to `.env.example` and `deploy/k8s`.
- Default `CARD_PROVIDER` stays `fake`.

**Never:**
- Batch A or C work (findings 17, 25; no menu regrouping, filters or teacher term screen).
- A real card, mail or SMS provider; deleting anything in `data/backups`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| 2 Money back with no next invoice | Credit waiting; family has nothing left that an invoice would be made for | Money-back screen explains the term-1 / January case and lists such families with the sum | Family with an invoice still to issue is not listed |
| 7 Cards off | `CARD_PROVIDER=none` | No pay button; invoice mail and reminder do not offer card payment | Pay 409 `card_unavailable`; fake page and callback 404, nothing recorded |
| 11 Mistaken rental | Rental on no invoice line | Office deletes it (asks first); open one frees the instrument; nothing is billed | On an invoice: 409 `rental_billed` |
| 14 Old bank words | Row not paying (unmatched or aside) loaded over `BANK_WORDS_KEEP_DAYS` (365) ago; or row assigned to an erased family's invoice | name, message, note blank; row and its identity stay | Younger rows and rows paying a live family keep words |
| 15 After restore | Hold set by restore | `unpaid` sends no reminder and blocks no family; paying still unblocks. A loaded statement or the office button clears it | Invalid statement file keeps the hold |
| 16 Missing rate | Held lesson without a rate | 409 `rate_not_set`; school's month not locked, marks still editable | Unmarked / not ended: same refusals as before |
| 18 Notices off | Parent switches off trial or moved-lesson email | None queued | On by default |
| 19 Started lesson | `school.lesson_cancelled` same_day handled after the start, or SMS still unsent at start | No SMS (not queued / expired); email unchanged | - |
| 21 Term nobody is enrolled in | Rental continues into a new term of the year without enrolments | Term is listed; preview and issue give rent | Term with nothing due: empty preview, not 404 |
| 22 Price changed later | Course invoiced, then price or calendar changed, refund due | Credit = invoiced term price // invoiced lessons total | Not invoiced: the event's amount |
| 23 Ended before invoice | Enrolment ended from a date, or family marked left, no invoice yet | Invoice line = price * lessons before end date // lessons total | Ended before the first lesson: no line |
| 24 Unfinished restore | Marker set | Services refuse to start and report unhealthy; backup refuses nightly/manual runs and is unhealthy; a second `restore.sh` while one runs is refused | `restore-finished` clears; stale lock of a dead process is taken over |
| 28 Instrument audience | Office picks "violin" | Parents of current violin pupils, each family once | Nobody: 409 `no_recipients` |
| 29 Own password | Staff gives current and new password | Changed; other sessions end, this one continues | Wrong current 401 `invalid_credentials` (rate limited); short 422 `password_too_short`; parent 403 |
| S1 School details | `SCHOOL_ADDRESS`, `SCHOOL_COMPANY_ID` set | Kept on invoice at issue; printed on invoice and invoice mail | Unset: nothing printed |
| S4 Zero invoice | Money back covers the whole sum | Mail says nothing is to be paid, no account/symbol; invoice page shows no payment block | - |

</intent-contract>

## Code Map

Billing `services/billing/app/`:
- `invoicing.py` -- `terms()` (derived from enrolments only; 404 in `plan_term` when none), `rentals_due`, `_course_lines`, `_plan_family`, `plan_term` (candidates = status active only; skips), `issue`/`_publish_issued`, `document`, `add_credit` (takes event amount), `credit_rows`.
- `payments.py` -- `blank`, `refresh_block`, `record`, `unpaid_job`, `load_statement`, `assign`. `privacy.py` -- erase, `FAMILY_TABLES`/`OTHER_TABLES`.
- `pay.py` -- `close` locks school's month (`_lessons_of`) before `rules.month_pay` finds missing rates.
- `card.py` `make_provider` (only fake), `card_api.py`, `family_api.py` (pay, document). `instruments.py` `rental_rows`, `_FAMILY_FIELDS`. `api.py`, `bank_api.py`, `instruments_api.py`, `jobs.py` (static `JOBS`), `cli.py` (jobs only; `songthrush_common.cli.Command` exists), `config.py`, `main.py`, `handlers.py`, `models.py`, `migrations/versions/0004_erasure.py` (trigger refuses invoice update/delete).
- `rules.py` -- `course_part` (S2: audit points here), `pays_alone`, `rental_covers`.

School `services/school/app/`:
- `office_api.py::mark_left` (~623) sets `status="ended"` with no `end_date`, then `lessons.sync_family`. `lessons.py` `sync` (~804: `billable` counts days before `end_date`), `_publish_if_changed` (~748, republishes when state differs). `makeups.py::refunds_due` (~248; excludes lessons >= `end_date`). `api.py` `create_year` / `update_year` (~264-295). `models.py::Term`, `jobs.py`, `privacy.py`, `lessons_api.py` / `lessons.py::close_month` and its `/internal/months/{m}/close` route. `family_api.py::_first_day` (start of a late-accepted offer).

Messages `services/messages/app/`: `rules.py` (`CHOICES`, `targeted`, `current_enrolments`, `invoice_email`, `reminder_email`, `_how_to_pay`), `handlers.py` (`_email`, `_sms`, `lesson_cancelled`, `invoice_issued`, `reminder_due`, `enrolment_changed`), `api.py` (`Target`, `Choices` with `extra="forbid"`, `/bulk/targets`), `delivery.py` (any row past `expires_at` is given up), `models.py`.

Identity `services/identity/app/`: `api.py` (`sign_in_with_password` rate-limit pattern, `reset_password`), `service.py::set_password` (ends all sessions), `ratelimit.py`.

Operations: `ops/backup/backup.py` (`UNFINISHED` marker, `make_backup`, `health`, `restore_databases`, `restore-finished`), `ops/backup/tests/`, `ops/backup/Dockerfile` (test stage copies only tests), `scripts/restore.sh`, `libs/common/songthrush_common/app.py` (lifespan, `/health`), `compose.yaml`, `compose.test.yaml`, `.env.example`, `.gitignore`, `deploy/k8s/{apps,secret}.yaml`, `README.md`.

Web `web/src/`: `areas/billing/{MoneyBackPage,BankPage,UnpaidPage,InstrumentsPage,PayPage,Document,InvoicesPage}`, `areas/family/{InvoicesPage,MessagesPage}`, `areas/messages/BulkEmailPage`, `areas/{office/OfficeArea,teacher/TeacherArea,director/DirectorArea}`, `api/{billing,messages,identity}.ts`, `i18n/{cs,en}.ts`, `components/ErrorMessage`, tests with `test/server.tsx`.

## Tasks & Acceptance

**Execution** (design in Design Notes):
- [x] `services/billing/**` -- migration 0005; findings 2, 7, 11, 14, 15, 16, 21, 22, 23, S1; zero-total handling for S4; tests `tests/test_audit_billing.py`.
- [x] `services/billing/tests/` -- S2: first write scenario tests (leaves and returns within a term, before and after invoicing, with and without a sibling); fix only if a result breaks D7/D8/A4/A6; record the verdict and numbers in Implementation Notes.
- [x] `services/school/**` -- migration 0008; `school.term_changed`; `mark_left` end date; `enrolment_id` in refunds; `instrument` in enrolment event; month preview endpoint; tests.
- [x] `services/messages/**` -- migration 0005; findings 7 (texts), 18, 19, 28, S1, S4 (test first); tests.
- [x] `services/identity/**` -- finding 29; tests.
- [x] `ops/backup/**`, `libs/common/**`, `scripts/restore.sh`, `.gitignore` -- findings 24 and 15 (restore sets the hold); tests, including one running `restore.sh` against a fake `docker` for the lock and the hold step.
- [x] `web/src/**` -- screens and texts for 2, 7, 11, 14, 15, 16, 18, 28, 29, S1, S4; `test/audit.test.tsx`.
- [x] `compose.yaml`, `.env.example`, `deploy/k8s/**` -- `SCHOOL_ADDRESS`, `SCHOOL_COMPANY_ID`, `BANK_WORDS_KEEP_DAYS`, `CARD_PROVIDER`.
- [x] `README.md`, PRD, spine -- go-live list; every changed behaviour; PRD A32+; spine events, endpoints, entities, codes, rules.

**Acceptance Criteria:**
- Given each finding of the intent, then a test whose name carries its number fails without the fix.
- Given the README go-live list, then it names card provider (`CARD_PROVIDER=none` until a real one), card callback secret, internal token secret, database passwords, bank account placeholder, school name/address/company number, mail and SMS outbox, `PUBLIC_URL`/HTTPS/`COOKIE_SECURE`/`TRUSTED_PROXIES`, off-machine backups, no sample data, first director password, and legal checks (VAT, invoice contents, personal data).
- Given a stack upgraded with data, then the new migrations apply and the hourly sync republishes terms and enrolments without duplicating anything.
- Given a clean checkout, then `scripts/test.sh` and `scripts/test.sh e2e` pass.

## Implementation Notes

**S2: real, but only before invoicing; the cause is finding 23, not `rules.course_part`.** Scenario tests (`services/billing/tests/test_audit_s2.py`, 19-lesson term) were run on the unchanged code first. A family leaving after 5 lessons and returning with 10, not yet invoiced, was billed 4105 only; the 2052 for the lessons had was missing. With a sibling it was billed [2842, 4105] instead of [763, 1421, 2052, 2842, 4105], discount -428. After invoicing the three scenarios (with and without a sibling) already met D7, D8, A4 and A6. Fixed by finding 23; `course_part` is unchanged.

**S4: real.** On the unchanged code the mail for a zero-total invoice carried a due date, the account, the variable symbol and the card offer, in cs and en. Fixed in messages and on the invoice page.

**Behaviour changes seen in existing tests** (expectations changed on purpose):
- A family marked left gets no money back for lessons dated from the day of leaving (A37).
- A bank row assigned to an erased family's invoice is blanked at once and stays blank after an undo (finding 14).

**Also to know:**
- An enrolment ended by "left" now has an end date, so current places show it until the term ends.
- After the upgrade, places that ended before they were ever invoiced appear in invoice previews (intended by 23). Individual enrolments are republished once (new `instrument` field).
- The `restore.sh` lock takeover relies on the recorded process id; a reused id would make a dead lock look held (the message says how to remove it).

**Verification:** see Auto Run Result.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 5 findings — high 0, medium 1, low 4, false 0, maybe-false 0
- findings:
  - `[medium]` `[patch]` Group places ended before the upgrade are never republished, so billing never gets their end date -- confirmed: school's published state already held `end_date`, the baseline billing handler dropped it. Patched: migration `0008` clears `published` on ended enrolments with an end date; upgrade test extended.
  - `[low]` `[reject]` A family marked left twice before the upgrade gets the second date on the first, never invoiced, enrolment -- real by inspection, but needs left, returned and left again on old code before any invoice, on a system not yet in use (PRD: no deployment); the first date is not stored, so a fix would be a new heuristic.
  - `[low]` `[patch]` The hold banner could show the restore a day early -- confirmed (date cut from the serialized moment). Patched: `formatMomentDate`.
  - `[low]` `[patch]` A test comment cites PRD A34 for A37 -- confirmed. Patched.
  - `[low]` `[patch]` `error.rate_not_set` says the month is not locked, false for a month locked by the old code -- confirmed. Patched: the text only says the month was not closed (cs, en).

## Design Notes

**2.** Each `GET /credits` row gains `next_invoice`: true when the family is planned or skipped by `plan_term` for any term billing knows (erased families are not listed at all). Web: a box above the waiting list with the explanation (money for term 1 is due after 31 January, usually after the term-2 invoice; it waits for a later invoice, or the office repays it) and the families with money waiting and `next_invoice` false, with sums.

**7.** `CARD_PROVIDER` `fake|none`; with `none`, `app.state.card` is None; pay, fake page (GET, POST) and callback refuse. Family invoice document carries `card`. `billing.invoice_issued` and `billing.reminder_due` carry `card` (bool; missing = true) so texts drop the card sentence.

**11.** `DELETE /rentals/{id}` (office), under `payments.lock`; refused if any invoice line names it; instrument back to `available` only if the rental was open. Rental rows gain `deletable` (office only).

**14.** Daily job `forget-bank-words`: blank rows in state unmatched/aside with `uploaded_at` older than the setting, and rows whose standing payment is for an erased family's invoice. `assign` to an erased family blanks at once.

**15.** Table `money_hold` (at most one row). CLI command `hold-reminders` sets it; `restore.sh` runs it (`compose run --rm -T --no-deps billing python -m app.cli hold-reminders`) after the swap and before `restore-finished`, so a failure keeps the restore unfinished. While held: `unpaid_job` does nothing that tells or blocks (lifting a block is still published); `refresh_block` never newly blocks. Cleared at the end of a successful `load_statement` and by `POST /hold/clear`; `GET /hold` -> `{since}`. Banner with button (asks first) on Banka and Neuhrazené.

**16.** School `GET /internal/months/{YYYY-MM}` (service): same refusals and shape as close, locks nothing. `pay.close` asks it first, checks rates, only then POSTs close (keep the check after it too). Months already locked by the old behaviour close normally once the rate is set.

**18/19.** Add `trial_invitation`, `lesson_moved` to `CHOICES["email"]`, API model and parent screen. SMS: not queued if `clock.now() >= starts_at`; else `expires_at = starts_at`.

**21.** School publishes `school.term_changed` `{term_id, year_name, number, start, end, version}` when its state differs from the last published (columns on `terms`), from year create/update and from the hourly job (backfill). Billing keeps a `terms` projection (no family data: `OTHER_TABLES`); `terms()` is the union with enrolment-derived ones (projection wins for dates); `plan_term` 404s only for a term in neither. Renting rules unchanged.

**22.** `school.refund_due` gains `enrolment_id`; `add_credit` uses `term_price // lessons_total` of that enrolment's course line when there is one.

**23.** Billing stores `end_date` from `school.enrolment_changed` (absent = null). Candidates: not yet on a line and (active, or ended with `end_date`). `lessons_billable` already stops before `end_date`. `mark_left` sets `end_date` on each enrolment it ends: today, or tomorrow if today's lesson of it has started; an earlier existing one stays. Consequence, same as A26: no money back for lessons dated from that day (record in PRD). Migration 0008 gives already-ended enrolments of families still marked left (not erased, no end date) the Prague date of `left_at`.

**24.** The services cannot see `data/backups`, so the backup tool also marks the databases: `COMMENT ON DATABASE ... IS 'songthrush:unfinished-restore'` on all live and `_restore` databases before the first swap; cleared where today the marker file is removed (swap-back of a first try, and `restore-finished`, which clears comments before the file). `create_app` lifespan raises on a marked database, before migrations; `/health` answers 503 on one. CLI commands are not blocked (restore uses them). `make_backup` refuses every kind but before-restore while the file exists, and removes nothing; `health` reports it. `restore.sh` takes a lock directory (`.restore.lock` in the repository root, holding its PID; git-ignored) before touching anything but listing, released on exit.

**28.** `school.enrolment_changed` gains `instrument` (only for individual courses). Messages `enrolments.instrument`, `bulk_emails.instrument`; target `{to: "instrument", instrument: code}`; `/bulk/targets` adds `instruments` (codes with current pupils); web shows their Czech names.

**29.** `POST /me/password` `{current, password}` (office, director, teacher); failed attempts count against the password sign-in limit of the account's email and address; on success end all sessions and start a new one for this browser. Screen "Změna hesla" linked in the three staff areas.

**S1.** Settings `school_address`, `school_company_id` (default empty); columns on `invoices` (default ''); in document, `billing.invoice_issued` and the mail when set.

**S4.** Mail with `total == 0`: says nothing is to be paid, omits how-to-pay; web hides the payment block.

## Verification

Docker runs only outside the sandbox, one command at a time, never two test runs at once. SANDBOX RULE (verbatim, binding for everyone working on this plan): dangerouslyDisableSandbox: true is allowed ONLY for a single command of exactly the form
`DOCKER_CONFIG=/private/tmp/claude-501/s/018429252983/scratchpad/dcfg COMPOSE_PROJECT_NAME=songthrush-bmad GATEWAY_PORT=38080 <docker ...|scripts/...sh ...>`
with no pipes, redirects, loops, heredocs, `;` or `&&`. No `docker ps`/`docker compose ls` that lists other projects (here the CLI talks to Podman). No headless browser, package install or file editing outside the sandbox. To exercise the running stack, write the script file in the sandbox and run it inside your own project's containers. Never touch anything outside project songthrush-bmad, never prune, never --remove-orphans, never read ~/.docker or other worktrees. data/backups holds files left by earlier runs: do not delete them. When done, `docker compose down -v`. Stay inside this checkout.

**Commands** (prefix each with the variables above):
- `scripts/test.sh` -- expected: all suites pass
- `scripts/test.sh e2e` -- expected: passes
- `docker compose down -v` -- afterwards

Commit when done (repo rule), never push.

## Auto Run Result

Status: built

**Summary.** Audit batch B is fixed: findings 2, 7, 11, 14, 15, 16, 18, 19 (messages part), 21, 22, 23, 24, 28, 29, S1 and S4, each with tests carrying its number; web screens, a go-live list in README, PRD A32-A42 and the spine. S2 is real only before invoicing and is fixed by finding 23. S4 is real and fixed.

**Files changed**
- `services/billing/**` -- migration `0005`; cards off, rental delete, bank-word cleanup, reminder hold, terms projection, money back from the invoice, ended places, rate check before the month lock, school details.
- `services/school/**` -- migration `0008`; `school.term_changed`, end date on leaving, `enrolment_id` in refunds, instrument in enrolment event, month preview.
- `services/messages/**` -- migration `0005`; notice choices, expiring same-day SMS, instrument audience, invoice texts.
- `services/identity/**` -- staff change their own password.
- `libs/common`, `ops/backup`, `scripts/restore.sh` -- unfinished-restore marks, restore lock, hold step.
- `web/src/**` -- screens and cs/en texts.
- `compose.yaml`, `.env.example`, `.gitignore`, `deploy/k8s` -- new settings and the lock directory.
- `README.md`, PRD, architecture spine -- go-live list and changed behaviour.

**Review.** One quick pass. Patched: 1 medium, 3 low. Deferred: none. Rejected: 1 low (a family marked left twice on the old code before the upgrade, see triage log). Follow-up review recommended: false.

**Verification (2026-12-03, after the patches)**
- `scripts/test.sh`: all passed in one run -- common 35, identity 56, school 310, billing 218, messages 141, web 152, gateway 9, backup 35.
- `scripts/test.sh e2e`: 9 passed.
- `docker compose down -v` for `compose.yaml` and `compose.test.yaml`.

**Not verified / residual risks**
- No running stack with data was upgraded from the baseline: the republish by `sync-lessons` after the upgrade, and billing's charge from it, are untested end to end. Messages `0005` has no upgrade-with-data test.
- New tests were not each run against the unchanged code (S2 and S4 were).
- No browser check of the new screens; `deploy/k8s` not applied to a cluster; `restore.sh` tested only against a fake `docker`.
- A month locked by the old code with a rate still missing stays locked until the rate is set, although README says a missing rate locks nothing.
- After the upgrade the office should check the first invoice preview: places ended earlier and never invoiced now appear.
