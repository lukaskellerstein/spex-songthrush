# 006 Joining the school

Epic: st-huw

## Why
New students apply, try a lesson and get a place; when there is none they wait, first come, first served.

## What
- A parent applies on the website for a child, in Czech or English: course or instrument, days and times that suit, and what the child already plays.
- The office invites to a free trial lesson, then offers a place with teacher, time and room. The parent accepts or declines.
- Without a free place the application waits on the waiting list for that instrument or group; the office sees who is first.
- A student can start in the middle of a term.
- The form shows a placeholder privacy notice with an acknowledgement box.

## Not this
- The email about an offer: 010.
- The real privacy text: the owners supply it before real use.
- Price of a late start: 012.

## Acceptance
- A1 A visitor can send an application in Czech or English; it cannot be sent without acknowledging the privacy notice.
- A2 The office can invite to a trial lesson with teacher, time and room that obey the timetable rules; it costs the family nothing.
- A3 The office can offer a place; the offered time is held so it cannot be given to another student.
- A4 A parent can accept, which creates the place and its lessons, or decline, which frees the time.
- A5 Applications without a place are on a waiting list per instrument or group in order of arrival.
- A6 When a place becomes free, the office sees who is first.
- A7 A place can start in the middle of a term.

## Your words
> IDEA.md lines 56-65, 69

## Decisions
- D1 2026-12-04 A placeholder privacy notice in Czech and English with an acknowledgement box; the owners replace the text before real use. (my pick, ok)
- D2 2026-12-04 A teacher is paid for a free trial lesson (counted in 014). (my pick, ok)
- D3 2026-12-04 An applicant's parent confirms their email with a one-time link and sees the application and offer after signing in. (my pick, added while writing; not on the screen you approved)
- D4 2026-12-04 (build, st-huw) now: an application with a known parent email is added to that family (the family's contacts are not changed); a teacher's email is refused · was: "creates the family and applicant" · why: one email is one family
- D5 2026-12-04 (build, st-huw) now: school publishes notify {family_id, kind, params} when a family should be told something; kind "offer" has student, course_cs, course_en, teacher, weekday, time, start_date · was: "publishing an event" · why: messages knows addresses and choices
- D6 2026-12-04 (build, st-huw) now: declining an offer closes the application (it leaves the waiting list); the office sees a "freed" entry when others wait · was: not said · why: simplest
- D7 2026-12-04 (build, st-huw) now: a trial for a group course can also be a guest visit to one of its lessons · was: "a one-off lesson" · why: a group is tried by joining it

## Changes
