"""Money that came in or goes out: the bank file, matching and sorting by hand, the card
result, reminders, and money back that is paid by bank.

A payment pays invoices through allocations. An invoice is paid once its allocations reach
its total. Callers commit.
"""

import csv
import hashlib
import io
import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.billing import invoicing
from songthrush.billing.models import (
    CardCheckout,
    Invoice,
    MoneyBackPaid,
    Payer,
    Payment,
    PaymentAllocation,
)
from songthrush.common import events
from songthrush.common.fields import MESSAGE_REQUESTED

COLUMNS = ["date", "amount", "currency", "variable_symbol", "account_name", "message"]
REMIND_AFTER = timedelta(days=7)
UNPAID_AFTER = timedelta(days=30)
_AMOUNT = re.compile(r"-?\d{1,10}(\.\d{1,2})?")


class Refused(Exception):
    """A rule says no; the text names the rule."""


@dataclass(frozen=True)
class Row:
    date: date
    hellers: int
    currency: str
    variable_symbol: str
    account_name: str
    message: str


def parse(content: str) -> list[Row]:
    """The rows of a bank file. One wrong row refuses the whole file."""
    table = csv.reader(io.StringIO(content.removeprefix("﻿")), delimiter=";")
    try:
        if [name.strip() for name in next(table)] != COLUMNS:
            raise Refused("bad_file")
        rows = []
        for cells in table:
            if not cells:
                continue
            day, amount, currency, symbol, name, message = (cell.strip() for cell in cells)
            if not _AMOUNT.fullmatch(amount) or len(currency) != 3:
                raise Refused("bad_file")
            rows.append(
                Row(
                    date.fromisoformat(day),
                    int(Decimal(amount) * 100),
                    currency.upper(),
                    symbol[:20],
                    name[:200],
                    message[:500],
                )
            )
    except (StopIteration, ValueError, csv.Error) as error:
        raise Refused("bad_file") from error
    return rows


def lock_family(db: Session, family_id: int) -> None:
    db.scalar(select(Payer).where(Payer.family_id == family_id).with_for_update())


def allocate(db: Session, payment: Payment, invoice: Invoice, hellers: int) -> None:
    db.add(PaymentAllocation(payment_id=payment.id, invoice_id=invoice.id, hellers=hellers))
    db.flush()
    if invoicing.owed(db, invoice) <= 0:
        invoice.state = "paid"
        invoice.paid_on = payment.date
        db.flush()


def _pay_in_full(db: Session, payment: Payment, invoice: Invoice) -> bool:
    """Pay the invoice with this payment if it is exactly what the whole invoice asks."""
    lock_family(db, invoice.family_id)
    db.refresh(invoice)
    full = invoice.total * 100
    if (
        invoice.state != "sent"
        or payment.currency != "CZK"
        or payment.hellers <= 0
        or payment.hellers != full
        or invoicing.owed(db, invoice) != full
    ):
        return False
    payment.state = "matched"
    allocate(db, payment, invoice, full)
    invoicing.tell_debt(db, invoice.family_id)
    return True


def _by_symbol(db: Session, symbol: str) -> Invoice | None:
    """The invoice whose number without the dash is the symbol, if it is not cancelled."""
    number = f"{symbol[:4]}-{symbol[4:]}"
    return db.scalar(select(Invoice).where(Invoice.number == number, Invoice.state == "sent"))


def import_rows(db: Session, rows: list[Row]) -> dict[str, int]:
    """Save the payments not seen before and match them. Equal rows in one file are told
    apart by their order, so loading a file again changes nothing."""
    seen: Counter[Row] = Counter()
    result = {"added": 0, "paid": 0, "to_sort": 0, "known": 0}
    for row in rows:
        seen[row] += 1
        parts = [str(value) for value in (*vars(row).values(), seen[row])]
        fingerprint = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()
        if db.scalar(select(Payment.id).where(Payment.fingerprint == fingerprint)):
            result["known"] += 1
            continue
        payment = Payment(source="bank", fingerprint=fingerprint, state="open", **vars(row))
        db.add(payment)
        db.flush()
        result["added"] += 1
        invoice = _by_symbol(db, row.variable_symbol)
        paid = invoice is not None and _pay_in_full(db, payment, invoice)
        result["paid" if paid else "to_sort"] += 1
    return result


def _open_payment(db: Session, payment_id: int) -> Payment:
    payment = db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise Refused("not_found")
    if payment.state != "open":
        raise Refused("already_sorted")
    return payment


def assign(db: Session, payment_id: int, invoice_ids: list[int]) -> None:
    """The office says which invoices a payment pays, in this order. Each takes what it
    still asks, as far as the money goes."""
    payment = _open_payment(db, payment_id)
    if payment.currency != "CZK":
        raise Refused("wrong_currency")
    if payment.hellers <= 0:
        raise Refused("not_incoming")
    left = payment.hellers
    payment.state = "assigned"
    for invoice_id in dict.fromkeys(invoice_ids):
        invoice = db.get(Invoice, invoice_id)
        if invoice is None:
            raise Refused("not_found")
        lock_family(db, invoice.family_id)
        db.refresh(invoice)
        owed = invoicing.owed(db, invoice)
        if invoice.state != "sent" or owed <= 0:
            raise Refused("nothing_to_pay")
        if left <= 0:
            raise Refused("too_little")
        part = min(left, owed)
        left -= part
        allocate(db, payment, invoice, part)
        invoicing.tell_debt(db, invoice.family_id)


def set_aside(db: Session, payment_id: int) -> None:
    _open_payment(db, payment_id).state = "set_aside"


def card_result(db: Session, checkout: CardCheckout, paid: bool) -> None:
    """The card provider's answer. Money for an invoice that no longer asks exactly this
    much goes to the list that the office sorts."""
    if checkout.result is not None:
        raise Refused("already_answered")
    checkout.result = "paid" if paid else "failed"
    if not paid:
        return
    invoice = db.get(Invoice, checkout.invoice_id)
    assert invoice is not None
    payment = Payment(
        source="card",
        fingerprint=f"card:{checkout.reference}",
        date=invoicing.today(),
        hellers=checkout.hellers,
        currency="CZK",
        variable_symbol=invoice.number.replace("-", ""),
        account_name=invoice.family,
        message="",
        state="open",
    )
    db.add(payment)
    db.flush()
    lock_family(db, invoice.family_id)
    db.refresh(invoice)
    if invoice.state == "sent" and invoicing.owed(db, invoice) == checkout.hellers:
        payment.state = "matched"
        allocate(db, payment, invoice, checkout.hellers)
        invoicing.tell_debt(db, invoice.family_id)


def unpaid(db: Session) -> list[Invoice]:
    """Invoices 30 days or more after their due date that still ask for money."""
    query = (
        select(Invoice)
        .where(Invoice.state == "sent", Invoice.due_on <= invoicing.today() - UNPAID_AFTER)
        .order_by(Invoice.due_on, Invoice.id)
    )
    return [invoice for invoice in db.scalars(query) if invoicing.owed(db, invoice) > 0]


def remind(db: Session) -> None:
    """The job: one reminder for an invoice, 7 days after its due date."""
    query = (
        select(Invoice)
        .where(
            Invoice.state == "sent",
            Invoice.reminded_on.is_(None),
            Invoice.due_on <= invoicing.today() - REMIND_AFTER,
            # A deleted family has no payer, and nobody left to remind.
            Invoice.family_id.in_(select(Payer.family_id)),
        )
        .order_by(Invoice.id)
        .with_for_update()
    )
    for invoice in db.scalars(query):
        owed = invoicing.owed(db, invoice)
        if owed <= 0:
            continue
        invoice.reminded_on = invoicing.today()
        data = {
            "number": invoice.number,
            "amount": invoicing.crowns(owed),
            "due_date": invoice.due_on.isoformat(),
        }
        message = {"kind": "reminder", "account_id": invoice.account_id, "data": data}
        events.publish(db, MESSAGE_REQUESTED, message)


def tell_debts(db: Session) -> None:
    """The job: tell school what it has not heard, such as invoices made before."""
    for family_id in db.scalars(select(Payer.family_id).order_by(Payer.family_id)).all():
        invoicing.tell_debt(db, family_id)


def money_back_due(db: Session, payer: Payer) -> list[tuple[dict[str, Any], int]]:
    """Money back for which no next invoice will come: the family has left, or a later
    term is invoiced and the family has no course in the latest one. With its value."""
    latest = max(payer.facts.get("sent", []), default=None)
    goes_on = any([c["year"], c["term"]] == latest for c in payer.facts["courses"])
    lines = invoicing.valid_lines(db, payer.family_id)
    return [
        (lesson, value)
        for lesson, value in invoicing.open_money_back(db, payer, lines)
        if payer.facts.get("gone")
        or (latest is not None and latest > [lesson["year"], lesson["term"]] and not goes_on)
    ]


def pay_money_back(db: Session, family_id: int, amount: int) -> None:
    """The office has sent this much by bank."""
    payer = db.scalar(select(Payer).where(Payer.family_id == family_id).with_for_update())
    due = money_back_due(db, payer) if payer else []
    if not due:
        raise Refused("not_found")
    if sum(value for _, value in due) != amount:
        raise Refused("amount_changed")
    for lesson, value in due:
        db.add(
            MoneyBackPaid(
                family_id=family_id,
                lesson_id=lesson["lesson_id"],
                student_id=lesson["student_id"],
                amount=value,
                paid_on=invoicing.today(),
            )
        )
