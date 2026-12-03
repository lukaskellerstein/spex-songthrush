# Constitution review of the built system

Constitution 1.0.0. "Test" means an automated test shows it; "Code" means it was read in the code
only. This is the builder's own review, not an independent one.

| Principle | Point | Result | Evidence |
|:--|:--|:--|:--|
| I | Automatic backups; restore tested | Met, one part unproven | `e2e/restore/*.sh`. A copy at start is tested; waiting for 02:00 is not. Yearly test is a README instruction |
| I | Invoice numbers without gaps | Met | Test: billing `test_numbering.py` |
| I | Sent invoice never edited or deleted | Met | Database trigger `invoice_is_final`; only the 10-year retention job may delete |
| I | Closed month never changes | Met | Database triggers in school and billing; tests `test_month_lock.py`, `test_month_close.py` |
| I | Money, attendance, pay changes say who and when | Met after a fix | `audit` table. Cancellations did not record it until this review. Lessons changed by a scheduled job or a weekly booking over a concert are recorded as `system` |
| II | Rules behave as specified, with boundary tests | Met for the listed rules | unit and integration tests per service |
| II | Exact money arithmetic | Met | Code: integers and `Decimal`; no `float` in services |
| II | Europe/Prague time | Met | Test: clock and 24-hour tests |
| II | Prices, rates, breaks, hours are data | Met | office and director screens |
| II | Missing rules asked, not invented | **Not fully met** | See "Choices the school has not made" |
| III | Access enforced at the server | Met | journey `us9-access.spec.ts` |
| III | Teacher sees own students, with parents' phone and email | Met after a fix | contacts were missing until this review; test `test_teacher_contacts.py` |
| III | Download, deletion after a year, photo consent | Met | school, billing, messages privacy tests |
| III | No personal data in logs or repository | Met for what is checked | `log-redaction.spec.ts` (addresses, a name, a sign-in link); no keys found in the repository; test data is made up |
| III | Passwords unreadable, no card numbers | Met | Argon2; the pretend provider asks for no card data |
| IV | Routine tasks in the interface | Met for daily work | first director, sample data and restore are commands, as the owners asked |
| IV | Irreversible actions confirmed | Met after a fix | invoice run, credit note, repayment, statement row and deposit had none |
| IV | Failures visible with a way out | Met after a fix | messages retry, statement rows, backup warning; failed card payments were not shown |
| V | Czech and English for parents | Met for screens | `phone-languages.spec.ts` checks for untranslated keys and width; the wording was not read by a person |
| V | Sign-in without a password; works on a phone; message choices | Met | journeys us1, us4, us7, phone-languages |
| Constraints | GDPR | **Not assessed** | needs the school or a lawyer |
| Constraints | VAT | Owners' decision: none | `owner-decisions.md` |

## Choices the school has not made

Made while building, where the specification was silent. The school should confirm or change them.

1. A term's invoices cannot be issued more than 14 days before the term starts.
2. A single lesson, trial or make-up time cannot be booked into a concert. A weekly time that runs
   over a concert evening is accepted, and that one lesson is cancelled by the school (with a
   make-up right and a message), because refusing it would block whole terms for one evening.
3. Reports: "students" counts those with a place in the term, including who left; the waiting list
   is today's, not the term's; a lesson was "held" if at least one student attended.
4. The weekly picture of room use counts booked time against the building's opening time.
