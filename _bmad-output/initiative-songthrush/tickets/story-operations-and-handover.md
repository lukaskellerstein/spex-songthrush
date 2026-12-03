---
id: 9
type: story
title: "The owners can run, back up, restore and try the system"
parent: initiative-songthrush
covers: [R9]
after: [8]
refined: true
hitl: false
risk: high
---

# The owners can run, back up, restore and try the system

## Description

Nightly backups with one-command restore, one-command sample data, Kubernetes files, a README for non-technical office staff, and an end-to-end test of the whole path.

## Requirements

1. **Backup** (R9)
   **Given** the running stack
   **When** the nightly time comes or the command is run
   **Then** each database is dumped to data/backups/<timestamp>/, verified readable, copies older than 30 days removed (never the newest good one); a failure is visible (unhealthy container, log)

2. **Restore** (R9)
   **Given** a backup
   **When** the one documented command is run
   **Then** all four databases return to it, services restart cleanly, and events do not replay stale changes; the command first saves the current state

3. **Sample data** (R9)
   **Given** a running system with the director optional
   **When** the one documented command is run
   **Then** the data of PRD D10 exists with consistent ids across services, with timetable, enrolments, sample accounts and printed sign-in details; it never runs by itself and refuses to run on a system that already has families

4. **Kubernetes** (R9)
   **Given** deploy/k8s
   **When** `kubectl kustomize deploy/k8s` runs offline
   **Then** valid manifests for every part incl. databases with volumes, secrets placeholders, network policy, backup CronJob; a README says how to build images and apply; nothing is deployed

5. **README** (R9)
   **Given** an office person
   **When** they read README.md
   **Then** start, first director, daily work, sample data, backup, restore, stop, tests, what is fake and what is needed before real use are explained plainly

6. **End to end** (R9)
   **Given** a fresh stack
   **When** `scripts/test.sh e2e` runs
   **Then** apply, offer, accept, lessons, attendance, invoice, bank payment, month close and message files all pass through the gateway

## Boundaries

- No deployment and no cluster.

## References

- source — IDEA.md, sections: What we do not know, Personal data (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From ticket 1: rate limits use the gateway's X-Real-IP (remote address); behind an ingress the gateway must take the real client address, or all users share one limit. Add the e2e suite to scripts/test.sh.
- From story 6: billing needs SCHOOL_URL (default http://school:8000; k8s env too); billing migration 0003 inserts rental prices 900/2000; sample instruments and rates belong to the seed (POST /instruments, PUT /teachers/{id}/rates); the e2e path can close only a past, fully marked month; the README needs instrument rental and month close.
- From story 7: messages has the setting SMS_SENDER (file) and writes data/outbox/email/*.eml and data/outbox/sms/*.txt through the job 'send' (also python -m app.cli send); sample data and the end-to-end test will produce these messages.
- From story 8: school needs IDENTITY_URL, BILLING_URL, MESSAGES_URL (data download) and NATS_URL for the daily jobs erase-families and clear-stream; billing has the job purge-invoices. Backups must be deleted after 30 days (A20); restoring an older database brings an erased family back in that service, so restore must say what to do (spine 'Numbers, personal data and concerts').
