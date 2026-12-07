# HTTP interface (web UI to services, through the gateway)

JSON under `/api/<service>/`. Each service publishes its OpenAPI description; the web types are
generated from it. This file fixes the resources and who may use them. P = parent (own family
only), T = teacher (own students and lessons only), O = office, D = director (all that O may do).

Errors: `{ "code": "...", "details": {...} }` with 400, 401, 403, 404 (also for another family's
data), 409 (rule broken; names the rule and the clash), 423 (month closed), 503 (backup pause).
The UI translates codes. Writes need the header `X-Requested-With`.

## identity

| Request | Who |
|:--|:--|
| `POST /sign-in/link` (always 202), `POST /sign-in/link/use` | anyone |
| `POST /sign-in/password`, `POST /sign-out`, `GET /me`, `PATCH /me` (language, password) | anyone / signed in |
| `/accounts` list, create, reset password, disable | D for office; O for teachers |
| `GET /internal/authorize` | gateway only |

## school

| Request | Who |
|:--|:--|
| `GET /public/courses`, `POST /public/applications` (rate limited) | anyone |
| `/buildings`, `/rooms`, `/years`, `/terms`, `/closed-days`, `/courses`, `/groups`, `/teachers`, `/teachers/{id}/availability` | O write; staff read |
| `POST /closed-days/preview`, `POST /opening-hours/preview` (lessons affected) | O |
| `/families`, `/students`, `POST /families/{id}/leave` | O; P reads and edits own contacts |
| `PUT /students/{id}/photo-consent` | P, O |
| `GET /applications`, `/applications/{id}/trial`, `/offer`, `/withdraw`; `GET /waiting-lists` | O |
| `GET /my/applications`, `POST /offers/{id}/accept`, `/decline` | P |
| `POST /terms/{id}/confirmation` (open with date) | O |
| `POST /enrolments/{id}/confirm`, `/leave` | P confirm; O both |
| `POST /enrolments`, `PATCH /enrolments/{id}` (time, teacher, room) | O |
| `GET /lessons?from&to` | P, T, O (filtered) |
| `POST /teachers/{id}/cancel-days` (preview, then confirm), `POST /lessons/{id}/move` | O |
| `POST /lessons/cancel` (chosen lessons, by the school; preview, then confirm) | O |
| `PUT /lessons/{id}/marks` | T own, O |
| `POST /participants/{id}/excuse` | P, O |
| `/makeup-offers` create, withdraw | T own, O |
| `GET /my/makeup-rights`, `POST /makeup-bookings`, `/makeup-bookings/{id}/cancel` | P |
| `/concerts`, `POST /concerts/{id}/preview`, `/confirm` | O |
| `GET /reports/students`, `/rooms`, `/lessons`, `/teacher-hours` | D, O |
| `GET /my/export` | P |

## billing

| Request | Who |
|:--|:--|
| `/prices`, `/pay-rates`, `/school-details` | D write; O read |
| `POST /invoice-runs/preview`, `POST /invoice-runs` (idempotent) | O |
| `GET /invoices`, `GET /invoices/{id}/document?lang` | P own, O |
| `POST /invoices/{id}/credit-notes`, `GET /families/{id}/credit`, `POST /families/{id}/repayments` | O |
| `GET /unpaid` (a parent gets their own family's) | O, D, P |
| `GET /money-to-repay` | O, D |
| `POST /statements` (file), `GET /statement-rows?state`, `POST /statement-rows/{id}/resolve` | O |
| `POST /invoices/{id}/card-payments`, `GET /card-payments/{id}` | P |
| `/test-card/{ref}` (fake provider page) | P |
| `/instruments`, `/rentals`, `/rentals/{id}/return`, `/deposit-repaid` | O |
| `GET /months`, `POST /months/{yyyy-mm}/close`, `GET /months/{yyyy-mm}/pay.csv` | O, D |
| `GET /reports/unpaid` | D, O |

## messages

| Request | Who |
|:--|:--|
| `GET/PUT /my/preferences` | P |
| `POST /announcements/preview`, `POST /announcements` | O |
| `GET /messages?state`, `POST /messages/{id}/retry` | O |
| `GET /system-status` (last backup, failures) | O, D |

Each service also has `GET /health` and, reachable only inside the network,
`POST /internal/pause`, `/internal/resume`, `GET /internal/pending`.
