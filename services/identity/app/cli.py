"""`python -m app.cli`: the first director (PRD D6) and the jobs."""

import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import cli
from songthrush_common.db import advisory_xact_lock

from . import rules, security, service
from .config import Settings
from .jobs import JOBS
from .models import Account


def create_director(session: Session, args: argparse.Namespace) -> str:
    email = rules.normalise_email(args.email)
    if not rules.is_email(email):
        raise cli.CliError("that is not an email address")
    if not rules.password_long_enough(args.password):
        raise cli.CliError(f"the password needs at least {rules.MIN_PASSWORD_LENGTH} characters")

    advisory_xact_lock(session, "create-director")
    director_exists = session.scalar(select(Account.id).where(Account.role == "director").limit(1))
    if director_exists and not args.force:
        raise cli.CliError("a director already exists; use --force to create or reset one")

    account = service.staff_by_email(session, email)
    if account is not None:
        if account.role != "director":
            raise cli.CliError(f"this email belongs to a {account.role} account")
        # Only reachable with --force: reset the password and reactivate.
        account.active = True
        if args.name:
            account.name = args.name
        service.set_password(session, account, args.password)
        service.announce(session, account)
        return f"director {email}: password reset, account active"

    account = Account(
        email=email,
        name=args.name or "Ředitel",
        role="director",
        password_hash=security.hash_password(args.password),
        active=True,
        version=0,
    )
    session.add(account)
    service.announce(session, account)
    return f"director {email} created"


def _arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--email", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--name")
    parser.add_argument("--force", action="store_true", help="although a director already exists")


COMMANDS = [
    cli.Command("create-director", "create the director account", create_director, _arguments)
]


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    return cli.run(settings or Settings(), jobs=JOBS, commands=COMMANDS, argv=argv)


if __name__ == "__main__":
    sys.exit(main())
