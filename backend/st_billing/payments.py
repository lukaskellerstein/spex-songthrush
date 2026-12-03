"""Bank statement import and the list the office sorts out by hand."""
import csv
import hashlib
import io
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import select

from st_common.errors import ApiError, not_found

from . import invoicing
from .models import Invoice, Payment

HEADER = ["date", "amount", "currency", "variable_symbol", "account_name", "message"]


def parse(text: str) -> list[dict]:
    rows = list(csv.reader(io.StringIO(text.lstrip("﻿")), delimiter=";"))
    if not rows or [c.strip().lower() for c in rows[0]] != HEADER:
        raise ApiError("bad_file", line=1)
    out = []
    for number, cells in enumerate(rows[1:], 2):
        if not any(c.strip() for c in cells):
            continue
        if len(cells) < 6:
            raise ApiError("bad_file", line=number)
        # A semicolon inside the message must not break the row.
        cells = cells[:5] + [";".join(cells[5:])]
        row = dict(zip(HEADER, (c.strip() for c in cells)))
        try:
            row["date"] = date.fromisoformat(row["date"])
            amount = Decimal(row["amount"].replace(" ", "").replace(",", "."))
            if not amount.is_finite() or abs(amount) >= 10**12:
                raise ValueError
        except (ValueError, InvalidOperation):
            raise ApiError("bad_file", line=number)
        row["amount"] = f"{amount:.2f}"
        row["currency"] = row["currency"].upper()[:3]
        row["variable_symbol"] = row["variable_symbol"].lstrip("0")[:20]
        out.append(row)
    return out


def _by_vs(s, vs: str) -> Invoice | None:
    if not (vs.isdigit() and len(vs) >= 8):
        return None
    return s.scalar(select(Invoice).where(Invoice.number == f"{vs[:4]}-{vs[4:]}"))


def _settle(s, invoice: Invoice, on: date) -> None:
    if invoicing.outstanding(s, invoice) == 0 and invoice.paid_on is None:
        invoice.paid_on = on
    paid = s.scalars(select(Payment.date).where(Payment.invoice_id == invoice.id))
    if invoice.paid_on:
        invoice.paid_on = max([on, *paid])
    invoicing.update_blocks(s)


def load(s, text: str) -> dict:
    invoicing.lock(s)
    rows = parse(text)
    seen: dict[tuple, int] = {}
    result = {"matched": 0, "unmatched": 0, "duplicates": 0}
    for row in rows:
        if Decimal(row["amount"]) <= 0:
            continue  # money going out of our account is not a payment of an invoice
        content = tuple(str(row[k]) for k in HEADER)
        seen[content] = seen.get(content, 0) + 1
        # Two equal rows in one file are two payments; the same row in a later file is not.
        key = hashlib.sha256("\x1f".join((*content, str(seen[content]))).encode()).hexdigest()
        if s.scalar(select(Payment.id).where(Payment.key == key)):
            result["duplicates"] += 1
            continue
        payment = Payment(source="bank", key=key, date=row["date"], amount=row["amount"], currency=row["currency"],
                          vs=row["variable_symbol"], account_name=row["account_name"], message=row["message"],
                          status="unmatched")
        s.add(payment)
        invoice = _by_vs(s, payment.vs)
        if (invoice and invoice.paid_on is None and payment.currency == "CZK"
                and Decimal(payment.amount) == invoice.total):
            payment.status, payment.invoice_id = "matched", invoice.id
            s.flush()
            invoice.paid_on = payment.date
            invoicing.update_blocks(s)
        result[payment.status] += 1
        s.flush()
    return result


def unmatched(s) -> list[Payment]:
    s.flush()
    return list(s.scalars(select(Payment).where(Payment.status == "unmatched").order_by(Payment.date, Payment.vs,
                                                                                       Payment.amount.desc())))


def _open_payment(s, payment_id: str) -> Payment:
    payment = s.get(Payment, payment_id, with_for_update=True)
    if payment is None:
        raise not_found()
    if payment.status != "unmatched":
        raise ApiError("wrong_status")
    return payment


def assign(s, payment_id: str, invoice_number: str) -> None:
    invoicing.lock(s)
    payment = _open_payment(s, payment_id)
    invoice = s.scalar(select(Invoice).where(Invoice.number == invoice_number.strip()))
    if invoice is None:
        raise ApiError("no_such_invoice")
    if invoice.paid_on:
        raise ApiError("already_paid")
    if payment.currency != "CZK":
        raise ApiError("not_czk")
    payment.status, payment.invoice_id = "matched", invoice.id
    s.flush()
    _settle(s, invoice, payment.date)


def dismiss(s, payment_id: str, note: str) -> None:
    payment = _open_payment(s, payment_id)
    if not note.strip():
        raise ApiError("invalid", fields="note")
    payment.status, payment.note = "dismissed", note.strip()
