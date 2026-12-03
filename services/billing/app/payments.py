"""Money received, the bank statement, reminders and the family block.

Everything here that writes runs under `lock`, taken before anything is read.
"""

import uuid
from collections.abc import Collection
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from songthrush_common import clock, erasure, outbox
from songthrush_common.db import advisory_xact_lock
from songthrush_common.errors import ApiError

from . import rules
from .models import BankRow, Family, FamilyBlock, Invoice, MoneyHold, Payment, Reminder

ZERO = Decimal("0.00")


def lock(session: Session) -> None:
    """The one lock of every write of invoices, payments, bank rows, credits and blocks."""
    advisory_xact_lock(session, "billing:money")


def amount_text(value: Decimal | int) -> str:
    """Amounts that may have haléře go out as text, never as a float."""
    return str(Decimal(value).quantize(Decimal("0.01")))


# --- what is paid ------------------------------------------------------------------------


def received(session: Session, invoice_ids: Collection[uuid.UUID] | None = None) -> dict:
    """The sum of the payments that stand, per invoice."""
    query = (
        select(Payment.invoice_id, func.sum(Payment.amount))
        .where(Payment.undone_at.is_(None))
        .group_by(Payment.invoice_id)
    )
    if invoice_ids is not None:
        query = query.where(Payment.invoice_id.in_(invoice_ids))
    return dict(session.execute(query).all())


def received_for(session: Session, invoice: Invoice) -> Decimal:
    return received(session, [invoice.id]).get(invoice.id, ZERO)


def is_paid(session: Session, invoice: Invoice) -> bool:
    return rules.is_paid(invoice.total, received_for(session, invoice))


def unpaid_invoices(
    session: Session, family_id: uuid.UUID | None = None
) -> list[tuple[Invoice, Decimal]]:
    """Every unpaid invoice with what has come in for it, in number order."""
    query = select(Invoice).order_by(Invoice.year, Invoice.seq)
    if family_id is not None:
        query = query.where(Invoice.family_id == family_id)
    invoices = session.scalars(query).all()
    sums = received(session, None if family_id is None else [i.id for i in invoices])
    return [
        (invoice, sums.get(invoice.id, ZERO))
        for invoice in invoices
        if not rules.is_paid(invoice.total, sums.get(invoice.id, ZERO))
    ]


# --- the hold on reminders and blocks ----------------------------------------------------


def held_since(session: Session) -> datetime | None:
    """While held, no reminder is sent and no family is newly blocked: after a restore
    the books may lack payments."""
    return session.scalar(select(MoneyHold.since))


def hold(session: Session) -> None:
    lock(session)
    row = session.get(MoneyHold, 1)
    if row is None:
        row = MoneyHold(id=1)
        session.add(row)
    row.since = clock.now()
    session.flush()


def clear_hold(session: Session) -> None:
    lock(session)
    row = session.get(MoneyHold, 1)
    if row is not None:
        session.delete(row)
        session.flush()


# --- personal words ----------------------------------------------------------------------


def blank(row: BankRow) -> None:
    """Take the personal words out of a bank row. It stays, and its identity (made from
    the file's own fields) still recognises it in another upload."""
    row.account_name = row.message = ""
    row.note = None


def forget_bank_words(session: Session, keep_days: int) -> None:
    """The `forget-bank-words` job: rows that pay nothing and were loaded over
    `keep_days` ago, and rows that pay an erased family's invoice, lose their words."""
    lock(session)
    before = clock.now() - timedelta(days=keep_days)
    erased = (
        select(Payment.bank_row_id)
        .join(Invoice, Invoice.id == Payment.invoice_id)
        .where(
            Payment.undone_at.is_(None),
            Payment.bank_row_id.is_not(None),
            Invoice.family_id.in_(select(erasure.ErasedFamily.family_id)),
        )
    )
    old = BankRow.state.in_(("unmatched", "aside")) & (BankRow.uploaded_at < before)
    for row in session.scalars(select(BankRow).where(old | BankRow.id.in_(erased))):
        blank(row)


# --- the family block --------------------------------------------------------------------


def refresh_block(session: Session, family_id: uuid.UUID) -> None:
    """Blocked while any invoice of the family is 30 days late; said only on a change.
    Nothing is said of an erased family, and none is newly blocked while held."""
    if erasure.erased(session, family_id):
        return
    session.flush()
    today = clock.today()
    blocked = any(
        rules.late(invoice.due_on, today) for invoice, _ in unpaid_invoices(session, family_id)
    )
    block = session.get(FamilyBlock, family_id)
    if blocked and (block is None or not block.blocked) and held_since(session) is not None:
        return
    if block is None:
        if not blocked:
            return
        block = FamilyBlock(family_id=family_id, blocked=True, version=1)
        session.add(block)
    elif block.blocked == blocked:
        return
    else:
        block.blocked = blocked
        block.version += 1
    session.flush()
    outbox.publish(
        session,
        "billing.family_block_changed",
        {"family_id": family_id, "blocked": blocked, "version": block.version},
    )


def record(session: Session, invoice: Invoice, amount: Decimal, **source) -> None:
    """A payment of an invoice: `source` and the bank row or card payment it came by."""
    session.add(Payment(invoice_id=invoice.id, amount=amount, **source))
    refresh_block(session, invoice.family_id)


# --- the daily job -----------------------------------------------------------------------


def unpaid_job(session: Session, cards: bool = True) -> None:
    """The `unpaid` job (A8): one reminder per invoice, and every block brought up to
    date. While held it reminds nobody and only lifts blocks. `cards`: whether the
    reminder may offer card payment."""
    lock(session)
    today = clock.today()
    gone = set(session.scalars(select(erasure.ErasedFamily.family_id)))
    unpaid = [(i, s) for i, s in unpaid_invoices(session) if i.family_id not in gone]
    reminded = set(session.scalars(select(Reminder.invoice_id)))
    holding = held_since(session) is not None
    for invoice, sum_ in [] if holding else unpaid:
        if invoice.id in reminded or not rules.reminder_due(invoice.due_on, today):
            continue
        session.add(Reminder(invoice_id=invoice.id, sent_on=today))
        outbox.publish(
            session,
            "billing.reminder_due",
            {
                "invoice_id": invoice.id,
                "number": invoice.number,
                "family_id": invoice.family_id,
                "total": invoice.total,
                "outstanding": amount_text(rules.outstanding(invoice.total, sum_)),
                "due_date": invoice.due_on,
                "variable_symbol": invoice.variable_symbol,
                "account_name": invoice.account_name,
                "account_number": invoice.account_number,
                "card": cards,
            },
        )
    families = {invoice.family_id for invoice, _ in unpaid if rules.late(invoice.due_on, today)}
    families |= set(
        session.scalars(select(FamilyBlock.family_id).where(FamilyBlock.blocked.is_(True)))
    )
    for family_id in sorted(families, key=str):
        refresh_block(session, family_id)


def unpaid_list(session: Session) -> list[dict]:
    """The families with an invoice 30 days late, and what they owe on those."""
    today = clock.today()
    families: dict[uuid.UUID, dict] = {}
    for invoice, sum_ in unpaid_invoices(session):
        if not rules.late(invoice.due_on, today):
            continue
        row = families.get(invoice.family_id)
        if row is None:
            family = session.get(Family, invoice.family_id)
            row = families[invoice.family_id] = {
                "family_id": invoice.family_id,
                "family_name": family.name if family else invoice.family_name,
                "parent_name": family.parent_name if family else invoice.parent_name,
                "email": family.email if family else "",
                "phone": family.phone if family else "",
                "owed": ZERO,
                "invoices": [],
            }
        outstanding = rules.outstanding(invoice.total, sum_)
        row["owed"] += outstanding
        row["invoices"].append(
            {
                "id": invoice.id,
                "number": invoice.number,
                "due_on": invoice.due_on,
                "total": invoice.total,
                "outstanding": amount_text(outstanding),
            }
        )
    for row in families.values():
        row["owed"] = amount_text(row["owed"])
    return sorted(families.values(), key=lambda row: (row["family_name"], str(row["family_id"])))


def owed(session: Session) -> dict:
    """The director's numbers: every unpaid invoice, however old, and what is owed."""
    total = ZERO
    rows = []
    for invoice, sum_ in unpaid_invoices(session):
        outstanding = rules.outstanding(invoice.total, sum_)
        total += outstanding
        rows.append(
            {
                "id": invoice.id,
                "number": invoice.number,
                "family_id": invoice.family_id,
                "family_name": invoice.family_name,
                "issued_on": invoice.issued_on,
                "due_on": invoice.due_on,
                "total": invoice.total,
                "outstanding": amount_text(outstanding),
            }
        )
    return {"owed": amount_text(total), "invoices": rows}


# --- the bank statement ------------------------------------------------------------------


def load_statement(session: Session, raw: bytes) -> dict:
    """Load a bank file: all of it or, if any line is wrong, nothing (A7)."""
    try:
        lines = rules.parse_bank_file(raw)
    except rules.BankFileError as error:
        raise ApiError(
            422, "bank_file_invalid", "Not a bank statement", line=error.line
        ) from None
    identities = rules.row_identities(lines)
    lock(session)
    known = set(session.scalars(select(BankRow.identity).where(BankRow.identity.in_(identities))))
    result = {"new": 0, "known": 0, "paid": 0, "unmatched": 0}
    for line, identity in zip(lines, identities, strict=True):
        if identity in known:
            result["known"] += 1
            continue
        invoice = None
        if line.variable_symbol:
            invoice = session.scalar(
                select(Invoice).where(Invoice.variable_symbol == line.variable_symbol)
            )
        matched = (
            invoice is not None
            and rules.pays_alone(line, invoice.total)
            and not is_paid(session, invoice)
        )
        row = BankRow(
            identity=identity,
            date=line.date,
            amount=line.amount,
            currency=line.currency,
            variable_symbol=line.variable_symbol,
            account_name=line.account_name,
            message=line.message,
            state="matched" if matched else "unmatched",
        )
        # Money that by itself pays an erased family's invoice brings no names back. A
        # row that only names it may be another family's mistake, so it keeps its words.
        if matched and erasure.erased(session, invoice.family_id):
            blank(row)
        session.add(row)
        session.flush()  # in file order: `seq` keeps it
        if matched:
            record(session, invoice, line.amount, source="bank", bank_row_id=row.id)
        result["new"] += 1
        result["paid" if matched else "unmatched"] += 1
    # The books are up to date again.
    clear_hold(session)
    return result


def _row(session: Session, row_id: uuid.UUID) -> BankRow:
    row = session.get(BankRow, row_id)
    if row is None:
        raise ApiError(404, "bank_row_not_found", "No such bank row")
    return row


def _wrong_state() -> ApiError:
    return ApiError(409, "bank_row_state", "The row is not in a state for that")


def assign(session: Session, row_id: uuid.UUID, invoice_id: uuid.UUID) -> BankRow:
    lock(session)
    row = _row(session, row_id)
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise ApiError(404, "invoice_not_found", "No such invoice")
    if row.state != "unmatched":
        raise _wrong_state()
    if not rules.assignable(row.currency, row.amount):
        raise ApiError(409, "bank_row_not_assignable", "Only money received in CZK")
    if is_paid(session, invoice):
        raise ApiError(409, "invoice_paid", "The invoice is paid")
    row.state = "assigned"
    record(session, invoice, row.amount, source="bank", bank_row_id=row.id)
    if erasure.erased(session, invoice.family_id):
        blank(row)
    return row


def set_aside(session: Session, row_id: uuid.UUID, note: str) -> BankRow:
    lock(session)
    row = _row(session, row_id)
    if row.state != "unmatched":
        raise _wrong_state()
    row.state, row.note = "aside", note
    session.flush()
    return row


def undo(session: Session, row_id: uuid.UUID) -> BankRow:
    """Take back a match, an assignment or a setting aside: the row is unmatched again."""
    lock(session)
    row = _row(session, row_id)
    if row.state == "unmatched":
        raise _wrong_state()
    payment = session.scalar(
        select(Payment).where(Payment.bank_row_id == row.id, Payment.undone_at.is_(None))
    )
    row.state, row.note = "unmatched", None
    if payment is not None:
        payment.undone_at = clock.now()
        refresh_block(session, session.get(Invoice, payment.invoice_id).family_id)
    session.flush()
    return row


def bank_rows(session: Session, rows: list[BankRow] | None = None) -> list[dict]:
    """Rows as the office sees them, newest first, each with the invoice it pays."""
    if rows is None:
        rows = list(session.scalars(select(BankRow).order_by(BankRow.date.desc(), BankRow.seq)))
    invoices = {
        row_id: (invoice_id, number)
        for row_id, invoice_id, number in session.execute(
            select(Payment.bank_row_id, Invoice.id, Invoice.number)
            .join(Invoice, Invoice.id == Payment.invoice_id)
            .where(Payment.undone_at.is_(None), Payment.bank_row_id.is_not(None))
        )
    }
    return [
        {
            "id": row.id,
            "date": row.date,
            "amount": amount_text(row.amount),
            "currency": row.currency,
            "variable_symbol": row.variable_symbol,
            "account_name": row.account_name,
            "message": row.message,
            "state": row.state,
            "note": row.note,
            "assignable": rules.assignable(row.currency, row.amount),
            "invoice_id": invoices.get(row.id, (None, None))[0],
            "invoice_number": invoices.get(row.id, (None, None))[1],
        }
        for row in rows
    ]
