"""Payments: the office loads the bank file and sorts, a parent starts a card payment."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.billing import invoices, invoicing, payments
from songthrush.billing.models import CardCheckout, Invoice, Payer, Payment
from songthrush.common import auth
from songthrush.common.db import get_db

router = APIRouter(prefix="/api/billing")
office = APIRouter(dependencies=[Depends(auth.require("office"))])

STATUS = {"not_found": 404, "already_sorted": 409, "amount_changed": 409}


@contextmanager
def rules() -> Iterator[None]:
    try:
        yield
    except payments.Refused as refused:
        raise HTTPException(STATUS.get(str(refused), 422), str(refused)) from refused


class Statement(BaseModel):
    content: str = Field(max_length=2_000_000)


class Loaded(BaseModel):
    added: int
    paid: int
    to_sort: int
    known: int  # loaded before


class PaymentView(BaseModel):
    id: int
    source: str  # bank, card
    date: date
    amount: float
    currency: str
    variable_symbol: str
    account_name: str
    message: str


class Assignment(BaseModel):
    invoice_ids: list[int] = Field(min_length=1, max_length=50)


class MoneyBackItem(BaseModel):
    family_id: int
    family: str
    amount: int
    students: list[str]


class Owed(BaseModel):
    total: float  # in CZK
    invoices: list[invoices.InvoiceView]


class Amount(BaseModel):
    amount: int


class CardStart(BaseModel):
    language: Literal["cs", "en"] = "cs"


class CardPage(BaseModel):
    url: str


@office.post("/bank-statements")
def load_statement(body: Statement, db: Session = Depends(get_db)) -> Loaded:
    with rules():
        rows = payments.parse(body.content)
    try:
        result = payments.import_rows(db, rows)
        db.commit()
    except IntegrityError as error:  # the same file loaded twice at the same moment
        raise HTTPException(409, "try_again") from error
    return Loaded(**result)


@office.get("/payments")
def to_sort(db: Session = Depends(get_db)) -> list[PaymentView]:
    query = select(Payment).where(Payment.state == "open").order_by(Payment.date, Payment.id)
    keys = ("id", "source", "date", "currency", "variable_symbol", "account_name", "message")
    return [
        PaymentView(**{key: getattr(p, key) for key in keys}, amount=p.hellers / 100)
        for p in db.scalars(query)
    ]


@office.post("/payments/{payment_id}/assign", status_code=204)
def assign(payment_id: int, body: Assignment, db: Session = Depends(get_db)) -> None:
    with rules():
        payments.assign(db, payment_id, body.invoice_ids)
    db.commit()


@office.post("/payments/{payment_id}/set-aside", status_code=204)
def set_aside(payment_id: int, db: Session = Depends(get_db)) -> None:
    with rules():
        payments.set_aside(db, payment_id)
    db.commit()


@office.get("/unpaid")
def unpaid(db: Session = Depends(get_db)) -> list[invoices.InvoiceView]:
    return [invoices.view(db, invoice) for invoice in payments.unpaid(db)]


@office.get("/owed")
def owed(db: Session = Depends(get_db)) -> Owed:
    """Every invoice that still asks for money, late or not."""
    query = select(Invoice).where(Invoice.state == "sent").order_by(Invoice.due_on, Invoice.id)
    asking = [(i, invoicing.owed(db, i)) for i in db.scalars(query)]
    return Owed(
        total=sum(hellers for _, hellers in asking) / 100,
        invoices=[invoices.view(db, i) for i, hellers in asking if hellers > 0],
    )


@office.get("/money-back")
def money_back(db: Session = Depends(get_db)) -> list[MoneyBackItem]:
    found = []
    for payer in db.scalars(select(Payer).order_by(Payer.name, Payer.family_id)):
        due = payments.money_back_due(db, payer)
        if due:
            found.append(
                MoneyBackItem(
                    family_id=payer.family_id,
                    family=payer.name,
                    amount=sum(value for _, value in due),
                    students=sorted({lesson["student"] for lesson, _ in due}),
                )
            )
    return found


@office.post("/money-back/{family_id}/paid", status_code=204)
def money_back_paid(family_id: int, body: Amount, db: Session = Depends(get_db)) -> None:
    with rules():
        payments.pay_money_back(db, family_id, body.amount)
    db.commit()


@router.post("/my/invoices/{invoice_id}/card")
def pay_by_card(
    invoice_id: int,
    body: CardStart,
    request: Request,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> CardPage:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or invoice.account_id != principal.id:
        raise HTTPException(404, "not_found")
    owed = invoicing.owed(db, invoice)
    if invoice.state != "sent" or owed <= 0:
        raise HTTPException(409, "nothing_to_pay")
    checkout = CardCheckout(
        reference=str(uuid.uuid4()),
        invoice_id=invoice.id,
        account_id=principal.id,
        hellers=owed,
    )
    db.add(checkout)
    url = request.app.state.cards.checkout(checkout.reference, owed, body.language)
    db.commit()
    return CardPage(url=url)


router.include_router(office)
