# Songthrush Constitution

Songthrush is one system for the parents, teachers, office and director of a private music school
in Brno. `IDEA.md` describes the school and its rules.

## Core Principles

### I. No Lost Data, No Rewritten History

- Data MUST NOT be lost. Backups MUST be automatic, and restoring from them MUST be tested before
  real data is entered and at least once a year afterwards.
- Invoice numbers MUST increase with no gaps within each year, also when actions run at the same
  time or fail halfway.
- A sent invoice MUST NOT be edited or deleted; a correction is a new, traceable record.
- A closed month MUST NOT change.
- Changes to money, attendance and pay records MUST record who made them and when.
- Records are permanently deleted only under the retention rules of Principle III.

Rationale: the school's accountant, the law and the families' trust depend on these records.

### II. School Rules Are Exact and Tested

- The rules for money, attendance, make-up lessons, the timetable and teachers' pay MUST behave as
  the accepted specification states them.
- Each such rule MUST have automated tests, including its boundaries (for example, an excuse
  exactly 24 hours before a lesson). A change is not done while any test fails.
- Money MUST be calculated with exact decimal or integer arithmetic, never binary floating point.
- Dates, deadlines and lesson times MUST follow Europe/Prague time, including daylight saving.
- Prices, pay rates, school breaks and opening hours MUST be data that the school can change
  without a developer. A price or rate change MUST NOT alter past invoices or closed months.
- When a rule is missing or ambiguous, it MUST be asked of the school, not invented.

Rationale: a wrong rule shows up as a wrong invoice, wrong pay or a double-booked room.

### III. Personal Data Is Private by Default

- Access MUST be enforced where the data is served, not only hidden on screen.
- A parent sees only their own family. A teacher sees only their own students: the student's name,
  the parents' phone and email, and the notes. Only the office and the director see everything.
- A parent MUST be able to download all data kept about the family.
- A family's data MUST be deleted one year after it leaves; invoices are kept for ten years.
- Photo consent MUST be an explicit yes or no; no answer counts as no.
- Only data that a feature needs is collected. Real personal data MUST NOT be committed to the
  repository, used in tests or written to logs.
- Passwords and card numbers MUST NOT be stored in readable form; card numbers SHOULD never reach
  the system at all.

Rationale: many students are children, and the school is responsible for their data.

### IV. Two Non-Technical People Can Run It

- Every routine task MUST be possible in the user interface, without a developer, a command line
  or direct database access.
- Mistakes that cannot be undone MUST require confirmation that states what will happen.
- A failed email, text message, payment or bank file load MUST be visible to the office, with a
  way to resolve it.
- The simplest design and the fewest services that meet the requirements MUST be chosen; managed
  services SHOULD be preferred to ones the school has to operate. Added complexity MUST be
  justified in the plan.
- Features are built only when a specification asks for them.

Rationale: the school has no developer.

### V. Easy for Families, in Their Language

- Everything that parents see, including emails, text messages and invoices, MUST exist in Czech
  and in English. Screens for the office and teachers are in Czech.
- Signing in MUST be easy for a parent who has forgotten their password, without calling the
  office.
- Parent and teacher tasks MUST work on a phone.
- Parents choose which messages they get, except invoices and reminders, which are always sent.

Rationale: families should be able to do on their own what they now phone the office for.

## Constraints

- Prices and payments are in CZK. The school year has two terms: September to January and February
  to June.
- Handling of personal data MUST comply with the law that applies in the Czech Republic,
  including GDPR.
- Not yet decided: technology, hosting, card payments, text messages, sign-in method and VAT. Each
  MUST be decided and written down before work that depends on it is built. Technical choices
  MUST be explained so the school can understand their cost and consequences. VAT and other legal
  or accounting questions MUST be confirmed by the school or its accountant.
- Concerts come later, after everything else in `IDEA.md` works.

## Development Workflow

- Each feature goes through specification, plan and tasks before implementation.
- A feature SHOULD be small enough that the office can try it and judge it on its own.
- Specifications MUST be written so that people at the school can read and check them.
- Work is committed when a part is done. It is not pushed.

## Governance

This constitution overrides other project practices. `IDEA.md` states what the school wants; where
a specification departs from it, the specification MUST say so and the school MUST agree.

- **Amendments**: a change is proposed with its reason, approved by the project owner, and written
  to this file with a new version and date.
- **Versioning**: MAJOR for removing or redefining a principle, MINOR for a new principle or
  section or materially expanded guidance, PATCH for clarifications and wording.
- **Compliance**: every plan MUST check itself against these principles, and every review MUST
  verify them. An exception MUST be written in the plan with its reason and the simpler option
  that was rejected.

**Version**: 1.0.0 | **Ratified**: 2026-12-03 | **Last Amended**: 2026-12-03
