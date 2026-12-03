# Songthrush

The system of the Songthrush music school. What it has to do: [IDEA.md](IDEA.md). How it is
built: [the architecture spine](_bmad-output/initiative-songthrush/arch-spine-songthrush/arch-spine-songthrush.md).

So far: the platform and signing in. Everything else arrives with later work.

## Start

You need Docker with Compose. No configuration file is needed.

```sh
docker compose up -d --build --wait
```

Open <http://localhost:8080>. For another port: `GATEWAY_PORT=9000 docker compose up -d --wait`.
Settings that can be changed are listed in [.env.example](.env.example). The defaults, including
the secrets, are for this computer only.

Stop with `docker compose down`. The data stays in Docker volumes.

## The first director

Once, after the first start (the password needs at least 10 characters):

```sh
docker compose exec identity python -m app.cli create-director --email boss@example.com --password 'choose a long password'
```

The director then creates office accounts, and the office creates teacher accounts, on the
**Účty** screen. If the director forgets the password, run the same command with `--force` added.

## Email

No real email is sent. Each message is one `.eml` file in `data/outbox/email/`; parents'
sign-in links arrive there.

## Tests

```sh
scripts/test.sh            # everything
scripts/test.sh identity   # one of: common identity school billing messages web gateway
```

Tests run in containers with their own throwaway database and leave a running system alone.
