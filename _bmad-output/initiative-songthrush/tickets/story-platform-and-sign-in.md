---
id: 1
type: story
title: "Everyone can sign in to a running Songthrush"
parent: initiative-songthrush
covers: [R1]
after: []
refined: true
hitl: false
risk: high
---

# Everyone can sign in to a running Songthrush

## Description

One `docker compose up` starts gateway, web, four services, four databases and NATS; parents sign in by emailed link and staff by password, and staff accounts are managed along the chain director, office, teacher.

## Requirements

1. **Clean start** (R1)
   **Given** a clean checkout with no .env
   **When** `docker compose up -d --build` runs
   **Then** every container becomes healthy, the web page loads on the gateway port, nothing else is published, and no sample data exists

2. **First director** (R1)
   **Given** a fresh system
   **When** the documented `docker compose exec identity ...` command is run with an email and password
   **Then** that director can sign in; running it again for another director is refused unless forced

3. **Account chain** (R1)
   **Given** signed-in director, then office
   **When** the director creates an office account and the office creates a teacher account
   **Then** both can sign in; the office cannot create office or director accounts; a teacher can create none; accounts can be deactivated (sessions end at once) and a staff password reset by whoever may create that role

4. **Parent link** (R1)
   **Given** a parent account (made from a `school.family_changed` event)
   **When** the parent asks for a sign-in link
   **Then** an email file with the link, in the family language, appears in data/outbox/email within seconds; the link works once, expires after 30 minutes, and an unknown address gets the same answer and no file

5. **Sessions and guards** (R1)
   **Given** any API call
   **When** it lacks a session, role or CSRF header, or sends its own X-Internal-Token
   **Then** it is refused with the AD-7 error shape; password attempts and link requests are rate limited

6. **Events are durable** (R1)
   **Given** NATS is stopped while a change is made
   **When** NATS comes back
   **Then** the event is delivered and handled exactly once in effect (outbox and inbox)

7. **Tests** (R1)
   **Given** the repository
   **When** `scripts/test.sh` runs
   **Then** common and identity suites pass in containers

## Boundaries

- Builds the shared plumbing every later story reuses: libs/common (config, db, migrations, outbox, inbox, consumer, internal auth, CSRF, errors, clock, scheduler, service client), the service skeleton for all four services, gateway, web shell with role areas and cs/en i18n, scripts/test.sh, git-ignore of data/.
- messages here only needs the file EmailSender and the sign-in link email; the rest is story 7. Domain features of school and billing are later stories.

## References

- source — IDEA.md, sections: Who uses it, Languages, Personal data, What we do not know (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
