"""Made-up prices, pay rates and instruments. Run only by `./songthrush sample-data`."""
from sqlalchemy import select

from st_common.app import database_from_env
from st_common.sample_ids import TEACHERS, YEAR, teacher_id

from . import instruments, invoicing, models, payroll

PRICES = {"individual_30": 5400, "individual_45": 7800, "individual_60": 10200, "theory": 2900,
          "songbirds": 3200, "ensemble": 2400, "rent": 900, "deposit": 2000}


def load(s) -> None:
    invoicing.set_prices(s, YEAR, PRICES)
    for i in range(len(TEACHERS)):
        payroll.set_rate(s, teacher_id(i), 400 + 20 * (i % 4), 450 + 20 * (i % 3))
    stock = [("HO", "violin", size) for size in ("1/4", "1/2", "3/4", "4/4") for _ in range(4)]
    stock += [("VC", "cello", "")] * 6 + [("FL", "flute", "")] * 8 + [("KY", "guitar", "")] * 10
    numbers: dict[str, int] = {}
    for prefix, kind, size in stock:
        numbers[prefix] = numbers.get(prefix, 0) + 1
        number = f"{prefix}-{numbers[prefix]:02d}"
        if not s.scalar(select(models.Instrument.id).where(models.Instrument.number == number)):
            instruments.add(s, number, kind, size, "dobrý")


if __name__ == "__main__":
    with database_from_env(models.Base).session() as session:
        load(session)
    print("Sample prices, pay rates and instruments loaded.")
