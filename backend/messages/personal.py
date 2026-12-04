"""The family's data in messages: the download, and deleting it with its outbox files."""

from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from messages.models import Choice, Family, Message


def family_deleted(messenger: Any, session: Session, p: dict[str, Any]) -> None:
    addresses = [*p["emails"], *p["phones"]]
    query = select(Message).where(
        or_(Message.family_id == p["id"], Message.recipient.in_(addresses))
    )
    for message in session.scalars(query).all():
        sender = messenger.email if message.channel == "email" else messenger.text
        sender.delete(message.id)
        session.delete(message)
    for choice in session.scalars(select(Choice).where(Choice.family_id == p["id"])).all():
        session.delete(choice)
    family = session.get(Family, p["id"])
    if family:
        session.delete(family)
