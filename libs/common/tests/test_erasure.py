"""The tombstone, a family's events in the outbox, and clearing the stream."""

import asyncio
import os
import uuid

import nats
from nats.js.errors import NotFoundError

from songthrush_common import erasure, events, outbox, testing

NATS_URL = os.environ["TEST_NATS_URL"]
ONE, TWO = str(uuid.uuid4()), str(uuid.uuid4())


def ref(family: str, name: str) -> dict:
    return {"family_id": family, "student_name": name}


def publish(db) -> None:
    with db.session() as session:
        outbox.publish(session, "test.own", {"family_id": ONE, "url": "secret"})
        outbox.publish(session, "test.shared", {"families": [ref(ONE, "A"), ref(TWO, "B")]})
        outbox.publish(session, "test.alone", {"families": [ref(ONE, "A")]})
        outbox.publish(session, "test.kept", {"family_id": ONE})
        outbox.publish(session, "test.other", {"family_id": TWO})
        outbox.publish(session, "test.nobody", {"n": 1})


def test_the_events_of_a_family_name_no_other(db):
    publish(db)
    with db.session() as session:
        found = outbox.family_events(session, ONE, without=("url",))
    assert [(e["type"], e["data"]) for e in found] == [
        ("test.own", {"family_id": ONE}),
        ("test.shared", {"families": [ref(ONE, "A")]}),
        ("test.alone", {"families": [ref(ONE, "A")]}),
        ("test.kept", {"family_id": ONE}),
    ]


def test_forgetting_a_family_leaves_the_others(db):
    publish(db)
    for _ in range(2):
        with db.session() as session:
            outbox.forget_family(session, ONE, keep=("test.kept",))
        assert [(e.type, e.data) for e in testing.published(db)] == [
            ("test.shared", {"families": [ref(TWO, "B")]}),
            ("test.kept", {"family_id": ONE}),
            ("test.other", {"family_id": TWO}),
            ("test.nobody", {"n": 1}),
        ]


def test_a_family_is_marked_erased_once(db):
    with db.engine.begin() as connection:
        erasure.ErasedFamily.__table__.create(connection, checkfirst=True)
    with db.session() as session:
        assert not erasure.erased(session, ONE)
        erasure.mark_erased(session, ONE)
        erasure.mark_erased(session, uuid.UUID(ONE))
    with db.session() as session:
        assert erasure.erased(session, ONE) and not erasure.erased(session, TWO)


def test_messages_are_taken_out_of_the_stream(db):
    async def run():
        connection = await nats.connect(NATS_URL)
        js = connection.jetstream()
        try:
            await js.delete_stream(events.STREAM)
        except NotFoundError:
            pass
        assert await events.delete_messages(js, lambda envelope: True) == 0
        await events.ensure_stream(js)
        assert await events.delete_messages(js, lambda envelope: True) == 0
        publish(db)
        await outbox.publish_pending(db, js)

        def goes(envelope):
            return envelope.data.get("family_id") == ONE

        counts = [await events.delete_messages(js, goes) for _ in range(2)]
        left = []
        state = (await js.stream_info(events.STREAM)).state
        await events.delete_messages(js, lambda envelope: left.append(envelope.type))
        await connection.close()
        return counts, state.messages, left

    counts, remaining, left = asyncio.run(run())
    assert counts == [2, 0] and remaining == 4
    assert left == ["test.shared", "test.alone", "test.other", "test.nobody"]


def test_clearing_from_a_job_connects_by_itself(db):
    events.clear_stream(NATS_URL, lambda envelope: False)
