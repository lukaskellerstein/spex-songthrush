"""python -m billing_app.cli sample-data | run-daily [--today YYYY-MM-DD]"""
import argparse
import sys
from datetime import date

from sqlalchemy import select

from st_common import clock, sample
from st_common.db import init_db, session

from . import invoicing
from .models import Base, Instrument, Price, Rate

PRICES = {"individual-30": 5400, "individual-45": 7800, "individual-60": 10200, "theory": 2900,
          "songbirds": 3200, "ensemble": 2400, "instrument-rent": 900, "instrument-deposit": 2000}
PREFIX = {"violin": "V", "cello": "C", "flute": "F", "guitar": "G"}


def sample_data() -> None:
    with session() as db:
        if db.scalar(select(Instrument.id).limit(1)):
            sys.exit("The sample data is loaded already.")
        for code, amount in PRICES.items():
            db.merge(Price(school_year="2026/27", code=code, amount=amount))
        for i, teacher in enumerate(sample.teachers()):
            db.merge(Rate(teacher_id=teacher["id"], individual=420 + i % 4 * 20, group=480 + i % 4 * 20))
        stock = [("violin", "1/4", 5), ("violin", "1/2", 6), ("violin", "3/4", 6), ("violin", "4/4", 5),
                 ("cello", "3/4", 6), ("flute", "", 6), ("guitar", "", 6)]
        counts: dict[str, int] = {}
        for kind, size, how_many in stock:
            for _ in range(how_many):
                counts[kind] = counts.get(kind, 0) + 1
                number = f"{PREFIX[kind]}{counts[kind]:02d}"
                db.add(Instrument(number=number, kind=kind, size=size, condition="dobrý stav"))
        db.commit()
    print("Sample prices, teachers' rates and 40 instruments made.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sample-data", "run-daily"])
    parser.add_argument("--today", type=date.fromisoformat)
    args = parser.parse_args()
    init_db(Base)
    if args.command == "sample-data":
        sample_data()
    else:  # the reminders and the unpaid list, as of a given day
        with session() as db:
            invoicing.daily(db, args.today or clock.today())
            db.commit()
        print("Done.")


if __name__ == "__main__":
    main()
