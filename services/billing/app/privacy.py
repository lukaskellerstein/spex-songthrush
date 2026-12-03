"""A family's data in billing: what the export holds, what erasure removes and what goes
after ten years.

Invoices and their lines stay as they were issued, names included, for ten years. All
writes run under `payments.lock`, taken before the family's erasure lock.
"""

import uuid
from collections.abc import Collection

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure, outbox
from songthrush_common.auth import require_service
from songthrush_common.db import SessionDep

from . import payments, rules
from .models import (
    BankRow,
    CardPayment,
    Credit,
    CreditUse,
    Enrolment,
    Family,
    FamilyBlock,
    Invoice,
    InvoiceLine,
    Payment,
    Reminder,
    Rental,
)

# Every table is one or the other; a test fails when a new one is in neither.
FAMILY_TABLES = frozenset(
    {
        "families",
        "enrolments",
        "invoices",
        "invoice_lines",
        "card_payments",
        "bank_rows",
        "payments",
        "credits",
        "credit_uses",
        "reminders",
        "family_blocks",
        "rentals",
        "outbox",
    }
)
OTHER_TABLES = frozenset(
    {
        "instruments",
        "rental_prices",
        "teachers",
        "teacher_rates",
        "closed_months",
        "pay_rows",
        "terms",
        "money_hold",
        "inbox",
        "erased_families",
        "alembic_version",
    }
)


def _invoices(session: Session, family_id: uuid.UUID) -> list[Invoice]:
    query = select(Invoice).where(Invoice.family_id == family_id)
    return list(session.scalars(query.order_by(Invoice.year, Invoice.seq)))


def _names(session: Session, others_than: uuid.UUID, own: bool) -> set[tuple[str, ...]]:
    """The names, as words, of the family (`own`) or of every other family."""

    def whose(column):
        return column == others_than if own else column != others_than

    names: list[str] = []
    for model in (Family, Invoice):
        for pair in session.execute(
            select(model.name if model is Family else model.family_name, model.parent_name).where(
                whose(model.family_id)
            )
        ):
            names += pair
    for model in (Enrolment, Rental):
        names += session.scalars(select(model.student_name).where(whose(model.family_id)))
    names += session.scalars(
        select(InvoiceLine.student_name)
        .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
        .where(whose(Invoice.family_id))
    )
    return {words for name in names if (words := rules.name_words(name))}


def bank_rows_of(session: Session, family_id: uuid.UUID) -> list[BankRow]:
    """Rows that pay one of the family's invoices, and rows paying nothing that name one
    of its invoices and carry a name of the family that no other family has."""
    invoices = _invoices(session, family_id)
    if not invoices:
        return []
    standing = select(Payment.bank_row_id).where(
        Payment.undone_at.is_(None), Payment.bank_row_id.is_not(None)
    )
    paying = session.scalars(
        select(BankRow).where(
            BankRow.id.in_(standing.where(Payment.invoice_id.in_([i.id for i in invoices])))
        )
    ).all()
    named = session.scalars(
        select(BankRow).where(
            BankRow.variable_symbol.in_([i.variable_symbol for i in invoices]),
            BankRow.id.not_in(standing),
        )
    ).all()
    names = _names(session, family_id, own=True) - _names(session, family_id, own=False)
    theirs = [row for row in named if rules.name_words(row.account_name) in names]
    return sorted([*paying, *theirs], key=lambda row: row.seq)


def export(session: Session, family_id: uuid.UUID) -> dict:
    """No bank row's hash and no card payment's id (it opens the payment page)."""

    def of_family(model):
        return session.scalars(select(model).where(model.family_id == family_id)).all()

    invoices = _invoices(session, family_id)
    ids = [invoice.id for invoice in invoices]

    def of_invoices(model, *order):
        return session.scalars(
            select(model).where(model.invoice_id.in_(ids)).order_by(*order)
        ).all()

    credits = of_family(Credit)
    uses = session.scalars(
        select(CreditUse).where(CreditUse.credit_id.in_([c.id for c in credits]))
    )
    return {
        "families": erasure.records(of_family(Family)),
        "enrolments": erasure.records(of_family(Enrolment)),
        "invoices": erasure.records(invoices),
        "invoice_lines": erasure.records(
            of_invoices(InvoiceLine, InvoiceLine.invoice_id, InvoiceLine.position)
        ),
        "payments": erasure.records(
            of_invoices(Payment, Payment.created_at), without=("card_payment_id",)
        ),
        "card_payments": erasure.records(
            of_invoices(CardPayment, CardPayment.created_at), without=("id",)
        ),
        "reminders": erasure.records(of_invoices(Reminder, Reminder.sent_on)),
        "bank_rows": erasure.records(
            bank_rows_of(session, family_id), without=("identity", "seq")
        ),
        "credits": erasure.records(credits),
        "credit_uses": erasure.records(uses),
        "family_blocks": erasure.records(of_family(FamilyBlock)),
        "rentals": erasure.records(of_family(Rental)),
        "events": outbox.family_events(session, family_id),
    }


def _drop_unbilled_rentals(session: Session, family_ids: Collection[uuid.UUID]) -> None:
    """Returned ones no invoice line refers to. An open one stays: the instrument is out."""
    billed = select(InvoiceLine.rental_id).where(InvoiceLine.rental_id.is_not(None))
    session.execute(
        delete(Rental).where(
            Rental.family_id.in_(family_ids),
            Rental.returned_on.is_not(None),
            Rental.id.not_in(billed),
        )
    )


def erase(session: Session, family_id: uuid.UUID) -> None:
    """Everything personal but the invoices and their lines."""
    payments.lock(session)
    erasure.mark_erased(session, family_id)
    # Before the names go: they are what finds the rows.
    for row in bank_rows_of(session, family_id):
        payments.blank(row)
    for rental in session.scalars(select(Rental).where(Rental.family_id == family_id)):
        rental.student_name = ""
        rental.return_note = rental.deposit_repaid_note = None
    for credit in session.scalars(select(Credit).where(Credit.family_id == family_id)):
        credit.student_name = ""
        for use in session.scalars(select(CreditUse).where(CreditUse.credit_id == credit.id)):
            use.note = None
    for model in (Family, Enrolment, FamilyBlock):
        session.execute(delete(model).where(model.family_id == family_id))
    session.flush()
    _drop_unbilled_rentals(session, [family_id])
    outbox.forget_family(session, family_id)


def purge_invoices(session: Session) -> None:
    """The `purge-invoices` job: invoices of erased families issued over ten years ago,
    with their lines and payments."""
    payments.lock(session)
    before = rules.years_before(clock.today(), rules.INVOICE_YEARS)
    old = session.execute(
        select(Invoice.id, Invoice.family_id).where(
            Invoice.family_id.in_(select(erasure.ErasedFamily.family_id)),
            Invoice.issued_on < before,
        )
    ).all()
    if not old:
        return
    ids = [invoice_id for invoice_id, _ in old]
    # For this transaction only; the trigger refuses anything younger all the same.
    session.execute(
        text("SELECT set_config('songthrush.purge_before', :day, true)"),
        {"day": before.isoformat()},
    )
    for model in (Payment, CardPayment, Reminder, CreditUse, InvoiceLine):
        session.execute(delete(model).where(model.invoice_id.in_(ids)))
    session.execute(delete(Invoice).where(Invoice.id.in_(ids)))
    _drop_unbilled_rentals(session, {family_id for _, family_id in old})


router = APIRouter()


@router.get("/internal/families/{family_id}/export", dependencies=[Depends(require_service)])
def export_family(family_id: uuid.UUID, session: SessionDep):
    return export(session, family_id)
