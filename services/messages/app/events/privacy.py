"""What messages keeps about a family, including the files it wrote (FR-044)."""

import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.adapters.email import safe_key
from app.db.models import ContactCopy, Message, Preference
from common import clock
from common.db import Database
from common.events import Event

# Messages not tied to a family (sign-in links of people who never joined).
LOOSE_KEPT = timedelta(days=365)


def exporter(db: Database):
    def export_family(data: dict[str, Any]) -> dict[str, Any]:
        family_id = uuid.UUID(data["family_id"])
        with db.transaction() as session:
            preferences = session.scalars(
                select(Preference).where(Preference.family_id == family_id)
            )
            return {
                "choices": {p.topic: p.on for p in preferences},
                "messages": [
                    {
                        "channel": m.channel,
                        "to": m.recipient,
                        "subject": m.subject,
                        "text": m.body,
                        "state": m.state,
                        "at": m.created_at.isoformat(),
                    }
                    for m in session.scalars(
                        select(Message)
                        .where(Message.family_id == family_id)
                        .order_by(Message.created_at)
                    )
                ],
            }

    return export_family


def _remove(session: Session, messages: list[Message], outbox: str) -> None:
    for message in messages:
        folder = Path(outbox) / message.channel
        suffix = ".eml" if message.channel == "email" else ".txt"
        for file in folder.glob(f"*_{safe_key(message.key)}{suffix}"):
            file.unlink(missing_ok=True)
        session.delete(message)


def family_erased(outbox: str):
    def handler(session: Session, event: Event) -> None:
        family_id = uuid.UUID(event.data["family_id"])
        family = session.get(ContactCopy, family_id)
        addresses = [c["email"] for c in family.contacts] if family else []
        query = select(Message).where(
            or_(Message.family_id == family_id, Message.recipient.in_(addresses))
        )
        _remove(session, list(session.scalars(query)), outbox)
        session.execute(delete(Preference).where(Preference.family_id == family_id))
        session.execute(delete(ContactCopy).where(ContactCopy.family_id == family_id))

    return handler


def purge(session: Session, outbox: str) -> None:
    query = select(Message).where(
        Message.family_id.is_(None), Message.created_at < clock.now() - LOOSE_KEPT
    )
    _remove(session, list(session.scalars(query)), outbox)
