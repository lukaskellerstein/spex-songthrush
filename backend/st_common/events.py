"""Events between services: transactional outbox -> NATS JetStream -> idempotent handlers.

A change and its event are committed together. The publisher sends outbox rows
in order; each service consumes the stream one message at a time and records the
event id in the same transaction as its effect.
"""
import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, String, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Database, InfraBase

log = logging.getLogger("events")
STREAM = "SONGTHRUSH"


class Outbox(InfraBase):
    __tablename__ = "event_outbox"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36))
    type: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Processed(InfraBase):
    __tablename__ = "event_processed"
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def emit(session: Session, type_: str, payload: dict) -> None:
    session.add(Outbox(event_id=str(uuid.uuid4()), type=type_, payload=json.loads(json.dumps(payload, default=str))))


def dispatch(db: Database, handlers: dict, event_id: str, type_: str, payload: dict) -> None:
    handler = handlers.get(type_)
    if handler is None:
        return
    with db.session() as s:
        added = s.execute(insert(Processed).values(event_id=event_id).on_conflict_do_nothing()
                          .returning(Processed.event_id)).first()
        if added:
            handler(s, payload)


def purge_old(session: Session, days: int = 30) -> None:
    """Event payloads hold personal data; sent rows are not kept for long."""
    limit = datetime.now(timezone.utc).timestamp() - days * 86400
    cutoff = datetime.fromtimestamp(limit, timezone.utc)
    session.execute(delete(Outbox).where(Outbox.sent_at.is_not(None), Outbox.created_at < cutoff))


async def _connect(nats_url: str):
    import nats
    from nats.js.api import StreamConfig

    nc = await nats.connect(nats_url, max_reconnect_attempts=-1)
    js = nc.jetstream()
    config = StreamConfig(name=STREAM, subjects=["events.>"], max_age=30 * 86400, duplicate_window=120)
    try:
        await js.add_stream(config)
    except Exception:
        await js.stream_info(STREAM)  # another service made it first
    return nc, js


def _unsent(db: Database) -> list[tuple]:
    with db.session() as s:
        rows = s.scalars(select(Outbox).where(Outbox.sent_at.is_(None)).order_by(Outbox.id).limit(100))
        return [(r.id, r.event_id, r.type, r.payload) for r in rows]


def _mark_sent(db: Database, row_id: int) -> None:
    with db.session() as s:
        s.get(Outbox, row_id).sent_at = datetime.now(timezone.utc)


async def _publish(db: Database, js) -> None:
    while True:
        rows = await asyncio.to_thread(_unsent, db)
        for row_id, event_id, type_, payload in rows:
            body = json.dumps({"id": event_id, "type": type_, "payload": payload}).encode()
            await js.publish(f"events.{type_}", body, headers={"Nats-Msg-Id": event_id})
            await asyncio.to_thread(_mark_sent, db, row_id)
        if not rows:
            await asyncio.sleep(0.3)


async def _consume(db: Database, js, name: str, handlers: dict) -> None:
    from nats.errors import TimeoutError as NatsTimeout
    from nats.js.api import ConsumerConfig

    sub = await js.pull_subscribe(
        "events.>", durable=name, stream=STREAM,
        config=ConsumerConfig(max_ack_pending=1, ack_wait=60),
    )
    while True:
        try:
            messages = await sub.fetch(1, timeout=5)
        except (NatsTimeout, asyncio.TimeoutError):
            await sub.consumer_info()  # raises if the consumer or stream is gone
            continue
        for msg in messages:
            try:
                event = json.loads(msg.data)
                await asyncio.to_thread(dispatch, db, handlers, event["id"], event["type"], event["payload"])
                await msg.ack()
            except Exception:
                log.exception("handling %s failed, will retry", msg.subject)
                await msg.nak(delay=5)


async def run_bus(db: Database, name: str, handlers: dict, nats_url: str) -> None:
    """Publish and consume; on any bus trouble start again, re-creating what is missing."""
    while True:
        nc, tasks = None, []
        try:
            nc, js = await _connect(nats_url)
            tasks = [asyncio.create_task(_publish(db, js)),
                     asyncio.create_task(_consume(db, js, name, handlers))]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
            for task in done:
                task.result()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("event bus failed, reconnecting")
        finally:
            for task in tasks:
                task.cancel()
            if nc is not None and not nc.is_closed:
                try:
                    await asyncio.wait_for(nc.close(), 2)
                except Exception:
                    pass
        await asyncio.sleep(2)
