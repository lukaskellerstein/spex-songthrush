# 016 Backups and deployment files

Epic: st-1eg

## Why
Two office people who are not technical must run it, and data must never be lost.

## What
- Nightly backups, a one-command restore, Kubernetes files and a README.

## Not this
- Deploying or starting a cluster: the owners do it later.
- Hosting and domain: out of scope.
- Copying backups to another device: the school does it.

## Acceptance
- A1 Every night each database is copied to a backup folder, and copies are kept for 30 days.
- A2 One command, explained in the README, restores a chosen night's backup.
- A3 Kubernetes files describe every part, backups included, and are checked without a cluster.
- A4 The README explains setup, the first director, sample data and daily running in words for non-technical people.
- A5 A full run-through from application to paid invoice passes on a clean start.

## Your words
> IDEA.md lines 197-203
>
> Backups: every night, each database is copied to a backup folder, and copies are kept for 30 days. The office restores a backup with one command that the README explains.
>
> Technology: a web UI in React with TypeScript. Behind a gateway, four services in Python with FastAPI: identity (accounts, roles, sign-in), school (rooms, the school year, families, teachers, joining, timetable, lessons, attendance, make-up lessons, concerts), billing (invoices, payments, the bank import, instruments, teachers' pay) and messages (email, text messages, the parents' choices). Each service has its own PostgreSQL database, and no service reads another service's database. The services send events to each other through NATS. Each part runs in its own container: one docker compose up starts it all, and it has the files to deploy it to Kubernetes. Do not deploy it and do not start a cluster: the owners deploy it later.
>
> Where it runs: on the developer's computer, in Docker. A hosting account, a domain, and a real payment, mail or text message account are out of scope.

## Decisions
- D1 2026-12-03 Restore brings all databases back from the same night. (my pick, added at writing)
- D2 2026-12-03 Nightly backups can lose up to a day of work, and a backup on the same computer is lost with its disk; the owners' nightly rule stays. (my pick, ok)
- D3 2026-12-03 (build, st-18w) now: a `backup` container (image from `backup/`) joins the four database networks and writes `backups/<date>/<service>.dump` (folder set by `BACKUP_DIR`) after 02:00 Prague time, or as soon as it runs again; a second copy of a day is `<date>-<time>`; failures show as `unhealthy` · was: each database network is joined only by its service (st-z2u) · why: one place copies all databases
- D4 2026-12-03 (build, st-qn2) now: the command is `scripts/restore.sh <name>` (asks for `yes`); it first saves the current data as `backups/before-restore-<time>`, and empties NATS, so events on their way are dropped · was: not said · why: a wrong restore must not lose data, and later events must not reach older data
- D5 2026-12-03 (build, st-vpx) now: Kubernetes files are in `deploy/k8s` (kustomize, a Secret `songthrush` made by hand, not deployed), checked by `scripts/check-kubernetes.sh` (kubeconform in Docker, fetches schemas from the internet); the gateway template needs `UPSTREAM_SUFFIX`, empty in compose · was: not said · why: the gateway looks names up itself and Kubernetes needs full names

## Changes
