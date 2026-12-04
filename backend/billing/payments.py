"""Money coming in and going out: card, bank statement, reminders, unpaid, pay-backs."""

import hashlib
from collections import Counter as Tally
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from billing import cards, invoicing
from billing.invoice_api import family_of, invoice_out
from billing.models import BankRow, CardPayment, Family, Invoice, PayBack
from common import clock
from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")

REMIND_AFTER = timedelta(days=7)
UNPAID_AFTER = timedelta(days=30)
HEADER = "date;amount;currency;variable_symbol;account_name;message"


# --- paid, unpaid, blocked -----------------------------------------------------------------


def overdue(session: Session) -> list[Invoice]:
    """Thirty days after the due date: the office's list, and no make-up bookings."""
    query = select(Invoice).where(
        Invoice.status == "issued", Invoice.due_on <= clock.today() - UNPAID_AFTER
    )
    return list(session.scalars(query.order_by(Invoice.due_on, Invoice.number)))


def update_blocks(session: Session) -> None:
    session.flush()
    blocked = {i.family_id for i in overdue(session)}
    for family in session.scalars(select(Family)):
        if family.blocked != (family.id in blocked):
            family.blocked = family.id in blocked
            publish(session, "family.blocked", {"id": family.id, "blocked": family.blocked})


def mark_paid(session: Session, invoice: Invoice, day: date) -> None:
    invoice.status, invoice.paid_on = "paid", day
    update_blocks(session)


def pay_back(session: Session, invoice: Invoice, amount: int, reason: str) -> None:
    session.add(PayBack(
        family_id=invoice.family_id, family_name=invoice.customer["name"], amount=amount,
        reason=reason, invoice_id=None, created_on=clock.today(),
    ))


def received(session: Session, invoice_id: str) -> int:
    """Whole CZK the office has put on this invoice from bank rows."""
    total = session.scalar(
        select(func.sum(BankRow.amount)).where(
            BankRow.invoice_id == invoice_id, BankRow.status.in_(["matched", "assigned"]),
            BankRow.currency == "CZK",
        )
    )
    return (total or 0) // 100


def after_cancel(session: Session, invoice: Invoice, was_paid: bool) -> None:
    """Money already received on a cancelled invoice goes back to the family."""
    paid = invoice.total if was_paid else received(session, invoice.id)
    if paid > 0:
        pay_back(session, invoice, paid, f"Zaplacená a stornovaná faktura {invoice.number}")
    update_blocks(session)


invoicing.ON_CANCEL.append(after_cancel)


# --- card ----------------------------------------------------------------------------------


def own_invoice(session: Session, principal: Principal, invoice_id: str) -> Invoice:
    invoice = found(session, Invoice, invoice_id)
    if invoice.family_id != family_of(session, principal).id or invoice.status == "draft":
        raise fail("not_found", 404)
    if invoice.status != "issued":
        raise fail("nothing_to_pay")
    return invoice


@router.post("/my/invoices/{invoice_id}/card", status_code=201)
def start_card(
    invoice_id: str, principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, str]:
    invoice = own_invoice(session, principal, invoice_id)
    payment = CardPayment(invoice_id=invoice.id, amount=invoice.total, status="started")
    session.add(payment)
    session.flush()
    url = cards.provider.start(payment.id, payment.amount)
    session.commit()
    return {"payment_id": payment.id, "url": url}


class CardAnswer(BaseModel):
    answer: str = Field(max_length=2000)


@router.post("/my/card/{payment_id}")
def finish_card(
    payment_id: str, body: CardAnswer, principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    payment = found(session, CardPayment, payment_id)
    invoice = own_invoice(session, principal, payment.invoice_id)
    if payment.status != "started":
        raise fail("wrong_state")
    if cards.provider.succeeded(payment.id, body.answer):
        payment.status = "paid"
        mark_paid(session, invoice, clock.today())
    else:
        payment.status = "failed"
    session.commit()
    return {"status": payment.status, "invoice": invoice_out(session, invoice)}


# --- bank statement ------------------------------------------------------------------------


class Statement(BaseModel):
    content: str = Field(max_length=2_000_000)


def parse(content: str) -> list[dict[str, Any]]:
    """The whole file is read before anything is kept: one bad line refuses it all."""
    lines = [x.strip() for x in content.lstrip("﻿").splitlines() if x.strip()]
    if not lines or lines[0] != HEADER:
        raise fail("bad_bank_file")
    rows = []
    for line in lines[1:]:
        parts = line.split(";", 5)
        if len(parts) != 6:
            raise fail("bad_bank_file")
        try:
            day = date.fromisoformat(parts[0])
            amount = Decimal(parts[1])
            if not amount.is_finite() or amount != round(amount, 2) or abs(amount) > 10**9:
                raise fail("bad_bank_file")
        except (ValueError, InvalidOperation) as error:
            raise fail("bad_bank_file") from error
        rows.append({
            "date": day, "amount": int(amount * 100), "currency": parts[2].upper()[:3],
            "variable_symbol": parts[3].strip()[:20], "account_name": parts[4][:200],
            "message": parts[5][:300],
        })
    return rows


def match(session: Session, item: BankRow) -> None:
    """The right symbol and the full amount pay an invoice. Anything else waits."""
    invoice = None
    symbol = item.variable_symbol.lstrip("0")
    if len(symbol) > 4 and symbol.isdigit():
        number = f"{symbol[:4]}-{symbol[4:]}"
        invoice = session.scalar(select(Invoice).where(Invoice.number == number))
    item.status = "open"
    item.invoice_id = None
    if item.currency != "CZK":
        item.reason = "not_czk"
    elif item.amount <= 0:
        item.reason = "outgoing"
    elif not item.variable_symbol:
        item.reason = "no_symbol"
    elif invoice is None:
        item.reason = "unknown_symbol"
    elif invoice.status != "issued":
        item.reason = "already_paid" if invoice.status == "paid" else "cancelled"
    elif item.amount != invoice.total * 100:
        item.reason = "wrong_amount"
    else:
        item.status, item.invoice_id = "matched", invoice.id
        mark_paid(session, invoice, item.date)


@router.post("/bank/import", dependencies=[Depends(office)])
def load(body: Statement, session: Session = Depends(get_session)) -> dict[str, int]:
    result = {"paid": 0, "to_sort": 0, "seen_before": 0}
    same: Tally[str] = Tally()
    for values in parse(body.content):
        text = "|".join(str(v) for v in values.values())
        same[text] += 1  # two equal lines in one file are two payments
        fingerprint = hashlib.sha256(f"{text}|{same[text]}".encode()).hexdigest()
        if session.scalar(select(BankRow.id).where(BankRow.fingerprint == fingerprint)):
            result["seen_before"] += 1
            continue
        item = BankRow(fingerprint=fingerprint, **values)
        match(session, item)
        session.add(item)
        session.flush()
        result["paid" if item.status == "matched" else "to_sort"] += 1
    session.commit()
    return result


def bank_out(item: BankRow) -> dict[str, Any]:
    out = row(item)
    del out["fingerprint"]
    out["amount"] = item.amount / 100
    return out


@router.get("/bank/open", dependencies=[Depends(office)])
def to_sort(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(BankRow).where(BankRow.status == "open").order_by(BankRow.date, BankRow.id)
    return [bank_out(x) for x in session.scalars(query)]


class Assign(BaseModel):
    invoice_id: str
    settle: bool = False  # count the invoice as paid even though less money came


def open_row(session: Session, row_id: str) -> BankRow:
    item = found(session, BankRow, row_id)
    if item.status != "open":
        raise fail("wrong_state")
    return item


@router.post("/bank/{row_id}/assign")
def assign(
    row_id: str, body: Assign, principal: Principal = Depends(office),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = open_row(session, row_id)
    invoice = found(session, Invoice, body.invoice_id)
    if invoice.status != "issued":
        raise fail("nothing_to_pay")
    item.status, item.invoice_id = "assigned", invoice.id
    item.resolved_by = principal.email
    session.flush()
    total = received(session, invoice.id)
    if body.settle or total >= invoice.total:
        if total > invoice.total:
            pay_back(session, invoice, total - invoice.total,
                     f"Přeplatek faktury {invoice.number}")
        mark_paid(session, invoice, item.date)
    session.commit()
    return {**bank_out(item), "invoice_status": invoice.status, "received": total}


class Close(BaseModel):
    note: str = Field(min_length=1, max_length=300)


@router.post("/bank/{row_id}/close")
def close(
    row_id: str, body: Close, principal: Principal = Depends(office),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = open_row(session, row_id)
    item.status, item.note, item.resolved_by = "closed", body.note, principal.email
    session.commit()
    return bank_out(item)


# --- what is owed to whom ------------------------------------------------------------------


@router.get("/unpaid", dependencies=[Depends(office)])
def unpaid(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [
        {**invoice_out(session, i), "received": received(session, i.id)}
        for i in overdue(session)
    ]


@router.get("/pay-backs", dependencies=[Depends(office)])
def pay_backs(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(PayBack).order_by(PayBack.paid_on.nulls_first(), PayBack.created_on)
    return [row(x) for x in session.scalars(query)]


@router.post("/pay-backs/{pay_back_id}/paid")
def paid_back(
    pay_back_id: str, principal: Principal = Depends(office),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    item = found(session, PayBack, pay_back_id)
    if item.paid_on:
        raise fail("wrong_state")
    item.paid_on, item.paid_by = clock.today(), principal.email
    session.commit()
    return row(item)


@router.get("/numbers/unpaid", dependencies=[Depends(office)])
def owed(session: Session = Depends(get_session)) -> dict[str, Any]:
    """Every issued invoice that is not paid, and how much is still to come."""
    query = select(Invoice).where(Invoice.status == "issued").order_by(Invoice.due_on)
    items = [
        {"number": i.number, "family": i.customer["name"], "due_on": i.due_on,
         "owed": max(i.total - received(session, i.id), 0)}
        for i in session.scalars(query)
    ]
    return {"invoices": items, "total": sum(x["owed"] for x in items)}


# --- daily ---------------------------------------------------------------------------------


def remind(session: Session) -> None:
    """One reminder, seven days after the due date."""
    query = select(Invoice).where(
        Invoice.status == "issued", Invoice.reminded_on.is_(None),
        Invoice.due_on <= clock.today() - REMIND_AFTER,
    )
    for invoice in session.scalars(query).all():
        invoice.reminded_on = clock.today()
        invoicing.email_family(
            session, invoice, "reminder", invoicing.invoice_params(session, invoice)
        )


JOBS: list = [remind, update_blocks]
