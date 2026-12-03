"""What was sent or failed, and sending a failed message again."""

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.db.models import Message
from common.api import Tx, get_or_404
from common.auth import require
from common.web import conflict

router = APIRouter(dependencies=[Depends(require("office"))])


def _row(message: Message) -> dict[str, Any]:
    names = ("id", "channel", "topic", "recipient", "subject", "state", "error", "created_at")
    return {name: getattr(message, name) for name in names}


@router.get("/messages")
def listing(
    session: Tx, state: Literal["pending", "written", "skipped", "failed"] = "failed"
) -> list[dict[str, Any]]:
    query = (
        select(Message).where(Message.state == state).order_by(Message.created_at.desc()).limit(200)
    )
    return [_row(m) for m in session.scalars(query)]


@router.post("/messages/{ident}/retry")
def retry(ident: uuid.UUID, session: Tx) -> dict[str, Any]:
    message = get_or_404(session, Message, ident)
    # A sign-in link is not stored, so the parent asks for a new one instead.
    if message.state != "failed" or message.topic == "sign_in":
        raise conflict("cannot_retry")
    message.state, message.error = "pending", None
    return _row(message)
