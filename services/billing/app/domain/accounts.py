"""A family's credit, what an invoice still asks, and who is blocked."""

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    CreditEntry,
    CreditNote,
    FamilyBlockState,
    Invoice,
    Payment,
    shared,
)
from common import clock, events

# Reminder and block, counted from the due date (FR-033).
REMIND_AFTER = timedelta(days=7)
BLOCK_AFTER = timedelta(days=30)


def balance(session: Session, family_id: uuid.UUID) -> int:
    query = select(func.coalesce(func.sum(CreditEntry.amount), 0)).where(
        CreditEntry.family_id == family_id
    )
    return int(session.scalar(query) or 0)


def credit(
    session: Session,
    family_id: uuid.UUID,
    amount: int,
    reason: str,
    reference: str,
    source_key: str,
) -> None:
    if amount and not session.scalar(
        select(CreditEntry.id).where(CreditEntry.source_key == source_key)
    ):
        session.add(
            CreditEntry(
                family_id=family_id,
                amount=amount,
                reason=reason,
                reference=reference,
                source_key=source_key,
                created_at=clock.now(),
            )
        )
        session.flush()


def asked(session: Session, invoice: Invoice) -> int:
    """The total less the credit notes that lowered it."""
    notes = session.scalar(
        select(func.coalesce(func.sum(CreditNote.off_due), 0)).where(
            CreditNote.invoice_id == invoice.id
        )
    )
    return invoice.total - int(notes or 0)


def paid(session: Session, invoice: Invoice) -> Decimal:
    total = session.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.invoice_id == invoice.id)
    )
    return Decimal(total or 0)


def owed(session: Session, invoice: Invoice) -> Decimal:
    if invoice.state == "paid":
        return Decimal(0)
    return max(Decimal(asked(session, invoice)) - paid(session, invoice), Decimal(0))


def settle_state(session: Session, invoice: Invoice) -> None:
    """Marks the invoice paid once nothing is owed; a surplus becomes family credit."""
    session.flush()
    surplus = paid(session, invoice) - asked(session, invoice)
    if invoice.state != "paid" and surplus >= 0:
        invoice.state = "paid"
        session.flush()
        refresh_block(session, invoice.family_id)


def pay(
    session: Session, invoice: Invoice, amount: Decimal, source: str, reference: str, who: str
) -> None:
    before = owed(session, invoice)
    session.add(
        Payment(
            invoice_id=invoice.id,
            amount=amount,
            source=source,
            reference=reference,
            at=clock.now(),
        )
    )
    # Money beyond what was owed is the family's.
    surplus = int(max(amount - before, Decimal(0)))
    credit(session, invoice.family_id, surplus, "correction", invoice.number, f"over:{reference}")
    shared.record(
        session, who, "payment", invoice.id, None, {"amount": str(amount), "source": source}
    )
    settle_state(session, invoice)


def overdue(session: Session, family_id: uuid.UUID) -> bool:
    limit = clock.today() - BLOCK_AFTER
    query = select(Invoice.id).where(
        Invoice.family_id == family_id, Invoice.state == "issued", Invoice.due_on <= limit
    )
    return session.scalar(query.limit(1)) is not None


def refresh_block(session: Session, family_id: uuid.UUID) -> None:
    """Tells the school when a family becomes blocked or free again."""
    blocked = overdue(session, family_id)
    known = session.get(FamilyBlockState, family_id)
    if blocked == bool(known and known.blocked):
        return
    session.merge(FamilyBlockState(family_id=family_id, blocked=blocked))
    events.publish(
        session,
        shared,
        "family_block_changed",
        {"family_id": family_id, "blocked": blocked},
        object_key=f"block:{family_id}",
    )
