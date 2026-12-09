"""Sample prices, family discounts, pay rates, school details and instruments (FR-049)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FamilyDiscount, Instrument, PayRate, Price, SchoolDetails
from common.config import load_settings
from common.db import Database
from common.sample import TEACHERS, YEAR, sample_id

# IDEA.md, the price of one term.
INDIVIDUAL = {30: 5400, 45: 7800, 60: 10200}
GROUPS = {
    **{f"theory{n}": 2900 for n in range(1, 5)},
    "songbirds": 3200,
    "strings": 2400,
    "band": 2400,
}
INSTRUMENTS = ("piano", "violin", "cello", "guitar", "flute", "drums", "singing")
# What the school lends: about forty.
STOCK = [
    ("housle", "1/2", 12),
    ("violoncello", "3/4", 6),
    ("kytara", "3/4", 12),
    ("flétna", "", 10),
]


def load(session: Session) -> None:
    year = sample_id("year", YEAR)
    prices = {f"{i}{m}": amount for i in INSTRUMENTS for m, amount in INDIVIDUAL.items()} | GROUPS
    for key, amount in prices.items():
        course = sample_id("course", key)
        session.add(Price(school_year_id=year, course_id=course, amount=amount))
    # Term 1 keeps the old rule; from term 2 it is 15 % on courses and rent (spec 004).
    for term, percent, covers_rent in ((1, 10, False), (2, 15, True)):
        session.add(
            FamilyDiscount(
                school_year_id=year, term_number=term, percent=percent, covers_rent=covers_rent
            )
        )
    for number, _ in enumerate(TEACHERS):
        teacher = sample_id("teacher", number)
        for kind, per_hour in (("individual", 400), ("group", 500)):
            session.add(
                PayRate(
                    teacher_id=teacher, kind=kind, per_hour=per_hour, valid_from=date(2026, 9, 1)
                )
            )
    session.merge(
        SchoolDetails(
            id=1,
            name="Hudební škola Drozd (ukázka)",
            address="Ukázková 1, 110 00 Praha",
            company_id="00000000",
            bank_account="000000-0000000000/0000",
        )
    )
    number = 0
    for kind, size, count in STOCK:
        for _ in range(count):
            number += 1
            session.add(
                Instrument(number=f"N-{number:03}", type=kind, size=size, condition="dobrý")
            )


def main() -> None:
    with Database(load_settings("billing").database_url).transaction() as session:
        if session.scalar(select(Price.id).limit(1)):
            print("billing: prices exist already, nothing was changed.")
            return
        load(session)
    print("billing: price table, family discounts, pay rates, school details and 40 instruments")


if __name__ == "__main__":
    main()
