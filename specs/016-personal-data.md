# 016 Personal data

Epic: st-sw0

## Why
The school holds data about children and must limit who sees it and how long it is kept.

## What
- A teacher sees only their own students: name, parents' phone and email, and the notes. Only the office and director see everything.
- A parent can download all the data kept about the family.
- The office marks when a family leaves. One year later its data is deleted. Invoices stay ten years.
- The privacy notice can be read at any time.

## Not this
- The real privacy text: the owners supply it.
- Removing data from old backups: they expire after 30 days (017).

## Acceptance
- A1 Through every service, a teacher gets only own students' names, parents' phone and email, and notes.
- A2 A parent can download one file with all data about their family from all services.
- A3 One year after a family is marked as left, its data is deleted in all services, including messages in the outbox.
- A4 Invoices of a deleted family stay readable for ten years with what the invoice itself shows.
- A5 The privacy notice is reachable from the parent pages in Czech and English.

## Your words
> IDEA.md lines 175-182

## Decisions
- D1 2026-12-04 The office marks when a family leaves, which starts the one-year clock. (my pick, ok)
- D2 2026-12-04 Deleted data stays in backups for up to 30 days. (my pick, ok)
- D3 2026-12-04 Invoices are kept ten years from the end of their year, then deleted. (my pick, added while writing; not on the screen you approved)

## Changes
