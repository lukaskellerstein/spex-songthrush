"""A parent's own invoices and rentals (INV-4)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep

from . import card, instruments, invoicing

router = APIRouter(prefix="/family")

Parent = Annotated[Principal, Depends(require("parent"))]


@router.get("/invoices")
def invoices(parent: Parent, session: SessionDep):
    if parent.family_id is None:
        return []
    return invoicing.invoices(session, parent.family_id)


@router.get("/rentals")
def rentals(parent: Parent, session: SessionDep):
    if parent.family_id is None:
        return []
    return instruments.family_rentals(session, parent.family_id)


@router.get("/invoices/{invoice_id}")
def invoice(invoice_id: uuid.UUID, parent: Parent, session: SessionDep):
    return invoicing.document(session, invoicing.own(session, invoice_id, parent.family_id))


@router.post("/invoices/{invoice_id}/pay")
def pay(invoice_id: uuid.UUID, parent: Parent, request: Request, session: SessionDep):
    payment = card.start(session, invoice_id, parent.family_id)
    return {"url": request.app.state.card.checkout_url(payment.id)}
