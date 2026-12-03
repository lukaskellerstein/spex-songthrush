# 003 Families and teachers

Epic: st-ng8

## Why
The system must know the families, their children and the 22 teachers before anything can be planned.

## What
- A family has one or more children, or is one adult student, with contacts, language and each child's photo answer.
- A teacher has contacts, subjects and teaching hours for each building.

## Not this
- Importing today's spreadsheets: not asked for.
- Applications: 006.
- Rates: 013.
- Download and deletion of data: 015.

## Acceptance
- A1 The office keeps a family with sign-in email, phone, language (Czech or English) and one or more students with birth date; an adult student is a family of one.
- A2 A student keeps a yes or no answer for concert photos, and a family can be marked as left with a date.
- A3 The office keeps a teacher, linked to their account, with the subjects they teach.
- A4 A teacher enters the hours they can teach for each building; the office can edit them.
- A5 The sample data command adds 22 teachers and about 40 families, all made up.

## Your words
> IDEA.md lines 9-15, 77-78, 179-182
>
> Sample data: one command loads made-up sample data for trying it out: the two buildings and 11 rooms of the idea, 22 teachers, about 40 families, the price table of the idea, and the school year 2026/27 (term 1: 1 September 2026 to 31 January 2027; term 2: 1 February to 30 June 2027; the Czech public holidays; autumn break 29 and 30 October 2026; Christmas break 23 December 2026 to 3 January 2027; half-term day 29 January 2027; spring break 8 to 12 March 2027; Easter break 25 March 2027). The sample data never loads by itself.

## Decisions
- D1 2026-12-03 One sign-in email per family. (my pick, ok)
- D2 2026-12-03 The teacher enters their own hours, and the office can edit them. (my pick, added at writing)
- D3 2026-12-03 Sample emails use example.com, and sample phone numbers are made up. (my pick, added at writing)

## Changes
