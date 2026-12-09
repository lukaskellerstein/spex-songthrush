# HTTP interface: Family Discount

Conventions as in [001](../../001-songthrush-system/contracts/http-api.md): behind `/api/billing`,
refusals are `409` with a code. No change to any existing path or to what parents can call.

| Method and path | Who | Does |
|:--|:--|:--|
| `GET /family-discounts` | office, director | every row: school year, term number, percent, covers_rent, and `locked` (an invoice exists for that term) |
| `PUT /family-discounts` | director | `{school_year_id, term_number, percent (0..100), covers_rent}` creates or changes the row. Codes: `discount_term_invoiced` (a term with sent invoices; nothing changes), `unknown_term` (no such term in the school year) |

Changed behaviour of existing paths:

| Path | Change |
|:--|:--|
| `POST` run of term invoices (`/invoices/run`) and the draft view | refused with `discount_rule_missing` (names the term) when the term has no row |
| `GET /invoices/{id}` and the invoice document (cs, en) | a discounted line says "{percent} % sibling discount"; an old invoice says 10 as before |
| rent lines in the draft | `rent` shows the discounted amount and `percent`; a later difference is a `rent_adjustment` line |

The office screen shows the table with a lock mark; the director's form is disabled for a locked row
and shows the code's reason.
