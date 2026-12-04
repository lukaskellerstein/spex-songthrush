---
title: 'Fix audit batch C: screens, and check batches A-C in a real browser'
type: bugfix
ticket: ''
created: '2026-12-03'
status: built
baseline_revision: '18abe4f96a401502409ab3e3e52bac57b5016297'
route: 'full'
route_source: 'auto'
risk: 'medium'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/audit-2026-12-03.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized', 'multiple-goals']
deferred: []
---

<intent-contract>

## Intent

**Problem:** Audit findings 17 and 25: on a phone the office's ~25 menu links fill half the screen, timetable, invoice and pay pages are very long, unmarked lessons are not visible, and teachers have no screen with term dates and breaks. The screens of batches A and B were never tried in a real browser.

**Approach:** Build the two fixes with tests and an accurate README, then drive every new or changed screen of batches A, B and C in a containerised browser on a stack built from empty volumes with sample data, at phone and desktop widths, and fix every defect found.

## Boundaries & Constraints

**Always:**
- IDEA.md is binding. Staff screens Czech; every new key in both `cs.ts` and `en.ts`; parent screens cs and en.
- Every office destination reachable today stays reachable, with the same URL; the director's way back stays.
- A teacher sees only their own lessons (including unmarked counts).
- Spine and README true for every changed behaviour or endpoint.
- Browser runs only in a container of compose project `songthrush-bmad`, never on the host. `data/backups` files are never deleted.

**Never:**
- Change business rules of batches A or B (except fixing a defect found, recorded in Implementation Notes with a test).
- New runtime dependencies or a UI library; a browser test tool added to the repository.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Office menu on a phone | 360-390 px wide | Header is a few lines at most; a "Menu" button opens grouped links; following a link closes the menu | Escape closes it |
| Office menu on desktop | >= 1000 px | Group headings in the header; opening one shows its links, only one open; current page's group is marked | Click outside or Escape closes |
| Timetable day filter | Choose a weekday | Only that day's lessons and trials of the chosen week; stays when the week changes | None that day: says so |
| Timetable building/teacher/room | Existing filters | Still work, combine with the day filter | - |
| Unmarked lessons | Started, scheduled lesson with a pupil without a mark, month not locked | Badge "Neoznačeno" on its card; above the timetable a count and the weeks that have some (choose one: that week, only unmarked); office all (filters apply), teacher own | None: nothing shown |
| Not unmarked | Future, cancelled, fully marked, parent-excused-all, locked month | Not counted, no badge | - |
| Invoice search | Part of number, family name (with or without diacritics) or variable symbol | Matching invoices only, with "shown of total" | No match: says so |
| Invoice status | all / unpaid / overdue (unpaid, due before today) / paid | Filtered, combines with search | - |
| Teacher term screen | Teacher opens "Školní rok" | Current and coming years: term dates, breaks, holidays, teaching dates (collapsed); read only | No year: says so |
| Pay page | Several closed months | Newest month open, older ones collapsed | - |

</intent-contract>

## Code Map

Web `web/src/`:
- `components/Layout.tsx` -- flat `NavItem[]` header used by all four areas; `areas/office/OfficeArea.tsx` -- the 26-item office nav (+ director link). `styles.css` -- header rules, one `@media (max-width: 40rem)`, `@media print` hides header.
- `areas/lessons/TimetablePage.tsx` (week, `OfficeFilters` teacher/building/room, lessons + trials by day, `AttentionList` from `Trials.tsx`), `LessonCard.tsx` (`canMark`, `LessonBadges` also used elsewhere), `api/lessons.ts` (`Filters`, `range`).
- `areas/billing/InvoicesPage.tsx` (list table; `Invoice` has `state`, `due_on`, `variable_symbol`, `family_name`, `number`), `PayPage.tsx` (`Month` cards).
- `areas/year/YearPage.tsx` (office editor), `api/school.ts` (`school.years`, `Year`), `areas/teacher/TeacherArea.tsx`; `components/format.ts` (`today`, `mondayOf`, `addDays`).
- `i18n/{cs,en}.ts`; tests `src/test/*.test.tsx` with `test/server.tsx` (`fakeApi`, `renderAt`; unknown route answers 404). Existing tests may click nav links: keep them passing honestly.

School `services/school/app/`:
- `lessons_api.py` -- `timetable_of`, `_own`, `current_year_start`, `_staff_row`; `lessons.py` -- `month_taught` (definition of unmarked), `locked_months`, `students_of`, `has_started`.
- `GET /years` (`api.py`) already allows teachers: no backend change for finding 25.
- Tests `services/school/tests/` (`conftest.py` `Town`, frozen clock).

Operations: `compose.yaml` (gateway published on `GATEWAY_PORT`; services `backup`, `messages` write `./data/`), `scripts/sample-data.sh` (needs a running, empty stack; prints accounts and password), `data/outbox/email/` (parents' sign-in links).

## Tasks & Acceptance

**Execution:**
- [x] `web/src/components/Layout.tsx`, `areas/office/OfficeArea.tsx`, `styles.css` -- grouped collapsible menu (groups in Design Notes); other areas keep flat links.
- [x] `services/school/app/lessons_api.py` -- `GET /unmarked` -> `{total, weeks:[{week, count}]}` (week = Monday), same filters and roles as `/lessons`; tests `services/school/tests/test_audit_c.py`.
- [x] `web/src/areas/lessons/**`, `api/lessons.ts` -- day filter, "only unmarked", badge, unmarked summary.
- [x] `web/src/areas/billing/{InvoicesPage,PayPage}.tsx` -- search, status, collapsed older months.
- [x] `web/src/areas/teacher/**`, new read-only term dates page -- finding 25.
- [x] `web/src/i18n/{cs,en}.ts`, `web/src/test/audit-c.test.tsx` -- texts; a test per matrix row, named with finding 17 or 25.
- [x] `README.md`, spine -- menu names/groups, filters, unmarked list, teacher screen, endpoint.
- [x] Browser verification (Design Notes) of every screen in the checklist; fix every defect found, each with a test where jsdom or pytest can see it; record screens seen, defects, fixes in Implementation Notes.

**Acceptance Criteria:**
- Given a stack from empty volumes with sample data, when each checklist screen is opened at 390x844 and 1280x800, then it renders without page-level horizontal scrolling, overlapping or cut controls, raw i18n keys or error codes, console errors, or failed API calls other than intended refusals, and its main action works.
- Given a clean checkout, then `scripts/test.sh` and `scripts/test.sh e2e` pass.

## Implementation Notes

**Built.** `GET /unmarked` (school); grouped office menu (`Layout` `NavGroup`; on a phone the links open as a panel under the header); timetable day filter, "only unmarked", badge and weekly summary; invoice search and status; older pay months collapsed; teacher "Školní rok" (`TermDatesPage`, sharing `areas/year/Terms.tsx` with the office page). Tests: `services/school/tests/test_audit_c.py`, `web/src/test/audit-c.test.tsx`.

**Browser run (2026-12-03).** Stack from empty volumes with sample data, cards on and later off (with school address and company id); Playwright (Python, Chromium) in `songthrush-bmad-browser` on the project network, 390x844 and 1280x800 (director menu also 360 and 1000). The Playwright image has no Python library, so the scratchpad Dockerfile installs it. Automatic checks per screen (sideways scroll, elements outside or cut, raw keys, console, failed calls) plus looking at screenshots; the first pass did not look at all of them, the second pass did (see below).

**Screens seen.** Screenshots of long pages were looked at only in their top part (see Not verified).
- C: office menu with every group; director menu; teacher and parent headers; timetable filters and unmarked (office, teacher); invoices search and status; pay page with three closed months; teacher term dates with one and two years.
- A: timetables with a trial; attention list (inactive teacher, clash); lesson card (excuse for parent, school cancel, restore, mark); family detail (change and end a placement); group slot change; parent family page cs and en; cancellations including started lessons; re-enrolment (age problem, write to families, a term without a round); concerts (preview with and without cancelled lessons, plan, edit); teacher and parent concerts; building/room and course refusals; break overlap; trial invite into a full group.
- B: money back (waiting, no next invoice, repaid); cards on (parent pays) and off; rental and delete; hold banner on bank and unpaid, lifted; pay refused for a missing rate; parent message choices cs and en; bulk email by instrument and sent list; own password (office, teacher, director); invoice with school address and company id; zero-total invoice (office, parent); a year nobody is enrolled in, with rent for a continuing rental.

**States made by hand** (sample data lacks them): term 1 issued with the billing clock at 18 August so that invoices are overdue; a `LessonClash` row; one teacher's `TeacherRate` rows removed; a money-back credit of 100 000 added through `invoicing.add_credit`; `python -m app.cli hold-reminders`; identity's `rate_events` cleared so that parents' sign-in links could be asked for again. Re-enrolments before the term 2 invoices were confirmed through the parents' API, and the missing rate was set through the director's API.

**Defects found in the browser and fixed.** (first pass)
1. C: a group button's accessible name included the arrow (CSS alternative text).
2. C: opening the phone menu moved the Menu button (menu is now a panel under the header).
3. A, finding 1: a current place ended with a stray comma (`place.weekly`; test).
4. A, finding 1: with a change ahead, the application card gave the new time as valid since the start date (the card now leaves the place line to the list of places; test).
5. A, finding 1: on the parent family page a confirmed place of the next term looked like a duplicate of the current one (the heading names the term; test).
6. The application card showed separators with nothing between them when days or times were empty (test).

No business rule of batch A or B changed.

**Second browser pass (2026-12-04), after the review fixes.** Stack again from empty volumes with sample data (cards on), Chromium in the same kind of container, 390x844 and 1280x800. Looked at: all 241 screenshots of the first pass (contact sheets); office applications list, office family pages and parent family pages (cs, en) with a placement change ahead; a weekday change that moves an end date (cs and en places), the dates and parent lesson lists after it and the e-mails in `data/outbox` (a change with no end date has no end line); teacher's view of school-cancelled lessons, past and future; inactive-teacher badge on the card and in the attention list; timetable filters closed and open, day filter, unmarked list and week selection; application cards after places of term 2 were confirmed (a group place shows the current term's place from 1. 9. 2026, and both terms are on the family pages); teacher "Školní rok"; office menu on phone and desktop; invoice search and status; pay page empty and with closed months; teacher timetable after the close. States made for it: the weekday changes and end dates, school cancellations, a blocked teacher, a re-enrolment round with confirmed places, term 1 invoices issued by a script in the billing container and one paid with the test card, 540 lessons marked through the API and the missing rate set by the director. No business rule changed. Defects found, both fixed and looked at again:
7. A badge was glued to the text before it (trial lesson time, trial pupil's name, first on the waiting list), because a badge does not draw its own leading space (`Trials.tsx`, `StudentsPage.tsx`, `ApplicationCard.tsx`; two tests, the waiting list one has none).
8. C: the week chosen from the unmarked list looked like the other weeks (`styles.css`; no test, jsdom does not see it).

`scripts/test.sh web` (174) passed after these two fixes.

**Seen, left as it is.**
- On a phone the teacher header is about 190 px and the parent header 190-230 px (flat links wrap, as the plan keeps them).
- Invoice, unpaid, sent and re-enrolment lists stay very long on a phone; no sideways scrolling.
- The test card page is unstyled (it stands for the provider's page).

**Third pass (2026-12-04): the other things the second pass had noted, fixed.** A card whose time is changing now says so; group course prices use the money format; a heading after a button, block or table gets room; money back says nothing about invoices to come when nothing waits; the question before a change of one place names one family (a group change still names families); the parent's place headings name the course. Looked at in the browser on a fresh stack: office family and parent family pages with a change ahead, applications list, courses, money back, invoice preview (the extra space under a table was added after this look and is not seen). The confirmation question is covered by a test only.

**Not verified.** Printing, file downloads (pay CSV, family data ZIP), a real restore behind the hold banner, browsers other than Chromium, real touch devices, and the lower part of long pages (below about 1900 px on the phone and 960 px on the desktop in the contact sheets).

**Verification.** After the last code change: `scripts/test.sh` (common 35, identity 56, school 324, billing 218, messages 143, web 176, gateway 9, backup 35) and `scripts/test.sh e2e` (9) passed.

## Plan Change Log

## Review Triage Log

### Review pass 2026-12-04

Quick lens (pinned): 6 findings, 6 patched (medium 1, low 5). Extra review of the end-date adjustment of commit 5a5bc63, asked for by the invocation: 7 findings and one remark, 6 patched (medium 4, low 2), 1 and the remark rejected.

| # | Finding | Verdict | Triage |
|--|--|--|--|
| Q1 | Office applications list gave the new time as valid since the start while a change is ahead | medium | patch: `enrolment.changing` |
| Q2 | Application card showed the next term's place after its confirmation | low | patch: `_enrolments_in_force` |
| Q3 | Teacher's term years sorted by their free-text name | low | patch: API order kept |
| Q4 | Checklist items not seen or not recorded | low | patch: second browser pass |
| Q5 | A test labelled with the wrong finding | low | patch |
| Q6 | Filter load errors hidden on a phone | low | patch: CSS |
| E1 | Holiday on the billed day: end moved, an unpaid lesson appeared | medium | patch |
| E2 | Move to an earlier weekday in an unbilled week: an unpaid extra lesson | medium | patch |
| E3 | End set after a change: billing and lessons disagreed | medium | patch: billed by the week's lesson day |
| E4 | New day after the term's end: end moved past the term | medium | patch |
| E5 | Holiday on the new day: end moved for nothing | low | patch. Sub-case (that week's lesson already cancelled, end still moves) rejected: moving keeps billing and the make-up right consistent |
| E6 | Family not told of a moved end date | low | patch: event field and e-mail line |
| E7 | A moved end never moves back | low | reject: needs a new column; no lesson or sum changes |
| remark | `change_group` may refuse `student_busy` over a date after a member's end | low | reject: older behaviour, only refuses |

## Design Notes

**Menu.** `Přehled` stays a direct link. Groups: Výuka (timetable, cancellations, to-move, reenrolment, concerts); Žáci a rodiny (applications, waiting, groups, families); Zprávy (messages, sent); Peníze (invoices, bank, unpaid, money-back, instruments, pay, rates); Nastavení (year, buildings, courses, teachers, accounts). Numbers, password and the director link stay direct or in a group, whichever keeps the header short. Disclosure buttons with `aria-expanded`; no hover-only behaviour; tap targets >= 40 px. On phones also keep filter blocks compact (e.g. collapsible) so lessons are visible without much scrolling.

**Unmarked.** Same definition as `month_taught` plus "has started". Office: no lower date bound (old unmarked lessons block a month close); teacher: from `current_year_start`. The summary lists weeks, not lessons, so months of unmarked sample lessons stay short.

**Browser verification.** Stack: `compose.yaml` plus an override file in the scratchpad setting `PUBLIC_URL: http://gateway:8080` on the services and adding a `browser` service (a Playwright image, project network, no published port, scripts and screenshots on a scratchpad mount). Start from `docker compose down -v`, then `up -d --build --wait`, `scripts/sample-data.sh`, create a director (README). Drive with scripts written in the scratchpad, run inside the browser container. For states sample data lacks (trial, clash, inactive teacher, closed month, rentals, bank rows, restore hold, zero invoice, concert, re-enrolment round, cards off) create them through the UI or API in the containers; cards off and school details via the override's environment and a service recreate. Look at the screenshots (Read tool), do not trust assertions alone. A screen that cannot be produced is reported as not verified, never claimed.

**Checklist.**
- C: office menu (all groups), director menu, teacher/parent headers on phone; timetable filters and unmarked (office, teacher); invoices filters; pay page; teacher term dates.
- A (`plan-fix-audit-batch-a-school-rules.md`): timetables with trials, attention list, inactive-teacher badge; lesson card (excuse for parent, restore by office, teacher on school-cancelled); family detail (change and end a placement); group slot change; parent family page (places; en); cancellations (include started); re-enrolment (age problem, write to families); concerts (edit, preview); buildings and courses edit refusals; school year break overlap; trial invite into a full group.
- B (`plan-fix-audit-batch-b-billing-messages-ops.md`): money back; cards off (parent invoice) and on; rental delete; hold banner (bank, unpaid; set with `python -m app.cli hold-reminders` in billing); pay page missing rate; parent message choices (cs, en); bulk email by instrument; own password (office, teacher, director); invoice with school address and company id; zero-total invoice; term with no enrolments if producible.

## Verification

Docker runs only outside the sandbox, one command at a time, never two test runs at once. SANDBOX RULE (verbatim, binding for everyone working on this plan): dangerouslyDisableSandbox: true is allowed ONLY for a single command of exactly the form
`DOCKER_CONFIG=/private/tmp/claude-501/s/018429252983/scratchpad/dcfg COMPOSE_PROJECT_NAME=songthrush-bmad GATEWAY_PORT=38080 <docker ...|scripts/...sh ...>`
with no pipes, redirects, loops, heredocs, `;` or `&&`. No `docker ps`/`docker compose ls` that lists other projects (here the CLI talks to Podman). No headless browser, package install or file editing outside the sandbox. To exercise the running stack, write the script file in the sandbox and run it inside your own project's containers. Never touch anything outside project songthrush-bmad, never prune, never --remove-orphans, never read ~/.docker or other worktrees. data/backups holds files left by earlier runs: do not delete them. When done, `docker compose down -v` and remove the browser container you started. Any extra container is named songthrush-bmad-*. Stay inside this checkout.

**Commands** (prefix each with the variables above):
- `scripts/test.sh` -- expected: all suites pass
- `scripts/test.sh e2e` -- expected: passes
- `docker compose down -v` -- afterwards (also for `compose.test.yaml`)

Commit when done (repo rule), never push.

## Auto Run Result

Status: built

**Change.** Findings 17 and 25 of the audit: grouped office menu usable on a phone, timetable day filter and unmarked lessons, invoice search and status, older pay months closed, teacher's term dates screen, README. Batches A-C looked at in a browser and the defects found fixed (see Implementation Notes). From the review: the end-date adjustment of commit 5a5bc63 was wrong in several cases and is fixed.

**Files.**
- `services/school/app/`: `lessons_api.py` (unmarked), `lesson_rules.py` and `lessons.py` (billing by the week's lesson day), `placement.py` (when an end date moves; the family is told), `joining.py` (places in force, changing flag).
- `services/messages/app/`: the moved end date in the placement e-mail.
- `web/src/`: menu (`Layout`, `OfficeArea`), timetable, invoices, pay, teacher term dates (`TermDatesPage`, `year/Terms`), place and application cards, courses, money back, texts, styles.
- Tests: `test_audit_c.py` and `audit-c.test.tsx` (new), audit and lesson-access tests.
- README, architecture spine, PRD (A25, A37).

**Review findings.** Patched: high 0, medium 5 (Q1, E1-E4), low 7 (Q2-Q6, E5, E6). Deferred: none. Rejected: E7 (a moved end does not move back; needs a new column, no lesson or sum changes), the E5 sub-case (moving keeps billing and the make-up right consistent), the `change_group` remark (older behaviour, only refuses).

**Follow-up review recommended: true.** Unverified risk: the new billing and end-date rules (`lesson_day`, `_keep_last_week`) were written as review patches and not independently reviewed; they decide which lessons are billed.

**Verification.** `scripts/test.sh` and `scripts/test.sh e2e` passed (counts in Implementation Notes). Browser checks as in Implementation Notes, all in a container of project `songthrush-bmad`; stacks and volumes removed afterwards.

**Residual risks.** The items under "Not verified"; the last look did not include the confirmation question or the spacing under a table.

