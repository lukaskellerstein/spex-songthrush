"""The real bus. Needs a NATS with JetStream (TEST_NATS); skipped without one."""
import asyncio
import os
import socket
from urllib.parse import urlparse

import pytest

from st_common import events
from st_common.db import Database

URL = os.environ.get("TEST_NATS", "nats://127.0.0.1:54222")


def reachable() -> bool:
    try:
        socket.create_connection((urlparse(URL).hostname, urlparse(URL).port), timeout=0.5).close()
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not reachable(), reason="no NATS at TEST_NATS")


async def until(condition, seconds=40):
    for _ in range(seconds * 10):
        if condition():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("event did not arrive")


def send(db, n):
    with db.session() as s:
        events.emit(s, "test.ping", {"n": n})


def test_events_arrive_in_order_are_retried_and_survive_a_lost_stream(pg_url):
    db = Database.fresh(pg_url("bus"), None)
    seen, failures = [], []

    def handle(s, p):
        if p["n"] == 2 and not failures:
            failures.append(1)
            raise RuntimeError("first try fails")
        seen.append(p["n"])

    async def scenario():
        import nats

        admin = await nats.connect(URL)
        try:
            await admin.jetstream().delete_stream(events.STREAM)
        except Exception:
            pass
        bus = asyncio.create_task(events.run_bus(db, "tester", {"test.ping": handle}, URL))
        try:
            for n in (1, 2, 3):
                send(db, n)
            await until(lambda: len(seen) == 3)
            assert seen == [1, 2, 3]
            await admin.jetstream().delete_stream(events.STREAM)  # as after a restore
            send(db, 4)
            await until(lambda: seen[-1:] == [4])
        finally:
            bus.cancel()
            await admin.close()

    asyncio.run(scenario())
