"""Sample data, identity's part: staff accounts. Run by scripts/sample-data.sh inside the
identity container (`python - <command> < this file`); it is in no production image.

    accounts          a director if there is none, the office and 22 teachers; prints how
                      to sign in
    wait-parents N    until N parent accounts have been made from the family events
"""

import secrets
import sys
import time

from sqlalchemy import func, select

from app import rules, security, service
from app.config import Settings
from app.models import Account
from songthrush_common.db import Database, advisory_xact_lock

DIRECTOR = ("reditel@example.com", "Hana Ředitelová")
OFFICE = ("kancelar@example.com", "Iveta Kancelářová")
TEACHERS = (
    "Petr Dvořák", "Jana Malá", "Tomáš Horák", "Lucie Němcová", "Martin Kučera",
    "Eva Veselá", "Jakub Procházka", "Anna Králová", "David Beneš", "Tereza Fialová",
    "Ondřej Sedláček", "Michaela Doležalová", "Filip Zeman", "Kateřina Kolářová",
    "Vojtěch Navrátil", "Barbora Čermáková", "Lukáš Urban", "Zuzana Vaňková",
    "Marek Blažek", "Veronika Křížová", "Daniel Kopecký", "Klára Vlčková",
)


def teacher_email(number: int) -> str:
    return f"ucitel{number:02}@example.com"


def ensure(session, email: str, name: str, role: str, password: str) -> None:
    """The sample account with this run's password, made if missing."""
    account = service.staff_by_email(session, email)
    if account is None:
        account = Account(
            email=email,
            name=name,
            role=role,
            password_hash=security.hash_password(password),
            active=True,
            version=0,
        )
        session.add(account)
        service.announce(session, account)
        return
    if account.role != role:
        sys.exit(f"error: {email} is already a {account.role} account; nothing was changed")
    service.set_password(session, account, password)
    if not account.active:
        account.active = True
        service.announce(session, account)


def accounts(db: Database) -> None:
    password = secrets.token_urlsafe(12)
    assert rules.password_long_enough(password)
    with db.session() as session:
        advisory_xact_lock(session, "create-director")
        directors = session.scalars(select(Account.email).where(Account.role == "director")).all()
        own_director = bool(directors) and DIRECTOR[0] not in directors
        if not own_director:
            ensure(session, *DIRECTOR, "director", password)
        ensure(session, *OFFICE, "office", password)
        for number, name in enumerate(TEACHERS, start=1):
            ensure(session, teacher_email(number), name, "teacher", password)
    director = "your own account, unchanged" if own_director else DIRECTOR[0]
    print("Staff sign in with e-mail and password:")
    print(f"  director:  {director}")
    print(f"  office:    {OFFICE[0]}")
    print(f"  teachers:  {teacher_email(1)} ... {teacher_email(len(TEACHERS))}")
    print(f"Password: {password}")


def wait_parents(db: Database, wanted: int) -> None:
    deadline = time.monotonic() + 120
    while True:
        with db.session() as session:
            found = session.scalar(
                select(func.count()).select_from(Account).where(Account.role == "parent")
            )
        if found >= wanted:
            return
        if time.monotonic() > deadline:
            sys.exit(f"error: only {found} of {wanted} parent accounts have arrived")
        time.sleep(0.5)


if __name__ == "__main__":
    database = Database(Settings().database_url)
    if sys.argv[1] == "accounts":
        accounts(database)
    elif sys.argv[1] == "wait-parents":
        wait_parents(database, int(sys.argv[2]))
    else:
        sys.exit("usage: accounts | wait-parents N")
