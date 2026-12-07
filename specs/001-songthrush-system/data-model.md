# Data Model

Four databases. An id from another service is stored as a plain value, never a foreign key.
Every database also has `outbox_event`, `processed_event` and (where money, attendance or pay
change) `audit_entry` (who, when, what, before, after). Ids are UUIDs; times are UTC instants.

## identity

| Entity | Fields | Rules |
|:--|:--|:--|
| account | kind (parent, staff), email, role (parent, teacher, office, director), name, language, password_hash?, family_id?, teacher_id?, disabled | unique (kind, email lower-case); parents have no password |
| session | token_hash, account_id, expires_at | removed on sign-out or disable |
| sign_in_link | token_hash, account or application id, expires_at, used_at | 15 minutes, single use |
| failed_attempt | email, at | drives the delay |

Who may create or reset: director → office; office → teacher; command → director. Parent accounts
follow family contacts from school.

## school

| Entity | Fields | Rules |
|:--|:--|:--|
| building | name | |
| opening_hours | building, weekday, from, to | |
| room | building, name, capacity, has_piano, has_grand, is_drum_room, is_hall | |
| school_year | label | two terms |
| term | year, number, first_day, last_day, confirm_by? | no overlap |
| closed_day | year, date, kind (holiday, break), name_cs, name_en | no lessons; both names required |
| course | kind (individual, group), instrument?, level?, name_cs, name_en, minutes | both names required; individual: 30, 45, 60 |
| group | course, term, teacher, room, weekday, start, size_limit, min_age, max_age | room capacity ≥ limit; age on first day of term |
| teacher | name, contact, active | |
| availability | teacher, building, weekday, from, to | |
| family | language, left_on?, erased_at? | |
| contact | family, name, email, phone | 1 or 2 emails; an email belongs to one family |
| student | family, name, birth_date, photo_consent (default no), plays | |
| application | student data, contacts, course, preferred times, experience, submitted_at, state, closed_at? | see states; not joined: deleted 1 year after `closed_at` |
| enrolment | student, term, course, group? or (teacher, room, weekday, start), starts_on, ends_on?, state, previous_enrolment? | |
| lesson | kind (regular, trial, makeup), term, teacher, room, date, start, minutes, starts_at, enrolment? or group?, state (planned, cancelled_teacher, cancelled_school, moved), moved_to? | exclusion constraints on teacher and room for lessons not cancelled |
| participant | lesson, student, period, mark (attended, excused, not_excused, cancelled_teacher, cancelled_school), note, marked_by | exclusion on student; one mark per student |
| excuse | participant, received_at, in_time | in_time = starts_at − received_at ≥ 24 h |
| makeup_offer | teacher, room, date, start, minutes, state (free, booked, withdrawn) | occupies teacher and room |
| makeup_booking | offer, original participant, lesson, booked_at, state (booked, held, returned, forfeited) | one live booking per offer and per original |
| month_lock | year, month, locked_at | no change to lessons or marks inside |
| family_block | family, blocked | copy from billing |
| concert | date, start, end, state (draft, confirmed) | hall |
| concert_item | concert, order, student, piece, teacher | |

**Application states**: `unconfirmed → new → (trial_booked →) (waiting ↔ offered) → accepted`;
`offered → declined`; any open state → `withdrawn`.

**Enrolment states**: `offered → active → ended`; next term: `awaiting_confirmation → active`
(confirmed) or `lapsed` (date passed). Offered and awaiting enrolments hold their time.

**Make-up rights** are derived, not stored:

- original individual lesson marked cancelled (teacher or school): right until a booking is held or
  forfeited;
- excused: right only if the course has no held, booked or forfeited excused make-up this term;
- booking returned when the teacher or school cancels it, or the parent cancels ≥ 24 h ahead;
  forfeited when cancelled or excused later;
- the lesson created by a booking never creates a right of its own;
- booking refused while the family is blocked.

A blocked family also gets no place in a coming term
([002](../002-unpaid-blocks-next-term/spec.md)).

## billing

| Entity | Fields | Rules |
|:--|:--|:--|
| school_details | name, address, company_id, bank_account | director edits |
| price | school_year, course_id, amount | director only |
| pay_rate | teacher, kind (individual, group), per_hour, valid_from | director only; not before an open month |
| term_copy | school year, number, first and last day, confirm_by | from events |
| family_copy, student_copy, teacher_copy, enrolment_copy | names, language, birth date, course, term, lessons in term `N`, lessons charged `k` | from events; `N` fixed at first charge |
| number_counter | series (invoice, credit_note), year, last | locked while issuing |
| invoice | number, family, term, issued_on, due_on, total, snapshot, state (issued, paid), reminded_at? | never updated except state and reminder; never deleted |
| invoice_line | invoice, kind (course, adjustment, rent, deposit, credit_used), enrolment?, rental?, amount | whole CZK |
| credit_note | number, invoice, enrolment?, amount, reason, snapshot | counts against "already invoiced" (R8) |
| credit_entry | family, amount (+/−), reason (money_back, adjustment, correction, used, repaid), reference, unique source key | balance = sum |
| statement_import | file hash, loaded_by, rows | |
| statement_row | import, date, amount, currency, symbol, account_name, message, row_hash, occurrence, state (matched, to_sort, resolved), invoice?, resolution | |
| card_payment | invoice, provider_ref, state (started, succeeded, failed, cancelled) | |
| payment | invoice, amount, source (bank, card, manual), at | |
| instrument | number (unique), type, size, condition, state (available, rented, repair, retired) | |
| rental | instrument, student, from, returned_on?, return_condition?, deposit_repaid_on? | one open rental per instrument |
| month_close | year, month, closed_at, closed_by | unique; immutable |
| pay_line | month_close, teacher, individual_minutes, individual_pay, group_minutes, group_pay | |

Overdue: `due_on + 7` sends one reminder; `due_on + 30` unpaid lists it and blocks the family.
Rent is added to the term invoice, or an additional one, once per rental per term; the deposit
once per rental.

Pay per teacher and month: `minutes / 60 × rate valid on the lesson date`, summed per kind, then
rounded down to whole CZK per teacher and kind.

## messages

`contact_copy` is filled from the first story on, because the offer email needs it.

| Entity | Fields | Rules |
|:--|:--|:--|
| contact_copy | family, names, emails, phones, language | from events |
| preference | family, topic (offer, cancellation_email, cancellation_sms, makeup_booked, announcement), on | default on; invoice, reminder and sign-in cannot be off |
| message | key (unique), channel, family?, topic, language, recipient, subject, body, state (pending, written, skipped, failed), error | key makes sending happen once |
| announcement | author, audience (teacher, course, school), subject and body in cs and en, family ids | |

Sign-in link messages do not keep the link after writing.

## Erasure (one year after `family.left_on`)

School removes contacts, student names, birth dates, notes and applications, keeping anonymous
lesson rows for pay and statistics. Identity removes accounts. Messages removes copies, messages and
outbox files. Billing keeps invoices, credit notes, their snapshots and payments for ten years, and
removes the other copies. A family with money owed either way is listed for the office instead of
being erased silently. Copies in events, sent outbox rows, audit entries and
bank rows expire as in research R18.
