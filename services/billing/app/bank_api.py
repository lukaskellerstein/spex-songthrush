"""The office's bank statement: loading it and sorting out what did not match."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from songthrush_common.auth import require
from songthrush_common.db import SessionDep

from . import payments
from .api import Note

router = APIRouter(prefix="/bank", dependencies=[Depends(require("office"))])


async def raw_body(request: Request) -> bytes:
    """The request body as sent: a file, or bytes whose signature is checked."""
    return await request.body()


class AssignBody(BaseModel):
    invoice_id: uuid.UUID


class AsideBody(BaseModel):
    note: Note


@router.post("/files")
def upload(raw: Annotated[bytes, Depends(raw_body)], session: SessionDep):
    """The file itself is the body (text/csv)."""
    return payments.load_statement(session, raw)


@router.get("/rows")
def rows(session: SessionDep):
    return payments.bank_rows(session)


@router.post("/rows/{row_id}/assign")
def assign(row_id: uuid.UUID, body: AssignBody, session: SessionDep):
    return payments.bank_rows(session, [payments.assign(session, row_id, body.invoice_id)])[0]


@router.post("/rows/{row_id}/aside")
def aside(row_id: uuid.UUID, body: AsideBody, session: SessionDep):
    return payments.bank_rows(session, [payments.set_aside(session, row_id, body.note)])[0]


@router.post("/rows/{row_id}/undo")
def undo(row_id: uuid.UUID, session: SessionDep):
    return payments.bank_rows(session, [payments.undo(session, row_id)])[0]
