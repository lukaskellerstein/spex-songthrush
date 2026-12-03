import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.timetable import describe_enrolment
from app.db import continuation
from app.db.models import Enrolment, Student, Term
from common.api import Tx, get_or_404
from common.auth import Identity, require
from common.web import not_found

router = APIRouter()
office = require("office")


class ConfirmationIn(BaseModel):
    confirm_by: date


@router.post("/terms/{ident}/confirmation")
def open_confirmation(
    ident: uuid.UUID, body: ConfirmationIn, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    return continuation.open_confirmation(
        session, get_or_404(session, Term, ident), body.confirm_by
    )


@router.post("/enrolments/{ident}/confirm")
def confirm(
    ident: uuid.UUID, session: Tx, identity: Identity = Depends(require("office", "parent"))
) -> dict[str, Any]:
    enrolment = get_or_404(session, Enrolment, ident)
    by_parent = identity.role == "parent"
    if by_parent:
        student = get_or_404(session, Student, enrolment.student_id)
        if str(student.family_id) != identity.family_id:
            raise not_found()
    continuation.confirm(session, enrolment, by_parent)
    return describe_enrolment(session, enrolment)


@router.post("/enrolments/{ident}/leave")
def leave(ident: uuid.UUID, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    enrolment = get_or_404(session, Enrolment, ident)
    continuation.leave(session, enrolment)
    return describe_enrolment(session, enrolment)
