from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common.errors import AppError, not_found

from . import bank, invoicing
from .models import Invoice, Payment


def invoice_by_symbol(db: Session, symbol: str) -> Invoice | None:
    if len(symbol) < 8 or not symbol.isdigit():
        return None
    return db.scalar(select(Invoice).where(Invoice.number == f"{symbol[:4]}-{symbol[4:]}"))


def match(db: Session, payment: Payment) -> bool:
    """The right variable symbol and the full amount mark the invoice as paid."""
    invoice = invoice_by_symbol(db, payment.variable_symbol)
    reason = bank.refusal(payment.currency, payment.variable_symbol, payment.amount,
                          invoice and invoice.total, invoice and invoice.status)
    if reason:
        payment.status, payment.reason = "unmatched", reason
        db.add(payment)
        db.flush()
        return False
    payment.status, payment.invoice_id = "matched", invoice.id
    db.add(payment)
    invoicing.settle(db, invoice)
    return True


def import_statement(db: Session, content: bytes) -> dict:
    rows = bank.parse(content)
    invoicing.lock(db)
    result = {"paid": 0, "to_sort": 0, "already_loaded": 0, "outgoing": 0}
    for row in rows:
        if row.amount <= 0:
            result["outgoing"] += 1  # money that left the school's account pays nothing
        elif db.scalar(select(Payment.id).where(Payment.key == row.key)):
            result["already_loaded"] += 1
        else:
            paid = match(db, Payment(
                source="bank", date=row.date, amount=row.amount, currency=row.currency,
                variable_symbol=row.variable_symbol, account_name=row.account_name, message=row.message,
                key=row.key))
            result["paid" if paid else "to_sort"] += 1
    return result


def assign(db: Session, payment_id: str, invoice_number: str) -> None:
    """The office sorts a payment out by hand."""
    invoicing.lock(db)
    payment = db.get(Payment, payment_id)
    if not payment:
        raise not_found("payment")
    if payment.status != "unmatched":
        raise AppError("payment_not_open")
    if payment.currency != "CZK":
        raise AppError("payment_not_czk")
    invoice = db.scalar(select(Invoice).where(Invoice.number == invoice_number.strip()))
    if not invoice or invoice.status == "cancelled":
        raise not_found("invoice")
    payment.status, payment.invoice_id = "matched", invoice.id
    invoicing.settle(db, invoice)


def reopen(db: Session, payment_id: str) -> None:
    """Undo a sorting made by mistake."""
    invoicing.lock(db)
    payment = db.get(Payment, payment_id)
    if not payment or payment.source == "card" and payment.status == "matched":
        raise not_found("payment")
    invoice = db.get(Invoice, payment.invoice_id) if payment.invoice_id else None
    payment.status, payment.invoice_id, payment.reason = "unmatched", None, "reopened"
    if invoice:
        invoicing.settle(db, invoice)


def unpaid_remainder(db: Session, invoice: Invoice) -> int:
    return int(invoice.total - invoicing.paid_amount(db, invoice.id))
