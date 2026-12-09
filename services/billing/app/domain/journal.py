"""Issued invoices, credit notes and closed months, kept outside the database (R11).

A record is written after its rows are flushed and before the request is answered or
anything is announced. After a restore, what the backup lacks is put back, with the same
numbers, which are then never used again."""

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CreditEntry,
    CreditNote,
    FakeCard,
    Invoice,
    InvoiceLine,
    MonthClose,
    NumberCounter,
    PayLine,
    SummerPayment,
    SummerRefund,
    shared,
)
from app.domain import accounts
from common import events, journal

# Set when the service starts; the folder lives beside the backups.
DIRECTORY: str | None = None


def _write(kind: str, key: object, record: dict[str, Any]) -> None:
    if DIRECTORY:
        journal.write(DIRECTORY, kind, key, record)


def _entries(session: Session, family_id: object) -> list[dict[str, Any]]:
    query = select(CreditEntry).where(CreditEntry.family_id == family_id)
    return [journal.row(x) for x in session.scalars(query)]


def _counters(session: Session) -> list[dict[str, Any]]:
    return [journal.row(x) for x in session.scalars(select(NumberCounter))]


def invoice(session: Session, item: Invoice, event: dict[str, Any]) -> None:
    session.flush()
    lines = session.scalars(select(InvoiceLine).where(InvoiceLine.invoice_id == item.id))
    record = {
        "invoice": journal.row(item),
        "lines": [journal.row(x) for x in lines],
        "credit": _entries(session, item.family_id),
        "counters": _counters(session),
        "event": event,
    }
    _write("invoice", item.id, record)


def credit_note(session: Session, note: CreditNote, family_id: object) -> None:
    session.flush()
    record = {
        "note": journal.row(note),
        "credit": _entries(session, family_id),
        "counters": _counters(session),
    }
    _write("credit_note", note.id, record)


def month(session: Session, month: str) -> None:
    session.flush()
    close = session.get(MonthClose, month)
    assert close
    lines = session.scalars(select(PayLine).where(PayLine.month == month))
    record = {"close": journal.row(close), "lines": [journal.row(x) for x in lines]}
    _write("month", month, record)


def summer(session: Session, payment: SummerPayment, refund: SummerRefund | None) -> None:
    """A summer payment taken, and what has happened to its refund (specs/003, research S7)."""
    session.flush()
    record = {
        "payment": journal.row(payment),
        "refund": journal.row(refund) if refund else None,
    }
    _write("summer", payment.id, record)


def forget_summer(payment_id: object) -> None:
    if DIRECTORY:
        (Path(DIRECTORY) / "summer" / f"{payment_id}.json").unlink(missing_ok=True)


def _apply_summer(session: Session, record: dict[str, Any]) -> bool:
    """Puts one payment back and tells the school again. Returns whether anything changed."""
    stored = journal.values(SummerPayment, record["payment"])
    payment = session.get(SummerPayment, stored["id"])
    added = payment is None or payment.state != "succeeded"
    if payment is None:
        payment = SummerPayment(**(stored | {"confirmed_at": None}))
        session.add(payment)
    elif added:
        payment.state, payment.paid_at = stored["state"], stored["paid_at"]
    session.flush()
    # The pretend provider's memory is in this database; a real one keeps its own.
    card = session.get(FakeCard, payment.provider_ref)
    if card is None:
        card = FakeCard(
            ref=payment.provider_ref,
            reference="",
            amount=payment.amount,
            language="cs",
            return_url="/summer",
        )
        session.add(card)
    card.state, card.paid_at = "succeeded", payment.paid_at
    refund = None
    if record["refund"]:
        wanted = journal.values(SummerRefund, record["refund"])
        refund = session.get(SummerRefund, wanted["id"])
        if refund is None:
            refund = SummerRefund(**wanted)
            session.add(refund)
            added = True
        elif refund.state != wanted["state"]:
            # The journal is newer than the backup: money that went back stays gone back.
            for key, value in wanted.items():
                setattr(refund, key, value)
            added = True
    session.flush()
    if added:
        from app.domain import summer as payments  # it writes this journal

        if refund:
            data = payments.refunded_data(payment, refund)
            events.publish(session, shared, "summer_refunded", data)
        else:
            events.publish(session, shared, "summer_paid", payments.paid_data(payment))
    return added


def _add_missing(session: Session, model: type, stored: dict[str, Any], *key: str) -> bool:
    found = journal.values(model, stored)
    identity = tuple(found[k] for k in key)
    if session.get(model, identity) is not None:
        return False
    session.add(model(**found))
    session.flush()
    return True


def _restore_counters(session: Session, counters: list[dict[str, Any]]) -> None:
    for stored in counters:
        found = journal.values(NumberCounter, stored)
        counter = session.get(NumberCounter, (found["series"], found["year"]))
        if counter is None:
            session.add(NumberCounter(**found))
        else:
            counter.last = max(counter.last, found["last"])
        session.flush()


def apply(session: Session) -> dict[str, int]:
    """Puts back what is missing. Running it again changes nothing."""
    added = {"invoice": 0, "credit_note": 0, "month": 0, "summer": 0}
    directory = DIRECTORY
    if not directory or not Path(directory).is_dir():
        return added
    families = set()
    for record in journal.read(directory, "invoice"):
        _restore_counters(session, record["counters"])
        # Payments are not journalled: they come back from the bank statement.
        stored = record["invoice"] | {"state": "issued", "reminded_at": None}
        if _add_missing(session, Invoice, stored, "id"):
            added["invoice"] += 1
            for line in record["lines"]:
                _add_missing(session, InvoiceLine, line, "id")
            events.publish(session, shared, "invoice_issued", record["event"])
            if record["invoice"]["total"] == 0:
                restored = session.get(Invoice, journal.values(Invoice, stored)["id"])
                assert restored
                restored.state = "paid"
        for entry in record["credit"]:
            _add_missing(session, CreditEntry, entry, "id")
    for record in journal.read(directory, "credit_note"):
        _restore_counters(session, record["counters"])
        if _add_missing(session, CreditNote, record["note"], "id"):
            added["credit_note"] += 1
            found = session.get(Invoice, journal.values(CreditNote, record["note"])["invoice_id"])
            if found:
                families.add(found.family_id)
                accounts.settle_state(session, found)
        for entry in record["credit"]:
            _add_missing(session, CreditEntry, entry, "id")
    for record in journal.read(directory, "month"):
        if _add_missing(session, MonthClose, record["close"], "month"):
            added["month"] += 1
            for line in record["lines"]:
                _add_missing(session, PayLine, line, "month", "teacher_id")
    for record in journal.read(directory, "summer"):
        added["summer"] += _apply_summer(session, record)
    for family_id in families:
        accounts.refresh_block(session, family_id)
    return added
