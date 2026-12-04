"""Made-up instruments: part of ./scripts/sample-data.sh, never run by itself."""

import os

from sqlalchemy import select

from billing.models import Instrument
from common.db import make_engine, make_sessions

# (kind, size, how many)
STOCK = [("violin", "1/4", 4), ("violin", "1/2", 4), ("violin", "3/4", 5), ("violin", "4/4", 5),
         ("cello", "", 6), ("flute", "", 8), ("guitar", "", 8)]


def load(sessions) -> bool:
    with sessions.begin() as session:
        if session.scalar(select(Instrument.id).limit(1)):
            return False
        counts: dict[str, int] = {}
        for kind, size, many in STOCK:
            for _ in range(many):
                counts[kind] = counts.get(kind, 0) + 1
                session.add(Instrument(
                    number=f"{kind[:2].upper()}-{counts[kind]:02d}", kind=kind, size=size,
                    condition="v pořádku",
                ))
    return True


def main() -> None:
    loaded = load(make_sessions(make_engine(os.environ["DATABASE_URL"])))
    print("Sample instruments loaded." if loaded else "There are instruments already.")


if __name__ == "__main__":
    main()
