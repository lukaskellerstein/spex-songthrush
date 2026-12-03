"""The office's endpoints, served behind /api/billing (AD-2). "office" admits the
director; every endpoint declares its access."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints

from songthrush_common.auth import require
from songthrush_common.db import SessionDep

from . import invoicing, payments

router = APIRouter(dependencies=[Depends(require("office"))])

Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class IssueBody(BaseModel):
    term_id: uuid.UUID


class RepaidBody(BaseModel):
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None


@router.get("/terms")
def terms(session: SessionDep):
    return invoicing.terms(session)


@router.get("/invoices/preview")
def preview(term_id: uuid.UUID, session: SessionDep):
    return invoicing.preview(session, term_id)


@router.post("/invoices/issue")
def issue(body: IssueBody, request: Request, session: SessionDep):
    return invoicing.issue(session, body.term_id, request.app.state.settings)


@router.get("/invoices")
def invoices(session: SessionDep):
    return invoicing.invoices(session)


@router.get("/invoices/{invoice_id}")
def invoice(invoice_id: uuid.UUID, session: SessionDep):
    return invoicing.document(session, invoicing.found(session, invoice_id))


@router.get("/numbers/unpaid")
def unpaid_numbers(session: SessionDep):
    return payments.owed(session)


@router.get("/unpaid")
def unpaid(session: SessionDep):
    return payments.unpaid_list(session)


@router.get("/hold")
def hold(session: SessionDep):
    return {"since": payments.held_since(session)}


@router.post("/hold/clear")
def clear_hold(session: SessionDep):
    payments.clear_hold(session)
    return {"since": None}


@router.get("/credits")
def credits(session: SessionDep):
    return invoicing.credit_rows(session)


@router.post("/credits/{credit_id}/repaid")
def repaid(credit_id: uuid.UUID, session: SessionDep, body: RepaidBody | None = None):
    invoicing.repay(session, credit_id, (body.note or None) if body else None)
    return next(row for row in invoicing.credit_rows(session) if row["id"] == credit_id)
