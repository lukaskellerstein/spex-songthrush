"""Events between services: transactional outbox, JetStream, request and reply (research R5)."""

import asyncio
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import nats
from nats.aio.client import Client
from nats.js import JetStreamContext
from nats.js.api import ConsumerConfig, RetentionPolicy, StorageType, StreamConfig
from nats.js.errors import NotFoundError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from common import clock
from common.db import Database
from common.models import Shared
from common.web import ApiError

log = logging.getLogger("songthrush.events")

THIRTY_DAYS = 30 * 24 * 3600
ONE_HOUR = 3600
TOO_FAR_BEHIND = timedelta(days=1)
# Events carrying a sign-in link live in their own short-lived stream (research R18).
SHORT_LIVED = {"signin_link_requested"}


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    occurred_at: str
    data: dict[str, Any]


Handler = Callable[[Session, Event], None]


def subject_for(service: str, name: str, prefix: str = "songthrush") -> str:
    lane = "short" if name in SHORT_LIVED else "event"
    return f"{prefix}.{lane}.{service}.{name}.v1"


def publish(
    session: Session,
    shared: Shared,
    name: str,
    data: dict[str, Any],
    *,
    object_key: str | None = None,
) -> None:
    """Stores the event in the caller's transaction; the relay sends it after the commit."""
    session.execute(
        shared.outbox.insert().values(
            id=uuid.uuid4(),
            name=name,
            data=json.loads(json.dumps(data, default=str)),
            object_key=object_key,
            occurred_at=clock.now(),
        )
    )


def handle_once(
    db: Database, shared: Shared, consumer: str, message: dict[str, Any], handler: Handler
) -> None:
    """Runs the handler at most once per event; older versions of an object are ignored."""
    event = Event(message["id"], message["name"], message["occurred_at"], message["data"])
    with db.transaction() as session:
        first = session.execute(
            insert(shared.processed)
            .values(id=f"{consumer}:{event.id}", processed_at=clock.now())
            .on_conflict_do_nothing()
            .returning(shared.processed.c.id)
        ).first()
        if first is None:
            return
        key, version = message.get("object_key"), message.get("version")
        if key and version is not None:
            full_key = f"{consumer}:{key}"
            known = session.execute(
                select(shared.versions.c.version).where(shared.versions.c.object_key == full_key)
            ).scalar()
            if known is not None and known >= version:
                return
            session.execute(
                insert(shared.versions)
                .values(object_key=full_key, version=version)
                .on_conflict_do_update(index_elements=["object_key"], set_={"version": version})
            )
        handler(session, event)


class Bus:
    def __init__(
        self,
        service: str,
        db: Database,
        shared: Shared,
        url: str,
        prefix: str = "songthrush",
    ) -> None:
        self.service, self.db, self.shared, self.url, self.prefix = service, db, shared, url, prefix
        self.handlers: dict[str, Handler] = {}
        self.repliers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self.after_send: dict[str, Callable[[Session, int], None]] = {}
        self.before_send: dict[str, Callable[[dict[str, Any]], None]] = {}
        self._client: Client | None = None
        self._js: JetStreamContext | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._tasks: list[asyncio.Task[None]] = []
        self._subscriptions: list[Any] = []

    # Registration. A key is "<publishing service>.<event name>".
    def on(self, key: str) -> Callable[[Handler], Handler]:
        def register(handler: Handler) -> Handler:
            self.handlers[key] = handler
            return handler

        return register

    def reply(self, name: str):
        def register(function: Callable[[dict[str, Any]], dict[str, Any]]):
            self.repliers[name] = function
            return function

        return register

    def _stream(self, lane: str) -> str:
        return f"{self.prefix}-{lane}".upper().replace(".", "-")

    async def _ensure_streams(self) -> None:
        assert self._js
        for lane, age in (("event", THIRTY_DAYS), ("short", ONE_HOUR)):
            config = StreamConfig(
                name=self._stream(lane),
                subjects=[f"{self.prefix}.{lane}.>"],
                retention=RetentionPolicy.LIMITS,
                storage=StorageType.FILE,
                max_age=age,
            )
            try:
                await self._js.stream_info(self._stream(lane))
            except NotFoundError:
                await self._js.add_stream(config)

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._client = await nats.connect(self.url, max_reconnect_attempts=-1)
        self._js = self._client.jetstream()
        await self._ensure_streams()
        for key, handler in self.handlers.items():
            self._tasks.append(asyncio.create_task(self._consume(key, handler)))
        for name, function in self.repliers.items():
            await self._client.subscribe(
                f"{self.prefix}.rpc.{self.service}.{name}",
                queue=self.service,
                cb=self._answer(function),
            )
        self._tasks.append(asyncio.create_task(self._relay()))

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        if self._client:
            await self._client.close()

    async def _consume(self, key: str, handler: Handler) -> None:
        assert self._js
        publisher, name = key.split(".", 1)
        durable = f"{self.service}-{publisher}-{name}"
        subject = subject_for(publisher, name, self.prefix)
        subscription = await self._js.pull_subscribe(
            subject,
            durable=durable,
            stream=self._stream("short" if name in SHORT_LIVED else "event"),
            config=ConsumerConfig(ack_wait=60),
        )
        self._subscriptions.append(subscription)
        while True:
            try:
                messages = await subscription.fetch(20, timeout=1)
            except TimeoutError:
                continue
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("fetch failed for %s", durable)
                await asyncio.sleep(1)
                continue
            for message in messages:
                try:
                    body = json.loads(message.data)
                    await asyncio.to_thread(
                        handle_once, self.db, self.shared, durable, body, handler
                    )
                    await message.ack()
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    # The type only: the message may hold personal data.
                    log.error("handler %s failed: %s", durable, type(error).__name__)
                    await message.nak(delay=2)

    def _answer(self, function: Callable[[dict[str, Any]], dict[str, Any]]):
        async def callback(message) -> None:
            try:
                request = json.loads(message.data)
                body: dict[str, Any] = {"ok": await asyncio.to_thread(function, request)}
            except ApiError as error:
                body = {"error": [error.status, error.code, error.details]}
            except Exception as error:
                log.error("request failed: %s", type(error).__name__)
                body = {"error": [503, "service_unavailable", {}]}
            await message.respond(json.dumps(body, default=str).encode())

        return callback

    def request(self, service: str, name: str, data: dict[str, Any], timeout: float = 10) -> Any:
        """Called from a worker thread. Raises 503 if no answer comes."""
        if not self._client or not self._loop:
            raise ApiError(503, "service_unavailable", service=service)
        future = asyncio.run_coroutine_threadsafe(
            self._client.request(
                f"{self.prefix}.rpc.{service}.{name}",
                json.dumps(data, default=str).encode(),
                timeout=timeout,
            ),
            self._loop,
        )
        try:
            body = json.loads(future.result(timeout + 1).data)
        except Exception as error:
            raise ApiError(503, "service_unavailable", service=service) from error
        if "error" in body:
            status, code, details = body["error"]
            raise ApiError(status, code, **details)
        return body["ok"]

    async def send_pending(self) -> int:
        """Publishes stored events in order. The event id makes a repeat harmless."""
        assert self._js
        outbox = self.shared.outbox

        def load() -> list[Any]:
            with self.db.transaction() as session:
                query = (
                    select(outbox).where(outbox.c.sent_at.is_(None)).order_by(outbox.c.seq)
                ).limit(100)
                return list(session.execute(query).mappings())

        rows = await asyncio.to_thread(load)
        for row in rows:
            body = {
                "id": str(row["id"]),
                "name": row["name"],
                "occurred_at": row["occurred_at"].isoformat(),
                "data": row["data"],
                "object_key": row["object_key"],
                "version": row["seq"],
            }
            if hook := self.before_send.get(row["name"]):
                await asyncio.to_thread(hook, body)
            await self._js.publish(
                subject_for(self.service, row["name"], self.prefix),
                json.dumps(body).encode(),
                headers={"Nats-Msg-Id": str(row["id"])},
            )
            await asyncio.to_thread(self._mark_sent, row["seq"], row["name"])
        return len(rows)

    def _mark_sent(self, seq: int, name: str) -> None:
        outbox = self.shared.outbox
        with self.db.transaction() as session:
            session.execute(outbox.update().where(outbox.c.seq == seq).values(sent_at=clock.now()))
            if hook := self.after_send.get(name):
                hook(session, seq)

    def purge(self) -> None:
        """Sent rows are kept 7 days (research R18)."""
        outbox = self.shared.outbox
        with self.db.transaction() as session:
            session.execute(
                outbox.delete().where(outbox.c.sent_at < clock.now() - timedelta(days=7))
            )

    async def _relay(self) -> None:
        while True:
            try:
                if not await self.send_pending():
                    await asyncio.sleep(0.3)
            except asyncio.CancelledError:
                raise
            except Exception as error:
                log.error("relay failed: %s", type(error).__name__)
                await asyncio.sleep(2)

    async def lagging(self) -> list[str]:
        """Consumers of any service whose oldest unhandled event is over a day old (R18).

        Asked of NATS, so that a service that is down is reported by the others.
        """
        assert self._js
        behind = []
        for lane in ("event", "short"):
            stream = self._stream(lane)
            for info in await self._js.consumers_info(stream):
                if not (info.num_pending or info.num_ack_pending):
                    continue
                done = info.ack_floor.stream_seq if info.ack_floor else 0
                try:
                    message = await self._js.get_msg(
                        stream, seq=done + 1, subject=info.config.filter_subject, next=True
                    )
                except NotFoundError:
                    continue
                occurred = datetime.fromisoformat(json.loads(message.data or b"{}")["occurred_at"])
                if clock.now() - occurred > TOO_FAR_BEHIND:
                    behind.append(info.name)
        return sorted(behind)

    async def pending(self) -> int:
        """Unsent events plus events this service has not yet handled."""

        def unsent() -> int:
            outbox = self.shared.outbox
            with self.db.transaction() as session:
                return len(
                    session.execute(select(outbox.c.seq).where(outbox.c.sent_at.is_(None))).all()
                )

        total = await asyncio.to_thread(unsent)
        for subscription in self._subscriptions:
            info = await subscription.consumer_info()
            total += info.num_pending + info.num_ack_pending
        return total
