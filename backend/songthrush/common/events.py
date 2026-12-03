"""Events between services, over NATS JetStream.

`publish` saves the event in the same transaction as the change that caused it. The bus
sends saved events later, so a change and its event cannot drift apart. A consumer
records each event it handled, so a redelivered event changes nothing.
"""

import asyncio
import json
import logging
import uuid
from collections.abc import Callable, Mapping
from typing import Any

import nats
from nats.js.api import ConsumerConfig
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from songthrush.common import clock
from songthrush.common.models import InboxEvent, OutboxEvent

log = logging.getLogger("songthrush.events")

STREAM = "SONGTHRUSH"
SUBJECTS = "songthrush.>"
KEEP_SECONDS = 30 * 24 * 3600

# (database session, event id, data). Do not commit: the caller does.
Handler = Callable[[Session, str, dict[str, Any]], None]


def publish(db: Session, subject: str, data: dict[str, Any]) -> str:
    event_id = str(uuid.uuid4())
    db.add(OutboxEvent(id=event_id, subject=subject, payload=data, created_at=clock.now()))
    return event_id


def handle_once(
    sessions: sessionmaker[Session],
    consumer: str,
    event_id: str,
    data: dict[str, Any],
    handler: Handler,
) -> bool:
    """Run the handler unless this consumer has handled the event before."""
    with sessions.begin() as db:
        if db.get(InboxEvent, (consumer, event_id)):
            return False
        db.add(InboxEvent(consumer=consumer, event_id=event_id))
        db.flush()
        handler(db, event_id, data)
    return True


class Bus:
    def __init__(
        self,
        url: str,
        service: str,
        sessions: sessionmaker[Session],
        subscriptions: Mapping[str, Handler],
    ) -> None:
        self.url = url
        self.service = service
        self.sessions = sessions
        self.subscriptions = dict(subscriptions)
        self._client: Any = None
        self._subscribed: set[str] = set()
        self._tasks: list[asyncio.Task[None]] = []

    @property
    def ready(self) -> bool:
        return (
            self._client is not None
            and self._client.is_connected
            and self._subscribed == set(self.subscriptions)
        )

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._run())]

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        if self._client is not None:
            await self._client.close()

    async def _run(self) -> None:
        while True:
            try:
                self._client = await nats.connect(self.url, max_reconnect_attempts=-1)
                js = self._client.jetstream()
                await js.add_stream(name=STREAM, subjects=[SUBJECTS], max_age=KEEP_SECONDS)
                break
            except Exception:
                log.exception("cannot reach NATS, trying again")
                await asyncio.sleep(1)
        for subject, handler in self.subscriptions.items():
            self._tasks.append(asyncio.create_task(self._consume(js, subject, handler)))
        await self._relay(js)

    async def _relay(self, js: Any) -> None:
        while True:
            try:
                for event in await asyncio.to_thread(self._pending):
                    await js.publish(
                        event.subject,
                        json.dumps(event.payload).encode(),
                        headers={"Nats-Msg-Id": event.id},
                    )
                    await asyncio.to_thread(self._sent, event.id)
            except Exception:
                log.exception("could not publish, trying again")
            await asyncio.sleep(0.5)

    def _pending(self) -> list[OutboxEvent]:
        with self.sessions() as db:
            query = select(OutboxEvent).order_by(OutboxEvent.created_at).limit(100)
            return list(db.scalars(query))

    def _sent(self, event_id: str) -> None:
        with self.sessions.begin() as db:
            db.execute(delete(OutboxEvent).where(OutboxEvent.id == event_id))

    async def _consume(self, js: Any, subject: str, handler: Handler) -> None:
        consumer = f"{self.service}-{subject.replace('.', '-')}"
        while True:
            try:
                subscription = await js.pull_subscribe(
                    subject, durable=consumer, config=ConsumerConfig(ack_wait=30)
                )
                self._subscribed.add(subject)
                while True:
                    try:
                        messages = await subscription.fetch(10, timeout=2)
                    except TimeoutError:
                        continue
                    for message in messages:
                        await self._deliver(consumer, message, handler)
            except Exception:
                log.exception("consumer %s stopped, trying again", consumer)
                self._subscribed.discard(subject)
                await asyncio.sleep(1)

    async def _deliver(self, consumer: str, message: Any, handler: Handler) -> None:
        try:
            await asyncio.to_thread(
                handle_once,
                self.sessions,
                consumer,
                message.headers["Nats-Msg-Id"],
                json.loads(message.data),
                handler,
            )
        except Exception:
            log.exception("consumer %s could not handle an event", consumer)
            await message.nak(delay=5)
        else:
            await message.ack()
