---
title: 'Parents get the messages they chose and the office can write to them'
type: feature
ticket: '7'
created: '2026-12-03'
status: built
baseline_revision: 'f24796796711f8ecd98804f3e692d1fa0eb9a38a'
route: 'full'
route_source: 'auto'
risk: 'medium'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-messages.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** school and billing publish events that nobody turns into messages (only the sign-in link and trial invitation are written), parents cannot choose, and the office cannot write to families or see what was sent.

**Approach:** In `messages`, turn every Contract Index event into a stored message in the family's language, deliver it through `EmailSender`/`SmsSender` with retry, and add parents' choices, bulk email, the sent log and their screens. The story file's requirements 1-5, IDEA.md "Messages" and "Languages", PRD A21, A22, D3 are binding.

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and conventions; extensions go into the spine, same commit.
- Every message is a row of `messages` first; one job delivers it. Row id = uuid5(event or bulk id, channel + family) so nothing is ever queued or written twice.
- A21: only these can be switched off: email place_offer, lesson_cancellation, makeup_booking, announcement; SMS lesson_cancellation. Invoices, reminders, sign-in links, and (not listed by A21) trial invitations and moved lessons always go.
- A sign-in link's body (it holds the token) never appears in an API answer or a log line, and is erased from the row once sent or expired.
- Typed values from events are put on one line; domain rules and texts are pure functions in `app/rules.py` with direct tests.
- Parent: own family only. Office includes director. Teachers: nothing in messages.
- Staff screens Czech, parent screens cs and en, phone-usable, bulk send asks first, every new error code has both texts.

**Never:** real transport; consuming `school.family_erased`, export or erasure (ticket 8); concerts (8); e2e, seed, backups, k8s, README (9). No gateway change, no new Python or npm dependency, no change to school.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Events | place_offered, trial_invited, invoice_issued, reminder_due, lesson_cancelled, lesson_moved, makeup_booked, signin_link_requested | one email per family per event, cs or en | contact not yet known: event retried, nothing queued |
| Same-day cancel | `same_day` true, family has phone | email and one SMS file | no phone: email only; `same_day` false: no SMS |
| Siblings in one lesson | families[] names one family twice | one email (and SMS) naming both children | - |
| Redelivery | same event again, also after inbox loss | no second message or file | - |
| Invoice wording | lines course, discount, money_back, rent, deposit | each worded in the family's language, total, due date, variable symbol, account, link | account fields missing (old event): account left out |
| Switched off | family switched a category off | that message is not queued; always-go ones still are | - |
| Sender fails | send raises | row stays queued, tried again after 1, 2, 4 ... 60 s; other messages go | never given up, except a sign-in link past `expires_at` -> `expired` |
| Preview | target school / teacher / course | counts: recipients, of them English, opted out | unknown or empty target: 0 |
| Who is targeted | families with an active enrolment (of that teacher / course) in a term not ended; family not left | each family once, whatever the number of children | - |
| Bulk send | id, target, subject_cs, body_cs, subject_en?, body_en? | one email per recipient family in its language; opted-out skipped | no recipients 409 `no_recipients`; English recipients without English text 422 `english_text_missing` |
| Bulk repeated | same id again, also concurrently | same answer, nothing new | - |
| Log | office opens it | newest first: when queued and sent, channel, kind, name, address, subject, body, state; search; older pages | sign-in link body null |
| Choices | parent GET/PUT | own family's five switches, all on by default | extra or missing field 422; account without family 404 `family_not_found` |
| Access | anonymous, teacher, parent on office routes; staff on parent routes | 401 / 403 | - |

</intent-contract>

## Code Map

- `services/messages/app/handlers.py` -- `family_changed` (add phone, family name, status), `trial_invited`, `signin_link_requested` send directly today; `subscriptions(sender, public_url)` -> handlers now only queue. `ContactMissing` stays.
- `services/messages/app/email.py` -- `Email`, `EmailSender`, `FileEmailSender` (atomic, idempotent by id), `make_sender`. Keep; add `sms.py` of the same shape (`<outbox>/sms/<stamp>-<id>.txt`).
- `services/messages/app/{rules,models,api,jobs,main,config,cli}.py` -- `rules._line`, `_WEEKDAYS`; `api.router` empty; `JOBS` empty (`main`/`cli` must get a job bound to the senders).
- `services/messages/entrypoint.sh` -- already makes `/outbox/sms`.
- `services/messages/migrations/versions/0002_contacts.py` -- style; add `0003_messages.py`.
- `services/messages/tests/{conftest,test_signin_link,test_trial}.py` -- expect a file on delivery; they now also run the delivery.
- `libs/common/songthrush_common` -- read only: `scheduler.Job(every=)`, `consumer.retry_delay`, `outbox`, `auth.require/public`, `db.{SessionDep,advisory_xact_lock}`, `errors.ApiError`, `testing`, `clock`.
- `services/billing/app/invoicing.py:~400 _publish_issued`, `app/payments.py:~100 unpaid_job` -- events lack the account: add `account_name`, `account_number` from the invoice row; `billing/tests/test_invoices.py:~78` and `test_payments.py:~278` assert whole events.
- Event shapes: spine Contract Index; publishers `school/app/{office_api,lessons,lessons_api,makeups}.py`, `lessons._publish_if_changed` (`enrolment_changed`; `course_name_cs` may be missing in old ones), `identity/app/service.announce`.
- `compose.yaml` (messages env), `.env.example` -- add `SMS_SENDER`.
- `web/src/{api/billing.ts (style),api/client.ts,areas/office/OfficeArea.tsx,areas/family/FamilyArea.tsx,components/*,areas/joining/fields.tsx,i18n/{cs,en}.ts,test/server.tsx,test/instruments.test.tsx (style)}`.
- `services/billing/tests/test_access.py` -- pattern: every route against every role.

## Tasks & Acceptance

**Execution:** (first slice: place_offered -> queued row -> delivery job -> file -> log API; then widen)
- [x] `services/messages/migrations/versions/0003_messages.py`, `app/models.py` -- contacts + phone, family_name, status; enrolments and teachers projections; `switched_off`; `messages`; `bulk_emails`
- [x] `services/messages/app/{sms,delivery}.py`, `jobs.py`, `main.py`, `cli.py`, `config.py` -- SmsSender, queue and delivery job with retry
- [x] `services/messages/app/rules.py` -- pure: choices, retry/expiry, money and date formats, every text cs and en, recipient selection
- [x] `services/messages/app/handlers.py` -- all events and projections
- [x] `services/messages/app/api.py` -- bulk targets/preview/send, log, parent choices
- [x] `services/messages/tests/` -- every matrix row, real concurrent bulk send, every route against every role
- [x] `services/billing/app/{invoicing,payments}.py`, tests -- account in the two events
- [x] `compose.yaml`, `.env.example` -- `SMS_SENDER`
- [x] `web/src/` -- office bulk email and sent log, parent choices, `api/messages.ts`, nav, i18n, screen tests
- [x] arch spine -- section "Messages (set by story 7)", Contract Index (account fields; messages consumes account_changed, enrolment_changed)
- [x] `tickets.py note` for entries 8 and 9

**Acceptance Criteria:**
- Given an English family offered a place, when the event arrives, then within seconds one English `.eml` is in `data/outbox/email/` and the office log shows to whom and when.
- Given a parent who switched off lesson cancellation emails but not SMS, when a lesson is cancelled the same day, then only the SMS file appears; an invoice email still arrives.
- Given a teacher with students in three families, one with two children, when the office previews and sends to that teacher's parents, then the preview says 3 and exactly 3 emails appear.

## Implementation Notes

- Added beside the planned files: `app/choices.py` (stored switches). The log's search also matches the contact's family name.
- Preview `recipients` and `english` count those who would get the email; `opted_out` is counted separately. An unchosen teacher or course counts 0.
- Verified 2026-12-03: `scripts/test.sh` all suites pass; compose up healthy on the existing volumes (messages at revision 0003); walk through the gateway passed.
- Existing volumes: the new consumers replay the whole stream, so past offers, cancellations and invoices are written to the outbox once on upgrade; contacts stored before `0003` have no phone until the family changes again.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 3 findings — high 0, medium 0, low 3, false 0, maybe-false 0
- findings:
  - `[low]` `[reject]` Contacts stored before `0003` have no phone, so no same-day SMS until the family changes — real only on volumes that already held families; nothing is deployed (PRD non-goal) and a clean checkout is unaffected; a backfill needs a school republish or consumer and inbox surgery, more than a direct correction.
  - `[low]` `[reject]` On those volumes the new consumers replay the whole stream and write old messages once — same condition: no installation exists to upgrade and the senders only write files; a cut-off by event age would be a new rule that could drop a message that is really due.
  - `[low]` `[patch]` "Older messages" could append newer rows below older ones — the sent log now sorts the merged list by `queued_at`; screen test added.

## Design Notes

**Tables.** `messages(id, channel email|sms, kind, family_id null, to_name, to_address, subject, body, created_at (event time; file name), expires_at null, status queued|sent|expired, attempts, next_attempt_at, sent_at)`; insert on conflict do nothing. `switched_off(family_id, channel, category)`. `enrolments(enrolment_id, family_id, teacher_id, course_id, course_name_cs, term_end, status, version)`, `teachers(id, name, version)`, both by higher version. `bulk_emails(id, target, target_id, texts, sent_by, sent_at, recipients)`.

**Delivery.** Job `send` (`every` 1 s, also `python -m app.cli send`): due queued rows `FOR UPDATE SKIP LOCKED`, bounded batch, oldest due first; a raise is caught per row, logged by exception type only, `next_attempt_at = now + retry_delay(attempts)`.

**API** (behind `/api/messages`): office `GET /bulk/targets` -> `{teachers:[{id,name}], courses:[{id,name}]}` (only with current students), `POST /bulk/preview {to, target_id?}` -> `{recipients, english, opted_out}`, `POST /bulk {id, to, target_id?, subject_cs, body_cs, subject_en?, body_en?}` -> `{recipients}` (under an advisory lock on id), `GET /log?q=&offset=` -> `{items, more}`; parent `GET`/`PUT /family/preferences` `{email:{place_offer,lesson_cancellation,makeup_booking,announcement}, sms:{lesson_cancellation}}`. Subject at most 200, body 10000 characters. A bulk email ends with a line linking to `/family/messages`.

**Choices checked when queueing**, not at delivery.

## Verification

**Commands:** (one at a time)
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` -- expected: all healthy, migrations apply on the existing volumes
- walk script through the gateway, run inside a project container -- expected: offer email, parent switches, same-day cancellation SMS, bulk preview and send, log, role refusals, files in the outbox

## Auto Run Result

Status: built

**Summary.** `messages` turns every Contract Index event into a stored message in the family's language and delivers it through `EmailSender` or `SmsSender` with retry; a same-day cancellation adds an SMS. Parents choose per A21, the office previews and sends bulk email and reads the sent log.

**Files changed.**
- `services/messages/app/{handlers,rules,delivery,sms,choices,api,models,jobs,main,cli,config}.py`, `migrations/versions/0003_messages.py` -- events, texts, queue and delivery, providers, endpoints, tables.
- `services/messages/tests/` -- events, delivery, bulk, log and choices, rules, access.
- `services/billing/app/{invoicing,payments}.py` and tests -- the school account in `invoice_issued` and `reminder_due`.
- `web/src/` -- bulk email, sent log, parent choices, API client, texts, screen tests.
- `compose.yaml`, `.env.example` -- `SMS_SENDER`.
- Architecture spine -- "Messages (set by story 7)", Contract Index.
- `tickets/story-{numbers-data-concerts,operations-and-handover}.md` -- one note each.

**Review (quick).** 3 findings, all low: 1 patched, 0 deferred, 2 rejected (reasons in the triage log).

**Follow-up review recommended:** no (patched: high 0, medium 0, low 1).

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 209, billing 174, messages 110, web 117 (with typecheck), gateway 7 -- all passed.
- `docker compose up -d --build --wait`: all healthy on the existing volumes; then `docker compose down`.
- Walk through the gateway, run inside the `messages` container: English offer email in 0.8 s and in the log; same-day cancellation with email switched off gave only the SMS; invoice email with account; teacher preview 3 and exactly 3 emails, also after a resend; role refusals; no delivered sign-in link keeps its body -- passed.

**Residual risks and points for the owners.**
- No browser was used: layout and phone use are unverified. No linter was run.
- Choices made headless: trial invitations and moved lessons always go (A21 does not list them); "whole school" means parents of current students, not applicants, so between school years with no re-enrolment it reaches nobody; English bulk text is required when a recipient reads English.
- On volumes older than this story, past events are written to the outbox once, and families get no SMS until their record changes. Settle this before any real transport.
- A failure of the whole `send` job delays delivery 5 minutes (shared scheduler).
- Export and erasure of messages data are not handled (ticket 8). `README.md` unchanged (ticket 9).
- The `songthrush-bmad` volumes hold walk data.
- Subagents ran in the background: the host offers no blocking launch.
