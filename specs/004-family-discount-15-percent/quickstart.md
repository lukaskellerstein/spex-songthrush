# Trying the Family Discount

Run after implementation. Nothing here exists yet.

## Setup

```sh
SONGTHRUSH_TEST_CLOCK=1 docker compose up -d --build
./songthrush sample-data          # prints the staff sign-ins; adds the 2026/27 discount rules
./songthrush clock 2027-01-18T10:00
```

Open <http://localhost:8080>. If port 8080 is taken by another checkout, stop that one first.

## Walk-through

| # | Do | Expect |
|:--|:--|:--|
| 1 | Director: open the discount screen | term 1 = 10 %, courses; term 2 = 15 %, courses and rent |
| 2 | A family with courses of 7 800 and 5 400 CZK and a rented instrument on the second child: make the term-2 invoices | 7 800; 4 590; rent 765 (13 155 for courses and rent), and a deposit of 2 000 if the rental is new; line text "15 % sibling discount" |
| 3 | Open the invoices of term 1 (sent) | amounts and text unchanged ("10 %"); no rent discount |
| 4 | Director: change term 2 to 20 % before invoicing, then back to 15 % | audited; accepted |
| 5 | After step 2, change term 2 again | refused: `discount_term_invoiced` |
| 6 | Delete the term-2 row in a test database and make invoices | refused: `discount_rule_missing` |
| 7 | `./songthrush clock 2027-02-10`; a sibling with a 7 800 course joins from the start | additional invoice: sibling 7 800, credit 810 for the first child (6 990 in all) |
| 8 | A discounted child's lesson is given back (20 lessons, 7 800) | credit 331 CZK |
| 9 | A late term-1 charge made on 2027-02-10 | uses 10 %, no rent discount |
| 10 | Book the summer course for two children of one family | same price for both |

## Automated checks

```sh
uv run pytest services/billing/tests/unit/test_charges.py services/billing/tests/integration
cd web && npx playwright test billing
```

Every worked amount in the [spec](./spec.md) is a test: 13 155; 7 800 / 4 590 / 2 550; 4 536 for the
part term; 810 credit and 6 990; 331 money back; rent 900 for the first child; deposit 2 000;
a sent invoice renders the same text before and after the change.
