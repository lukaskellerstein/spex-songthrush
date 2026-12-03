# Events (NATS)

Subject `songthrush.<service>.<name>.v1`. Envelope: `id`, `name`, `occurred_at`, `data`.
Delivery is at least once; a consumer ignores an `id` it has processed. Events carry the current
state of what changed, so applying a newer one over an older one is safe; each has a `version` per
object and older versions are ignored. New fields may be added; changing meaning needs a new `v`.

| From | Event | Used by |
|:--|:--|:--|
| identity | `signin_link_requested` (address, language, link, expiry) | messages |
| identity | `application_email_confirmed` (application id) | school |
| school | `application_submitted` (id, email, language) | identity |
| school | `family_changed` (contacts, students, language, left_on) | identity, billing, messages |
| school | `family_erased` (family id) | identity, billing, messages |
| school | `teacher_changed` | identity, billing |
| school | `course_changed` | billing |
| school | `enrolment_changed` (student, course, term, state, N, k, starts_on) | billing |
| school | `place_offered` | messages |
| school | `lessons_cancelled` (lessons, families, by, same_day) | messages |
| school | `makeup_booked` | messages |
| school | `makeup_expired` (term, enrolment, lesson ids) | billing |
| billing | `invoice_issued` (number, family, enrolment ids) | messages, school |
| billing | `payment_reminder_due` | messages |
| billing | `family_block_changed` (family, blocked) | school |
| ops | `backup_finished` (ok, at, error) | messages |

## Request and reply

| Subject | Asked by | Answer |
|:--|:--|:--|
| `songthrush.school.freeze_month` | billing | unmarked lessons, or: month locked plus every countable lesson (teacher, kind, minutes, date). Asking again returns the same. |
| `songthrush.<service>.export_family` | school | that service's data about the family |

If a reply does not come, the user is told to try again; nothing is half done.
