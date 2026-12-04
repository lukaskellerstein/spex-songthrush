# Final verification, 2026-12-04

## Part 1: review of 428a063 (end date when a change moves the weekday)

**Fixed (71226d4).** A cancelled lesson stays on its old weekday after a change, but billing
dated the week by the new weekly time. A family could then be billed for a week whose only
lesson was cancelled and fell after the end (no make-up, no money back), or get a make-up
and money back for a week it was not billed. Billing now dates a week by the regular lesson
it has. A week with a cancelled lesson no longer moves the end date. Four tests added, one
of them for a restored lesson.

**Left open, for the owners** (read from the code, no test):

- When the end date moves *earlier*, a moved group lesson of that week dated between the
  new weekday and the old end is removed with it. One end date cannot both keep it and
  leave out the new weekday's lesson.
- When the new day of the last week is a holiday or after the term, that lesson is lost.
  Not yet invoiced: not billed. Already invoiced: no money back (A6). A later change to
  another day does not move the end date back out.
- An end date can become the day after the term's last day. Nothing past the term is billed.

Nothing found for: telling the family of a moved end date, make-ups already booked, group
members.

## Part 2: run from empty volumes, after the fix

Project `songthrush-bmad`, port 38080. The `docker` command here talks to Podman.

| Step | Result |
|--|--|
| `scripts/test.sh` | all passed: common 35, identity 56, school 328, billing 218, messages 143, web 176, gateway, backup |
| `scripts/test.sh e2e` | 9 of 9; a second load of sample data refused |
| `docker compose up -d --build --wait` after `down -v` | built (with cached layers), 12 of 12 containers healthy |
| First director (README command) | created |
| Sample data not loaded by itself | 0 families, teachers, years, buildings, places before the command |
| `scripts/sample-data.sh` | 40 families, 57 places |
| HTTP walk through the gateway, from the messages container | director, office and parent (link from the outbox) signed in; apply, offer, accept, 36 invoices issued, bank file (1 paid, 1 unmatched), fake card paid; 401 and 403 where due |
| `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore.sh <name> --yes` | school families and invoices emptied on purpose, then back (41 families, 58 places, 864 lessons, 36 invoices); 12 of 12 healthy |
| Hold after restore | present; lifted by loading a statement |
| `docker compose config --quiet`, both compose files | valid |
| `kubectl kustomize deploy/k8s` | renders |
| `docker compose down -v` | done |

README: one correction (the end date and the last week's lesson, in 71226d4). `docker compose
ps` showed no health words here; `docker inspect` did. That is expected to be Podman, but
Docker Desktop was not tried.

This run added `2026-12-04_06-53-15` and `2026-12-04_06-53-31-before-restore` to
`data/backups/` (the second holds the deliberately emptied state) and files to `data/outbox/`.

## Not verified

- Anything on Docker Desktop; a build without cache.
- Screens in a browser (no browser run; web unit tests only).
- Kubernetes beyond rendering: nothing applied, no server contacted.
- Real e-mail, SMS, card provider and bank export (none exist).
- The nightly 01:30 backup firing, backup ageing over 30 days, restore on another computer.
- `restore.sh` typed `yes` prompt and `--without-saving`, by hand (covered only as far as
  the backup suite goes).
- Erasure after a restore with a family to erase again (0 of 3 listed applied here).
