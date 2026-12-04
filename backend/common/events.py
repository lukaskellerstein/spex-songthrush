"""Events between services.

A service writes an event into its outbox in the same transaction as its data. The relay
sends it later. A receiver stores the event id with its own change, so a repeat does nothing.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    delete,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.orm import Session

from common.db import Sessions

log = logging.getLogger("events")

metadata = MetaData()
outbox = Table(
    "outbox",
    metadata,
    Column("seq", Integer, primary_key=True, autoincrement=True),
    Column("id", String(36), nullable=False, unique=True),
    Column("type", String(100), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("sent_at", DateTime(timezone=True)),
)
processed = Table(
    "processed_events",
    metadata,
    Column("event_id", String(36), primary_key=True),
    Column("processed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)

Handler = Callable[[Session, dict[str, Any]], None]
Receiver = Callable[[bytes], Awaitable[None]]


def publish(session: Session, type_: str, payload: dict[str, Any]) -> str:
    """Queue an event. It is sent only if the surrounding transaction commits."""
    event_id = str(uuid.uuid4())
    session.execute(insert(outbox).values(id=event_id, type=type_, payload=payload))
    return event_id


class Bus(Protocol):
    async def publish(self, type_: str, event_id: str, data: bytes) -> None: ...
    async def consume(self, durable: str, receiver: Receiver) -> None: ...
    async def close(self) -> None: ...


KEEP_SENT = timedelta(days=30)


def forget_sent(session: Session) -> None:
    """Event payloads hold personal data: sent ones are dropped after 30 days."""
    limit = datetime.now(UTC) - KEEP_SENT
    session.execute(delete(outbox).where(outbox.c.sent_at < limit))


async def relay_once(sessions: Sessions, bus: Bus) -> int:
    """Send waiting events in order. Stops at the first failure and keeps the rest."""
    with sessions() as session:
        rows = session.execute(
            select(outbox).where(outbox.c.sent_at.is_(None)).order_by(outbox.c.seq).limit(100)
        ).all()
    sent = 0
    for row in rows:
        data = json.dumps({"id": row.id, "type": row.type, "payload": row.payload}).encode()
        await bus.publish(row.type, row.id, data)
        with sessions.begin() as session:
            done = update(outbox).where(outbox.c.seq == row.seq)
            session.execute(done.values(sent_at=func.now()))
        sent += 1
    return sent


def apply_event(sessions: Sessions, data: bytes, handlers: dict[str, Handler]) -> bool:
    """Apply one received event once. Returns False for a repeat or an unused type."""
    event = json.loads(data)
    handler = handlers.get(event["type"])
    if handler is None:
        return False
    with sessions.begin() as session:
        seen = session.execute(
            select(processed.c.event_id).where(processed.c.event_id == event["id"])
        ).first()
        if seen:
            return False
        handler(session, {**event["payload"], "_event_id": event["id"]})
        session.execute(insert(processed).values(event_id=event["id"]))
    return True


class MemoryBus:
    """A bus in memory, for tests. It keeps every event, as the real stream does."""

    def __init__(self) -> None:
        self.up = True
        self.log: list[tuple[str, bytes]] = []
        self._cursor: dict[str, int] = {}

    async def publish(self, type_: str, event_id: str, data: bytes) -> None:
        if not self.up:
            raise ConnectionError("bus is down")
        self.log.append((event_id, data))

    async def consume(self, durable: str, receiver: Receiver) -> None:
        """Deliver everything the consumer has not acknowledged yet, then return."""
        while self.up and self._cursor.get(durable, 0) < len(self.log):
            index = self._cursor.get(durable, 0)
            await receiver(self.log[index][1])
            self._cursor[durable] = index + 1

    def redeliver(self, durable: str) -> None:
        self._cursor[durable] = 0

    async def close(self) -> None:
        return None


class NatsBus:
    """NATS JetStream. The stream is on disk, so a receiver that is down misses nothing."""

    STREAM = "EVENTS"

    def __init__(self, url: str) -> None:
        self.url = url
        self._nc: Any = None
        self._js: Any = None
        self._lock = asyncio.Lock()

    async def _connect(self) -> Any:
        import nats
        from nats.js.errors import NotFoundError

        async with self._lock:
            if self._nc is None or self._nc.is_closed:
                self._nc = await nats.connect(
                    self.url, connect_timeout=2, max_reconnect_attempts=-1
                )
                self._js = None
            if self._js is None:
                js = self._nc.jetstream()
                try:
                    await js.stream_info(self.STREAM)
                except NotFoundError:
                    await js.add_stream(
                        name=self.STREAM, subjects=["events.>"],
                        max_age=KEEP_SENT.total_seconds(),
                    )
                self._js = js
        return self._js

    async def publish(self, type_: str, event_id: str, data: bytes) -> None:
        js = await self._connect()
        await js.publish(f"events.{type_}", data, headers={"Nats-Msg-Id": event_id}, timeout=5)

    async def consume(self, durable: str, receiver: Receiver) -> None:
        """Run until cancelled. One event at a time, so the order is kept."""
        from nats.errors import TimeoutError as NatsTimeout
        from nats.js.api import ConsumerConfig

        js = await self._connect()
        sub = await js.pull_subscribe(
            "events.>",
            durable=durable,
            stream=self.STREAM,
            config=ConsumerConfig(max_ack_pending=1, ack_wait=30),
        )
        while True:
            try:
                messages = await sub.fetch(1, timeout=5)
            except (NatsTimeout, TimeoutError):
                continue
            for message in messages:
                try:
                    await receiver(message.data)
                except Exception:
                    log.exception("event failed; it will be delivered again")
                    await message.nak(delay=5)
                else:
                    await message.ack()

    async def close(self) -> None:
        if self._nc is not None:
            await self._nc.close()


async def run_relay(sessions: Sessions, bus: Bus, interval: float = 0.5) -> None:
    while True:
        try:
            await relay_once(sessions, bus)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log.warning("events not sent yet: %s", error)
            await asyncio.sleep(2)
        await asyncio.sleep(interval)


async def run_consumer(
    sessions: Sessions, bus: Bus, durable: str, handlers: dict[str, Handler]
) -> None:
    async def receiver(data: bytes) -> None:
        await asyncio.to_thread(apply_event, sessions, data, handlers)

    while True:
        try:
            await bus.consume(durable, receiver)
            await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log.warning("cannot receive events yet: %s", error)
            await asyncio.sleep(2)
