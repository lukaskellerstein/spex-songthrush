"""Transactional outbox: events are rows written with the change, published later."""

import asyncio
import uuid
from datetime import datetime

from pydantic_core import to_jsonable_python
from sqlalchemy import BigInteger, FetchedValue, select, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import clock
from .db import Base, Database
from .events import STREAM, Envelope, subject_for


class OutboxMessage(Base):
    __tablename__ = "outbox"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, server_default=FetchedValue())
    type: Mapped[str]
    data: Mapped[dict] = mapped_column(JSONB)
    occurred_at: Mapped[datetime]
    published_at: Mapped[datetime | None]


def publish(session: Session, event_type: str, data: dict) -> uuid.UUID:
    """Add an event to the caller's transaction. It is sent only if that commits."""
    message = OutboxMessage(
        id=uuid.uuid4(),
        type=event_type,
        data=to_jsonable_python(data),
        occurred_at=clock.now(),
    )
    session.add(message)
    return message.id


def _pending(db: Database, limit: int) -> list[Envelope]:
    with db.session() as session:
        rows = session.scalars(
            select(OutboxMessage)
            .where(OutboxMessage.published_at.is_(None))
            .order_by(OutboxMessage.seq)
            .limit(limit)
        )
        return [Envelope(row.id, row.type, row.occurred_at, row.data) for row in rows]


def _mark_published(db: Database, event_id: uuid.UUID) -> None:
    with db.session() as session:
        session.execute(
            update(OutboxMessage)
            .where(OutboxMessage.id == event_id)
            .values(published_at=clock.now())
        )


async def publish_pending(db: Database, js, limit: int = 100) -> int:
    """Send waiting events, oldest first. A row is marked only once the stream has it."""
    envelopes = await asyncio.to_thread(_pending, db, limit)
    for envelope in envelopes:
        await js.publish(
            subject_for(envelope.type),
            envelope.to_bytes(),
            stream=STREAM,
            headers={"Nats-Msg-Id": str(envelope.id)},
        )
        await asyncio.to_thread(_mark_published, db, envelope.id)
    return len(envelopes)
