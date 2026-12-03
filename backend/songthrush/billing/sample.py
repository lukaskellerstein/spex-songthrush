"""The price table of 2026/27. Adds what is missing; never changes a price."""

from sqlalchemy.orm import Session

from songthrush.billing.models import Price

PRICES = {
    "individual-30": 5400,
    "individual-45": 7800,
    "individual-60": 10200,
    "theory": 2900,
    "songbirds": 3200,
    "ensemble": 2400,
}


def load(db: Session) -> None:
    for item, czk in PRICES.items():
        if db.get(Price, (2026, item)) is None:
            db.add(Price(year=2026, item=item, czk=czk))
