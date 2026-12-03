# Operator commands

| Command | Does | Refuses when |
|:--|:--|:--|
| `docker compose up -d` | starts everything and prepares empty databases | |
| `./songthrush create-director <email>` | creates the first director, or resets that director's password; asks for the password | the email belongs to another role |
| `./songthrush sample-data` | loads the made-up data and prints the sample staff sign-ins | the system already holds school data |
| `./songthrush backup` | takes a backup now | |
| `./songthrush backups` | lists backups and whether each is complete | |
| `./songthrush restore <backup>` | restores all four databases, after the user types the backup name to confirm; takes a safety copy first | the backup is incomplete |
| `./songthrush clock <time>` / `clock reset` | moves the test clock | the test clock is not enabled |
| `./songthrush test` | runs all checks | |

Each exits non-zero on failure and says what was and was not changed. The web UI is at
`http://localhost:8080`.
