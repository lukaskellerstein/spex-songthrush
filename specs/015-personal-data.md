# 015 Personal data

Epic: st-o6p

## Why
The school must respect the families' data and the law.

## What
- Parents download their data and answer about photos; data of families that left is deleted after a year.

## Not this
- Teacher access limits are built in 004 and 008.
- Writing the privacy notice text: the school's.

## Acceptance
- A1 A parent downloads all data that all services keep about the family.
- A2 A parent says yes or no to concert photos for each child, and the office sees the answer.
- A3 The office marks a family as left.
- A4 One year after leaving, the family's data is deleted in all services; invoices are kept for ten years.
- A5 Data of applicants who never joined is deleted after one year.

## Your words
> IDEA.md lines 175-182

## Decisions
- D1 2026-12-03 The office marks when a family has left; that starts the one-year clock. (answer 8A)
- D2 2026-12-03 Data of applicants who never joined is deleted after one year. (my pick, ok)
- D3 2026-12-03 The download is a ZIP with data files and invoice PDFs; kept invoices keep the names and address on them. (my pick, added at writing)
- D4 2026-12-03 (build, st-a53) now: the download is `GET /api/school/my/download`; school asks identity, billing and messages for `GET /api/<service>/my/data` over HTTP at `http://<service>:8000` with the parent's cookie (`common/peers.py`), and fails whole (503 `try_again`) if one does not answer; a service that starts to keep family data must add it to its `my/data` and to its deletion · was: services only send events to each other (001) · why: a person waits for one file with all services' data
- D5 2026-12-03 (build, st-ioh) now: a family stops once its leaving date has come, no course of a term begun before that date still runs, and it sent no application after it; then identity makes the parent account inactive and ends its sessions, and messages sends it nothing (event `songthrush.school.family_access`); emptying the date or accepting an offer brings it back; office emails go to it until it stops · was: marking left does not close the account (st-4om); a closed account cannot be reopened (st-23e, still true for staff); no office email from the leaving date (st-dbg) · why: sign-in and messages stop after the last course ends · replaces st-dbg
- D6 2026-12-03 (build, st-bcr) now: 365 days after the leaving date the family is deleted in every service by the hourly job (event `songthrush.school.family_deleted` {family_id, account_id}): students, lessons' marks and notes, applications, places, rentals, money back, account, contact, message log and its outbox files; also money or deposits still to pay back leave their lists and an unreturned instrument shows as free · was: students and families are not deleted (st-4om) · why: A4 · replaces st-4om
- D7 2026-12-03 (build, st-bcr) now: the director's numbers and teacher hours of past terms no longer count the lessons whose only students were deleted; closed months' pay files stay; a past trial still counts, with no name · was: not said · why: the marks are the family's data
- D8 2026-12-03 (build, st-bcr) now: billing keeps a deleted family's invoices until the tenth calendar year after the year of issue is over; a deleted family is one with invoices and no payer, gets no reminder, and the bank's name and text are blanked on its payments · was: not said · why: A4
- D9 2026-12-03 (build, st-bcr) now: an applicant who never joined (no accepted offer, place, lesson, rental or billing) is deleted 365 days after the last application, also when still waiting; an open application sent within the last 365 days also keeps a family that left · was: not said · why: A5 and D2

## Changes
