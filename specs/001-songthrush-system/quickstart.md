# Quickstart: checking that it works

For use once the system is built. Details: [commands](./contracts/commands.md),
[HTTP](./contracts/http-api.md), [data model](./data-model.md).

## Start

Needs Docker with Compose; port 8080 free.

```sh
docker compose up -d
./songthrush create-director director@example.test
./songthrush sample-data          # optional; never loads by itself
```

Open `http://localhost:8080`. Mail and text messages appear in `./outbox`. For the date-dependent
checks, start with the test clock enabled (see README).

## Automated checks

```sh
./songthrush test                              # unit, service, web and end-to-end tests
kubectl kustomize deploy/k8s/overlays/example  # renders the files; contacts no cluster
```

## Walk-throughs

| # | Do | Expect | Covers |
|:--|:--|:--|:--|
| 1 | Director creates an office account; office creates a teacher; a parent asks for a link and opens it from the outbox twice | All sign in; the second use of the link fails | US1 |
| 2 | Apply on the public page, confirm by email, book a trial, offer, accept; apply for a full group | Lessons appear without closed days; second application is on the waiting list | US2 |
| 3 | Try a teacher clash, a 20-minute building change, drums outside the drum room | Each refused with the reason | US3 |
| 4 | Excuse exactly 24 h before and 23 h 59 min before; mark with a note | Excused, not excused; parent reads the note | US4 |
| 5 | Cancel a teacher's day; book a make-up; try a second excused make-up | SMS file only for same-day; second refused | US3, US5, US7 |
| 6 | Run invoices for a two-child family; mid-term sibling with a higher total | 7 800 + 4 860; then an additional invoice with a 540 credit | US6 |
| 7 | Load the example bank file with right, wrong and missing symbols, twice | One paid, others listed, nothing doubled | US6 |
| 8 | Move the clock past due + 7 and + 30 | One reminder; then listed and make-up booking blocked; card payment unblocks | US5, US6 |
| 9 | Open confirmation, confirm one student, pass the date | One keeps the time; one place is released | US8 |
| 10 | As a teacher and as another parent, request someone else's data by its address; download own data | Refused; export holds only own family | US9 |
| 11 | Rent, return, mark repair | Charges 900 + 2 000; deposit shown to repay; repair cannot be rented | US10 |
| 12 | Close a month with and without an unmarked lesson; download the file; try to edit | Refused, then closed, then edit refused | US11 |
| 13 | Compare director figures with the data | They agree | US12 |
| 14 | `./songthrush backup`; issue an invoice; close a month; change data; restore; issue another | Data restored; the invoice is still there and its number not reused; the month is still closed with the same marks; no message written twice | US13 |
| 15 | Confirm a concert that clashes with lessons | Preview, then cancellations with make-up rights | US14 |
| 16 | Stop the messages service, send an invoice, start it | Exactly one email file | edge case |
| 17 | Use parent and teacher screens at phone width, in both parent languages | Usable; no untranslated text | FR-045 |

The full acceptance scenarios are in [spec.md](./spec.md).
