"""Inbox: the ids of handled events, written in the handler's transaction."""

import uuid
from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import clock
from .db import Base


class InboxMessage(Base):
    __tablename__ = "inbox"

    event_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    type: Mapped[str]
    processed_at: Mapped[datetime]


def claim(session: Session, event_id: uuid.UUID, event_type: str) -> bool:
    """True if this transaction is the one that handles the event."""
    inserted = session.execute(
        insert(InboxMessage)
        .values(event_id=event_id, type=event_type, processed_at=clock.now())
        .on_conflict_do_nothing(index_elements=[InboxMessage.event_id])
        .returning(InboxMessage.event_id)
    )
    return inserted.first() is not None
