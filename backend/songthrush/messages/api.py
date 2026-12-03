"""A parent's choices, and the log of sent messages for the office."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.messages.models import Contact, SentMessage, TurnedOff
from songthrush.messages.templates import KINDS

router = APIRouter(prefix="/api/messages")


class Choice(BaseModel):
    kind: str
    channel: str
    on: bool
    always: bool


class Wanted(BaseModel):
    on: bool


class Sent(BaseModel):
    kind: str
    channel: str
    to: str
    language: str
    subject: str
    sent_at: float


def _choices(db: Session, account_id: str) -> list[Choice]:
    off = set(db.scalars(select(TurnedOff.kind).where(TurnedOff.account_id == account_id)))
    return [
        Choice(kind=name, channel=kind.channel, on=name not in off, always=kind.always)
        for name, kind in KINDS.items()
    ]


@router.get("/my/choices")
def my_choices(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[Choice]:
    return _choices(db, principal.id)


@router.get("/my/data")
def my_data(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> dict[str, Any]:
    contact = db.get(Contact, principal.id)
    keys = ("email", "name", "phone", "language")
    query = select(SentMessage).where(SentMessage.account_id == principal.id)
    return {
        "contact": {key: getattr(contact, key) for key in keys} if contact else None,
        "choices": [c.model_dump() for c in _choices(db, principal.id)],
        "sent": [
            Sent.model_validate(row, from_attributes=True).model_dump()
            for row in db.scalars(query.order_by(SentMessage.sent_at))
        ],
    }


@router.put("/my/choices/{kind}")
def choose(
    kind: str,
    body: Wanted,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> list[Choice]:
    if kind not in KINDS:
        raise HTTPException(404, "not_found")
    if KINDS[kind].always and not body.on:
        raise HTTPException(422, "always_sent")
    row = db.get(TurnedOff, (principal.id, kind))
    if body.on and row:
        db.delete(row)
    elif not body.on and not row:
        db.add(TurnedOff(account_id=principal.id, kind=kind))
    db.commit()
    return _choices(db, principal.id)


@router.get("/log", dependencies=[Depends(auth.require("office"))])
def log(db: Session = Depends(get_db)) -> list[Sent]:
    """The newest 500 sent messages."""
    query = select(SentMessage).order_by(SentMessage.sent_at.desc()).limit(500)
    return [Sent.model_validate(row, from_attributes=True) for row in db.scalars(query)]
