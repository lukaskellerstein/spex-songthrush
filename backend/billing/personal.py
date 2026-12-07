"""The family's data in billing: the download, and deleting it. Invoices stay ten years."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from billing import invoicing
from billing.invoice_api import family_of, invoice_out
from billing.models import (
    BankRow,
    CardPayment,
    Charge,
    Credit,
    Family,
    Invoice,
    Line,
    PayBack,
    Place,
    Rental,
    SummerPayment,
)
from common import clock
from common.auth import Principal, require
from common.service import get_session
from common.web import row

router = APIRouter()
parent_only = require("parent")
KEPT_YEARS = 10


@router.get("/my/data")
def my_data(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    family = family_of(session, principal)

    def mine(model: Any) -> list[Any]:
        return list(session.scalars(select(model).where(model.family_id == family.id)))

    invoices = [i for i in mine(Invoice) if i.status != "draft"]
    ids = [i.id for i in invoices]
    bank = session.scalars(select(BankRow).where(BankRow.invoice_id.in_(ids)))
    cards = session.scalars(select(CardPayment).where(CardPayment.invoice_id.in_(ids)))
    return {
        "family": row(family),
        "invoices": [invoice_out(session, i) for i in invoices],
        "bank_payments": [
            {"date": b.date, "amount": b.amount / 100, "currency": b.currency,
             "account_name": b.account_name, "message": b.message}
            for b in bank
        ],
        "card_payments": [row(c) for c in cards],
        "rentals": [row(x) for x in mine(Rental)],
        "rent_and_deposits": [row(x) for x in mine(Charge)],
        "money_back": [row(x) for x in mine(Credit)],
        "sent_back_to_you": [row(x) for x in mine(PayBack)],
        "places": [row(x) for x in mine(Place)],
        "summer_payments": [row(x) for x in mine(SummerPayment)],
    }


def family_deleted(session: Session, p: dict[str, Any]) -> None:
    family_id = p["id"]
    drafts = select(Invoice).where(Invoice.family_id == family_id, Invoice.status == "draft")
    for draft in session.scalars(drafts).all():
        invoicing.delete_draft(session, draft)
    for invoice in session.scalars(select(Invoice).where(Invoice.family_id == family_id)):
        # Only what the invoice itself shows stays.
        invoice.customer = {
            **invoice.customer,
            "parents": [{"name": x["name"], "email": ""} for x in invoice.customer["parents"]],
        }
    # Payment records stay ten years: who, for which child, how much.
    for payment in session.scalars(
        select(SummerPayment).where(SummerPayment.family_id == family_id)
    ):
        payment.email = ""
    for model in (Charge, Credit, Place):
        session.execute(delete(model).where(model.family_id == family_id))
    # An instrument that never came back stays on record.
    session.execute(
        delete(Rental).where(Rental.family_id == family_id, Rental.returned_on.is_not(None))
    )
    session.execute(delete(Family).where(Family.id == family_id))


def delete_old_invoices(session: Session) -> None:
    """Daily: ten years after the end of the year they were issued in."""
    keep_from = date(clock.today().year - KEPT_YEARS, 1, 1)
    for invoice in session.scalars(select(Invoice).where(Invoice.issued_on < keep_from)).all():
        for model in (Line, BankRow, CardPayment):
            session.execute(delete(model).where(model.invoice_id == invoice.id))
        session.execute(delete(PayBack).where(PayBack.invoice_id == invoice.id))
        session.delete(invoice)
    session.execute(delete(PayBack).where(PayBack.paid_on < keep_from))
    session.execute(delete(SummerPayment).where(SummerPayment.paid_on < keep_from))
    session.execute(delete(BankRow).where(BankRow.date < keep_from))
