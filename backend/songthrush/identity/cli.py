"""The setup command: make the first director, or reset the director's password."""

import argparse
import getpass
import sys
from collections.abc import Sequence

from songthrush.common.config import Settings
from songthrush.common.db import session_factory
from songthrush.identity import accounts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="songthrush-director", description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name")
    parser.add_argument("--password-stdin", action="store_true", help="read it from standard input")
    args = parser.parse_args(argv)

    if args.password_stdin:
        password = sys.stdin.readline().rstrip("\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Password again: ") != password:
            print("The two passwords differ.", file=sys.stderr)
            return 1

    sessions = session_factory(Settings.from_env().database_url)
    try:
        with sessions.begin() as db:
            result = accounts.set_up_director(db, args.email, args.name, password)
    except accounts.AccountError as error:
        if error.code == "password_too_short":
            message = f"The password needs at least {accounts.PASSWORD_MIN} characters."
        elif error.code == "email_taken":
            message = "Another account already uses this email."
        else:
            message = f"Nothing changed: {error.code}."
        print(message, file=sys.stderr)
        return 1
    print("Director account created." if result == "created" else "Director password reset.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
