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

## Changes
