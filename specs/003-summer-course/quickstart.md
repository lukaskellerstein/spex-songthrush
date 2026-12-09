# Trying the Summer Course

Run after implementation. Nothing here exists yet.

## Setup

```sh
SONGTHRUSH_TEST_CLOCK=1 docker compose up -d --build
./songthrush sample-data          # prints the staff sign-ins
./songthrush clock 2027-04-01T10:00
```

Open <http://localhost:8080>. Emails are files in `outbox/email/`. If port 8080 is taken by
another checkout, stop that one first or change the published port.

## Walk-through

| # | Do | Expect |
|:--|:--|:--|
| 1 | Office: new summer course, first day 12 July 2027, publish without a price | refused, price named |
| 2 | Add price and teacher, publish | five mornings 9:00–12:00 in the hall |
| 3 | Not signed in: `/summer`, give a new email, open the link from the outbox | signed in, booking form |
| 4 | Enter a child aged 6, then one aged 9; press **Zaplatit** | first refused; second booked, one email |
| 5 | Book another child and press **Selhat** | no booking, place free |
| 6 | Book until 5 children; `./songthrush clock 2027-07-05T09:00` | within a minute: cancelled, 5 refunds, one email per family |
| 7 | New course, 19 July, 6 children, clock to 12 July 9:00 | going ahead, no refund, give up not offered |
| 8 | Repeat 6 with one payment made with "refund fails" | office sees it; retry or record by hand |
| 9 | Close July after 31 July | the teacher has 15 group hours |

## Automated checks

```sh
./songthrush test                 # unit, service and browser journeys, with e2e/tests/summer.spec.ts
sh e2e/restore/test_restore.sh    # also: a booking and a refund made after the backup survive
```

Boundaries that must have tests (Principle II): age 7 and 12 on the first day; the 12th and 13th
place, also two at once; a payment at, just before and just after the decision time; 5 and 6
children; give up one minute before and at the decision time; a refund run twice.
