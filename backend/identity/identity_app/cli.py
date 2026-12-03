"""Commands for the person who sets the system up.

    python -m identity_app.cli create-director --email ... --name ...
    python -m identity_app.cli reset-password --email ...
    python -m identity_app.cli sample-data
"""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from st_common import sample
from st_common.db import init_db, session
from st_common.errors import AppError

from . import accounts
from .models import Account, Base
from .passwords import hash_password


def ask_password() -> str:
    if os.environ.get("ST_PASSWORD"):  # for scripts and tests
        return os.environ["ST_PASSWORD"]
    first = getpass.getpass("Password (at least 10 characters): ")
    if getpass.getpass("The same password again: ") != first:
        sys.exit("The two passwords differ.")
    return first


def create_director(args) -> None:
    with session() as db:
        if db.scalar(select(Account).where(Account.role == "director")):
            sys.exit("A director account exists already. To set a new password: reset-password")
        accounts.create_staff(db, args.email, args.name, "director", ask_password())
        db.commit()
    print(f"Director account made for {args.email}.")


def reset_password(args) -> None:
    with session() as db:
        account = db.scalar(select(Account).where(
            Account.email == args.email.lower(), Account.is_parent.is_(False)))
        if not account:
            sys.exit("No staff account with this email.")
        account.password_hash = hash_password(ask_password())
        account.failed_attempts, account.locked_until = 0, None
        db.commit()
    print("Password changed.")


def sample_data(args) -> None:
    password = os.environ.get("ST_PASSWORD") or sample.random_password()
    with session() as db:
        if db.scalar(select(Account).where(Account.email == sample.OFFICE[0][0])):
            sys.exit("The sample data is loaded already.")
        made = []
        if not db.scalar(select(Account).where(Account.role == "director")):
            accounts.create_staff(db, *sample.DIRECTOR, "director", password, id=sample.uid("director"))
            made.append(sample.DIRECTOR[0])
        for i, (email, name) in enumerate(sample.OFFICE):
            accounts.create_staff(db, email, name, "office", password, id=sample.uid(f"office-{i}"))
            made.append(email)
        for teacher in sample.teachers():
            accounts.create_staff(db, teacher["email"], teacher["name"], "teacher", password, id=teacher["id"])
        db.commit()
    print("Sample accounts made. Password for all of them (shown only now):", password)
    for email in made + [sample.teachers()[0]["email"] + "  (a teacher; 22 in all)"]:
        print("  ", email)


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("create-director")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    p.set_defaults(run=create_director)
    p = commands.add_parser("reset-password")
    p.add_argument("--email", required=True)
    p.set_defaults(run=reset_password)
    commands.add_parser("sample-data").set_defaults(run=sample_data)
    args = parser.parse_args()
    init_db(Base)
    try:
        args.run(args)
    except AppError as error:
        sys.exit(f"Error: {error.code} {error.params or ''}")


if __name__ == "__main__":
    main()
