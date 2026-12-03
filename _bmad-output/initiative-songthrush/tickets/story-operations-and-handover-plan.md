---
title: 'The owners can run, back up, restore and try the system'
type: feature
ticket: '9'
created: '2026-12-03'
status: built
baseline_revision: 'b6c3625fe7d25a30e310cbb4b350bfb2eccdd45d'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
followup_review_recommended: true
context:
  - '{project-root}/_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md'
  - '{project-root}/_bmad-output/initiative-songthrush/tickets/story-operations-and-handover.md'
  - '{project-root}/_bmad-output/initiative-songthrush/prd-songthrush/prd-songthrush.md'
  - '{project-root}/IDEA.md'
warnings: ['oversized']
deferred:
  - summary: >-
      After a restore the daily unpaid job runs as soon as billing starts (after 06:00), so a family who paid after the backup can be reminded or blocked before the office loads the statement.
    evidence: |-
      Scheduler keeps the last run day in memory and a restored database has neither the later payments nor the later reminder rows. The script and README now say so; holding reminders needs a product decision (A8) and new state in billing.
    location: >-
      services/billing/app/jobs.py
    severity: medium
---

<intent-contract>

## Intent

**Problem:** The system cannot be backed up, restored, tried with sample data, run on Kubernetes or handed to the office, and nothing tests the whole path.

**Approach:** Add a backup container with nightly verified dumps, a one-command restore, a one-command sample-data load, a kustomize base, a plain README and an end-to-end suite. The story file's requirements 1-6 and Notes, PRD D9, D10 (counts and dates literally) and A20 are binding.

## Boundaries & Constraints

**Always:**
- Spine AD-1..AD-13 and conventions; extensions go into the spine, same commit.
- "We must never lose data": restore verifies the backup before it touches anything, saves the current state first, and a failed restore leaves the live databases as they were (or says exactly what state they are in and how to get back).
- A backup counts as good only after every dump was read back successfully; a half-made one never looks good.
- Restore never brings back an erased family, never delivers events from the stream of the state being replaced, and does not leave pre-restore sign-in sessions or links valid.
- Sample data runs only by its command; refuses on a system with families (changing nothing).
- compose.test.yaml: only `test-*` services, own networks and throwaway storage, never an app volume name or `data/`; never `--remove-orphans`. Tests leave a running app alone.
- Every command written in README.md was run as written (placeholders filled in).

**Never:** contact, create or start a Kubernetes cluster (only `kubectl kustomize`); deploy; push; real providers; new web screens (no criterion names one); new npm dependency; a published port besides the gateway's.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Backup | command or nightly time | `data/backups/<timestamp>/` with four dumps and a manifest (checksums, families count), each read back | any dump fails: no good backup left behind, log, non-zero exit, container unhealthy |
| Missed night | computer off at the time; container starts | one backup made at start when the newest good one is older than the last scheduled time | database not yet up: retried |
| Healthy again | a later backup succeeds | healthy | newest good one older than 26 h: unhealthy |
| Retention | backups older than 30 days, failed leftovers | older removed, younger kept | the newest good one is never removed, however old |
| Restore | `scripts/restore.sh <name>` | current state saved, four databases as in the backup, stream rebuilt from them, all services healthy | unknown, incomplete or damaged backup: refused before anything is stopped or changed; one dump fails to load: live databases unchanged, services started again |
| No name | `scripts/restore.sh` | lists backups with date and number of families | - |
| Erased since | family erased after the backup was taken | after restore it is erased again in all four services and their outbox files | ids come from the live databases and the ledger file |
| Changes after backup | families, payments made after it | gone; their stream events are not delivered; no outbox file is written twice | restore prints what to re-check |
| Sample data | empty system, with or without a director | PRD D10 data, timetable, enrolments, accounts; sign-in details printed | - |
| Sample refused | families (or any school setup) exist | nothing changes | clear message, non-zero exit |
| Gateway behind proxy | `TRUSTED_PROXIES` set; request with X-Forwarded-For | X-Real-IP is the client's address | unset: client headers ignored as today |
| e2e | `scripts/test.sh e2e` | fresh throwaway stack; whole path through the gateway passes; torn down | non-zero exit on any failed step |

</intent-contract>

## Code Map

- `compose.yaml` -- anchors `x-service`, `x-db`; DB user = DB name = service name, passwords `<NAME>_DB_PASSWORD` (default `<name>-dev`); messages binds `./data/outbox`; no bind of `data/backups` yet. No `image:` keys (images are named by project): keep it so.
- `compose.test.yaml`, `scripts/test.sh` -- suites run one by one; `e2e` currently exits with "arrives with ticket 9"; cleanup is `compose down`. `test-gateway-*` services already alias `identity`, `school`... on network `test` (an e2e stack needs its own network).
- `gateway/{nginx.conf,api.conf,Dockerfile,templates/}`, `gateway/tests/` -- `upstream x { server x:8000 resolve; }`: nginx's resolver ignores DNS search domains, so short names will not resolve in Kubernetes; make the suffix a templated setting (default empty). X-Real-IP is `$remote_addr`.
- `services/messages/{Dockerfile,entrypoint.sh}` -- pattern for a container that starts as root to own a bind mount, then `setpriv`. `app/email.py`, `sms.py`: file names derive from message time and id, so a re-send overwrites the same file.
- `services/*/Dockerfile` -- `python:3.13-slim` (Debian; has `postgresql-client-17` available), workdir `/srv` holding `app/`, targets `runtime`, `test`.
- `libs/common/songthrush_common/` -- `outbox` (rows keep `published_at`; envelope id = row id, so re-publishing is deduplicated by consumers' `inbox`), `events` (stream `SONGTHRUSH`, `ensure_stream`; `clear_stream` shows connecting without a loop), `worker` (consumers: durable, `DeliverPolicy.ALL`), `cli.run(settings, jobs, commands)`, `clock.freeze` (process-local), `auth.Principal`, `db.Database`.
- `services/school/app/` -- `privacy.erase(session, family)` / `erase_families` (needs `timetable.lock`), `families.erased_at`; `apply_api.apply`, `office_api.offer_place` (refuses `start_date < today`), `family_api.accept_offer` (runs `lessons.sync`; first sync makes all dates from the start date), `api.py` (years, breaks, buildings, rooms, courses, prices, teacher instruments/availability), `rules` (holidays computed), `jobs.py`, `cli.py`.
- `services/identity/app/{cli,service,models}.py` -- `create-director`, `announce` (publishes `account_changed`, which makes school/billing teacher projections), tables `sessions`, `signin_links`, `accounts`.
- `services/billing/app/` -- `instruments_api` / `pay_api` (instruments, rates, rental prices 900/2000 already in a migration), `erased_families` table.
- Daily jobs run at service start when their time has passed (e.g. billing `unpaid`).
- `web/src/i18n/cs.ts` -- the real Czech screen names for the README.
- `README.md`, `.env.example`, `.dockerignore` (excludes `data`), `.gitignore` (`/data/`).
- Spine sections "Runtime", "Tests", "Numbers, personal data and concerts" (restore must say what to do about erasure).

## Tasks & Acceptance

**Execution:** (slice 1 is the tracer: backup then restore of the running stack)
- [x] `ops/backup/` (Dockerfile, Python tool, tests), `compose.yaml` service `backup`, `compose.test.yaml` suite `backup` -- `run`, `list`, `verify`, `health`, scheduler, retention, database restore, erased-id ledger; tests include a real dump/restore round trip against test-postgres and the failure and retention rows
- [x] `scripts/backup.sh`, `scripts/restore.sh` -- one command each (see Design Notes)
- [x] `libs/common/songthrush_common/events.py`, `services/school/app/{cli,privacy}.py`, tests -- delete the stream; erase listed families again
- [x] `ops/seed/`, `scripts/sample-data.sh` -- sample data
- [x] `gateway/`, `gateway/tests/` -- upstream suffix and trusted proxies, tested
- [x] `deploy/k8s/` + `deploy/k8s/README.md` -- kustomize base
- [x] `ops/e2e/` (or similar), `compose.test.yaml`, `scripts/test.sh` -- e2e suite; suite `backup` in the default run
- [x] `README.md`, `.env.example` -- rewrite for office staff and installer
- [x] arch spine -- section "Operations (set by story 9)"; fix "Tests" and layout lines that change

**Acceptance Criteria:**
- Given the running stack with data, when a backup is made, data is then changed and `scripts/restore.sh <that backup>` is run, then the change is gone from all four databases, the earlier data is back, every container is healthy, a new change still travels between services as events, and a "before restore" backup holds the changed state.
- Given a family erased after a backup, when that backup is restored, then the family is in no database again (invoices excepted).
- Given the backup directory cannot be written or a database is down, when a backup runs, then the log says so and `docker compose ps` shows backup unhealthy.
- Given empty volumes, when the stack is started and `scripts/sample-data.sh` run, then 2 buildings, 11 rooms, 22 teachers, 40 families, the six prices of IDEA.md, school year 2026/27 with terms 2026-09-01..2027-01-31 and 2027-02-01..2027-06-30, breaks 2026-10-29..30, 2026-12-23..2027-01-03, 2027-01-29, 2027-03-08..12, 2027-03-25 and lessons from September exist, projections in billing and messages carry the same ids, the printed accounts sign in, and a second run refuses.
- Given `kubectl kustomize deploy/k8s` offline, then it renders gateway, web, four services, four databases with volumes, NATS with a volume, outbox and backup volumes, Secret placeholders, NetworkPolicies and the backup CronJob, with every env var compose sets for a service.
- Given an office person, when they read README.md, then start, first director, daily work (incl. instrument rental and month close), sample data, backup, restore, stop, tests, what is fake and what is needed before real use are explained in plain words.
- Given a fresh stack, when `scripts/test.sh e2e` runs, then apply, offer, accept, lessons, attendance, invoice, bank payment, month close and message files all pass through the gateway.

## Implementation Notes

Where the build differs from, or adds to, the Design Notes:

- Sample data: both refusal checks (school, billing) run first, then identity accounts, billing stock (waits for the teacher projections), and school last in one transaction, so a half-finished run can be run again.
- Backup: every `.partial` leftover is removed at the next run, whatever its age. Retention also protects the newest good backup that is not `-before-restore`. A command `recover` finishes or undoes an interrupted database swap.
- Restore: identity also drops unsent sign-in link outbox rows.
- `scripts/sample-data.sh` honours `SAMPLE_SERVICE_PREFIX` (the e2e services are `test-e2e-*`).
- Known limit: message files of mail sent after a restored backup are unknown to the restored database, so a later erasure does not remove them (said in README and by the restore script).

## Plan Change Log

## Review Triage Log

### 2026-12-03 — Review pass
- verdicts: 6 findings — high 1, medium 2, low 3, false 0, maybe-false 0
- findings:
  - `[high]` `[patch]` A re-run after a half-finished restore could fail early and start the services on mixed databases — nothing recorded the unfinished restore; now `data/backups/.unfinished-restore` is written before the first swap, removed on completion, and no failure path starts services while it exists.
  - `[medium]` `[patch]` A re-run dropped the `<name>_old` databases the failure message pointed to (same cause as above) — while a restore is unfinished they are renamed aside with a time suffix.
  - `[medium]` `[patch]` "Load the statement now so nobody who paid gets a reminder" was false: the unpaid job runs at start — script, README and Design Notes now say what may already have happened and what to do; the behaviour itself is in `deferred`.
  - `[low]` `[patch]` The sample password was printed only at the end, so a later failure lost it — printed as soon as the accounts exist and again at the end.
  - `[low]` `[reject]` Sample data does not notice edited group courses (a renamed one stops the load half way) — needs someone to edit courses in a system with no year, building or family and then load sample data; the fix adds another guard.
  - `[low]` `[patch]` A read-only backup mount made the entrypoint restart-loop — a failing mkdir/chown is reported and the tool starts.

## Design Notes

**Backup tool.** Image `python:3.13-slim` + `postgresql-client-17`, stdlib only, service `backup` (one long-running `serve` loop; same image for one-off commands). Env: the four `*_DB_PASSWORD`/URLs, `BACKUP_AT` (default `01:30`, Europe/Prague; clear of the 02:00-03:30 jobs), 30 days fixed. Dump with `pg_dump -Fc`, the four in parallel (near-same instant, so little differs between services); verify by reading the whole archive (`pg_restore -f /dev/null`, not only `--list`) and checksum. Write into `<timestamp>.partial`, rename when complete. A file lock in the backup directory keeps nightly, manual and restore apart. Name `YYYY-MM-DD_HH-MM-SS` Prague; pre-restore ones end `-before-restore` and age out like others. Age from the manifest's moment; remove at 30 days or older. Health from a status file plus newest good age. Files readable by the host user on Docker Desktop; root only to own the bind mount. Depends on the databases only.

**Restore order** (`scripts/restore.sh <name> [--yes] [--without-saving]`, bash 3.2 compatible, only `docker compose`):
1. verify the backup; ask for confirmation (type `yes`) unless `--yes`;
2. stop gateway, web, the four services and `backup` (databases and nats stay);
3. save the current state (`--without-saving` only for a database too damaged to dump) and record erased family ids;
4. load every dump into a new database `<name>_restore`; only when all four succeeded swap them in by rename. In each, before the swap: `UPDATE outbox SET published_at = NULL`; identity also empties `sessions` and `signin_links`;
5. delete the stream (with its consumers);
6. school one-off: erase the recorded ids again (publishes `school.family_erased`);
7. `up -d --wait` everything.

**Why republish.** The stream holds the replaced state's events, so it goes. Deleting it alone would lose events that were committed but not yet consumed at backup time; marking every outbox row unpublished rebuilds the stream as of the backup, and each consumer's restored `inbox` skips what it had already handled. So nothing is applied twice and nothing in flight is lost. Verify this on the stack (no duplicate messages or outbox files after restore).

**Erased ids.** `data/backups/erased-families.txt`, one UUID per line (no personal data), the union of school `families.erased_at` and billing/messages/identity `erased_families`, appended by every backup run and step 3, never removed by retention. Re-erasure ignores ids unknown to school or already erased there, and works whatever status the restored row has. Document what remains: whoever copies backups elsewhere must delete copies after 30 days and keep the ledger with them.

**What restore cannot undo** (print and put in README): everything entered after the backup is gone, including invoices (their numbers will be given again — look in `data/outbox/email/` for ones sent since), payments (the unpaid job runs from 06:00 as soon as the system is up, so a family who paid may already have been reminded or blocked: load the bank file at once, which lifts blocks, then check `data/outbox/email/` and tell them), sent messages stay sent, accounts deactivated since are active again.

**Sample data.** `ops/seed/{identity,school,billing}.py` fed by `scripts/sample-data.sh` into the running containers (`docker compose exec -T <svc> python - < file`), so no sample code is in production images and nothing runs by itself. They use the services' own domain functions (so clash rules, events and ids are real); school runs under `clock.freeze` at a day in August 2026 so enrolments start with term 1. Order: school refusal check first (any family, school year, building or teacher), identity accounts (director only if none, office, 22 teachers; one random password per run, printed), wait for the teacher projections, school (one transaction), billing (about 40 instruments, teacher rates valid from 2026-09-01). A half-finished run can be run again. Content: Main building 8 rooms (4 with piano, one grand; drum room; hall of 20; Mon-Fri 13-20, Sat 9-13), Garden house 3 rooms (1 piano; Mon-Thu 14-19), 40 families (cs and en, several with two or three children, at least one adult student), all seven instruments and group courses with limits and ages, a few waiting or new applications, `@example.com` addresses only. Lessons stay unmarked (the office or e2e marks them). `COMPOSE_FILE`/project are honoured, so e2e can use the same script.

**e2e.** `test-e2e-*` services in `compose.test.yaml` (prefer `extends` of `compose.yaml` so they cannot drift; override networks, storage, ports, depends_on) on their own network with aliases equal to the app's service names; databases, NATS and outbox on throwaway storage, so every run is fresh. `test.sh e2e` starts them, runs sample data into them, checks the second run refuses, then runs a runner container that only talks HTTP to the gateway and reads the outbox files: counts and dates of D10; a new family applies publicly; office signs in with the printed password and offers (start today or later, in a term with lesson days left); parent signs in by the link from the outbox, accepts, sees dated lessons; office issues the term's invoices; invoice email file exists; bank CSV pays it; teacher marks a past lesson and the office the rest of September 2026 (closing before that is refused `month_unmarked`); month closed and CSV downloaded; access checks (parent/teacher/anonymous refused on office endpoints). No fixed sleeps: poll.

**Kubernetes.** Plain manifests, one namespace, `images:` transformer so registry and tag are set once. Service names as in compose; gateway gets the FQDN suffix and `TRUSTED_PROXIES` placeholder, ClusterIP only (ingress is the installer's). Databases and NATS as StatefulSets with volume claims; services one replica, `Recreate`; probes; non-root where compose is. Secret with obvious `CHANGE-ME` placeholders. NetworkPolicy: deny ingress by default, then only the needed edges (include billing→school, school→identity/billing/messages, backup→databases). CronJob runs `backup run` at 01:30 `Europe/Prague` into its claim; a failed Job is the visible failure. `deploy/k8s/README.md`: build (`docker compose build`, then tag and push — say what was not run), set secrets and addresses, apply, sample data, and that Kubernetes restore is not scripted or tried.

**Gateway real address.** `TRUSTED_PROXIES` (one CIDR, default `127.0.0.1/32`) → `set_real_ip_from`, `real_ip_header X-Forwarded-For`, `real_ip_recursive on`.

## Verification

**Commands:** (one at a time; never two test runs together)
- `scripts/test.sh` -- all suites pass, including `backup`
- `scripts/test.sh e2e` -- passes from empty, leaves nothing running
- `docker compose down -v && docker compose up -d --build --wait && scripts/sample-data.sh` -- all healthy; second `scripts/sample-data.sh` refuses
- backup, change data, erase a family, restore: the acceptance criteria above, checked with a script run inside project containers
- a forced backup failure turns `backup` unhealthy; a damaged dump is refused by restore with services untouched
- `kubectl kustomize deploy/k8s` -- renders

## Auto Run Result

Status: built

**Summary:** backup service with nightly verified dumps and health, `scripts/backup.sh`, `scripts/restore.sh` (verify, save, load beside, swap, clear stream, erase again, start), `scripts/sample-data.sh` (PRD D10), gateway settings for Kubernetes and proxies, kustomize base, README for office and installer, end-to-end suite.

**Files changed**
- `ops/backup/` — backup and restore tool, image, tests
- `ops/seed/`, `scripts/sample-data.sh` — sample data fed into running containers
- `scripts/backup.sh`, `scripts/restore.sh` — the two commands
- `ops/e2e/`, `compose.test.yaml`, `scripts/test.sh` — suites `backup` and `e2e`
- `compose.yaml`, `.env.example` — backup service and settings
- `libs/common/songthrush_common/events.py`, `services/school/app/{cli,privacy}.py` and test — delete stream, erase listed families
- `gateway/` — upstream suffix, trusted proxies, tests
- `deploy/k8s/` — manifests and notes
- `README.md`, architecture spine — documentation

**Review:** quick lens, 6 findings. Patched: 1 high, 2 medium, 2 low. Rejected: edited group courses not detected by sample data (low; needs an unlikely sequence and another guard). Deferred: reminders sent right after a restore.

**Follow-up review recommended:** yes. A high finding was patched; the unfinished-restore paths were checked with unit tests, a fake `docker` and a hand-written marker, never with a real half-swapped restore, and the patches were not reviewed again.

**Verification (2026-12-03)**
- `scripts/test.sh` after the patches: all passed (common 34, identity 50, school 245, billing 188, messages 118, web 126, gateway 9, backup 26)
- `scripts/test.sh e2e`: 9/9 from fresh storage; second sample load refused
- `down -v`, `up -d --build --wait`, create-director, `scripts/sample-data.sh`: all healthy; second load refused. D9/D10 counts, dates and shared ids checked in the databases (before the review patches)
- Restore on the running stack (before the patches): changes gone, old session rejected, family erased after the backup erased again in all four databases, an unconsumed cancellation event handled without a duplicate file, new application travelled as an event
- After the patches: re-run with an unfinished marker (declined: told to leave services stopped; `--yes`: saved state called half-restored, marker removed), `--yes --without-saving`, listing; damaged backup refused with nothing stopped (before the patches)
- Database stopped: backup failed, container unhealthy; after it returned, a retry succeeded and it was healthy
- `kubectl kustomize deploy/k8s`: renders (40 objects)

**Residual risks**
- Answering `yes` at the restore prompt was never typed; only `--yes` and the refusal path ran.
- Nothing stops two restores at once (README says not to).
- Message files of mail sent after a restored backup are not removed by a later erasure.
- Time-suffixed `_old` databases from a re-run are never removed automatically.
- Kubernetes: rendered only; no cluster, push or restore there.
- e2e closes September 2026, so it needs a date after that month.
- An unwritable backup directory is covered by unit tests and a one-off container, not a long-running one.
- `data/backups/` in this worktree (git-ignored) holds test backups, one deliberately damaged (`2026-12-01_00-00-00`).
