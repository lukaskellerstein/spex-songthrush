# 002 Parent sign-in and message outbox

Epic: st-6zm

## Why
Parents forget passwords, so signing in must be easy for them.

## What
- Every email and text message is written as a file into a local outbox folder, behind one interface for email and one for text messages.
- A parent signs in with a one-time link sent to their email, with no password.
- Messages to parents are in the family's language, Czech or English.

## Not this
- Which events send a message, parents' choices, office emails: 010.
- A real mail server or text message service.

## Acceptance
- A1 Sending an email writes one file with recipient, subject and body into the outbox.
- A2 Sending a text message writes one file with the phone number and text into the outbox.
- A3 A parent who enters a known email gets a link that signs them in once; a used or expired link is refused.
- A4 An unknown email gets the same answer on screen as a known one, and no link.
- A5 A message to a family is in that family's language.

## Your words
> Email and text messages: no real mail server and no real text message service. Each message is written as a file into a local outbox folder, behind one interface for email and one for text messages.
>
> Signing in: parents sign in with a one-time link that we send to their email, with no password.
>
> IDEA.md lines 184-187, 199-202

## Decisions
- D1 2026-12-04 Fake outbox behind one interface for email and one for text messages. (the owners' words)
- D2 2026-12-04 A link works once and expires after 30 minutes. (my pick, added while writing; not on the screen you approved)

## Changes
