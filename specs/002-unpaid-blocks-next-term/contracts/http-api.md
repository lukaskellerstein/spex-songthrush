# HTTP and screen changes

Changes to [001 http-api](../../001-songthrush-system/contracts/http-api.md). Events and requests
between services do not change.

## school

New refusal, `409` with code `family_held_back` and no details:

| Endpoint | Who gets it | When |
|:--|:--|:--|
| `POST /enrolments/{id}/confirm` | parent, office, director | family held back |
| `POST /enrolments` | office, director | held back and term not started |
| `POST /applications/{id}/offer` | office, director | held back and term not started |
| `POST /offers/{id}/accept` | parent | held back and term not started |

Another family's enrolment or offer still answers `404`, before any look at the hold.

## billing

| Endpoint | Before | After |
|:--|:--|:--|
| `GET /unpaid` | office, director: all | office, director: all; parent: own family only |

Teachers stay refused. The shape of the answer does not change.

## Screens

| Screen | Shows |
|:--|:--|
| Office, next term (Czech) | a column marking each student of a family in `/unpaid`: invoice number, amount owed, due date, one line per invoice; the error if `/unpaid` fails |
| Parent, continuing (cs, en) | above the list, when `/unpaid` is not empty: why no place can be confirmed, and per invoice number, amount, due date, variable symbol and a link to the document |
| Parent, my applications (cs, en) | the same notice |
| Office, applications and timetable | the text of `errors.family_held_back` after a refused action |

`errors.family_held_back` is read by parents and staff: it says that the family has an invoice
unpaid 30 days after its due date, and that no place in a coming term can be given until it is paid.
