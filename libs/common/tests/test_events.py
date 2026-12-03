import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import Column, String, Table, select

from common import clock, events, testing
from common.config import local_nats_url
from common.db import new_base
from common.models import Shared

pytestmark = pytest.mark.integration


def _service(prefix: str, name: str):
    base = new_base()
    shared = Shared(base)
    seen = Table("seen", base.metadata, Column("id", String, primary_key=True))
    db = testing.fresh_database(name, metadata=base.metadata)
    return events.Bus(name, db, shared, local_nats_url(), prefix), db, shared, seen


def _count(db, table) -> int:
    with db.transaction() as session:
        return len(session.execute(select(table)).all())


async def _wait(condition, seconds: float = 15) -> None:
    for _ in range(int(seconds / 0.1)):
        if condition():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("condition not reached")


def test_event_published_while_consumer_is_down_arrives_once():
    prefix = f"t{uuid.uuid4().hex[:8]}"
    sender, sender_db, sender_shared, _ = _service(prefix, "school")
    receiver, receiver_db, _, seen = _service(prefix, "billing")

    @receiver.on("school.thing_changed")
    def handle(session, event):
        session.execute(seen.insert().values(id=event.data["id"]))

    async def scenario() -> None:
        await sender.start()
        with sender_db.transaction() as session:
            events.publish(session, sender_shared, "thing_changed", {"id": "one"})
        await _wait(lambda: len(testing.published(sender_db, sender_shared)) == 1)
        await asyncio.sleep(1)
        await receiver.start()
        await _wait(lambda: _count(receiver_db, seen) == 1)
        # The same message again has no second effect.
        row = testing.published(sender_db, sender_shared)
        assert row == [{"id": "one"}]
        with sender_db.transaction() as session:
            session.execute(sender_shared.outbox.update().values(sent_at=None))
        await asyncio.sleep(2)
        assert _count(receiver_db, seen) == 1
        assert await receiver.pending() == 0
        await receiver.stop()
        await sender.stop()

    asyncio.run(scenario())


def test_redelivery_and_older_version_have_no_effect():
    base = new_base()
    shared = Shared(base)
    seen = Table("seen", base.metadata, Column("id", String, primary_key=True))
    db = testing.fresh_database("once", metadata=base.metadata)

    def handler(session, event):
        session.execute(seen.insert().values(id=event.data["id"]))

    testing.deliver(db, shared, handler, "x", {"id": "new"}, event_id="1", key="k", version=5)
    testing.deliver(db, shared, handler, "x", {"id": "new"}, event_id="1", key="k", version=5)
    testing.deliver(db, shared, handler, "x", {"id": "old"}, event_id="2", key="k", version=4)
    assert _count(db, seen) == 1


def test_rolled_back_transaction_publishes_nothing():
    base = new_base()
    shared = Shared(base)
    db = testing.fresh_database("rollback", metadata=base.metadata)
    with pytest.raises(RuntimeError):
        with db.transaction() as session:
            events.publish(session, shared, "thing_changed", {"id": "one"})
            raise RuntimeError
    assert testing.published(db, shared) == []


def test_request_and_reply_between_services():
    prefix = f"t{uuid.uuid4().hex[:8]}"
    school, *_ = _service(prefix, "school")
    billing, *_ = _service(prefix, "billing")

    @school.reply("double")
    def double(data):
        return {"value": data["value"] * 2}

    async def scenario() -> None:
        await school.start()
        await billing.start()
        answer = await asyncio.to_thread(billing.request, "school", "double", {"value": 21})
        assert answer == {"value": 42}
        await billing.stop()
        await school.stop()

    asyncio.run(scenario())


def test_a_consumer_more_than_a_day_behind_is_reported(monkeypatch):
    prefix = f"t{uuid.uuid4().hex[:8]}"
    sender, sender_db, sender_shared, _ = _service(prefix, "school")
    receiver, *_ = _service(prefix, "billing")

    @receiver.on("school.thing_changed")
    def handle(session, event):
        raise RuntimeError("broken")

    async def scenario() -> None:
        await sender.start()
        await receiver.start()
        await asyncio.sleep(0.5)
        with sender_db.transaction() as session:
            events.publish(session, sender_shared, "thing_changed", {"id": "one"})
        await _wait(lambda: len(testing.published(sender_db, sender_shared)) == 1)
        await asyncio.sleep(1)
        assert await sender.lagging() == []
        real = clock.now
        monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=1, minutes=1))
        assert await sender.lagging() == ["billing-school-thing_changed"]
        await receiver.stop()
        await sender.stop()

    asyncio.run(scenario())


def test_streams_forget_messages_after_30_days_and_sign_in_links_after_an_hour():
    prefix = f"t{uuid.uuid4().hex[:8]}"
    bus, *_ = _service(prefix, "identity")

    async def scenario() -> None:
        await bus.start()
        ages = [
            (await bus._js.stream_info(bus._stream(lane))).config.max_age
            for lane in ("event", "short")
        ]
        assert ages == [30 * 24 * 3600, 3600]
        await bus.stop()

    asyncio.run(scenario())
