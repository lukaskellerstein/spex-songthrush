# Songthrush

The system for the Songthrush music school. So far it holds the foundation: staff sign-in and
staff accounts.

## Start it

You need Docker.

```sh
docker compose up --build -d
```

Then open <http://localhost:8080>. To use another port, set `WEB_PORT`.
To stop it: `docker compose down` (the data stays).

## The first director account

Make it once, after the first start. The command asks for the password (10 characters or more).

```sh
docker compose exec identity python -m identity.cli create-director --email you@example.org --name "Your Name"
```

The director signs in and makes the office accounts. The office makes the teacher accounts.

## Parents

Parents sign in at <http://localhost:8080/parent> with a link sent to their email; the link
works once, for 30 minutes. No real email or text message is sent. Each one is written as a
file into the `outbox/` folder (`outbox/email/*.eml`, `outbox/sms/*.txt`). On Linux, make the
folder writable for the container first: `mkdir -p outbox && chmod 777 outbox`.

## Sample data

To try the system with made-up data (two buildings, 11 rooms, 22 teachers, 40 families, the
price table and the school year 2026/27, and a timetable for term 1), run once, after the start:

```sh
./scripts/sample-data.sh
```

It also makes 40 instruments. It prints the password of the sample teachers. It never runs by itself. Do not run it on a
system that holds real data.

## Before real use

`compose.yaml` has passwords and a secret that are for your own computer only. Put your own
values in a `.env` file: `INTERNAL_SECRET` (32 characters or more), `IDENTITY_DB_PASSWORD`,
`SCHOOL_DB_PASSWORD`, `BILLING_DB_PASSWORD`, `MESSAGES_DB_PASSWORD`. Set the database
passwords before the first start. Behind HTTPS, the session cookie must also be marked
secure (`COOKIE_SECURE=true` for the identity service).

## For developers

`./scripts/check.sh` runs the tests, the type checks and the lint. It needs no Docker.
`cd web && npm run e2e` checks the started system in a browser
(first: `npx playwright install chromium`).
