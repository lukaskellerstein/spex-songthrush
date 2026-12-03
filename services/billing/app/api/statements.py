"""Loading the bank statement and sorting out what did not match (FR-032)."""

import hashlib
import uuid
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, Depends, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import Invoice, StatementImport, StatementRow, shared
from app.domain import accounts, bank, invoicing
from common import clock
from common.api import Tx, get_or_404
from common.auth import Identity, require
from common.web import ApiError, conflict

router = APIRouter()
office = require("office")
MAX_BYTES = 5_000_000


class ResolveIn(BaseModel):
    action: Literal["assign", "repaid", "dismiss"]
    invoice_number: str | None = None
    note: str = ""


def _by_symbol(session: Session) -> dict[str, Invoice]:
    return {bank.key(invoicing.symbol(i.number)): i for i in session.scalars(select(Invoice))}


@router.post("/statements", status_code=201)
def load(file: UploadFile, session: Tx, identity: Identity = Depends(office)) -> dict[str, Any]:
    content = file.file.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise ApiError(400, "file_too_large")
    try:
        rows, ignored = bank.parse(content)
    except bank.BadFile as error:
        raise ApiError(400, "unreadable_file", line=str(error.line)) from error
    # Two uploads at once would both think a row is new.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('bank-statement'))"))
    batch = StatementImport(
        file_hash=hashlib.sha256(content).hexdigest(),
        loaded_by=identity.account_id,
        loaded_at=clock.now(),
        rows=len(rows),
    )
    session.add(batch)
    session.flush()
    invoices = _by_symbol(session)
    counts = {"matched": 0, "to_sort": 0, "known": 0}
    for row, occurrence in bank.numbered(rows):
        stored = session.scalar(select(func.count()).where(StatementRow.row_hash == row.hash))
        if stored and stored >= occurrence:
            counts["known"] += 1
            continue
        invoice = invoices.get(bank.key(row.symbol))
        due = {k: accounts.owed(session, i) for k, i in invoices.items() if i is invoice}
        why = bank.reason(row, due)
        record = StatementRow(
            import_id=batch.id,
            day=row.day,
            amount=row.amount,
            currency=row.currency,
            symbol=row.symbol,
            account_name=row.account_name,
            message=row.message,
            row_hash=row.hash,
            occurrence=occurrence,
            state="to_sort" if why else "matched",
            reason=why,
            invoice_id=None if why else invoice.id,  # type: ignore[union-attr]
        )
        session.add(record)
        session.flush()
        if why is None:
            assert invoice
            accounts.pay(
                session, invoice, row.amount, "bank", f"bank:{record.id}", identity.account_id
            )
        counts[record.state] += 1
    return counts | {"outgoing_ignored": ignored}


def _describe(row: StatementRow) -> dict[str, Any]:
    names = "id day amount currency symbol account_name message state reason resolution".split()
    return {n: getattr(row, n) for n in names} | {"amount": str(row.amount)}


@router.get("/statement-rows", dependencies=[Depends(office)])
def statement_rows(
    session: Tx, state: Literal["matched", "to_sort", "resolved"] = "to_sort"
) -> list[dict[str, Any]]:
    query = (
        select(StatementRow)
        .where(StatementRow.state == state)
        .order_by(StatementRow.day, StatementRow.id)
        .limit(500)
    )
    return [_describe(r) for r in session.scalars(query)]


@router.post("/statement-rows/{ident}/resolve")
def resolve(
    ident: uuid.UUID, body: ResolveIn, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('bank-statement'))"))
    row = get_or_404(session, StatementRow, ident)
    session.refresh(row)
    if row.state != "to_sort":
        raise conflict("already_resolved")
    if body.action == "assign":
        wanted = bank.key((body.invoice_number or "").replace("-", ""))
        invoice = _by_symbol(session).get(wanted)
        if invoice is None:
            raise conflict("unknown_invoice")
        if invoice.state == "paid":
            raise conflict("already_paid")
        if row.currency != "CZK":
            raise conflict("wrong_currency")
        row.invoice_id = invoice.id
        accounts.pay(
            session,
            invoice,
            Decimal(row.amount),
            "manual",
            f"bank:{row.id}",
            identity.account_id,
        )
        row.resolution = f"assigned {invoice.number} {body.note}".strip()
    else:
        if not body.note.strip():
            raise ApiError(400, "invalid_input", fields=["note"])
        row.resolution = f"{body.action}: {body.note.strip()}"
        shared.record(session, identity.account_id, f"statement_{body.action}", row.id)
    row.state = "resolved"
    return _describe(row)
