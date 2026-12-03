"""Sample staff sign-ins, with passwords printed once (FR-049)."""

import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Account
from app.domain import security
from common.config import load_settings
from common.db import Database
from common.sample import TEACHERS, sample_id, teacher_email


def load(session: Session, passwords: dict[str, str]) -> list[tuple[str, str]]:
    """Returns (role, email) of the accounts made; existing ones are left alone."""
    wanted = [("office", f"office{n}@sample.example.test", f"Kancelář {n}", None) for n in (1, 2)]
    wanted += [
        ("teacher", teacher_email(n), name, sample_id("teacher", n))
        for n, (name, _) in enumerate(TEACHERS)
    ]
    made = []
    hashes = {role: security.hash_password(word) for role, word in passwords.items()}
    for role, email, name, teacher_id in wanted:
        if session.scalar(
            select(Account.id).where(Account.kind == "staff", Account.email == email)
        ):
            continue
        session.add(
            Account(
                kind="staff",
                role=role,
                email=email,
                name=name,
                teacher_id=teacher_id,
                password_hash=hashes[role],
            )
        )
        made.append((role, email))
    return made


def main() -> None:
    passwords = {role: secrets.token_urlsafe(12) for role in ("office", "teacher")}
    with Database(load_settings("identity").database_url).transaction() as session:
        made = load(session, passwords)
    if not made:
        print("identity: the sample accounts exist already.")
        return
    print("Sample sign-ins. The passwords are shown only now:")
    print(f"  office  office1@sample.example.test, office2@…   {passwords['office']}")
    print(
        f"  teacher {teacher_email(0)} … {teacher_email(len(TEACHERS) - 1)}   "
        f"{passwords['teacher']}"
    )
    print("  parents family1@sample.example.test … sign in with a link from the outbox folder.")
    print("  director: ./songthrush create-director <email>")


if __name__ == "__main__":
    main()
