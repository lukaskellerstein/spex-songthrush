"""What billing keeps about a family, what it forgets, and when (FR-044, R18)."""

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, text, update
from sqlalchemy.orm import Session

from app.db.models import (
    CardPayment,
    CreditEntry,
    CreditNote,
    EnrolmentCopy,
    FakeCard,
    FamilyBlockState,
    FamilyCopy,
    Invoice,
    InvoiceLine,
    Payment,
    Rental,
    StatementRow,
    StudentCopy,
    SummerPayment,
    SummerRefund,
)
from app.domain import accounts, journal, rentals
from common import clock
from common.db import Database
from common.events import Event

INVOICE_YEARS = 10
BANK_TEXT_KEPT = timedelta(days=365)
# A card payment that never succeeded records no money.
UNPAID_KEPT = timedelta(days=30)
# Kept in a summer payment after its family is erased, like the names on an invoice.
KEPT_IN_SNAPSHOT = (
    "child",
    "contact_name",
    "name_cs",
    "name_en",
    "first_day",
    "language",
    "student_id",
)


def balance_replier(db: Database):
    def family_balance(data: dict[str, Any]) -> dict[str, Any]:
        family_id = uuid.UUID(data["family_id"])
        with db.transaction() as session:
            open_invoices = session.scalars(
                select(Invoice).where(Invoice.family_id == family_id, Invoice.state == "issued")
            )
            owed = sum(accounts.owed(session, i) for i in open_invoices)
            # A deposit still to be given back is money owed to the family.
            deposits = sum(
                rentals.deposit_to_repay(session, r)
                for r in session.scalars(select(Rental).where(Rental.family_id == family_id))
            )
            # So is a summer refund that has not gone through.
            refunds = sum(
                session.scalars(
                    select(SummerPayment.amount)
                    .join(SummerRefund, SummerRefund.payment_id == SummerPayment.id)
                    .where(
                        SummerPayment.family_id == family_id,
                        SummerRefund.state.in_(("due", "failed")),
                    )
                )
            )
            credit = accounts.balance(session, family_id) + deposits + refunds
            return {"owed": str(owed), "credit": credit}

    return family_balance


def export(session: Session, family_id: uuid.UUID) -> dict[str, Any]:
    family = session.get(FamilyCopy, family_id)
    invoices = session.scalars(
        select(Invoice).where(Invoice.family_id == family_id).order_by(Invoice.number)
    ).all()
    ids = [i.id for i in invoices]
    payments = session.scalars(select(Payment).where(Payment.invoice_id.in_(ids))).all()
    summer = session.execute(
        select(SummerPayment, SummerRefund)
        .outerjoin(SummerRefund, SummerRefund.payment_id == SummerPayment.id)
        .where(SummerPayment.family_id == family_id)
        .order_by(SummerPayment.created_at)
    )
    return {
        "summer_payments": [
            {
                "amount": p.amount,
                "state": p.state,
                "paid_at": p.paid_at and p.paid_at.isoformat(),
                "paid_for": p.snapshot,
                "refund": r and {"state": r.state, "reason": r.reason},
            }
            for p, r in summer
        ],
        "contacts": family.contacts if family else [],
        "students": [
            {"name": s.name, "birth_date": s.birth_date.isoformat()}
            for s in session.scalars(select(StudentCopy).where(StudentCopy.family_id == family_id))
        ],
        "invoices": [
            {
                "number": i.number,
                "issued_on": i.issued_on.isoformat(),
                "due_on": i.due_on.isoformat(),
                "total": i.total,
                "state": i.state,
                "lines": i.snapshot["lines"],
            }
            for i in invoices
        ],
        "rentals": [
            {
                "from": r.from_day.isoformat(),
                "returned_on": r.returned_on and r.returned_on.isoformat(),
                "deposit_repaid_on": r.deposit_repaid_on and r.deposit_repaid_on.isoformat(),
            }
            for r in session.scalars(select(Rental).where(Rental.family_id == family_id))
        ],
        "payments": [
            {"amount": str(p.amount), "source": p.source, "at": p.at.isoformat()} for p in payments
        ],
        "credit": [
            {"amount": e.amount, "reason": e.reason, "at": e.created_at.isoformat()}
            for e in session.scalars(select(CreditEntry).where(CreditEntry.family_id == family_id))
        ],
    }


def exporter(db: Database):
    def export_family(data: dict[str, Any]) -> dict[str, Any]:
        with db.transaction() as session:
            return export(session, uuid.UUID(data["family_id"]))

    return export_family


def family_erased(session: Session, event: Event) -> None:
    """Invoices, credit notes and payments stay ten years; the other copies go now."""
    family_id = uuid.UUID(event.data["family_id"])
    for model in (EnrolmentCopy, StudentCopy):
        session.execute(delete(model).where(model.family_id == family_id))
    session.execute(delete(FamilyCopy).where(FamilyCopy.id == family_id))
    session.execute(delete(FamilyBlockState).where(FamilyBlockState.family_id == family_id))
    payments = select(SummerPayment).where(SummerPayment.family_id == family_id)
    for payment in session.scalars(payments):
        payment.snapshot = {k: v for k, v in payment.snapshot.items() if k in KEPT_IN_SNAPSHOT}
        refund = session.scalar(select(SummerRefund).where(SummerRefund.payment_id == payment.id))
        if refund:
            refund.note = ""
        if payment.state == "succeeded":
            journal.summer(session, payment, refund)
    # A repayment note is free text.
    session.execute(
        update(CreditEntry)
        .where(CreditEntry.family_id == family_id, CreditEntry.reason == "repaid")
        .values(reference="")
    )


def forget_old_bank_text(session: Session) -> None:
    """Rows that paid no invoice lose names and messages after a year. The stored hash
    still keeps them from being counted twice."""
    session.execute(
        update(StatementRow)
        .where(
            StatementRow.invoice_id.is_(None),
            StatementRow.day <= clock.today() - BANK_TEXT_KEPT,
            or_(StatementRow.account_name != "", StatementRow.message != ""),
        )
        .values(
            account_name="",
            message="",
            resolution=func.split_part(func.coalesce(StatementRow.resolution, ""), ":", 1),
        )
    )


def remove_old_invoices(session: Session) -> int:
    today = clock.today()
    limit = date(today.year - INVOICE_YEARS, today.month, min(today.day, 28))
    ids = list(session.scalars(select(Invoice.id).where(Invoice.issued_on < limit)))
    if not ids:
        return 0
    # The database refuses to delete an invoice except for this.
    session.execute(text("SET LOCAL songthrush.retention = 'on'"))
    refs = select(CardPayment.provider_ref).where(CardPayment.invoice_id.in_(ids))
    session.execute(delete(FakeCard).where(FakeCard.ref.in_(refs)))
    session.execute(delete(StatementRow).where(StatementRow.invoice_id.in_(ids)))
    for model in (InvoiceLine, CreditNote, Payment, CardPayment):
        session.execute(delete(model).where(model.invoice_id.in_(ids)))
    session.execute(delete(Invoice).where(Invoice.id.in_(ids)))
    return len(ids)


def remove_old_summer_payments(session: Session) -> None:
    now, today = clock.now(), clock.today()
    limit = date(today.year - INVOICE_YEARS, today.month, min(today.day, 28))
    old = select(SummerPayment).where(
        or_(
            (SummerPayment.state != "succeeded") & (SummerPayment.created_at < now - UNPAID_KEPT),
            func.date(SummerPayment.paid_at) < limit,
        )
    )
    for payment in session.scalars(old).all():
        session.execute(delete(SummerRefund).where(SummerRefund.payment_id == payment.id))
        session.execute(delete(FakeCard).where(FakeCard.ref == payment.provider_ref))
        journal.forget_summer(payment.id)
        session.delete(payment)


def purge(session: Session) -> None:
    remove_old_summer_payments(session)
    forget_old_bank_text(session)
    remove_old_invoices(session)
