"""Deposits of returned instruments that the office has to pay back by bank."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.billing import invoicing
from songthrush.billing.models import DepositPaidBack, Invoice, InvoiceLine, Payer
from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.common.fields import DEPOSIT_CZK

router = APIRouter(prefix="/api/billing/deposits", dependencies=[Depends(auth.require("office"))])


class DepositView(BaseModel):
    rental_id: int
    family: str
    student: str
    instrument: str
    deposit: int
    keep: int
    reason: str
    amount: int  # to pay back
    invoice: str | None  # the invoice the deposit is on; none: not invoiced here
    invoice_paid: bool


def _due(db: Session) -> list[DepositView]:
    done = set(db.scalars(select(DepositPaidBack.rental_id)))
    found = []
    for payer in db.scalars(select(Payer).order_by(Payer.name, Payer.family_id)):
        returns = [r for r in payer.facts.get("returns", []) if r["rental_id"] not in done]
        if not returns:
            continue
        invoiced: dict[int, tuple[InvoiceLine, Invoice]] = {}
        for line in invoicing.valid_lines(db, payer.family_id):
            if line.kind == "deposit":
                invoice = db.get(Invoice, line.invoice_id)
                assert invoice is not None
                invoiced[line.data["rental_id"]] = (line, invoice)
        for item in returns:
            line_and_invoice = invoiced.get(item["rental_id"])
            deposit = line_and_invoice[0].amount if line_and_invoice else DEPOSIT_CZK
            number = line_and_invoice[1].number if line_and_invoice else None
            paid = line_and_invoice is not None and line_and_invoice[1].state == "paid"
            if deposit <= item["keep"]:
                continue
            found.append(
                DepositView(
                    rental_id=item["rental_id"],
                    family=payer.name,
                    student=item["student"],
                    instrument=item["course"],
                    deposit=deposit,
                    keep=item["keep"],
                    reason=item["reason"],
                    amount=deposit - item["keep"],
                    invoice=number,
                    invoice_paid=paid,
                )
            )
    return sorted(found, key=lambda d: d.rental_id)


@router.get("")
def to_pay_back(db: Session = Depends(get_db)) -> list[DepositView]:
    return _due(db)


@router.post("/{rental_id}/paid", status_code=204)
def paid_back(rental_id: int, db: Session = Depends(get_db)) -> None:
    """The office has sent the money by bank."""
    item = next((d for d in _due(db) if d.rental_id == rental_id), None)
    if item is None:
        raise HTTPException(404, "not_found")
    db.add(DepositPaidBack(rental_id=rental_id, amount=item.amount, paid_on=invoicing.today()))
    try:
        db.commit()
    except IntegrityError as error:  # pressed twice at the same moment
        raise HTTPException(404, "not_found") from error
