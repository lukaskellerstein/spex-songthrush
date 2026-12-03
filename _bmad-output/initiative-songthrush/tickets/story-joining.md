---
id: 3
type: story
title: "A family applies, tries a lesson and gets a place"
parent: initiative-songthrush
covers: [R3]
after: [2]
refined: true
hitl: false
risk: high
---

# A family applies, tries a lesson and gets a place

## Description

A parent applies on the website, the office invites to a free trial and offers teacher, weekly time and room, the parent accepts or declines in the family area, and full courses queue first come, first served.

## Requirements

1. **Apply** (R3)
   **Given** a visitor on /apply in Czech or English
   **When** they apply for a child or for themselves (instrument or group, days and times that suit, what they already play, photo consent)
   **Then** family, student and application are stored, `school.family_changed` is published so the parent can sign in; per A16 an existing email gets the application added without changing family data or revealing it

2. **Trial** (R3)
   **Given** a new application
   **When** the office invites to a free trial with date, time, teacher, room
   **Then** the parent sees it and gets an email; it is clash-checked and costs nothing

3. **Offer** (R3)
   **Given** an application
   **When** the office offers teacher, weekly time, room (or a group course) and a start date
   **Then** it is refused unless teacher availability, room, opening hours, equipment, capacity, size limit and age range allow it and nobody is double booked including the 30-minute building move; the offer holds the slot; `school.place_offered` is published

4. **Accept or decline** (R3)
   **Given** an open offer
   **When** the parent accepts or declines
   **Then** accept creates an enrolment from the start date; decline frees the slot

5. **Waiting list** (R3)
   **Given** no free place
   **When** the office puts the application on the waiting list
   **Then** the list per instrument or group is ordered by application time; when a place frees the office sees who is first

6. **Family area** (R3)
   **Given** a signed-in parent
   **When** they open the family area
   **Then** they see and edit only their own contacts, language, children, photo consent, applications and offers

7. **Office families** (R3)
   **Given** the office
   **When** it searches families
   **Then** it sees everything, can add a family by hand, and mark one as left

## Boundaries

- The clash and room rules live in one module (AD-8) that story 4 reuses for lessons.
- Enrolments here produce `school.enrolment_changed` once lessons exist (story 4).

## References

- source — IDEA.md, sections: Joining the school, Who uses it, Languages, Personal data (binding in full for this story)
- prd — _bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md (decisions D1-D10, answers A1-A24, invariants)
- architecture — _bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md (AD-1..AD-13, Contract Index)

## Notes

- Decision: 2026-12-03 the web screens for these criteria are part of this story, with automated tests of the domain rules and of access control.
- From ticket 2: place offers must use school's rules.room_suits, within_hours and availability together (opening-hours changes keep old availability); group courses have no size limit or ages until the office enters them, and such a group suits no room; group course attributes are not per year, only prices are; term names are not stored (terms have number 1/2).
