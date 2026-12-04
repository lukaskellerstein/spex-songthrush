"""Setup commands.

python -m identity.cli create-director --email you@example.org --name "Your Name"
"""

import argparse
import getpass
import os
import sys

from common.db import make_engine, make_sessions
from identity import accounts

MESSAGES = {
    "director_exists": "A director account already exists. No account was made.",
    "email_taken": "An account with this email already exists.",
    "invalid_account": "Give a valid email and a name.",
    "password_too_short": f"The password needs at least {accounts.MIN_PASSWORD} characters.",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="identity.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    director = commands.add_parser("create-director", help="make the first director account")
    director.add_argument("--email", required=True)
    director.add_argument("--name", required=True)
    director.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args(argv)

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Password again: ") != password:
            print("The passwords differ.", file=sys.stderr)
            return 1

    sessions = make_sessions(make_engine(os.environ["DATABASE_URL"]))
    try:
        with sessions.begin() as session:
            accounts.create_first_director(session, args.email, args.name, password)
    except accounts.AccountError as error:
        print(MESSAGES[error.code], file=sys.stderr)
        return 1
    print(f"Director account made for {accounts.normal_email(args.email)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
