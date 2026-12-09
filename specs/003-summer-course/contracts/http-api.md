# HTTP interface: Summer Course

Conventions as in [001](../../001-songthrush-system/contracts/http-api.md): behind `/api/<service>`,
refusals are `409` with a code, another family's object is `404`.

## school

| Method and path | Who | Does |
|:--|:--|:--|
| `GET /public/summer` | anyone | published and going-ahead courses: names, descriptions, days, times, ages, price, free places, decision time, booking open. No names of people |
| `POST /public/summer/sign-up` | anyone, rate limited | `{course_id, contact_name, email, phone, language}` → always `202 {accepted}` |
| `GET /summer/courses`, `POST /summer/courses`, `PATCH /summer/courses/{id}` | office | list, create (defaults filled in), change |
| `POST /summer/courses/{id}/publish` | office | `{accept_warnings}`; codes `price_missing`, `teacher_missing`, `too_late`, `room_busy`, `teacher_busy`, `check_days` (with the days) |
| `POST /summer/courses/{id}/cancel` | office | `{confirm_bookings}` = number shown in the confirmation; `changed` if it no longer matches; `already_started` |
| `GET /summer/courses/{id}` | office | bookings with child, age, contacts, state; count against min and max; decision pending |
| `GET /my/summer-teaching` | teacher | own summer courses: days, children's names, parents' phone and email. No money |
| `GET /my/summer` | parent | own bookings, own children, whether each can be given up and why not |
| `POST /summer/courses/{id}/bookings` | parent | `{student_id}` or `{child_name, birth_date, photo_consent}` → `{booking_id, hold_until}`; `course_full`, `age_outside_range`, `already_booked`, `booking_closed` |
| `POST /summer/bookings/{id}/give-up` | parent | `too_late` from the decision time |

## billing

| Method and path | Who | Does |
|:--|:--|:--|
| `POST /summer/bookings/{booking_id}/card-payments` | parent | `{id, redirect_url}`; `hold_lapsed`, `already_paid` |
| `GET /summer/card-payments/{id}` | parent | `started`, `succeeded`, `failed`, `cancelled`, and whether the booking is confirmed |
| `GET /summer/courses/{course_id}/money` | office | per booking: amount, paid at, refund state |
| `GET /summer/attention` | office | failed refunds, and paid with no booking |
| `POST /summer/refunds/{id}/retry` | office | `failed → due` |
| `POST /summer/refunds/{id}/by-hand` | office | `{note}` records repayment another way |
| `POST /summer/payments/{id}/refund` | office | refund a "paid, no booking" payment |

The existing test card page `/test-card/{ref}` also serves summer payments, and gets one more
button, "pay, but a later refund fails", so the office can try User Story 3, scenario 4.

## identity

`POST /sign-in/link/use` also handles a summer sign-up link: signs the parent in and returns the
account with `summer_course_id`; `503` leaves the link unused.

## Screens

| Path | Who |
|:--|:--|
| `/summer` | anyone: course and email form; signed-in parent: book, my bookings, give up |
| `/office/summer` | office: create, publish, follow, cancel; money and items needing action |
| `/teacher/summer` | teacher: who is coming |

Office home also counts items needing action, as it does failed card payments.
