"""Outbox, inbox and consumers against a real Postgres and a real NATS."""

import asyncio
import os
import socket
import threading
import time
from urllib.parse import urlsplit

import nats
import pytest
from nats.js.errors import NotFoundError
from sqlalchemy import select, text

from songthrush_common import consumer, outbox, testing
from songthrush_common.consumer import Subscription
from songthrush_common.events import STREAM, subject_for
from songthrush_common.worker import EventWorker

NATS_URL = os.environ["TEST_NATS_URL"]


class Proxy:
    """A TCP door in front of NATS: closed means NATS is unreachable."""

    def __init__(self, target_url: str) -> None:
        target = urlsplit(target_url)
        self.target = (target.hostname, target.port)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.url = f"nats://127.0.0.1:{self.port}"
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True).start()
        self._server = None
        self._writers = set()

    def _call(self, coroutine):
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout=5)

    async def _pipe(self, reader, writer):
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        except OSError:
            pass
        finally:
            writer.close()

    async def _accept(self, reader, writer):
        upstream_reader, upstream_writer = await asyncio.open_connection(*self.target)
        self._writers |= {writer, upstream_writer}
        await asyncio.gather(
            self._pipe(reader, upstream_writer), self._pipe(upstream_reader, writer)
        )

    async def _open(self):
        self._server = await asyncio.start_server(self._accept, "127.0.0.1", self.port)

    async def _close(self):
        if self._server is None:
            return
        self._server.close()
        for writer in self._writers:
            writer.close()
        self._writers.clear()
        self._server = None

    def open(self):
        self._call(self._open())

    def close(self):
        self._call(self._close())

    def shutdown(self):
        self.close()
        self._loop.call_soon_threadsafe(self._loop.stop)


@pytest.fixture(autouse=True)
def fresh_stream():
    async def delete():
        connection = await nats.connect(NATS_URL)
        try:
            await connection.jetstream().delete_stream(STREAM)
        except NotFoundError:
            pass
        await connection.close()

    asyncio.run(delete())


@pytest.fixture
def proxy():
    door = Proxy(NATS_URL)
    yield door
    door.shutdown()


@pytest.fixture
def workers():
    started: list[EventWorker] = []

    def start(*args) -> EventWorker:
        worker = EventWorker(*args)
        worker.start()
        started.append(worker)
        return worker

    yield start
    for worker in started:
        worker.stop()


def record(session, envelope):
    session.execute(text("INSERT INTO effects (note) VALUES (:n)"), {"n": envelope.data["n"]})


def effects(db) -> list[str]:
    with db.session() as session:
        return list(session.scalars(text("SELECT note FROM effects ORDER BY id")))


def wait_until(condition, timeout: float = 20) -> None:
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "condition not met in time"
        time.sleep(0.05)


def unpublished(db) -> int:
    with db.session() as session:
        return len(
            session.scalars(
                select(outbox.OutboxMessage).where(outbox.OutboxMessage.published_at.is_(None))
            ).all()
        )


def publish(db, n: str, event_type: str = "test.happened") -> None:
    with db.session() as session:
        outbox.publish(session, event_type, {"n": n})


def test_rolled_back_change_publishes_nothing(db):
    with pytest.raises(RuntimeError):
        with db.session() as session:
            outbox.publish(session, "test.happened", {"n": "never"})
            raise RuntimeError("change failed")
    assert testing.published(db) == []


def test_delivered_once_nats_is_reachable(db, proxy, workers):
    publish(db, "before start")  # NATS is unreachable: the change still commits
    workers(db, proxy.url, "one", [Subscription("test.happened", record)])
    time.sleep(1.5)
    assert unpublished(db) == 1 and effects(db) == []

    proxy.open()
    wait_until(lambda: effects(db) == ["before start"])

    proxy.close()  # NATS goes away while running
    time.sleep(0.5)
    publish(db, "during outage")
    time.sleep(1.5)
    assert unpublished(db) == 1

    proxy.open()
    wait_until(lambda: len(effects(db)) == 2)
    time.sleep(1.5)
    assert effects(db) == ["before start", "during outage"]
    assert unpublished(db) == 0


def test_duplicate_delivery_is_handled_once(db, workers):
    message = testing.envelope("test.happened", {"n": "once"})

    async def send_twice():
        connection = await nats.connect(NATS_URL)
        js = connection.jetstream()
        from songthrush_common.events import ensure_stream

        await ensure_stream(js)
        # No Nats-Msg-Id: the stream keeps both copies, so the inbox has to catch it.
        for _ in range(2):
            await js.publish(subject_for(message.type), message.to_bytes())
        await connection.close()

    asyncio.run(send_twice())
    workers(db, NATS_URL, "two", [Subscription("test.happened", record)])
    wait_until(lambda: effects(db) == ["once"])
    publish(db, "after")
    wait_until(lambda: "after" in effects(db))
    assert effects(db) == ["once", "after"]


def test_the_stream_drops_a_republished_event(db):
    async def run() -> int:
        connection = await nats.connect(NATS_URL)
        js = connection.jetstream()
        from songthrush_common.events import ensure_stream

        await ensure_stream(js)
        publish(db, "x")
        await outbox.publish_pending(db, js)
        with db.session() as session:  # as if the service died before marking the row
            session.execute(text("UPDATE outbox SET published_at = NULL"))
        await outbox.publish_pending(db, js)
        info = await js.stream_info(STREAM)
        await connection.close()
        return info.state.messages

    assert asyncio.run(run()) == 1


def test_failing_handler_is_retried_until_it_succeeds(db, workers):
    attempts = []

    def flaky(session, envelope):
        record(session, envelope)  # rolled back with the failure
        attempts.append(time.monotonic())
        if len(attempts) < 3:
            raise RuntimeError("not yet")

    workers(db, NATS_URL, "three", [Subscription("test.happened", flaky)])
    publish(db, "eventually")
    wait_until(lambda: len(attempts) == 3)
    wait_until(lambda: effects(db) == ["eventually"])
    time.sleep(1)
    assert len(attempts) == 3
    assert attempts[2] - attempts[1] > attempts[1] - attempts[0] > 0.5  # backing off


def test_events_published_before_the_consumer_existed_arrive(db, workers):
    publish(db, "early")
    workers(db, NATS_URL, "publisher")
    wait_until(lambda: unpublished(db) == 0)
    workers(db, NATS_URL, "late", [Subscription("test.happened", record)])
    wait_until(lambda: effects(db) == ["early"])


def test_retry_delay_grows_to_a_minute():
    assert [consumer.retry_delay(n) for n in (1, 2, 3, 6, 7, 8, 10_000)] == [
        1,
        2,
        4,
        32,
        60,
        60,
        60,
    ]


def test_durable_name():
    assert (
        consumer.durable_name("identity", "school.family_changed")
        == "identity--school_family_changed"
    )
