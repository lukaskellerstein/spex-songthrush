---
id: 2
type: story
title: "The office and director set up the school"
parent: initiative-songthrush
covers: [R2]
after: [1]
refined: true
hitl: false
risk: medium
---

# The office and director set up the school

## Description

School year, terms, breaks, buildings, rooms, courses with prices, teachers' profiles and their availability can be entered, and the lesson dates of a term follow from them.

## Requirements

1. **School year** (R2)
   **Given** the office
   **When** it enters a school year with two terms and its breaks
   **Then** Czech public holidays (fixed dates and Easter-based Good Friday and Easter Monday) are excluded automatically and the term shows every teaching date

2. **Buildings and rooms** (R2)
   **Given** the office
   **When** it enters buildings with opening hours per weekday and rooms with capacity and equipment (piano, grand piano, drum kit, hall)
   **Then** they are saved and editable

3. **Courses and prices** (R2)
   **Given** the director
   **When** prices are set for a school year
   **Then** individual lessons (7 instruments x 30/45/60 min, price by length) and group courses (music theory 1-4, Little Songbirds, two ensembles: weekly slot to come, size limit, age range, duration, price) carry that year price; only the director changes prices; a new year can copy the last one

4. **Teachers** (R2)
   **Given** a teacher account created in identity
   **When** the event arrives
   **Then** a teacher profile appears; the office sets instruments taught, and the teacher or office enters availability per building and weekday within opening hours

5. **Roles** (R2)
   **Given** a teacher or parent
   **When** they try to change setup data
   **Then** they are refused

## Boundaries

- No families, enrolments or lessons yet (stories 3 and 4).
- Piano needs a room with a piano (a grand counts); drums only the drum room; a group needs capacity >= its size limit.

## References

- source — IDEA.md, sections: What we teach, The buildings and the rooms, The school year, The timetable (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
