"""Events between services, over NATS JetStream.

A service writes an event into its own `outbox` table in the same transaction as the
change (so an event is never lost and never sent for a change that failed). A background
task publishes the outbox. Each consumer keeps the ids it has handled in
`processed_events`, so a redelivery does nothing. A consumer handles one event at a time,
in the order of the stream; an event that fails is retried until it succeeds.
"""
import asyncio
import json
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import nats
from nats.js.api import ConsumerConfig, StreamConfig
from nats.js.errors import BadRequestError
from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session

from .db import session, table

STREAM = "SONGTHRUSH"
SUBJECT = "st."
log = logging.getLogger("events")

Handler = Callable[[Session, dict, str], None]  # (db, data, event_id)


def publish(db: Session, type: str, data: dict) -> str:
    """Queue an event; it leaves when the transaction commits."""
    event_id = str(uuid.uuid4())
    db.execute(insert(table("outbox")).values(event_id=event_id, type=type, data=data))
    return event_id


def handle(handlers: dict[str, Handler], type: str, event_id: str, data: dict) -> None:
    """Apply one event once."""
    processed = table("processed_events")
    handler = handlers.get(type)
    with session() as db:
        if db.execute(select(processed).where(processed.c.event_id == event_id)).first():
            return
        if type == "identity.account.status":
            _revocation(db, data)
        if handler:
            handler(db, data, event_id)
        db.execute(insert(processed).values(event_id=event_id))
        db.commit()


def _revocation(db: Session, data: dict) -> None:
    revoked = table("revoked_accounts")
    db.execute(delete(revoked).where(revoked.c.account_id == data["id"]))
    if not data["active"]:
        db.execute(insert(revoked).values(account_id=data["id"]))


def _pending() -> list[tuple]:
    outbox = table("outbox")
    with session() as db:
        return db.execute(
            select(outbox.c.seq, outbox.c.event_id, outbox.c.type, outbox.c.data)
            .where(outbox.c.published_at.is_(None)).order_by(outbox.c.seq).limit(100)
        ).all()


def _published(seq: int) -> None:
    outbox = table("outbox")
    with session() as db:
        db.execute(update(outbox).where(outbox.c.seq == seq).values(published_at=datetime.now(UTC)))
        db.commit()


def purge_old() -> None:
    """Events carry personal data; do not keep delivered ones longer than needed."""
    outbox, processed = table("outbox"), table("processed_events")
    with session() as db:
        db.execute(delete(outbox).where(outbox.c.published_at < datetime.now(UTC) - timedelta(days=7)))
        db.execute(delete(processed).where(processed.c.processed_at < datetime.now(UTC) - timedelta(days=90)))
        db.commit()


class Bus:
    def __init__(self, service: str, url: str, handlers: dict[str, Handler]):
        self.service, self.url, self.handlers = service, url, handlers
        self.tasks: list[asyncio.Task] = []
        self.nc = None
        self.stopping = False

    async def start(self) -> None:
        self.nc = await nats.connect(self.url, max_reconnect_attempts=-1)
        self.js = self.nc.jetstream()
        try:
            await self.js.add_stream(StreamConfig(name=STREAM, subjects=[SUBJECT + ">"], max_age=30 * 24 * 3600))
        except BadRequestError:
            pass  # another service made it
        self.tasks = [asyncio.create_task(self._publisher()), asyncio.create_task(self._consumer())]

    async def stop(self) -> None:
        # Let the event in hand finish; the loops end at their next turn.
        self.stopping = True
        if self.tasks:
            _, late = await asyncio.wait(self.tasks, timeout=8)
            for task in late:
                task.cancel()
        if self.nc:
            await self.nc.close()

    async def _publisher(self) -> None:
        while not self.stopping:
            try:
                rows = await asyncio.to_thread(_pending)
                for seq, event_id, type, data in rows:
                    await self.js.publish(
                        SUBJECT + type, json.dumps(data).encode(), headers={"Nats-Msg-Id": event_id}
                    )
                    await asyncio.to_thread(_published, seq)
                if not rows:
                    await asyncio.sleep(0.3)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("publishing failed; trying again")
                await asyncio.sleep(2)

    async def _consumer(self) -> None:
        # Every service listens for account status, so that a removed account is locked out.
        types = sorted(set(self.handlers) | {"identity.account.status"})
        subscription = None
        while not self.stopping:
            try:
                if subscription is None:
                    subscription = await self.js.pull_subscribe(
                        "", durable=self.service, stream=STREAM,
                        config=ConsumerConfig(
                            filter_subjects=[SUBJECT + t for t in types], max_ack_pending=1, ack_wait=60,
                        ),
                    )
                try:
                    messages = await subscription.fetch(1, timeout=2)
                except nats.errors.TimeoutError:
                    continue
                for message in messages:
                    type = message.subject.removeprefix(SUBJECT)
                    event_id = message.headers["Nats-Msg-Id"]
                    try:
                        await asyncio.to_thread(handle, self.handlers, type, event_id, json.loads(message.data))
                    except Exception:
                        log.exception("event %s %s failed; it will be tried again", type, event_id)
                        await message.nak(delay=5)
                    else:
                        await message.ack()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("consuming failed; trying again")
                subscription = None
                await asyncio.sleep(2)
