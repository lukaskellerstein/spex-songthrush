# 017 Backups and running it

Epic: st-b4g

## Why
Two office people who are not technical must run it, and data must not be lost.

## What
- Every night each database is copied to a backup folder, and copies are kept for 30 days.
- The office restores a backup with one command that the README explains.
- The README explains setup, the first director, sample data, daily office work and the backups.
- There are files to deploy to Kubernetes.

## Not this
- Deploying, starting a cluster, hosting and a domain: the owners do it later.
- Backup copies off the computer: not asked for. Nightly copies on one computer can lose up to a day, or all if the disk fails.

## Acceptance
- A1 A nightly job copies each of the four databases to the backup folder, and removes copies older than 30 days.
- A2 One command restores a chosen night, and the system works with that data.
- A3 Kubernetes files for every part build with Kustomize and pass validation without a cluster.
- A4 The README explains setup, first director, sample data, office work, backup and restore, and what to replace before real use.

## Your words
> Backups: every night, each database is copied to a backup folder, and copies are kept for 30 days. The office restores a backup with one command that the README explains.
>
> Where it runs: on the developer's computer, in Docker. A hosting account, a domain, and a real payment, mail or text message account are out of scope.
>
> IDEA.md lines 199-203

## Decisions
- D1 2026-12-04 Plain Kubernetes files with Kustomize. (my pick, ok)
- D2 2026-12-04 One restore command puts all four databases back to the same night, so they agree. (my pick, added while writing; not on the screen you approved)
- D3 2026-12-04 (build, st-b4g) now: the copy is made after 02:00 Prague time, or after the next start if the computer was off; restore first saves the present state, then empties the message stream and sends the last day's events again · was: "every night", "one restore command" · why: no work lost by a wrong choice, and the four databases stay in step
- D4 2026-12-04 (build, st-b4g) now: the Kubernetes kustomization is at the top of the repo (kustomization.yaml, k8s/); the backend image runs as user 10001 · was: not said · why: it shares the gateway config and backup script with Docker
- D5 2026-12-04 (build, st-b4g) now: the backup container is on all four database networks and holds their passwords; it only copies and restores, and no service gained access to another database · was: each database reached by its own service only · why: nightly copies of all four

## Changes
