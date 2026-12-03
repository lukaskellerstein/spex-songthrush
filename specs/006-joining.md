# 006 Joining the school

Epic: st-2ay

## Why
New students apply on the website instead of phoning, and places go out fairly.

## What
- A parent applies on the website; the office runs the trial lesson, the offer and the waiting list.
- A student can start in the middle of a term.

## Not this
- Confirming for the next term: 007.
- The price of a part term: 010.

## Acceptance
- A1 Without signing in, a parent applies for a child with course or instrument, suitable days and times and what the child already plays, in Czech or English, after seeing the privacy notice; this makes the parent account.
- A2 An application with no free place is on the waiting list of that instrument or group, first come first served, and when a place becomes free the office sees who is first.
- A3 The office invites the child to a free trial lesson with a teacher, date and room that clash with nothing, and the parent gets an email.
- A4 The office offers a place (teacher, weekly time, room) that passes the timetable rules, holds it, and the parent gets an email.
- A5 The parent accepts or declines; accepting puts the student in the timetable, declining frees the place.
- A6 A place accepted during a term has lessons only from its start date.

## Your words
> IDEA.md lines 56-69

## Decisions
- D1 2026-12-03 The first application makes the parent account. (my pick, ok)
- D2 2026-12-03 The privacy notice text is a placeholder that the school must supply. (my pick, ok)
- D3 2026-12-03 An offer does not expire by itself; the office can withdraw it. A declined offer closes the application, and the office can reopen it. (my pick, added at writing)
- D4 2026-12-03 The trial invitation is sent by email. (my pick, added at writing)
- D5 2026-12-03 (build, st-1yy) now: the public form is `/apply` (`GET` and `POST /api/school/apply`, no sign-in; applications are in school, table `applications`); an application with a known family email adds the child to that family (same name and birth date: the same student) and changes nothing else in it; a staff email is refused (`email_taken`); the same child and course twice while open is one application; the office reads `/api/school/applications` · was: not said · why: anyone can send the form, so it must not overwrite a family
- D6 2026-12-03 (build, st-r06) now: every `waiting` application is on the list of its instrument or group course (`/api/school/waiting`), ordered by when it was sent, also after a withdraw or reopen; a freed place is recorded (table `freed_places`) when a weekly lesson is removed, a group loses a student, an offer is withdrawn or declined, or a family gets a leaving date; it shows until it is offered or the office dismisses it · was: not said · why: instruments have no fixed number of places
- D7 2026-12-03 (build, st-y07) now: a trial lesson is 30 minutes on a teaching day, is kept on the application (not in `lessons`), and counts as a clash for timetable lessons, offers and other trials; teachers and parents do not see it in their timetables · was: not said · why: simplest data that fits A3
- D8 2026-12-03 (build, st-ll8) now: an offered place is held on the application, not in the timetable; `planning.check` counts held places and trial lessons (teacher, room, student, travel, group size), so a new rule or a new kind of lesson must go through it; a group lesson with a held place cannot be moved or removed (`offer_held`) · was: the rules compare only weekly lessons (st-geq) · why: A4 holds the place
- D9 2026-12-03 (build, st-0w5) now: accepting makes or joins the weekly lesson through `timetable.save` and clears the family's leaving date; the parent answers under `/api/school/my/offers`, the office withdraws and reopens · was: not said · why: a family that comes back is a current family
- D10 2026-12-03 (build, st-90b) now: a place starts on the offered date, or with the term, and never before the day the parent accepts · was: not said · why: no lessons in the past

## Changes
