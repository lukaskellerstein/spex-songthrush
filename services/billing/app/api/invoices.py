import uuid
from datetime import datetime
from html import escape
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CardPayment,
    CreditEntry,
    CreditNote,
    FamilyCopy,
    Invoice,
    TermCopy,
)
from app.domain import accounts, corrections, documents, invoicing
from common import clock
from common.api import Name, Tx, get_or_404
from common.auth import Identity, require
from common.web import not_found

router = APIRouter()
office = require("office")
reader = require("office", "parent")


class RunIn(BaseModel):
    term_id: uuid.UUID


class CreditNoteIn(BaseModel):
    amount: int | None = Field(default=None, gt=0)
    enrolment_id: uuid.UUID | None = None
    reason: Name


class RepaymentIn(BaseModel):
    amount: int = Field(gt=0)
    note: Name


def contacts(session: Session, family_id: uuid.UUID) -> str:
    family = session.get(FamilyCopy, family_id)
    return ", ".join(c["name"] for c in family.contacts) if family else ""


def _card_failure(session: Session, invoice: Invoice) -> datetime | None:
    last = session.scalar(
        select(CardPayment)
        .where(CardPayment.invoice_id == invoice.id)
        .order_by(CardPayment.created_at.desc())
        .limit(1)
    )
    return last.created_at if last and last.state == "failed" else None


def describe(session: Session, invoice: Invoice) -> dict[str, Any]:
    notes = session.scalars(
        select(CreditNote).where(CreditNote.invoice_id == invoice.id).order_by(CreditNote.number)
    )
    return {
        "id": invoice.id,
        "number": invoice.number,
        "family_id": invoice.family_id,
        "family": contacts(session, invoice.family_id),
        "issued_on": invoice.issued_on,
        "due_on": invoice.due_on,
        "total": invoice.total,
        "owed": str(accounts.owed(session, invoice)),
        "state": invoice.state,
        # So that the office sees an attempt that did not go through.
        "card_failed_at": None if invoice.state == "paid" else _card_failure(session, invoice),
        "variable_symbol": invoicing.symbol(invoice.number),
        "lines": invoice.snapshot["lines"],
        "credit_notes": [
            {"number": n.number, "amount": n.amount, "reason": n.reason} for n in notes
        ],
    }


@router.post("/invoice-runs/preview", dependencies=[Depends(office)])
def preview(body: RunIn, session: Tx) -> dict[str, Any]:
    invoicing.term_ready(session, body.term_id)
    term = session.get(TermCopy, body.term_id)
    assert term
    found = []
    for family_id in invoicing.families_of(session, term.id):
        draft = invoicing.draft(session, term, family_id)
        if draft.lines:
            found.append(
                {
                    "family_id": family_id,
                    "family": contacts(session, family_id),
                    "lines": draft.lines,
                    "charged": draft.charged,
                    "credit": accounts.balance(session, family_id),
                }
            )
    return {"invoices": found}


@router.post("/invoice-runs")
def run(body: RunIn, request: Request, identity: Identity = Depends(office)) -> dict[str, Any]:
    # One transaction per family, so no session from the request.
    return {"numbers": invoicing.run(request.app.state.db, body.term_id, identity.account_id)}


def _own(session: Session, ident: uuid.UUID, identity: Identity) -> Invoice:
    invoice = get_or_404(session, Invoice, ident)
    if identity.role == "parent" and str(invoice.family_id) != identity.family_id:
        raise not_found()
    return invoice


@router.get("/invoices")
def invoices(session: Tx, identity: Identity = Depends(reader)) -> list[dict[str, Any]]:
    query = select(Invoice).order_by(Invoice.number.desc())
    if identity.role == "parent":
        query = query.where(Invoice.family_id == uuid.UUID(identity.family_id))
    return [describe(session, i) for i in session.scalars(query.limit(500))]


@router.get("/invoices/{ident}/document", response_class=HTMLResponse)
def document(
    ident: uuid.UUID,
    session: Tx,
    lang: Literal["cs", "en"] | None = None,
    identity: Identity = Depends(reader),
) -> HTMLResponse:
    invoice = _own(session, ident, identity)
    language = lang or invoice.snapshot.get("language", "cs")
    return HTMLResponse(documents.render(invoice, language, invoicing.symbol, escape))


@router.post("/invoices/{ident}/credit-notes", status_code=201)
def add_credit_note(
    ident: uuid.UUID, body: CreditNoteIn, request: Request, identity: Identity = Depends(office)
) -> dict[str, Any]:
    db = request.app.state.db
    with db.transaction() as session:
        invoice = get_or_404(session, Invoice, ident)
        note = corrections.credit_note(
            session,
            invoice,
            amount=body.amount,
            reason=body.reason,
            enrolment_id=body.enrolment_id,
            who=identity.account_id,
        )
        number, family_id, term_id = note.number, invoice.family_id, invoice.term_id
        leaving = body.enrolment_id is not None and body.amount is None
    # Leaving before the first lesson can move the discount: charge the difference now.
    additional = None
    if leaving:
        with db.transaction() as session:
            term = session.get(TermCopy, term_id)
            assert term
            if invoicing.draft(session, term, family_id).charged > 0:
                made = invoicing.issue(session, term, family_id, identity.account_id)
                additional = made.number if made else None
    return {"number": number, "additional_invoice": additional}


@router.get("/families/{ident}/credit", dependencies=[Depends(office)])
def family_credit(ident: uuid.UUID, session: Tx) -> dict[str, Any]:
    entries = session.scalars(
        select(CreditEntry).where(CreditEntry.family_id == ident).order_by(CreditEntry.created_at)
    )
    return {
        "balance": accounts.balance(session, ident),
        "entries": [
            {"amount": e.amount, "reason": e.reason, "reference": e.reference, "at": e.created_at}
            for e in entries
        ],
    }


@router.post("/families/{ident}/repayments", status_code=201)
def repayment(
    ident: uuid.UUID, body: RepaymentIn, session: Tx, identity: Identity = Depends(office)
) -> dict[str, int]:
    corrections.repay(session, ident, body.amount, body.note, identity.account_id)
    return {"balance": accounts.balance(session, ident)}


@router.get("/unpaid")
def unpaid(session: Tx, identity: Identity = Depends(reader)) -> list[dict[str, Any]]:
    """Invoices still unpaid thirty days after they were due; a parent's own only."""
    query = (
        select(Invoice)
        .where(Invoice.state == "issued", Invoice.due_on <= clock.today() - accounts.BLOCK_AFTER)
        .order_by(Invoice.due_on)
    )
    if identity.role == "parent":
        query = query.where(Invoice.family_id == uuid.UUID(identity.family_id))
    return [describe(session, i) for i in session.scalars(query)]


@router.get("/money-to-repay", dependencies=[Depends(office)])
def money_to_repay(session: Tx) -> list[dict[str, Any]]:
    found = []
    for family_id in session.scalars(select(CreditEntry.family_id).distinct()):
        amount = accounts.balance(session, family_id)
        if amount > 0:
            family = session.get(FamilyCopy, family_id)
            found.append(
                {
                    "family_id": family_id,
                    "family": contacts(session, family_id),
                    "amount": amount,
                    "left_on": family.left_on if family else None,
                }
            )
    return found
