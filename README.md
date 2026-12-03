# Songthrush

One system for the parents, the teachers and the office of Songthrush music school.
It runs on your own computer, in Docker (Docker or Podman, with Compose).

## Start it

```bash
docker compose up --detach --build --wait
```

Then open <http://localhost:8080>. To use another port, set `SONGTHRUSH_PORT`.

Stop it with `docker compose down`. The data stays. `docker compose down --volumes`
deletes it.

## The first director account

```bash
docker compose exec identity songthrush-director --email you@example.com --name "Your Name"
```

It asks for a password of at least 10 characters. Run the same command again to reset
the director's password.

## Signing in

- **Staff** sign in at <http://localhost:8080/staff> with an email and a password.
- The **director** makes the office accounts. The **office** makes the teacher accounts.
  Whoever makes an account sets the first password and can set a new one. A new password,
  or closing the account, signs that person out everywhere. A closed account cannot be
  opened again.
- **Parents** sign in at <http://localhost:8080> with a link sent to their email. It works
  once, for 15 minutes. Parent accounts will come from the applications; there is no
  screen to make one yet.

## Email

No real email is sent. Each message is a file in `outbox/email/`.

## Working on the code

You need [uv](https://docs.astral.sh/uv/) and Node.js.

```bash
scripts/check.sh              # all tests, type checks and lints
scripts/check.sh --no-docker  # without the tests that start the whole system
cd web && npm run dev         # web UI with live reload, against the running system
```

- `backend/songthrush/` — one folder for each service, and `common/` for what they share.
  Each service has its own database and its own migrations.
- `web/` — the React UI. Signed-in screens are listed in `web/src/screens.tsx`; texts are
  in `web/src/i18n/`.
- `gateway/` — the Nginx gateway. `compose.yaml` starts everything.
