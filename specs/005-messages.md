# 005 Messages

Epic: st-qty

## Why
Parents should learn what happens without phoning the office.

## What
- Email and text messages go through one interface each into the outbox, from Czech and English templates.
- Parents choose which messages they get.
- The office writes one email to a group of parents.

## Not this
- Real mail or text message accounts: out of scope.
- Each automatic message is sent by the spec of its event: 006, 008, 009, 010, 011.

## Acceptance
- A1 A text message is written as a file in the outbox through one text message interface.
- A2 Automatic messages use the family's language, and each sent message is logged.
- A3 A parent turns each kind of message on or off, except invoices, reminders and sign-in links, which always go.
- A4 The office writes one email to the parents of one teacher's students, of one course, or of the whole school, and each family gets it once.

## Your words
> IDEA.md lines 154-163
>
> Email and text messages: no real mail server and no real text message service. Each message is written as a file into a local outbox folder, behind one interface for email and one for text messages.

## Decisions
- D1 2026-12-03 Parents can turn off any message except invoices, reminders and sign-in links. (my pick, ok)
- D2 2026-12-03 The choices hold every message kind from the start, text messages included. (my pick, added at writing)
- D3 2026-12-03 (build, st-4io) now: a service sends a message by publishing `songthrush.message.requested` {kind, account_id, data} (`common.fields.MESSAGE_REQUESTED`); the kinds, their fields and Czech and English texts are in `messages/templates.py`: signin_link, trial_invitation, place_offer, lesson_cancelled, lesson_cancelled_sms, makeup_booked, invoice, reminder, office · was: `songthrush.email.requested` {to, subject, body} (st-c8p) · why: messages must pick the language and apply the parent's choice · replaces st-c8p
- D4 2026-12-03 (build, st-4io) now: school tells messages how to reach each family (`songthrush.school.family_saved`); a message for an account that messages does not know yet is tried again until it is · was: not said · why: messages cannot read school's database
- D5 2026-12-03 (build, st-4io) now: the sign-in link is in the family's language, and in the sign-in page's language only for an account with no family · was: the language the parent used (st-x8t) · why: A2
- D6 2026-12-03 (build, st-4io) now: the log of sent messages (kind, address, language, subject, no body) is at `GET /api/messages/log` for the office; there is no screen for it · was: not said · why: a body can hold a sign-in link
- D7 2026-12-03 (build, st-maa) now: a text message is `outbox/sms/<event id>.txt`; a family with no phone number gets none · was: not said · why: same shape as email

## Changes
