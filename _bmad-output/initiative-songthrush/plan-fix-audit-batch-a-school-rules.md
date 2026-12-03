---
title: 'Fix audit batch A: school rules'
type: bugfix
ticket: ''
created: '2026-12-03'
status: built
baseline_revision: '16b41a5c9f35309369a0aef89c61575ea1ebf58d'
route: 'full'
route_source: 'auto'
risk: 'high'
review: quick
review_source: pinned
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: true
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

**Problem:** The independent audit (`audit-2026-12-03.md`) found school rules that are missing or broken: findings 1, 3, 4, 5, 6, 8, 9, 10, 12, 13, 19 (school and web part), 20, 26, 27.

**Approach:** One coherent remediation of all fourteen, each with the "Required fix" and decision written in the audit table, with web screens (cs, and en where parents see them) and for each finding a test that fails without the fix. IDEA.md and PRD D1-D10 stay binding; where the audit amends a PRD answer (A12), amend the PRD.

## Boundaries & Constraints

**Always:**
- All fourteen findings are built; none is silently dropped.
- Changing or ending a placement never double-charges, never loses attendance history (marks, notes, excuses, cancelled lessons), never breaks a make-up entitlement or booking, never writes a lesson of a closed month or one that has started.
- Spine conventions (AD-5 outbox, AD-6 clock, AD-7 error codes with cs and en texts, AD-8 one placement module under `timetable.lock`, privacy table sets, month locks). Update the spine (entities, events, endpoints, codes, rules) in the same commit.
- New schema comes as school migration `0007`; it must upgrade a database with data.

**Never:**
- Batch B or C work: findings 2, 7, 11, 14-18, 19's messages-delivery part, 21-25, 28, 29, S1-S4 (so billing code is not changed; no menu regrouping or filters).
- No billing amount changes caused by a placement change; no automatic money back when an enrolment ends (A6).
- No change of course, lesson length or price through a placement change.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Change weekly time from a date | Individual enrolment, Mondays; change to Wednesdays, other teacher and room, from a date | Same enrolment id; lessons before the effective date untouched; later ones follow the new slot, at most one per ISO week; `school.enrolment_changed` keeps `lessons_total`/`lessons_billable`/`term_price`; family gets one message | AD-8 codes (`teacher_busy`, `room_busy`, `student_busy`, `outside_availability`, ...) and nothing changes |
| Change keeps history | Lessons ahead include a parent excuse (with a booked make-up), a note, a school-cancelled one | Excused/noted lesson row keeps id, mark, note, booking; cancelled one stays as it is and its week gets no new lesson; entitlements unchanged | None |
| Change mid-week | One of the week's old or new day lies before the date (or has started) | That whole week keeps the old slot; effective date = next Monday, returned and shown | None left in term: 409 `no_lessons_left` |
| Change into closed month or past | `from` before today, or in a locked month, or after term end | Refused | 422 `change_date_invalid`, 409 `month_closed` |
| Group slot change | Group with members, from a date | Group and all active members follow, same rules; billing counts unchanged | Open offer or future trial on the group: 409 `group_has_offers` |
| End enrolment from a date | Active enrolment | Regular lessons from that date go (cancelled rows stay but give no make-up or money back); earlier lessons, entitlements and booked make-ups of earlier lessons stay; status `ended` once the date arrives; no credit | Invalid date: 422 `change_date_invalid` |
| Deactivated teacher | Teacher account inactive with lessons ahead | Office sees them flagged | None |
| Trials | Trial with a teacher | In office and teacher timetable and teacher pupil list; bulk cancel and a covering break cancel it and mail the family | Started trials stay |
| Clash while generating | A regular date clashes | Individual: lesson created cancelled by school (make-up / money back / message) and listed for office. Group with teacher/room clash: cancelled lesson, on to-move list. Group member busy elsewhere: listed only | None |
| Accept old offer | `start_date` past | Starts at max(start_date, today), tomorrow if today's lesson began | None left: 409 `no_lessons_left` |
| Teacher marks school-cancelled lesson | Teacher | Refused; office may restore and families are told | 409 `restore_office_only` |
| Excused make-up of cancelled lesson | Make-up marked `excused`, source cancelled by teacher/school | Entitlement returns (bookable again; money back at term end if unused). `attended`/`not_excused` use it. Excused-source make-ups unchanged | Re-mark back to used cancels a second booking still ahead, else 409 `makeup_booked` |
| Room/course/hours edit | Edit would make booked future lessons impossible | Refused with the list | 409 `change_blocked`, `params.lessons`, `params.total` |
| Re-enrolment age | Pupil outside group range at term start | Pending row shows problem; confirm refused | 422 `age_not_allowed` |
| Round opened | Office presses "write to families" | One email per family with a pending place, with the deadline | None to write: 409 `no_recipients` |
| Concert performer | Performer has a lesson with a teacher not in the program at that time | In preview; cancelled by school | Started: `lesson_started`; performer trial: `student_busy` |
| Edit concert | Change title, pieces, entries | Same checks and preview; newly clashing lessons cancelled | `concert_changed`, `concert_cancelled`, `date_in_past` |
| Bulk cancel on today | Some lessons already started, unmarked | Skipped by default and counted; cancelled only with `include_started`; no SMS for a started lesson (`same_day` false) | None |
| Trial into full group | Seats plus trials of that date >= min(size limit, room capacity) | Refused | 409 `group_full` |
| Overlapping break | Overlaps a break of the year | Refused | 409 `break_overlap` |
| Office excuses | Parent phones; lesson not started | `excused` if >= 24 h before else `not_excused`, same effects as the parent's | Same codes as the parent's excuse; teachers 403 |

</intent-contract>

## Code Map

Backend `services/school/app/`:
- `lessons.py` -- `sync` / `_add_missing` / `_join` / `_remove_free_days` / `_withdraw` / `_publish_if_changed`; `cancel` (the one cancel path), `_tell_cancelled`, `_tell_joiner`, `mark` / `_restore`, `sources` / `booking_of` / `_drop_unqualified_booking`, `clashes_with` / `_cancel_for_concert`, `row`. Clashes are today only logged (`_log_skip`).
- `timetable.py` -- `place`, `clashing_dates`, `_bookings` (class-group slots via `_group_shapes`, pending confirmations use the enrolment's slot), `concert_bookings`, `joined_group`.
- `office_api.py` -- trial invite (no seat check), offers, groups, families, `mark_left`. `joining.py` -- `family_detail`, `weekly_row`, `group_row`, `seats_taken`.
- `lessons_api.py` -- `/lessons`, `/teaching/students`, marks, cancel, `/cancellations` (takes started lessons), to-move and `move` (uses source teacher and active members), month close.
- `makeups_api.py` (parent excuse logic to share), `makeups.py` (`bookable_times`/`book` use `enrolment.teacher_id`; `refunds_due` counts dates by `enrolment.weekday`), `lesson_rules.py` (pure rules), `rules.py`.
- `family_api.py::accept_offer` (no today check). `reenrolment.py` (`_propose`, `_check_place`, `confirm` copies the old enrolment slot, no age check), `reenrolment_api.py`.
- `concerts.py` (`check` looks at hall and program teachers only), `concerts_api.py` (no edit). `api.py` -- `add_break`, `update_building`, `update_room`, `update_course` check nothing booked.
- `privacy.py` -- `FAMILY_TABLES`/`OTHER_TABLES` (every table must be in one), export, erase. `models.py`; `migrations/versions/0004_lessons.py` (index `uq_lessons_makeup`, exclusion constraints on scheduled lessons).
- Tests: `tests/conftest.py` (`Town` fixture, frozen clock, helpers).

`services/messages/app/` -- `handlers.py`, `rules.py` (cs/en texts, `CHOICES`); new kinds need web labels `message.kind.*`.
`services/billing/app/handlers.py` -- read only: ignores unknown event fields; one course line per enrolment.
Web `web/src/` -- `areas/lessons/{TimetablePage,LessonCard,CancellationsPage,StudentsPage,ReenrolmentPage}`, `areas/joining/{FamilyDetailPage,ApplicationCard,GroupsPage}`, `areas/family/FamilyPage`, `areas/concerts/ConcertsPage`, `areas/buildings`, `areas/courses`, `areas/year/YearPage`, `components/ErrorMessage`, `api/*.ts`, `i18n/{cs,en}.ts`; tests with `test/server.tsx`.

## Tasks & Acceptance

**Execution** (design in Design Notes):
- [x] `services/school/migrations/versions/0007_*.py`, `app/models.py`, `app/privacy.py` -- `enrolments.billing_weekday`, `enrolments.end_date`, table `past_slots`, `lessons.released` (rebuild `uq_lessons_makeup` as `origin='makeup' and status='scheduled' and not released`; backfill), table `lesson_clashes`, `reenrolment_rounds.notified_at`; export/erase for new family data.
- [x] `app/{rules,lesson_rules,timetable,lessons,placement(new),makeups,reenrolment,joining,office_api,lessons_api}.py` -- finding 1: change and end, segment-aware generation, occupancy, make-ups, refunds, publishing; inactive-teacher flag and office attention list.
- [x] `app/{lessons_api,joining,api}.py` -- finding 3: trials in timetables and pupil list; cancel on bulk cancel and new break with mail.
- [x] `app/lessons.py` -- findings 4 and 6; `app/family_api.py` -- 5; `app/lesson_rules.py`, `lessons.py`, `makeups.py` -- 8.
- [x] `app/api.py` (+ a helper module) -- findings 9 and 26. `app/reenrolment*.py` -- 10.
- [x] `app/concerts.py`, `concerts_api.py`, `timetable.py`, `lessons.py` -- findings 12 and 13.
- [x] `app/lessons_api.py` -- findings 19, 27; `app/office_api.py` -- 20.
- [x] `services/messages/app/{handlers,rules}.py` -- `school.placement_changed`, `school.lesson_restored`, `school.reenrolment_opened`.
- [x] `web/src/**` -- screens for all of the above; every new code and message kind in `cs.ts` and `en.ts`.
- [x] `services/school/tests/test_audit_*.py`, `services/messages/tests/`, `web/src/test/audit.test.tsx` -- at least one test per finding (name carries the finding number) failing without the fix; every matrix row covered.
- [x] Spine and PRD (A12 amended; short answers A25+ for choices made here, for owners to confirm).

**Acceptance Criteria:**
- Given an invoiced or uninvoiced enrolment, when its placement changes, then billing's course data (price, counts, enrolment id) is unchanged and money back per lesson uses the same lesson count as before.
- Given a changed or ended placement, when `sync-lessons` runs again (also after a break is added or removed), then no lesson is duplicated, resurrected or removed from before the effective date.
- Given the office web, then every action (change, end, group change, excuse, include started, notify families, edit concert) is reachable, destructive ones ask first, results and refusals are in plain Czech.
- Given an English-speaking parent, then new parent-visible texts and messages are English.
- Given a clean checkout, then `scripts/test.sh` and `scripts/test.sh e2e` pass.

## Implementation Notes

- All tasks built. `scripts/test.sh` (common 34, identity 50, school 299, billing 188, messages 126, web 139, gateway 9, backup 26) and `scripts/test.sh e2e` (9) passed on 2026-12-03. The new screens were not tried in a real browser.
- New modules: school `placement.py`, `edits.py`; web `areas/joining/Placements.tsx`, `areas/lessons/Trials.tsx`. Billing code unchanged. The spine has a section "Placement changes and audit rules"; the PRD has A12 amended and A25-A31.
- Left as is, worth knowing: an ended enrolment not yet invoiced is no longer billed once `status` is `ended` (batch B, finding 23); another weekday can give one lesson more or fewer than billed around holidays; `status` turns `ended` at the next `sync` (hourly), so seats count until then; saving a concert edit checks again that every program teacher is active.

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 5 findings — high 0, medium 2, low 3, false 0, maybe-false 0
- findings:
  - `[medium]` `[patch]` Enrolments of finished terms are listed as current places -- nothing sets them `ended` when a term finishes; `current_places` now skips every term that ended before today, with a test (4819f67).
  - `[medium]` `[patch]` Changing the weekday of an enrolment with an end date ahead drops a billed lesson of the end week (individual deleted, group member taken off) -- confirmed in `_move_rows` and `_remove_after_end`; `_keep_last_week` moves `end_date` past the new day (4819f67), only when that week is billed (5a5bc63, an edge the fix itself opened), with tests.
  - `[low]` `[patch]` Offer into a changed group refused with a text naming none of its reasons -- reason added to `error.start_date_invalid`, cs and en (4819f67).
  - `[low]` `[patch]` Spine row `school.reenrolment_opened` lists fewer fields than published -- row corrected (4819f67).
  - `[low]` `[patch]` `cancellations.hint` still describes the old bulk cancel -- text corrected, cs and en (4819f67).

## Design Notes

**Placement history (1).** The enrolment / class group row holds the latest slot (teacher, room, weekday, start). `past_slots(id, enrolment_id xor group_id, until, teacher_id, room_id, weekday, starts_at)`: the slot of a date is the first past slot with `until > date`, else the row. A group member's history is the group's. A second change deletes past slots with `until` later than its effective date and records the slot then in force up to it.
Effective date (pure): in the ISO week of `from`, if both the old-slot and new-slot day are >= `from` and not started, `from`; otherwise the next Monday.
Apply, in one transaction under `timetable.lock`: check active, family not left, `today <= from <= term end`, month open; check the new slot with `timetable.place` (it learns to ignore the lessons and the group slot being replaced; dates = new-slot dates from effective, minus weeks that keep a cancelled lesson); move each scheduled regular lesson from effective to the new slot's date of the same ISO week by updating the row (same id, so marks, notes, excuses, make-up sources survive); a week without a new date: delete if untouched, keep if excused/noted/booked; cancelled lessons stay. Moved-origin and make-up lessons stay, except make-up bookings from effective with an old teacher who is inactive (cancel by school). Update the row, write the past slot, set `billing_weekday` (old weekday) if unset, then `sync`. Concert evenings apply to moved rows.
`sync`: expected dates are per slot segment; `_add_missing` skips an ISO week that already has a regular lesson of the owner; `_remove_free_days` uses segment dates. Counts published and the refund divisor use `billing_weekday or weekday`. Published `teacher_id` = slot of today. Other readers: make-up times bookable when their teacher is the slot's teacher on the time's date; `move` uses the group's teacher on the new date; `_bookings`/`joined_group` use per-segment group dates; offers into a group need `start_date >=` its latest `past_slots.until`.
Pending re-enrolment of a changed enrolment: re-check its next-term place with the new slot (refuse the change if that newly fails). For a group, `confirm`, pending holds and `reenrolment.row` take the slot from the next-term group (`confirmation.group_id`); an unused next-term copy (no offers/enrolments) of the old slot moves along.
End: set `end_date` (first day without lessons; only earlier than an existing one). Remove scheduled, not-started, not staff-marked regular/moved participation from it (cancelling a make-up booked for a removed lesson first); `sources` and `refunds_due` ignore lessons dated >= `end_date`. Billable counts stop before `end_date`; add `end_date` to `school.enrolment_changed` only when set (batch B #23 uses it). Status stays `active` until the date, then `ended` without cancelling remaining make-ups; a family that leaves is withdrawn as today. Decline its pending confirmation, propose none; `move` and group joins respect `end_date`.
Endpoints (office): `POST /enrolments/{id}/change` `{from,teacher_id,room_id,weekday,start}`, `POST /groups/{id}/change` (same body), `POST /enrolments/{id}/end` `{from}`; family detail gains `enrolments` (current ones: slot, effective-from if ahead, previous slot, end date) shown to office (with forms) and parent (read only, cs/en). Event `school.placement_changed` `{change moved|ended, families[{family_id,student_name,course_name}], from, teacher_name, weekday, time, room, building}`; email kind `placement_change`, always sent.
Attention: `GET /attention` (office) -> inactive-teacher future lessons and trials, and unresolved clash rows (4); shown on the office timetable page, and a badge on the lesson card.

**Trials (3).** `GET /trials?from&to&teacher_id&room_id&building_id` (office; teacher own), merged by day into the timetable; `/teaching/students` includes trial pupils (current year, not cancelled) marked as trial. Bulk cancel and `add_break` set not-yet-started trials `cancelled` and publish `school.lesson_cancelled` (`lesson_id` = trial id, course name suffixed "(zkušební lekce)"/"(trial lesson)").
**Clashes (4).** `lesson_clashes(id, enrolment_id, date, code, created_at; unique enrolment+date)`. A lesson created cancelled publishes `school.lesson_cancelled` unless started; joiners of such a group lesson are told.
**Restore (6).** Teachers get no mark form on a school-cancelled lesson. Office restore of one publishes `school.lesson_restored` `{lesson_id,families,starts_at,teacher_name}`.
**Make-up (8).** `released` = make-up of a teacher/school-cancelled lesson marked `excused`; a released one is not a booking anywhere (`sources`, `booking_of`, refunds, restore).
**Edits (9).** Refuse only what the edit newly breaks among future things that occupy: scheduled lessons, trials, open make-up times, open offers, class groups with dates ahead, planned concerts (hall flag). Covers room equipment/capacity, group size limit (also below seats taken) and minutes with future groups, opening hours.
**Age and notify (10).** Age at the next term's first day, in `problem` and `confirm`. `POST /reenrolments/{term_id}/notify` (office) -> `{families}`; event `school.reenrolment_opened` `{families[], deadline}`, email always sent; families with only age-blocked places are skipped.
**Concerts (12, 13).** Performers are occupied like program teachers (one-off placements, later-generated lessons, preview). A clashing group lesson is cancelled whole, as the audit says. `POST /concerts/{id}/preview` and `PUT /concerts/{id}` `{title,items,cancel_lesson_ids}`; date, time and hall stay; already cancelled lessons stay cancelled.
**Bulk (19).** `include_started` default false; answer `{cancelled,withdrawn,trials,started_skipped}`; the form warns. `same_day` is false for a started lesson.
**Excuse (27).** `POST /lessons/{id}/excuse` `{student_id}` (office), `marked_by="parent"` so every rule is the parent's; staff rows carry `excuse_in_time`.

## Verification

Docker runs only outside the sandbox, one command at a time, never two test runs at once. SANDBOX RULE (verbatim, binding for everyone working on this plan): dangerouslyDisableSandbox: true is allowed ONLY for a single command of exactly the form
`DOCKER_CONFIG=/private/tmp/claude-501/s/018429252983/scratchpad/dcfg COMPOSE_PROJECT_NAME=songthrush-bmad GATEWAY_PORT=38080 <docker ...|scripts/...sh ...>`
with no pipes, redirects, loops, heredocs, `;` or `&&`. No `docker ps`/`docker compose ls` that lists other projects (here the CLI talks to Podman). No headless browser, package install or file editing outside the sandbox. To exercise the running stack, write the script file in the sandbox and run it inside your own project's containers. Never touch anything outside project songthrush-bmad, never prune, never --remove-orphans, never read ~/.docker or other worktrees. When done, `docker compose down -v`.

**Commands** (prefix each with the variables above):
- `scripts/test.sh` -- expected: all suites pass
- `scripts/test.sh e2e` -- expected: passes
- `docker compose down -v` -- afterwards

Commit when done (repo rule), never push.

## Auto Run Result

Status: built

**Summary.** All fourteen findings of audit batch A (1, 3, 4, 5, 6, 8, 9, 10, 12, 13, 19 school and web part, 20, 26, 27) are built with web screens (cs; en where parents see them) and tests named by finding. Spine and PRD updated (A12 amended, A25-A31 added). Billing code unchanged.

**Files changed**
- `services/school/app/placement.py` (new): change and end placements, office attention list.
- `services/school/app/edits.py` (new): refuses room, course and opening-hours edits that break bookings.
- `services/school/app/{lessons,lesson_rules,timetable,makeups,reenrolment,joining,concerts,privacy,models}.py` and the `*_api.py`, `api.py` modules: the rules and endpoints.
- `services/school/migrations/versions/0007_placements.py`: new columns and tables, backfill of released make-ups.
- `services/messages/app/{handlers,rules}.py`: placement changed or ended, lesson restored, re-enrolment opened.
- `web/src/**`: screens and texts, including `Placements.tsx` and `Trials.tsx`.
- Tests in school, messages and web; spine and PRD.

**Review findings.** Quick lens, 5 findings: 5 patched (2 medium, 3 low), 0 deferred, 0 rejected.

**Follow-up review recommended: true.** Two medium entries were patched. Unverified risk: the end-date adjustment on a weekday change (`placement._keep_last_week`) was not independently reviewed and moves money-relevant dates; combinations of repeated changes, an end date and holidays are covered only by three tests.

**Verification** (after the last patch, commit 5a5bc63)
- `scripts/test.sh`: all passed (common 34, identity 50, school 303, billing 188, messages 126, web 139, gateway 9, backup 26).
- `scripts/test.sh e2e`: 9 passed.
- `docker compose down -v` run for both compose files.
- I/O matrix checked row by row against the tests. That each test fails without its fix was judged by reading; fixes were not reverted to prove it.

**Residual risks**
- New screens were not tried in a real browser (component tests with a faked API only).
- An ended enrolment not yet invoiced is no longer billed once `status` is `ended` (batch B, finding 23).
- Moving to another weekday can give one lesson more or fewer than billed around holidays.
- A change can move an office-chosen end date a few days later, so a billed lesson is still had.
- `status` turns `ended` at the next hourly `sync`, so the seat counts until then.
- Saving a concert edit checks again that every program teacher is active.
- PRD A25-A31 await the owners' confirmation.

