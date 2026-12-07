# Data Model

No new table, column, migration or event. The existing model is in
[001 data-model](../001-songthrush-system/data-model.md).

## Family hold (derived)

| Where | What | Role here |
|:--|:--|:--|
| billing `invoice` | `state = issued` and `due_on <= today − 30 days` (Prague date) | the rule (FR-001); source of `GET /unpaid` |
| billing `family_block_state` | last value sent | sends changes only |
| school `family_block` | `family_id`, `blocked` | read by the guard, as for make-up booking |

`blocked` now means two things: no make-up booking, and no new place. A family with no row is not
blocked.

```text
not held ──(an invoice reaches due + 30 with money owing; overdue job)──▶ held
held ──(no such invoice remains: card, statement, hand matching, credit note)──▶ not held
```

## Next-term place (existing enrolment states)

| Change | While held back |
|:--|:--|
| (none) → `awaiting_confirmation` (opening) | allowed |
| `awaiting_confirmation` → `active` (confirm) | **refused** |
| `awaiting_confirmation` → `lapsed` (date passed) | unchanged |
| (none) → `offered` or `active`, term not started | **refused** |
| `offered` → `active` (accept), term not started | **refused** |
| `active` stays `active` | unchanged |

A refused action changes nothing: no enrolment, no lesson, no application state, no message.
