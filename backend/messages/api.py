from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common.auth import Principal, require
from common.service import get_session
from common.web import fail, row
from messages.models import Choice, Family, Message
from messages.notify import OPTIONAL

router = APIRouter()
parent_only = require("parent")


def family_of(session: Session, parent_id: str) -> Family:
    for family in session.scalars(select(Family)):
        if any(p["id"] == parent_id for p in family.parents):
            return family
    raise fail("not_found", 404)


def choices_of(session: Session, family_id: str) -> dict[str, bool]:
    return {kind: session.get(Choice, (family_id, kind)) is None for kind in OPTIONAL}


@router.get("/my/data")
def my_data(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    family = family_of(session, principal.id)
    query = select(Message).where(Message.family_id == family.id).order_by(Message.created_at)
    return {
        "messages": [row(m) for m in session.scalars(query)],
        "choices": choices_of(session, family.id),
    }


@router.get("/my/choices")
def my_choices(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, bool]:
    return choices_of(session, family_of(session, principal.id).id)


@router.put("/my/choices")
def set_choices(
    body: dict[str, bool],
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, bool]:
    family = family_of(session, principal.id)
    if set(body) - set(OPTIONAL):
        raise fail("always_sent")
    for kind, enabled in body.items():
        session.execute(
            delete(Choice).where(Choice.family_id == family.id, Choice.kind == kind)
        )
        if not enabled:
            session.add(Choice(family_id=family.id, kind=kind))
    session.commit()
    return choices_of(session, family.id)
