"""Corrections are new records: credit notes and repayments (FR-026)."""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import CreditNote, EnrolmentCopy, Invoice, InvoiceLine, shared
from app.domain import accounts, invoicing, journal
from common import clock
from common.web import conflict


def credit_note(
    session: Session,
    invoice: Invoice,
    *,
    amount: int | None,
    reason: str,
    enrolment_id: uuid.UUID | None,
    who: str,
) -> CreditNote:
    """Lowers what an unpaid invoice asks; for a paid one the money becomes family credit.

    With an enrolment and no amount: everything invoiced for that enrolment on this invoice,
    which is the correction for leaving before the first lesson."""
    invoicing.lock_counter(session, "credit_note")
    session.refresh(invoice)
    if enrolment_id:
        copy = session.get(EnrolmentCopy, enrolment_id)
        on_invoice = session.scalar(
            select(func.sum(InvoiceLine.amount)).where(
                InvoiceLine.invoice_id == invoice.id, InvoiceLine.enrolment_id == enrolment_id
            )
        )
        if copy is None or on_invoice is None:
            raise conflict("not_on_this_invoice")
        most = min(int(on_invoice), invoicing.invoiced_amount(session, enrolment_id))
        if amount is None:
            if not invoicing.due_nothing(copy):
                raise conflict("lessons_already_taken")
            amount = most
    else:
        before = session.scalar(
            select(func.coalesce(func.sum(CreditNote.amount), 0)).where(
                CreditNote.invoice_id == invoice.id
            )
        )
        most = invoice.total - int(before or 0)
    if amount is None or not 0 < amount <= most:
        raise conflict("amount_too_high", most=str(max(most, 0)))
    off_due = 0
    if invoice.state != "paid":
        off_due = min(amount, accounts.asked(session, invoice))
    number = invoicing.next_number(session, "credit_note", "D")
    note = CreditNote(
        number=number,
        invoice_id=invoice.id,
        enrolment_id=enrolment_id,
        amount=amount,
        off_due=off_due,
        reason=reason,
        snapshot=invoice.snapshot | {"lines": [], "invoice": invoice.number},
        created_at=clock.now(),
    )
    session.add(note)
    session.flush()
    # What does not lower the amount asked, and money already received above the new
    # amount, belongs to the family.
    extra = amount - off_due
    if invoice.state != "paid":
        over = accounts.paid(session, invoice) - accounts.asked(session, invoice)
        extra += int(max(over, Decimal(0)))
    accounts.credit(session, invoice.family_id, extra, "correction", number, f"note:{note.id}")
    accounts.settle_state(session, invoice)
    accounts.refresh_block(session, invoice.family_id)
    journal.credit_note(session, note, invoice.family_id)
    shared.record(session, who, "credit_note", note.id, None, {"number": number, "amount": amount})
    return note


def repay(session: Session, family_id: uuid.UUID, amount: int, note: str, who: str) -> None:
    invoicing.lock_counter(session, "credit_note")
    if not 0 < amount <= accounts.balance(session, family_id):
        raise conflict("amount_too_high", most=str(accounts.balance(session, family_id)))
    ident = uuid.uuid4()
    accounts.credit(session, family_id, -amount, "repaid", note, f"repaid:{ident}")
    shared.record(session, who, "repayment", family_id, None, {"amount": amount})
