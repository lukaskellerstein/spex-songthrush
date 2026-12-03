---
type: initiative
title: "Songthrush runs the whole school in one system"
parent: none
sources: [IDEA.md, _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md]
companions: [_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md, _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md]
risk: high
---

# Songthrush runs the whole school in one system

## Description

Parents, teachers, the office and the director use one web system instead of spreadsheets, paper and hand-written invoices. [IDEA.md](../../IDEA.md) is binding in full, with the PRD's decisions D1-D10 and answers A1-A24.

## Outcome

Everyone at the school does their part of IDEA.md in the browser, on a stack that `docker compose up` starts.

## Requirements

- R1 (E01): accounts, roles and sign-in on a running platform.
- R2 (E02): the school year, buildings, rooms, courses, prices, teachers and availability.
- R3 (E03): applying, trial, offer, waiting list, family area.
- R4 (E04): timetable, lessons, attendance, excuses, make-ups, re-enrolment.
- R5 (E05): invoices, payments, bank import, reminders, money back.
- R6 (E06): instrument rental and teachers' pay.
- R7 (E07): email and text messages with parents' choices.
- R8 (E08): director's numbers, personal data, concerts.
- R9 (E09): backups, sample data, Kubernetes files, README.

## Constraints

- INV-1..INV-5 of the PRD; AD-1..AD-13 of the architecture spine.

## Done when

- A clean checkout starts with `docker compose up`, and the end-to-end test passes against it.
- Every section of IDEA.md up to "Later: concerts", and concerts too, works in the web UI.
- A backup restores with one command.

## Boundaries

- No deployment, cluster, real providers, VAT or native app.
- Tracer path: apply on the website, offer, accept, lessons, invoice, payment.

## References

- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md

## Notes

- Decision: 2026-12-03 the nine capabilities are stories directly under the initiative, not nine one-story epics.
- Decision: 2026-12-03 headless run; open questions answered in the PRD (A1-A24) for the owners to confirm.
