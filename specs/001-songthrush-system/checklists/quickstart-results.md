# Quickstart walk-throughs: results (2026-12-03)

**This is not the walk-through T186 asks for, which stays open.** It was not done from a clean
checkout or by a person following the steps, and the system was never started on the default
port 8080. It records what automated checks showed for each row.

"Live" means shown against the running system in containers. "Service test" means one service,
with a real database, but not the whole system.

| # | Live | Service test only |
|:--|:--|:--|
| 1 | sign-ins and the single-use link (`us1`) | |
| 2 | apply, confirm, offer, accept (`us2`) | trial booking, closed days, full group to waiting list |
| 3 | teacher clash refused (`us3`) | building change, drum room |
| 4 | excuse, mark, note (`us4`) | the 24 h boundary |
| 5 | make-up booked (`us5`), text only same day (`us7`) | second excused make-up refused |
| 6 | 7 800 + 4 860 (`us6`) | later sibling, 540 credit |
| 7 | right and missing symbol (`us6`) | wrong symbol, loading twice |
| 8 | | reminder, block, unblock |
| 9 | confirm, lapse (`us8`) | |
| 10 | refusals (`us9-access`) | export holds only own family |
| 11 | rent, return, repair (`walkthrough`) | |
| 12 | a month closed (restore test) | unmarked refused, file, edit refused |
| 13 | | director figures |
| 14 | backup, restore, numbers, month, messages (`test_restore.sh`) | the next number after a restore |
| 15 | preview and cancellation (`walkthrough`) | make-up rights |
| 16 | one email after messages was stopped (`walkthrough`) | |
| 17 | phone width, no untranslated keys (`phone-languages`) | |

`./songthrush test` passed as a whole. `kubectl kustomize deploy/k8s/overlays/example` renders;
nothing was applied to any cluster.

## Full size (SC-008, part of SC-004)

`sh e2e/perf/run.sh` with 280 students (258 weekly individual lessons, 24 group places), 22
teachers and 11 rooms, one user, on the developer's computer:

- nine office screens: 34 to 551 ms (limit 2 s); parent and teacher screens were not timed;
- the term invoice run: 202 invoices in 3.4 s. SC-004 also counts the office's own preparation,
  which only a timed trial can show.
