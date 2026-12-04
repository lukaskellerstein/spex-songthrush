from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from billing import invoicing, pdf
from billing.models import Credit, Family, Invoice, Term
from common.auth import Principal, require
from common.service import get_session
from common.web import fail, found, row

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")


def invoice_out(session: Session, invoice: Invoice) -> dict[str, Any]:
    return {
        **row(invoice),
        "variable_symbol": invoicing.variable_symbol(invoice.number) if invoice.number else None,
        "lines": [row(x) for x in invoicing.lines_of(session, invoice.id)],
    }


@router.get("/families", dependencies=[Depends(office)])
def families(session: Session = Depends(get_session)) -> list[dict[str, str]]:
    query = select(Family).order_by(Family.name)
    return [{"id": f.id, "name": f.name} for f in session.scalars(query)]


@router.get("/invoices", dependencies=[Depends(office)])
def invoices(
    term_id: str = "", status: str = "", session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    query = select(Invoice).order_by(Invoice.number.desc().nulls_first())
    if term_id:
        query = query.where(Invoice.term_id == term_id)
    if status:
        query = query.where(Invoice.status == status)
    return [invoice_out(session, i) for i in session.scalars(query)]


class ForTerm(BaseModel):
    term_id: str
    ids: list[str] | None = None


@router.post("/invoices/drafts", dependencies=[Depends(office)])
def drafts(body: ForTerm, session: Session = Depends(get_session)) -> dict[str, Any]:
    found(session, Term, body.term_id)
    result = invoicing.create_drafts(session, body.term_id)
    session.commit()
    return result


@router.post("/invoices/send", dependencies=[Depends(office)])
def send(body: ForTerm, session: Session = Depends(get_session)) -> dict[str, int]:
    query = select(Invoice.id).where(Invoice.term_id == body.term_id, Invoice.status == "draft")
    if body.ids is not None:
        query = query.where(Invoice.id.in_(body.ids))
    ids = list(session.scalars(query.order_by(Invoice.id)))
    session.commit()
    sent = 0
    for invoice_id in sorted(ids, key=lambda i: found(session, Invoice, i).customer["name"]):
        # One transaction each: a failure undoes its number and stops nothing already sent.
        sent += invoicing.issue(session, invoice_id) is not None
        session.commit()
    if body.ids is None:
        invoicing.pay_out_without_next_invoice(session, body.term_id)
        session.commit()
    return {"sent": sent}


@router.delete("/invoices/{invoice_id}", status_code=204, dependencies=[Depends(office)])
def delete(invoice_id: str, session: Session = Depends(get_session)) -> None:
    invoice = found(session, Invoice, invoice_id)
    if invoice.status != "draft":
        raise fail("wrong_state")
    invoicing.delete_draft(session, invoice)
    session.commit()


@router.post("/invoices/{invoice_id}/cancel", dependencies=[Depends(office)])
def cancel(invoice_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    invoice = found(session, Invoice, invoice_id)
    invoicing.cancel(session, invoice)
    session.commit()
    return invoice_out(session, invoice)


class CreditIn(BaseModel):
    family_id: str
    amount: int = Field(gt=0, le=1_000_000)
    reason: str = Field(min_length=1, max_length=150)


@router.post("/credits", status_code=201, dependencies=[Depends(office)])
def add_credit(body: CreditIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    found(session, Family, body.family_id)
    if not body.reason.strip():
        raise fail("reason_needed")
    credit = Credit(kind="manual", **body.model_dump())
    session.add(credit)
    session.commit()
    return {"id": credit.id}


def as_pdf(session: Session, invoice: Invoice, language: str, correction: bool) -> Response:
    if correction and not invoice.correction_number:
        raise fail("not_found", 404)
    content = pdf.render(
        invoice, invoicing.lines_of(session, invoice.id),
        language or invoice.customer["language"], correction,
    )
    name = invoice.correction_number if correction else invoice.number or "navrh"
    return Response(
        content, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{name}.pdf"'},
    )


@router.get("/invoices/{invoice_id}/pdf", dependencies=[Depends(office)])
def office_pdf(
    invoice_id: str, lang: str = "cs", correction: bool = False,
    session: Session = Depends(get_session),
) -> Response:
    return as_pdf(session, found(session, Invoice, invoice_id), lang, correction)


def family_of(session: Session, principal: Principal) -> Family:
    for family in session.scalars(select(Family)):
        if any(p["id"] == principal.id for p in family.parents):
            return family
    raise fail("not_found", 404)


@router.get("/my/invoices")
def my_invoices(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    query = select(Invoice).where(
        Invoice.family_id == family_of(session, principal).id, Invoice.status != "draft"
    )
    return [invoice_out(session, i) for i in session.scalars(query.order_by(Invoice.number.desc()))]


@router.get("/my/invoices/{invoice_id}/pdf")
def my_pdf(
    invoice_id: str, lang: str = "", correction: bool = False,
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session),
) -> Response:
    invoice = found(session, Invoice, invoice_id)
    if invoice.family_id != family_of(session, principal).id or invoice.status == "draft":
        raise fail("not_found", 404)
    return as_pdf(session, invoice, lang, correction)
