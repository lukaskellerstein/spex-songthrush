"""A family's data in billing: the parent's own copy, and its deletion.

Invoices are kept for ten years, with the names on them. A deleted family is one that has
invoices and no payer.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from songthrush.billing import invoices, invoicing
from songthrush.billing.models import (
    CardCheckout,
    Invoice,
    InvoiceLine,
    MoneyBackPaid,
    Payer,
    Payment,
    PaymentAllocation,
)
from songthrush.common import auth
from songthrush.common.db import get_db

KEEP_YEARS = 10  # whole calendar years after the year in which an invoice was issued

router = APIRouter(prefix="/api/billing/my")


def _payments(db: Session, invoice_ids: set[int]) -> list[dict[str, Any]]:
    """What paid these invoices. The bank's text is left out when the same payment also
    paid someone else's invoice."""
    found = []
    query = select(PaymentAllocation).where(PaymentAllocation.invoice_id.in_(invoice_ids))
    for part in db.scalars(query.order_by(PaymentAllocation.id)):
        payment = db.get(Payment, part.payment_id)
        assert payment is not None
        others = select(PaymentAllocation.id).where(
            PaymentAllocation.payment_id == payment.id,
            PaymentAllocation.invoice_id.not_in(invoice_ids),
        )
        row = {
            "invoice_id": part.invoice_id,
            "amount": invoicing.crowns(part.hellers),
            "date": payment.date,
            "source": payment.source,
        }
        if db.scalar(others.limit(1)) is None:
            row["account_name"] = payment.account_name
            row["message"] = payment.message
            row["variable_symbol"] = payment.variable_symbol
        found.append(row)
    return found


@router.get("/data")
def my_data(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> dict[str, Any]:
    query = select(Invoice).where(Invoice.account_id == principal.id).order_by(Invoice.id)
    own = list(db.scalars(query))
    payer = db.scalar(select(Payer).where(Payer.account_id == principal.id))
    paid_back = []
    if payer:
        rows = select(MoneyBackPaid).where(MoneyBackPaid.family_id == payer.family_id)
        paid_back = [
            {"student_id": r.student_id, "amount": r.amount, "paid_on": r.paid_on}
            for r in db.scalars(rows)
        ]
    cards = select(CardCheckout).where(CardCheckout.account_id == principal.id)
    return {
        "payer": {"name": payer.name, "language": payer.language, **payer.facts} if payer else None,
        "invoices": [invoices.view(db, invoice).model_dump() for invoice in own],
        "payments": _payments(db, {invoice.id for invoice in own}),
        "card_payments": [
            {
                "invoice_id": c.invoice_id,
                "amount": invoicing.crowns(c.hellers),
                "result": c.result,
            }
            for c in db.scalars(cards)
        ],
        "money_back_paid": paid_back,
    }


def _forget_payers_of(db: Session, family_invoices: list[Invoice]) -> None:
    """Take the bank's text off the payments of these invoices, unless a payment also
    paid an invoice of a family that is still here."""
    ids = [i.id for i in family_invoices]
    symbols = [i.number.replace("-", "") for i in family_invoices]
    allocated = select(PaymentAllocation.payment_id).where(PaymentAllocation.invoice_id.in_(ids))
    candidates = select(Payment).where(
        Payment.id.in_(allocated) | Payment.variable_symbol.in_(symbols)
    )
    for payment in db.scalars(candidates):
        still_here = (
            select(Payer.family_id)
            .join(Invoice, Invoice.family_id == Payer.family_id)
            .join(PaymentAllocation, PaymentAllocation.invoice_id == Invoice.id)
            .where(PaymentAllocation.payment_id == payment.id)
        )
        if db.scalar(still_here.limit(1)) is None:
            payment.account_name = payment.message = ""


def on_family_deleted(db: Session, event_id: str, data: dict[str, Any]) -> None:
    family_id = data["family_id"]
    db.execute(delete(Payer).where(Payer.family_id == family_id))
    db.execute(delete(MoneyBackPaid).where(MoneyBackPaid.family_id == family_id))
    db.execute(delete(CardCheckout).where(CardCheckout.account_id == data["account_id"]))
    db.flush()
    _forget_payers_of(db, list(db.scalars(select(Invoice).where(Invoice.family_id == family_id))))


def drop_old_invoices(db: Session) -> None:
    """The job: a deleted family's invoices go once their ten years are over."""
    cutoff = date(invoicing.today().year - KEEP_YEARS, 1, 1)
    query = select(Invoice.id).where(
        Invoice.issued_on < cutoff, Invoice.family_id.not_in(select(Payer.family_id))
    )
    ids = list(db.scalars(query))
    for model in (PaymentAllocation, CardCheckout, InvoiceLine):
        db.execute(delete(model).where(model.invoice_id.in_(ids)))
    db.execute(delete(Invoice).where(Invoice.id.in_(ids)))
