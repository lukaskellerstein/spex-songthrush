"""Made-up teacher accounts: part of ./scripts/sample-data.sh, never run by itself."""

import os
import secrets

from common.db import make_engine, make_sessions
from common.sample_data import TEACHERS, sample_id, teacher_email
from identity import accounts
from identity.models import Account


def load(sessions, password: str) -> int:
    made = 0
    with sessions.begin() as session:
        for key, name in TEACHERS:
            if session.get(Account, sample_id(key)):
                continue
            account = Account(
                id=sample_id(key),
                email=teacher_email(key),
                name=name,
                role="teacher",
                password_hash=accounts.hash_password(password),
            )
            session.add(account)
            session.flush()
            accounts.announce(session, account, "account.created")
            made += 1
    return made


def main() -> None:
    password = secrets.token_urlsafe(12)
    made = load(make_sessions(make_engine(os.environ["DATABASE_URL"])), password)
    if made:
        print(f"{made} sample teachers, {teacher_email('teacher-1')} and so on.")
        print(f"Their password: {password}")
    else:
        print("The sample teachers are already there.")


if __name__ == "__main__":
    main()
