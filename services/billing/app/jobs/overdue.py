"""One reminder a week after the due date; a block thirty days after it (FR-033)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import FamilyBlockState, Invoice, shared
from app.domain import accounts
from app.domain.invoicing import symbol
from common import clock, events


def run(session: Session) -> int:
    """Returns how many reminders were made."""
    due = session.scalars(
        select(Invoice)
        .where(
            Invoice.state == "issued",
            Invoice.reminded_at.is_(None),
            Invoice.due_on <= clock.today() - accounts.REMIND_AFTER,
        )
        .with_for_update(skip_locked=True)
    ).all()
    for invoice in due:
        invoice.reminded_at = clock.now()
        events.publish(
            session,
            shared,
            "payment_reminder_due",
            {
                "number": invoice.number,
                "family_id": invoice.family_id,
                "amount": str(accounts.owed(session, invoice)),
                "due_on": invoice.due_on,
                "variable_symbol": symbol(invoice.number),
            },
        )
    families = set(
        session.scalars(select(Invoice.family_id).where(Invoice.state == "issued").distinct())
    )
    families |= set(session.scalars(select(FamilyBlockState.family_id)))
    for family_id in families:
        accounts.refresh_block(session, family_id)
    return len(due)
