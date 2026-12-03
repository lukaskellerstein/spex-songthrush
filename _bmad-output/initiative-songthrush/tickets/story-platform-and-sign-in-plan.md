---
title: 'Everyone can sign in to a running Songthrush'
type: feature
ticket: '1'
created: '2026-12-03'
status: built
baseline_revision: 'b28ca3bf070c7418d8bb290f06536f8f943b9c21'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-platform-and-sign-in.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred: []
---

<intent-contract>

## Intent

**Problem:** The repository holds only planning documents: there is no running system and no one can sign in. Eight later stories need the shared plumbing, service skeleton, web shell and test runner.

**Approach:** Build the whole platform of the architecture spine (gateway, web, identity, school, billing, messages, four PostgreSQL, NATS) with `libs/common`, identity's accounts and sign-in, messages' file EmailSender for the sign-in link, web screens, and `scripts/test.sh`.

## Boundaries & Constraints

**Always:**
- The architecture spine AD-1..AD-13, its names, and PRD D6, A18, A22 are binding. Any extension or deviation is written into the spine in the same commit.
- `libs/common` is shared plumbing only, no domain rules.
- `compose.yaml` has `name: songthrush`, no `container_name`, and exactly one published port: `127.0.0.1:${GATEWAY_PORT:-8080}`. `COMPOSE_PROJECT_NAME` and `GATEWAY_PORT` from the environment are honoured by compose files and scripts.
- A clean checkout with no `.env` starts; every secret has a development default.
- Every endpoint declares its access (roles, service, or public); the app refuses to start otherwise.
- "Now" comes only from `songthrush_common.clock`; no `datetime.now()` or SQL `now()` elsewhere.
- Tests run in containers against throwaway Postgres.
- Staff screens Czech only; parent and public screens cs/en with a switch; usable on a phone.

**Never:**
- Domain features of school (tickets 2-4, 8) and billing (5, 6); other messages, preferences, contacts projection, bulk email, SMS (7); data export and family erasure (8); backups, seed data, k8s, e2e suite (9).
- Sample or default accounts, a published database or NATS port, `.env` files in git.
- Logging or storing raw session tokens, link tokens or passwords (the link URL travels only in the event payload and the email file).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| First director | CLI, no director | director created, can sign in | |
| Second director | CLI, director exists | refused, exit non-zero | `--force` creates it; `--force` with an existing director's email resets that password and reactivates |
| Account chain | director creates office/teacher; office creates teacher | 201 | other combinations 403 `forbidden`; nobody creates director or parent via API; duplicate staff email 409 `email_taken`; password < 10 chars 422 `password_too_short` |
| Deactivate / reset | by whoever may create that role | sessions end at once | otherwise 403 |
| Password sign-in | wrong password, unknown, inactive, parent | 401 `invalid_credentials` (same for all) | 5 failures per email or 30 per client address in 15 min: 429 `too_many_attempts`, even with the right password |
| Link request | known parent / unknown / staff address | always same 202 body; file only for parent | 3 per email or 20 per client address in 15 min: 429, same for unknown addresses |
| Link use | valid, once, within 30 min | parent session (30 days) | reused, expired, unknown, inactive: 401 `link_invalid` |
| Family event | `school.family_changed` new / newer / older or duplicate version | create parent account / update / ignored | changed email ends that parent's sessions and unused links; a staff member with the same email keeps a separate account |
| Request guards | no session / wrong role / unsafe method without `X-Requested-With: songthrush` / forged `X-Internal-Token` | 401 `not_signed_in` / 403 `forbidden` / 403 `csrf_header_missing` / forged header discarded, so 401 | AD-7 shape also for 404, 405, 422, 500 and gateway 502/504 |
| Internal paths | `/api/<service>/internal/...` from outside | 404 | |
| NATS down | change committed | request succeeds; delivered on return; handled once | handler failure: retried with backoff, never dropped; services start and stay healthy without NATS |

</intent-contract>

## Code Map

Greenfield: nothing but planning files, `.gitignore` (already ignores `/data/`, `.env`, `node_modules/`, `dist/`), `.claude/`, `_bmad*/` (do not touch `.claude/`, `_bmad/`, `.agents/`). Layout is the spine's "Stack and layout".

## Tasks & Acceptance

**Execution:** (first slice: compose + gateway + identity health + web page, healthy, before widening)
- [x] `libs/common/` (`pyproject.toml`, `songthrush_common/`) -- modules `config`, `db`, `migrations`, `errors`, `auth`, `csrf`, `clock`, `events`, `outbox`, `inbox`, `consumer`, `scheduler`, `client`, `app`, `cli`, `testing` as in Design Notes -- reused by every service
- [x] `libs/common/tests/`, `libs/common/Dockerfile` -- tests for guards, CSRF, error shape, access declaration, clock, scheduler lock, and outbox/inbox/consumer against real Postgres and NATS: NATS unreachable then back, duplicate delivery handled once, failing handler retried
- [x] `services/identity/` -- `app/`, `migrations/`, `tests/`, `Dockerfile`, `pyproject.toml`: accounts, sessions, sign-in links, rate limits, CLI `create-director`, cleanup job, `school.family_changed` handler, events `identity.account_changed` and `identity.signin_link_requested`; tests cover every identity row of the matrix and role checks
- [x] `services/messages/` -- skeleton plus `EmailSender` (file implementation, chosen by `EMAIL_SENDER=file`) and the cs/en sign-in link email consumed from `identity.signin_link_requested`; tests: language, link, one file after redelivery
- [x] `services/school/`, `services/billing/` -- skeleton only (health, migrations with outbox/inbox, empty handlers/jobs, CLI) with a smoke test each
- [x] `gateway/` (`nginx.conf`, `Dockerfile`) -- AD-2/AD-3 routing and `auth_request`
- [x] `web/` -- React 19 + TS + Vite + react-router, plain CSS, `package-lock.json`, `Dockerfile` (stages: test, build, static nginx); typed client, i18n, session, role guards, sign-in screens, `/signin/link`, accounts screen, area shells, Vitest tests
- [x] `compose.yaml`, `.env.example`, `.dockerignore`, `constraints.txt`
- [x] `compose.test.yaml`, `scripts/test.sh` -- AD-13
- [x] `README.md` -- short: start, first director command, where email files are, tests
- [x] arch spine -- add section "Conventions (set by story 1)" recording what later stories must follow; add new event fields to the Contract Index

**Acceptance Criteria:**
- Given a clean checkout with no `.env`, when `docker compose up -d --build` runs, then every container becomes healthy, the web page loads on the gateway port, no other port is published, and no account or other data exists.
- Given a fresh system, when `docker compose exec identity python -m app.cli create-director --email E --password P` runs, then that director signs in through the gateway; a second director is refused without `--force`.
- Given director then office, when they create office and teacher accounts through the web API, then both can sign in and the matrix refusals hold.
- Given a parent account made from a `school.family_changed` event published through school's outbox, when a link is requested, then within seconds a file with the link in the family language is in `data/outbox/email/`, and the link works once.
- Given any API call through the gateway, when it lacks session, role or CSRF header or sends its own `X-Internal-Token`, then it is refused with `{code, message, params}`.
- Given NATS stopped, when a change is made and NATS is started again, then the event is delivered and takes effect exactly once.
- Given the repository, when `scripts/test.sh` runs with no argument, then common, identity, school, billing, messages and web suites run in containers and pass, leaving a running app stack untouched; `scripts/test.sh common` and `identity` run alone.
- Given a signed-in user in a browser, when they open an area their role does not allow, then they are redirected; each signed-in role lands in its own area and can sign out.

## Implementation Notes

- All tasks done. Names, extensions and conventions are in the spine, "Conventions (set by story 1)".
- Added beyond the task list: `ops/nats/` (config with `sync_interval: always`, non-root image), `gateway/api.conf` and `gateway/templates/`, `songthrush_common.worker` and `inbox` modules.
- Verified on Podman 6 behind the Docker CLI, not on Docker Engine. The gateway reads its DNS resolver from `/etc/resolv.conf` for this reason.
- Matrix audit: the gateway rows had manual coverage only; added the `gateway` suite (`gateway/tests/`) and `GATEWAY_READ_TIMEOUT` so 504 is testable. After it: common 29, identity 43, school 1, billing 1, messages 8, web 37, gateway 7 passed.
- Notes for later tickets, added with `tickets.py note`: ticket 8 (erasure covers identity, outbox rows, event stream), ticket 9 (real client address behind an ingress; e2e suite).

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 8 findings — high 0, medium 1, low 7, false 0, maybe-false 0
- findings:
  - `[medium]` `[patch]` A link requested during a family email change could stay usable for the old address — confirmed: parent rows were read unlocked and the link flushed at commit. Fixed with a FOR SHARE lock and a concurrency test (`test_link_requested_during_an_email_change_is_not_left_usable`).
  - `[low]` `[patch]` `ServiceClient(base_url)` named every caller `service` — confirmed against `config.Settings` default. `settings` is now a required argument; spine updated.
  - `[low]` `[patch]` Spine said every `/internal/` call uses a service JWT, but `/internal/auth` is public and cookie-authorised — stated in the spine.
  - `[low]` `[patch]` Spine's error-code list missed six identity codes, and one link per family for a shared address was unrecorded — both added.
  - `[low]` `[patch]` Spine said "exactly one" access declaration while the check requires at least one — wording corrected.
  - `[low]` `[reject]` Link events with email, name and token URL stay in the unlimited NATS stream — real, but the token is single use and dead after 30 minutes, and a retention policy is new behaviour, not a direct correction. Personal-data erasure is ticket 8; noted there.
  - `[low]` `[reject]` Per-address rate limits can become one shared limit behind a proxy or port forwarding — real in some deployments; this system runs on one computer bound to 127.0.0.1 (PRD D4, deployment is a non-goal) and the fix adds trusted-proxy handling. Noted for ticket 9.
  - `[low]` `[reject]` A NUL character in an email or name gives 500 `internal_error` — real, only for crafted input, the answer still has the AD-7 shape, and the fix adds input guards.

## Design Notes

**Common (names later stories import).**
- `config.Settings` (pydantic-settings): `service_name, database_url, nats_url, internal_token_secret, cookie_secure, public_url`; services subclass.
- `db`: `Base`, `Database(url).session()` (commits on success, rolls back on error), FastAPI dependency `get_session`; UUID primary keys; `timestamptz`.
- `migrations`: `run_migrations()` at start under an advisory lock; a frozen helper creating `outbox`/`inbox` used by each service's `0001` revision.
- `errors.ApiError(status, code, message, **params)` and handlers.
- `auth`: roles `parent|office|director|teacher`; `require(*roles)` returns `Principal(id, role, name, family_id)`; `require("office")` also admits director; `public` and `require_service` dependencies; token issue/verify (HS256, `exp` <= 60 s).
- `outbox.publish(session, "school.family_changed", data)` adds a row in the caller's transaction; background publisher sets `Nats-Msg-Id`.
- `events`: stream `SONGTHRUSH`, subjects `songthrush.<type>`, envelope per AD-5.
- `consumer`: `Subscription(event_type, handler(session, envelope))`; one durable per service and event (`<service>--<type with . as _>`), unlimited redelivery, nak with exponential delay capped at 60 s; `inbox` row and handler effects in one transaction.
- `scheduler.Job(name, fn(session), every=... | daily_at=...)`, thread, Postgres advisory lock; `cli.run(...)` exposes jobs as `python -m app.cli <job>`.
- `client.ServiceClient(base_url)` sends a `role=service` token in `X-Internal-Token`.
- `app.create_app(settings, routers=, subscriptions=, jobs=, csrf_exempt=)`: error handlers, CSRF, access-declaration check, `GET /health` (database only), lifespan running migrations, publisher, consumers, scheduler. NATS being down never blocks start.

**Service shape.** `app/{main,config,models,api,handlers,jobs,cli}.py`, rules as pure functions in `app/rules.py` where there are any; `migrations/{env.py,versions/NNNN_name.py}`.

**Identity API** (behind `/api/identity`): `POST /signin/password`, `POST /signin/link-request {email}`, `POST /signin/link {token}`, `POST /signout`, `GET /me`, `GET|POST /accounts`, `POST /accounts/{id}/deactivate|activate|password`, `GET /internal/auth` (cookie in, `X-Internal-Token` out; always 200; authorised by the cookie, not a service token). The account list shows only roles the caller may manage.

**Identity data.** Staff email unique among staff; one parent account per `family_id`; emails lower-cased. A link request for an address shared by several parent accounts sends one link each. `account_changed` carries a per-account `version`. Passwords argon2; session and link tokens stored as SHA-256. A parent stays active when the family status is `left` (invoices remain reachable). Rate-limit records are committed even when the request is refused, serialised per key with an advisory lock. Link URL: `{PUBLIC_URL}/signin/link#token=...` (fragment, so it is not logged); the page signs in on a button press.

**Email file.** `/outbox/email/<occurred_at compact>-<event id>.eml`, UTF-8 8bit headers and body (readable, link unbroken), written to a temp name then renamed, so redelivery cannot duplicate. The messages container fixes ownership of the bind mount as root, then drops to a non-root user.

**Gateway.** nginx unprivileged, `upstream ... resolve` with Docker DNS so restarted services are found; `auth_request` on `/api/`; `X-Internal-Token` always overwritten; `X-Real-IP` set (used for rate limits).

**Tests.** `compose.test.yaml` (`name: songthrush`) runs under the same project name as the app, with only `test-*` services on its own `test` network and tmpfs data, so cleanup (`down` of that file, never `--remove-orphans`) cannot touch the app. `scripts/test.sh e2e` says the suite arrives with ticket 9 and exits non-zero. Python versions pinned in `constraints.txt`.

**Web.** `src/{api,i18n,auth,components,areas/<area>}`. `cs.ts` defines the keys and `en.ts` must satisfy them by type; error codes are `error.<code>`. Staff areas force `cs`. Server errors shown translated; deactivate asks first.

## Verification

**Commands:**
- `scripts/test.sh` -- expected: all suites pass
- `docker compose up -d --build --wait` then `docker compose ps` -- expected: all healthy, one published port
- gateway curl walk of the acceptance criteria, incl. `docker compose stop nats` / `start nats` -- expected: matrix behaviour

## Auto Run Result

Status: built

**Summary.** The platform of the architecture spine: gateway, web, identity, school and billing skeletons, messages with the file email sender, four databases, NATS, `libs/common`, accounts and sign-in, and `scripts/test.sh`.

**Files changed.**
- `libs/common/` -- shared plumbing and its tests.
- `services/identity/` -- accounts, sessions, sign-in links, rate limits, `create-director`, family event handler.
- `services/messages/` -- file `EmailSender` and the cs/en sign-in email.
- `services/school/`, `services/billing/` -- skeletons with smoke tests.
- `gateway/` -- routing, auth check, error shape, and the gateway test suite.
- `web/` -- sign-in, role areas, accounts screen, cs/en.
- `ops/nats/`, `compose.yaml`, `compose.test.yaml`, `scripts/test.sh`, `constraints.txt`, `.env.example`, `.dockerignore`, `README.md`.
- Architecture spine -- "Conventions (set by story 1)", `version` event fields, `gateway` suite.
- Tickets 8 and 9 -- one note each.

**Review (quick).** 8 findings: 5 patched (1 medium, 4 low), 0 deferred, 3 rejected as low: link events kept in the NATS stream (token dead after 30 minutes; retention is new behaviour; erasure is ticket 8); shared per-address rate limit behind a proxy (deployment is a non-goal; noted for ticket 9); NUL character in input gives 500 (crafted input only; the fix adds guards). Details in the Review Triage Log.

**Follow-up review recommended:** no. Patched: high 0, medium 1, low 4.

**Verification, on the final code.**
- `scripts/test.sh`: common 29, identity 44, school 1, billing 1, messages 8, web 37, gateway 7 -- all passed.
- Stack from empty volumes, no `.env`: all 11 containers healthy, one published port (127.0.0.1:38080), no accounts.
- curl walk through the gateway: director command and refusal, account chain and refusals, guards, forged token, internal paths, parent created from school's outbox with NATS stopped and delivered once after restart, email file in English, link works once, password rate limit, no link token or password in logs.
- Browser check at 375px: done once by the implementer before the review patches; not repeated, not a test in the repository.

**Residual risks.**
- The Docker CLI on this machine talks to Podman; not verified on Docker Engine (healthchecks use `start_interval`, Engine 25 or later).
- Two `scripts/test.sh` runs in one compose project at once break each other (seen during this run).
- The NATS stream has no limits (see review).
- Anyone can block a staff email for 15 minutes with 5 wrong passwords (as the matrix requires).
- Development secrets have public defaults (as the plan requires).
- Subagents ran in the background: the harness offers no blocking launch, unlike the workflow's rule.
