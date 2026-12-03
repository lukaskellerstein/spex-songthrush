"""Transactional outbox: events are rows written with the change, published later."""

import asyncio
import uuid
from datetime import datetime

from pydantic_core import to_jsonable_python
from sqlalchemy import BigInteger, FetchedValue, or_, select, update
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


def _of_family(session: Session, family_id: uuid.UUID | str) -> list[OutboxMessage]:
    """The events that name the family: in `data.family_id` or `data.families[]`."""
    family = str(family_id)
    return list(
        session.scalars(
            select(OutboxMessage)
            .where(
                or_(
                    OutboxMessage.data["family_id"].astext == family,
                    OutboxMessage.data.contains({"families": [{"family_id": family}]}),
                )
            )
            .order_by(OutboxMessage.seq)
        )
    )


def family_events(
    session: Session, family_id: uuid.UUID | str, without: tuple[str, ...] = ()
) -> list[dict]:
    """The family's events for its export: no other family of `families[]`, and none of
    the data fields in `without`."""
    family = str(family_id)
    events = []
    for message in _of_family(session, family):
        data = {key: value for key, value in message.data.items() if key not in without}
        if "families" in data:
            data["families"] = [r for r in data["families"] if r["family_id"] == family]
        events.append(
            to_jsonable_python(
                {"type": message.type, "occurred_at": message.occurred_at, "data": data}
            )
        )
    return events


def forget_family(
    session: Session, family_id: uuid.UUID | str, keep: tuple[str, ...] = ()
) -> None:
    """Delete the family's events, except of the types in `keep`. An event of several
    families loses this one only, and goes when none is left."""
    family = str(family_id)
    for message in _of_family(session, family):
        if message.type in keep:
            continue
        if message.data.get("family_id") != family:
            others = [r for r in message.data["families"] if r["family_id"] != family]
            if others:
                message.data = {**message.data, "families": others}
                continue
        session.delete(message)
    session.flush()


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
