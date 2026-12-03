# Songthrush Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkboxes.

**Goal:** The whole school system of `IDEA.md`, running with one `docker compose up`.

**Architecture:** nginx gateway → web (React/TS) and four FastAPI services, one
PostgreSQL each. Services talk only through NATS JetStream (transactional outbox,
idempotent ordered consumers). The gateway asks identity who the session cookie
belongs to and passes `X-User-Id`, `X-Role`, `X-Family-Id` to the services.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2 (sync) + psycopg 3, nats-py,
PostgreSQL 17, NATS 2.11, React 19 + TypeScript + Vite, nginx.

**Spec:** `IDEA.md`, `docs/decisions.md`

**Execution:** native (in this session), one fresh reviewer over the branch at the end.
The user opted out of further questions, so this plan is not held for review.

## Global Constraints

- No service reads another service's database; no HTTP calls between services.
- Whole CZK, rounded down. No VAT anywhere.
- Invoice numbers `YYYY-NNNN`, no gaps per year; variable symbol = number without dash.
- Due 14 days after issue; reminder at due+7; unpaid list and make-up block at due+30.
- Excuse and make-up booking need >= 24 hours notice (Europe/Prague).
- 30 minutes for a teacher to change building.
- Parent-facing text in Czech and English; staff text in Czech.
- API errors are `{"code": str, "params": dict}`; the web translates codes.
- No real mail, SMS or card provider; each behind one interface.

## Files

```
backend/st_common/{config,db,events,app,auth,errors,clock}.py
backend/st_identity/{models,api,handlers,cli,main}.py
backend/st_school/{models,calendar,scheduling,people,joining,lessons,concerts,stats,handlers,jobs,sample,cli,main}.py
backend/st_billing/{models,money,invoicing,payments,cards,instruments,payroll,api,handlers,jobs,cli,main}.py
backend/st_messages/{models,gateways,templates,api,handlers,main}.py
backend/tests/   web/   gateway/   ops/backup/   deploy/k8s/   compose.yaml   songthrush   README.md
```

## Events (type: payload; producer → consumers)

- `account.saved` {id, role, email, name, active}; identity → school
- `signin.link_requested` {email, link}; identity → messages
- `family.saved` {id, name, email, phone, language}; school → identity, billing, messages
- `family.erased` {id}; school → identity, billing, messages
- `year.saved` {id, name, terms:[{id, number, starts, ends}]}; school → billing
- `enrolment.saved` {id, family_id, student_id, student_name, term_id, year_id, course_id,
  course_name_cs, course_name_en, price_code, teacher_id, total_lessons, billable_lessons,
  status, starts}; school → billing, messages
- `lesson.saved` {id, teacher_id, teacher_name, date, minutes, kind, state: unmarked|taught|cancelled|removed}; school → billing
- `refund.due` {lesson_id, enrolment_id, family_id, term_id, date}; school → billing
- `place.offered`, `lesson.cancelled`, `makeup.booked` {family_id, student_name, date, time, teacher_name, ...}; school → messages
- `invoice.sent`, `invoice.reminder` {family_id, number, total, due, vs}; billing → messages
- `family.block_changed` {family_id, blocked}; billing → school
- `month.closed` {year, month}; billing → school

## Review Focus

- The same bank file, or an overlapping one, loaded twice: no payment counted twice.
- Two people booking the same free time or room at once: exactly one wins.
- A teacher or parent asking for another family's data by id: refused.
- A sibling who joins after the invoice went out: discount still right, nothing billed twice.
- An event delivered twice or while a service was down: applied exactly once.

## Tasks

Each task: write the failing tests, see them fail, implement, see them pass, commit.

- [ ] **1. Common library.** `make_infra(Base)` → (Outbox, Processed);
  `emit(session, type, payload)`; `dispatch(session_factory, handlers, event_id, type, payload)`;
  `create_app(service)`; `Principal` and `require(*roles)`; `ApiError(code, status=400, **params)`.
  Tests `test_events.py`: duplicate delivery applied once; a failing handler leaves nothing.
- [ ] **2. Identity.** Staff password sign-in with lockout; one-time parent link (30 min,
  single use); session cookie; `/internal/session` for the gateway; director makes office,
  office makes teachers; CLI `create-director`. Tests `test_identity.py`.
- [ ] **3. School.** Buildings, rooms, hours, school year with holidays and breaks, courses,
  families, availability, applications, trial, offer, accept/decline, waiting list,
  scheduling conflicts, lessons of a term, re-enrolment, attendance, excuses, make-ups,
  cancellations, teacher ill, group move, refunds at term end, concerts, director numbers,
  export, erasure after a year. Tests `test_school_*.py`.
- [ ] **4. Billing.** Prices per year, invoicing (part term, sibling discount, rent, deposit,
  money back), numbering, bank import, unmatched list, fake card provider, reminders and
  block, instruments, teacher rates, month close and file. Tests `test_billing_*.py`.
- [ ] **5. Messages.** Outbox-folder email and SMS, cs/en templates, parent choices, bulk
  email by teacher/course/school, same-day SMS. Tests `test_messages.py`.
- [ ] **6. Web.** Public, parent (cs/en), teacher, office and director pages. `npm run build`.
- [ ] **7. Operations.** Dockerfiles, compose, gateway, nightly backup and restore,
  sample data, `./songthrush` commands, Kubernetes files, README.
- [ ] **8. Verify.** Full test run; stack up under its own project name; end-to-end script
  through the gateway; backup and restore; browser check; fresh review of the branch.
