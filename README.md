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
  once, for 15 minutes. A parent account is made when the office adds the family.

## School setup

- The **office** keeps the buildings (opening hours) and rooms, the school years (two
  terms and the breaks; Czech public holidays are filled in) and the courses.
- The **director** sets the term prices for each school year, under "Ceník", after the
  office has entered that year.
- Buildings, rooms and courses can be changed, not deleted.

## Families and teachers

- The **office** adds each family under "Rodiny": the sign-in email, phone, language and
  students (an adult student is a family with one student). A family that leaves gets a
  date under "Odešli dne". A changed email signs the parent out everywhere.
- **Parents** see their family and say yes or no to concert photos. The answer is no
  until someone says yes.
- A teacher appears under "Učitelé" once the office has made the account. The office
  fills in phone and subjects there.
- **Teachers** enter the hours they can teach in each building under "Moje hodiny". The
  office can change them.

## Sample data

To try the system with made-up data, with the system running:

```bash
scripts/load-sample-data.sh
```

It loads the two buildings and 11 rooms, the instruments and group courses, the school
year 2026/27 and its prices, 22 teachers and 40 families, all made up. It adds only what
is missing, so it is safe to run again. The sample teachers
(`teacher01@example.com` …) have no password until the office sets one; the sample
parents (`family01@example.com` …) sign in with a link from `outbox/email/`.
Nothing loads it by itself.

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
