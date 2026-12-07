# Quickstart: checking that it works

For use once built. Details: [HTTP and screens](./contracts/http-api.md),
[data model](./data-model.md).

## Automated checks

Other checkouts on this computer may run the same stacks, and `e2e/run.sh` removes its stack and
volumes. Give this one its own name and ports:

```sh
export COMPOSE_PROJECT_NAME=songthrush-002 E2E_PORT=48320 TEST_PG_PORT=56433 TEST_NATS_PORT=56223
./songthrush test unit
./songthrush test          # adds service tests and browser journeys; needs Docker
```

## Walk-through

Start the system with the test clock enabled (see README). Take family A with two children and
family B with one, all studying now, and send the term invoices. B pays.

| # | Do | Expect | Covers |
|:--|:--|:--|:--|
| 1 | Open confirmation for the next term. Move the clock to A's due date + 29; as office, confirm A's first child | accepted | US1.1 |
| 2 | Move to due date + 30 and wait a minute; as parent A, confirm the second child | refused; notice names the invoice, in Czech and in English | US1.2, US1.4 |
| 3 | As office, open the next-term list | A's students marked with number, amount, due date; B's not; the child confirmed in 1 still confirmed | US2, FR-008 |
| 4 | As office, confirm for A; enrol an A child directly in the next term; offer an A application a place there | all refused | US1.3, US4.1 |
| 5 | Offer an A application a place in the running term | accepted | US4.4 |
| 6 | Pay part of A's invoice by bank file and resolve it by hand | still refused; the amount owed is lower | US1.5 |
| 7 | Pay the rest by card or bank file | within a minute the mark is gone and parent A confirms | US3 |
| 8 | Repeat with a family that does not pay, and pass the confirm-by date | place released; waiting list shows who is first | US1.6 |
| 9 | As a teacher, and as parent B, ask for `/api/billing/unpaid` | teacher refused; B gets an empty list | US2.3 |

Keep the confirm-by date later than A's due date + 30, or step 2 meets "confirmation closed" first.

The term dates must leave room for this: the confirm-by date is at least 15 days before the next
term starts.

## Results

Run on 2026-12-07 on a fresh system with the test clock, by a temporary browser script that was not
kept. The lasting checks are `services/school/tests/integration/test_holds.py`,
`services/billing/tests/integration/test_overdue.py` and the second journey in
`e2e/tests/us8-continuation.spec.ts`.

| # | Result |
|:--|:--|
| 1 | Pass: accepted at due + 29 |
| 2 | Pass: refused; the notice shows number, amount, due date and variable symbol; Czech (family A) and English (a third family, C) |
| 3 | Pass |
| 4 | Pass: confirm, direct enrolment and offer all answered `family_held_back` |
| 5 | Pass |
| 6 | Pass: still refused, amount owed lower by the 800 CZK paid |
| 7 | Pass: lifted within a second of the card payment |
| 8 | Pass |
| 9 | Pass: teacher `403`, parent B an empty list |

**Seen on the way**: between the moment billing lists an invoice as overdue and its next run of the
overdue job (up to a minute), the office's list already marks the family while school still accepts
a confirmation. This is the limit in [research.md](./research.md) R1.
