---
title: 'The director sees the numbers, families control their data, and concerts are planned'
type: feature
ticket: '8'
created: '2026-12-03'
status: built
baseline_revision: 'd8a040191a3dbe14785f7ce79b687f3f0df13fac'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-numbers-data-concerts.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** The director has no numbers, families can neither download nor lose their data, and concerts are planned outside the system.

**Approach:** Add the director/office numbers, a parent's zip export and the one-year erasure across identity, school, billing, messages, the outbox tables, the event stream and the outbox files, and concert planning in school's timetable. The story file's requirements 1-5, IDEA.md "The director's numbers", "Personal data", "Later: concerts" and PRD A20, A23, A24 are binding.

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and conventions; extensions go into the spine, same commit.
- The exporting family is the token's `family_id`, never a request value. Export and erasure select rows by `family_id` (or ids reached from it); any match by address or name must exclude what another family also uses. Never another family's data, never tokens, hashes or link URLs.
- Every table and file that holds family data is covered by export and erasure; each service has a test that fails when a new table is not classified.
- Erasure is idempotent, cannot be undone by a late, redelivered or replayed event, and skips a family not `left` at the moment it runs.
- Invoices and lines stay (10 years), still immutable until then. Closed months and lesson history keep their rows (INV-3).
- Concert writes run under `timetable.lock`; lessons are cancelled only through `lessons.cancel`.
- Parent: own family only. Teacher: only concerts they are in. Office includes director. Staff screens Czech, parent screens cs and en, phone-usable, destructive actions ask first, every new error code has both texts.

**Never:** e2e, seed, backups, k8s, README (ticket 9); gateway change; new Python or npm dependency; editing a concert (cancel and plan again); erasing teachers or staff; a stream age or size limit.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Numbers | term, a week | distinct students per instrument and group course; waiting count for each of 7 instruments and 7 groups; each room booked/open minutes of the week (holidays and breaks open 0, booked clipped to opening); teacher minutes per month of the term (started, not cancelled lessons); per course held, excused, not excused, cancelled | unknown term 404 `term_not_found`; no terms: empty |
| Unpaid numbers | invoices of any age | every unpaid invoice and the total owed | teacher/parent 403 |
| Export | signed-in parent | zip with identity.json, school.json, billing.json, messages.json of that family only | a service unreachable: 503 `service_unavailable`, no partial file; staff 403; erased family 404 |
| Erasure due | left, `left_at` date + 1 year <= today | school data blanked or deleted, `school.family_erased` published once; other three services erase on it; outbox rows, stream messages, outbox files of that family gone | - |
| Not due / returned | left 364 days, or marked returned, or left again recently | untouched | - |
| Repeated | job twice, event redelivered, event with new id | nothing more changes, no error | - |
| Late event | family_changed, enrolment_changed, refund_due, a notification after erasure | dropped; no data returns, no endless retry | - |
| Other family | shares a lesson, a concert, a past email address | every row, file and event of it unchanged | - |
| Ten years | erased family, invoice issued > 10 years ago | invoice, lines, payments deleted | younger invoice or active family: delete refused by trigger / not attempted |
| Concert preview | date, start, minutes, hall, program | the clashing scheduled lessons (hall overlap; program teacher, incl. 30 min between buildings) and open make-up times | not a hall 422 `room_not_suitable`; past 422 `date_in_past`; other concert or trial 409 `room_busy`/`teacher_busy`; clashing lesson already started 409 `lesson_started`; student of a left family 409 `family_left` |
| Plan concert | same plus the previewed lesson ids | concert stored, lessons cancelled "by school", make-up times withdrawn, families told | ids differ from now: 409 `concert_changed`, nothing written |
| After planning | trial, make-up time, moved lesson over it; weekly offer across it | single dates refused; weekly allowed, its lesson on that date is made cancelled by school | `room_busy`/`teacher_busy` |
| Cancel concert | planned, future | bookings released; lessons stay cancelled and the answer lists them | unknown 404 `concert_not_found`; already cancelled 409 `concert_cancelled`; started 422 `date_in_past` |
| Program | parent of a performer; teacher in it; others | they see the whole program; others see nothing | - |

</intent-contract>

## Code Map

Common (`libs/common/songthrush_common/`)
- `outbox.py` -- `OutboxMessage(type, data JSONB, published_at)`; add per-family read and removal here. Family data in events is under `data.family_id` or `data.families[].family_id`.
- `events.py` -- stream `SONGTHRUSH`, `Envelope.from_bytes`; add stream clearing (nats-py `stream_info`, `get_msg`, `delete_msg`, which erases securely). `worker.py` shows connecting. Tests in `libs/common/tests/test_events.py` use a real NATS (`TEST_NATS_URL`).
- `client.ServiceClient`, `auth.require_service`, `db.advisory_xact_lock`, `clock`, `migrations.create_outbox_inbox` (frozen), `testing`.

identity: `models.py` (`accounts` parent has `family_id`; `sessions`, `signin_links` cascade; `rate_events.key` = `link:email:<e>` / `password:email:<e>`), `handlers.family_changed` creates accounts, `api.py` publishes `identity.signin_link_requested` (email, name, url; no family_id today), `jobs.cleanup`.

school: `models.py`, `migrations/versions/0003_joining.py` (families check constraints), `0004_lessons.py`. Family data: `families`, `students`, `applications` (times, experience, days), `trials`, `offers`, `enrolments.published` (holds student_name), `lesson_students` (mark, note, excused_at), `refunds`, `confirmations`, `family_blocks`, outbox. `enrolments.application_id` is not null. `timetable.py` (`_bookings`, `place`, `clashing_dates`, `too_close`, `overlaps`), `lessons.py` (`cancel`, `_add_missing`, `sync`, `_sync_where`, `family_refs`), `makeups.refunds_due`, `reenrolment.py`, `joining.py` (`publish_family`, `application_rows`), `office_api.py` (`mark_left`, `mark_returned`, `_family`, `search_families`, `list_applications`), `family_api._family`, `lessons_api.py` (`/teaching/students`), `handlers.family_block_changed`, `jobs.JOBS` (tests import it), `config.py`, `main.py`, `cli.py`, `rules.public_holidays`/`teaching_dates`.

billing: `models.py`, `handlers.py` (`family_changed`, `enrolment_changed`, `refund_due`), `payments.py` (`lock`, `unpaid_invoices`, `unpaid_job`, `refresh_block`, `bank_rows`), `invoicing.py` (`plan_term`, `waiting_credits`, `rentals_due`, `add_credit`, `credit_rows`, `invoices`), `instruments.py` (`family_rentals`), `rules.row_identities` (sha256, so blanking row fields keeps re-upload idempotent), `migrations/versions/0002_money.py` (`refuse_invoice_change` trigger), `jobs.JOBS`, `api.py`. `invoice_lines.rental_id` references `rentals`.

messages: `models.py` (`contacts`, `enrolments`, `switched_off`, `messages`, `bulk_emails` office texts only), `handlers.subscriptions(public_url)` (signature will need the senders; `main.py`, test conftest), `delivery.message_id` (sign-in link ids computed with family None: keep), `email.py`/`sms.py` (`<outbox>/{email,sms}/<stamp>-<id>.{eml,txt}`, temp `.<name>.tmp`), `api.py`.

web: `App.tsx`, `areas/{director/DirectorArea,office/OfficeArea,family/FamilyArea,teacher/TeacherArea}.tsx`, `api/{client,school,billing}.ts`, `i18n/{cs,en}.ts`, `test/server.tsx`, `test/messages.test.tsx` (style). A download is a plain `<a href="/api/school/family/export">`.

`compose.yaml` -- school env gets the three URLs.

## Tasks & Acceptance

**Execution:** (slice 1 is the tracer: one family erased and exported through all four services; then concerts; numbers; web)
- [x] `libs/common/songthrush_common/{erasure,outbox,events}.py`, `libs/common/tests/` -- tombstone `erased_families` with per-family lock; read/remove a family's outbox events (redact `families[]`); clear stream messages
- [x] `services/identity/{app,migrations,tests}` -- consume `school.family_erased`, ignore later family_changed, `GET /internal/families/{id}/export`, `family_id` on the sign-in link event
- [x] `services/messages/{app,migrations,tests}` -- consume erasure, delete rows and files, drop late events, export, sign-in rows keep `family_id`
- [x] `services/billing/{app,migrations,tests}` -- consume erasure, export, planning/reminders/credits skip erased, ten-year purge job and trigger, `GET /numbers/unpaid`
- [x] `services/school/{app,migrations,tests}` -- `erase-families` and `clear-stream` jobs, erased families hidden and never re-synced, `GET /family/export` (zip), `compose.yaml`
- [x] `services/school/{app,migrations,tests}` -- concerts: tables, occupancy, preview/plan/cancel/read endpoints, cancelled lessons on later syncs
- [x] `services/school/{app,tests}` -- `GET /numbers`
- [x] `web/src/` -- numbers (office, director), concerts (office; parent and teacher programs), data download for parents, texts, screen tests
- [x] arch spine -- section "Numbers, personal data and concerts (set by story 8)", Contract Index, sync calls
- [x] `tickets.py note` for entry 9

**Acceptance Criteria:**
- Given a director with data of the term, when they open Čísla, then every number of story requirement 1 is shown; the office sees the same screen.
- Given a parent of a family with lessons, an invoice, a rental and messages, when they press download, then one zip arrives whose four files name their children and nobody else's.
- Given a family marked left over a year ago, when the daily jobs run, then within a minute its parent cannot sign in, its name, email, phone, address, children's names and notes are in no table (invoices and their lines excepted), no stream message and no outbox file, and a second family is unchanged.
- Given a lesson tonight in the hall or with a performing teacher, when the office previews and plans a concert over it, then the lesson shows cancelled by the school, the family gets the cancellation email, and the parent of a performer sees the program.

## Implementation Notes

- The download's file name carries the date (`songthrush-data-<date>.zip`).
- `test-school` now depends on `test-nats` (the `clear-stream` test uses a real stream).
- Billing also hides an erased family's amounts of money back from the office list (repaid: 404).
- The export keeps the texts of messages that are not sign-in links, with their ordinary page links.
- Marking a family left does not take its child out of a planned concert's program.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass

- verdicts: 5 findings — high 1, medium 2, low 1, false 1, maybe-false 0
- findings:
  - `[high]` `[patch]` A bank row was blanked whenever its symbol named an erased family's invoice (upload and recording), which could destroy another family's mistyped payment's name and message -- confirmed. Fixed: a row is blanked at upload only if it pays that invoice by itself (symbol, full amount, not already paid); blanking removed from `record`; billing test for unmatched upload, assign and undo; spine rule made exact.
  - `[medium]` `[patch]` Group members added to a lesson on a concert evening after the first member were not told it is cancelled -- confirmed. Fixed: `lessons._join` publishes `school.lesson_cancelled` naming that family only (helper `_tell_cancelled`); school test.
  - `[false]` `[reject]` 30 minutes between `erase-families` (03:00) and `clear-stream` (03:30) -- the acceptance criterion presumes the daily jobs have run, which includes `clear-stream`; within a minute of it the stream is clear.
  - `[medium]` `[patch]` `lessons.cancel` wrote a note onto an erased child's lesson row -- confirmed. Fixed: erased students are skipped as in `mark`; school test.
  - `[low]` `[reject]` A failed download through the plain link shows raw JSON -- only when a service is down or the session expired; handling it needs fetch and blob error handling, and the plan prescribes a plain link.

## Design Notes

**Tombstone.** `songthrush_common.erasure`: `erased(session, family_id) -> bool` and `mark_erased(session, family_id)`, both first taking `advisory_xact_lock("erasure:<id>")`, so an erasure and a concurrent handler cannot interleave. Every handler or endpoint-independent job that writes family data asks first. Tables `erased_families(family_id pk, erased_at)` in identity, billing, messages; school uses `families.erased_at` (and `stream_cleared_at`). Lock order in billing: `payments.lock`, then the family lock. Sort ids when locking several.

**Outbox and stream.** At erasure each publisher deletes its own outbox rows of the family (not `school.family_erased`) and removes the family from `families[]`. school's daily `clear-stream` job (also CLI) deletes stream messages whose `family_id` or `families[]` names an erased family, and every sign-in link message past `expires_at` (they carry email and URL; no matching by address). `stream_cleared_at` is set only by a pass at least a day after erasure. Whole multi-family messages go; they are long consumed.

**school erasure.** Keep skeleton rows so lessons, pay and statistics stay: `families` (names, phone, address empty; email `erased-<id>@invalid`; status left), `students` (name `(smazáno)`, birth_date 1900-01-01, consent false), `enrolments` (published null, status ended), applications referenced by enrolments (days, times, experience emptied). Delete other applications, trials, offers, confirmations, family_blocks, concert program entries; blank `lesson_students.note` and `excused_at`. `refunds` hold ids and amounts only: kept. Erased families are not listed, found, synced, refunded or returnable (404). One school year = calendar anniversary of the Prague date of `left_at` (29.2 -> 1.3).

**billing erasure.** Delete projections `families`, `enrolments`, `family_blocks`; blank `student_name` and notes on rentals (delete returned ones no line references; an open one stays so the instrument stays accounted for), `credits.student_name`, `credit_uses.note`. Bank rows: blank `account_name`, `message`, `note` on rows with an active payment to the family's invoices, and on rows paying nothing whose symbol is one of its invoices and whose account name has the same words (no case, accents, order) as a name of that family. Export uses the same selection. `card_payments`, `payments` hold no personal fields. Erased families get no invoice, reminder, block event or waiting credit.

**Ten years.** Job `purge-invoices`: `SET LOCAL songthrush.purge_before` (`set_config(..., true)`) to today minus 10 years; the new trigger allows DELETE only of an invoice (or its line) issued before it.

**messages.** Rows by `family_id`; sign-in rows without one (older) by an address the family used and no other contact or family's message uses. Delete rows first (waits for a sending transaction), then the files by id via `EmailSender.erase(id)`/`SmsSender.erase(id)`, then commit.

**Export.** school `GET /family/export` calls the three `/internal/families/{id}/export` (`IDENTITY_URL`, `BILLING_URL`, `MESSAGES_URL`) with no transaction open and zips with `zipfile`; each file maps a table or `events` to its rows.

**Concerts.** `concerts(date, starts_at, minutes (UI default 120), room_id (a hall), title, status planned|cancelled)`, `concert_items(concert, position, student, piece, teacher)`, `concert_cancellations(concert, lesson)`. Hall and each program teacher are bookings; no opening-hours or availability check. A placement of one date meets concerts as clashes; a weekly one ignores them. `lessons._add_missing` makes the lesson on a concert date and cancels it at once with `lessons.cancel`. Performers' other lessons are not cancelled (only hall and teachers). Office sees each performer's photo consent.

**Endpoints** (school, "office" includes director): office `POST /concerts/preview`, `POST /concerts` (`cancel_lesson_ids`), `POST /concerts/{id}/cancel`, `GET /concerts/options`; `GET /concerts` office (all) and teacher (own, upcoming); parent `GET /family/concerts`; office `GET /numbers?term_id=&week=`. billing office `GET /numbers/unpaid`.

## Verification

**Commands:** (one at a time)
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy, migrations apply on the existing volumes
- walk script run inside a project container, through the gateway -- expected: numbers, concert over a lesson with its email, parent zip with only own data, a family left with a moved clock erased in all four databases, stream and outbox files while another stays
- `docker compose down`

## Auto Run Result

Status: built

**Summary.** Director and office numbers (and unpaid invoices), a parent's zip export of the four services' data, erasure one year after a family left (four databases, outbox tables, event stream, outbox files; invoices kept ten years), and concert planning that cancels clashing lessons.

**Files changed**
- `libs/common/songthrush_common/{erasure,outbox,events}.py`, `libs/common/tests/test_erasure.py` -- tombstones, outbox clean-up per family, stream message deletion.
- `services/identity/{app,migrations,tests}` -- erasure, export, `family_id` on the sign-in link event.
- `services/messages/{app,migrations,tests}` -- erasure of rows and outbox files, export, late events dropped.
- `services/billing/{app,migrations,tests}` -- erasure, export, ten-year purge job and trigger, unpaid numbers.
- `services/school/{app,migrations,tests}` -- `erase-families` and `clear-stream` jobs, export zip, concerts, numbers.
- `web/src/` -- numbers and concert screens, concert programs, data download, cs and en texts, screen tests.
- `compose.yaml`, `compose.test.yaml`, `.env.example` -- the three service URLs for school; NATS for school tests.
- Architecture spine -- section for story 8, contract changes.
- `tickets/story-operations-and-handover.md` -- note for entry 9.

**Review** (one `quick` pass): patched high 1, medium 2, low 0; deferred none. Rejected: the 30 minutes between the two daily jobs (false: both are "the daily jobs"); raw JSON on a failed download (low: only on an outage or expired session, fix is more than a direct correction).

**Follow-up review recommended: true.** A high finding was patched and the changed bank row rule was not reviewed again: an unmatched or hand-assigned payment on an erased family's invoice, uploaded after erasure, now keeps its account name and message.

**Verification** (after the patches)
- `scripts/test.sh` -- all passed: common 34, identity 50, school 243, billing 188, messages 118, web 126, gateway.
- `docker compose up -d --build --wait` -- all healthy on the existing volumes.
- Walk through the gateway from inside the project's containers -- numbers; a concert over a lesson with its cancellation email; each parent's zip holds only their own data; a family with its leaving date moved back, after `erase-families` and `clear-stream`, is in no outbox file, in no checked table of the four databases (invoices and lines excluded) and in the stream only as `school.family_erased`; the other family remains. One exception, caused by the walk itself: its sign-in request for the erased address, made after erasure, left a `rate_events` row (as for any unknown address; the identity cleanup job removes it after the rate window), so that table was excluded from the identity re-check.
- `docker compose down` -- done.
- Not done: no browser check of the screens, no linter; bank rows and the ten-year purge are covered by tests, not by the walk.

**Residual risks and points for the owner**
- Billing also hides an erased family's amounts of money back, including unused waiting ones; marking one repaid returns 404.
- The export keeps the texts of messages that are not sign-in links.
- Unmatched bank rows without a symbol of the family's invoices cannot be attributed: neither exported nor erased.
- Outbox files written before story 7 (no message row) are not removed.
- School keeps nameless skeleton rows; invoice student ids can link to them while the invoices live.
- Stream clearing deletes whole messages, also ones that name other families.
- Marking a family left does not remove the child from a planned concert.
- Concerts are not checked against opening hours or availability; performers' other lessons are not cancelled.
- Enrolling back-dated onto a past concert date cancels that lesson and sends the email.
- The Czech `outside_hours` text reads oddly for a concert past midnight; a failed download shows raw JSON.
- Restoring an old backup can bring erased data back (entry 9).
- Reviewer and implementer ran as background subagents (no blocking launch available), awaited before proceeding.
