"""Sample data, billing's part: the instruments to rent and the teachers' rates. Run by
scripts/sample-data.sh inside the billing container; it is in no production image.

    check                  refuse a system that has instruments of its own
    stock                  40 instruments and a rate for every teacher
    wait FAMILIES ENROLMENTS   until the school's events have arrived
"""

import re
import sys
import time
from datetime import date

from sqlalchemy import func, select

from app import instruments, pay
from app.config import Settings
from app.models import Enrolment, Family, Instrument, Teacher, TeacherRate
from songthrush_common.db import Database

TEACHERS = 22
RATES_FROM = date(2026, 9, 1)
NUMBER = re.compile(r"^(H|C|F|K)-\d{2}$")
# (number prefix, kind, size, how many): 40 in all
STOCK = (
    ("H", "violin", "1/4", 3),
    ("H", "violin", "1/2", 4),
    ("H", "violin", "3/4", 5),
    ("H", "violin", "4/4", 6),
    ("C", "cello", None, 8),
    ("F", "flute", None, 7),
    ("K", "guitar", None, 7),
)


def check(db: Database) -> None:
    with db.session() as session:
        own = [n for n in session.scalars(select(Instrument.number)) if not NUMBER.match(n)]
    if own:
        sys.exit("Refused: this system already has instruments. Nothing was changed.")


def count(db: Database, model) -> int:
    with db.session() as session:
        return session.scalar(select(func.count()).select_from(model))


def wait(db: Database, wanted: dict) -> None:
    deadline = time.monotonic() + 120
    for model, number in wanted.items():
        while (found := count(db, model)) < number:
            if time.monotonic() > deadline:
                sys.exit(f"error: only {found} of {number} {model.__tablename__} have arrived")
            time.sleep(0.5)


def stock(db: Database) -> None:
    wait(db, {Teacher: TEACHERS})
    with db.session() as session:
        have = set(session.scalars(select(Instrument.number)))
        serial: dict[str, int] = {}
        for prefix, kind, size, many in STOCK:
            for _ in range(many):
                serial[prefix] = serial.get(prefix, 0) + 1
                number = f"{prefix}-{serial[prefix]:02}"
                if number not in have:
                    instruments.record(
                        session, number=number, kind=kind, size=size, condition="v pořádku"
                    )
        rated = set(session.scalars(select(TeacherRate.teacher_id)))
        teachers = session.scalars(select(Teacher.id).order_by(Teacher.name)).all()
        for position, teacher in enumerate(teachers):
            if teacher not in rated:
                extra = 20 * (position % 4)
                pay.set_rate(session, teacher, RATES_FROM, 420 + extra, 480 + extra)


if __name__ == "__main__":
    database = Database(Settings().database_url)
    if sys.argv[1] == "check":
        check(database)
    elif sys.argv[1] == "stock":
        stock(database)
    elif sys.argv[1] == "wait":
        wait(database, {Family: int(sys.argv[2]), Enrolment: int(sys.argv[3])})
    else:
        sys.exit("usage: check | stock | wait FAMILIES ENROLMENTS")
