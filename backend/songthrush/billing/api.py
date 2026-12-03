"""The term prices: the office reads them, only the director sets them."""

from typing import Annotated, Literal, get_args

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.billing import invoicing
from songthrush.billing.models import Payer, Price
from songthrush.common import auth
from songthrush.common.db import get_db

# Individual lessons by length; group courses by their kind in the school service.
Item = Literal["individual-30", "individual-45", "individual-60", "theory", "songbirds", "ensemble"]
ITEMS: tuple[str, ...] = get_args(Item)

router = APIRouter(prefix="/api/billing")

Year = Annotated[int, Path(ge=2000, le=2100)]
Czk = Annotated[int, Field(ge=0, le=1_000_000, strict=True)]


class NewPrices(BaseModel):
    prices: dict[Item, Czk]


class Prices(BaseModel):
    year: int
    prices: dict[str, int | None]  # None: not set yet


def _prices(db: Session, year: int) -> Prices:
    saved = {row.item: row.czk for row in db.scalars(select(Price).where(Price.year == year))}
    return Prices(year=year, prices={item: saved.get(item) for item in ITEMS})


@router.get("/prices/{year}", dependencies=[Depends(auth.require("office"))])
def read_prices(year: Year, db: Session = Depends(get_db)) -> Prices:
    return _prices(db, year)


@router.put("/prices/{year}", dependencies=[Depends(auth.require("director"))])
def set_prices(year: Year, body: NewPrices, db: Session = Depends(get_db)) -> Prices:
    """Set the prices that are named; the others stay."""
    for item, czk in body.prices.items():
        db.merge(Price(year=year, item=item, czk=czk))
    db.flush()
    # Invoices that waited for a price are made now.
    for family_id in db.scalars(select(Payer.family_id).order_by(Payer.family_id)).all():
        invoicing.reconcile(db, family_id)
    db.commit()
    return _prices(db, year)
