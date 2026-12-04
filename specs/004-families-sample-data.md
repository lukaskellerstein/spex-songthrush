# 004 Families and sample data

Epic: st-8kr

## Why
Every student belongs to one family account, and the owners want to try the system with made-up data.

## What
- A family has one or more students and up to two parent email addresses, phone numbers, a language and a yes or no to concert photos for each child. An adult student is a family of one.
- The office can see and add families by hand; a parent sees only their own family.
- One command loads made-up sample data. It never loads by itself.

## Not this
- Importing the school's current spreadsheets: not asked for.
- Applying on the website: 006.
- Download and deletion of data: 016.
- Sample timetable: 005. Sample instruments: 011.

## Acceptance
- A1 The office can add and edit a family, its parents and students; an adult student is a family of one.
- A2 A family holds up to two parent emails, and each can sign in with a link.
- A3 A parent sees and edits their own family's contacts, language and photo yes or no, and no other family.
- A4 Only the office and the director see all families.
- A5 One command loads the two buildings, 11 rooms, 22 teachers, about 40 families, the price table and school year 2026/27 with the listed holidays and breaks.
- A6 Starting the system loads no sample data.

## Your words
> Sample data: one command loads made-up sample data for trying it out: the two buildings and 11 rooms of the idea, 22 teachers, about 40 families, the price table of the idea, and the school year 2026/27 (term 1: 1 September 2026 to 31 January 2027; term 2: 1 February to 30 June 2027; the Czech public holidays; autumn break 29 and 30 October 2026; Christmas break 23 December 2026 to 3 January 2027; half-term day 29 January 2027; spring break 8 to 12 March 2027; Easter break 25 March 2027). The sample data never loads by itself.
>
> IDEA.md lines 11-12, 179

## Decisions
- D1 2026-12-04 A family can have two parent email addresses. (my pick, ok)
- D2 2026-12-04 The office can add families by hand. (my pick, ok)
- D3 2026-12-04 Sample data also gets places, a timetable and instruments, added by the specs that make them. (my pick, ok)
- D4 2026-12-04 (build, st-8kr) now: school publishes family.saved {id, name, language, parents[{id,name,email,phone}], students[{id,name}]}; identity makes parent accounts (account id = parent id), billing and messages keep copies · was: "parent accounts through events" · why: later specs use these copies
- D5 2026-12-04 (build, st-8kr) now: a parent changes names, phones, language and photo yes or no; only the office changes a parent's email or the children · was: "contacts" · why: a mistyped sign-in email would lock the parent out
- D6 2026-12-04 (build, st-8kr) now: one email address is a parent or a staff member, not both · was: not said · why: one account per address
- D7 2026-12-04 (build, st-8kr) now: sample data is loaded by ./scripts/sample-data.sh (identity.sample, then school.sample); later specs add steps to school.sample.STEPS or the script · was: "one command" · why: no service writes another's database

## Changes
