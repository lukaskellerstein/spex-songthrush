# Events: Summer Course

Rules of [001](../../001-songthrush-system/contracts/events.md) apply. Events of different names can
arrive in any order, so every handler is safe to repeat and works on the booking and payment ids.

| From | Event | Data | Used by |
|:--|:--|:--|:--|
| school | `summer_signup_submitted` | signup id, email, language | identity |
| billing | `summer_paid` | booking, payment, amount, paid_at, snapshot | school |
| billing | `summer_payment_failed` | booking, payment | school |
| billing | `summer_refunded` | booking, payment, reason | school |
| school | `summer_refund_due` | booking, payment, reason, by | billing |
| school | `summer_booked` | booking, payment, family, child, course names, days, times, room, amount, decision time | billing (confirms), messages |
| school | `summer_course_cancelled` | course, names, days; per family: children and amounts | messages |
| school | `summer_booking_refused` | booking, family, child, amount, reason | messages |

`summer_refunded` is sent when a refund is `done` or `by_hand`, and again after a restore.

## Request and reply

| Subject | Asked by | Answer |
|:--|:--|:--|
| `songthrush.school.summer_hold` | billing | for a booking and family: amount, hold_until, snapshot; or refusal |
| `songthrush.billing.summer_paid_before` | school | for a course and instant: booking, payment, amount, paid_at of unrefunded payments |
| `songthrush.school.confirm_signup` | identity | family id, name, language, course id; asking again returns the same |

## Card provider (changes [adapters.md](../../001-songthrush-system/contracts/adapters.md))

- `status(provider_ref)` unchanged.
- New `paid_at(provider_ref) -> instant | None`.
- New `refund(key, provider_ref, amount_czk) -> succeeded | failed`. Money returns to the card of
  that payment. The same `key` never pays out twice. An error means "unknown": ask again.
