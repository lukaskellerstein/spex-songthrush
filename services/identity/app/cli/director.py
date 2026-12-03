"""`./songthrush create-director <email>`: first director, or reset that director's password."""

import getpass
import os
import sys

from sqlalchemy import delete, select

from app.db.models import Account, LoginSession
from app.domain import security
from common.config import load_settings
from common.db import Database


def create_director(db: Database, email: str, password: str, name: str = "Ředitel") -> str:
    email = email.strip().lower()
    if len(password) < security.MIN_PASSWORD:
        raise ValueError(f"The password needs at least {security.MIN_PASSWORD} characters.")
    with db.transaction() as session:
        account = session.scalar(
            select(Account).where(Account.kind == "staff", Account.email == email)
        )
        if account and account.role != "director":
            raise ValueError("That email belongs to an account with another role.")
        if account is None:
            session.add(
                Account(
                    kind="staff",
                    role="director",
                    email=email,
                    name=name,
                    password_hash=security.hash_password(password),
                )
            )
            return "created"
        account.password_hash = security.hash_password(password)
        account.disabled = False
        session.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
        return "reset"


def main() -> int:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print("usage: create-director <email>")
        return 2
    password = os.environ.get("DIRECTOR_PASSWORD") or getpass.getpass("New password: ")
    db = Database(load_settings("identity").database_url)
    try:
        result = create_director(db, sys.argv[1], password)
    except ValueError as error:
        print(f"{error} Nothing was changed.")
        return 1
    print(f"Director account {result}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
