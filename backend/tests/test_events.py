import pytest
from sqlalchemy import select

from st_common import events
from st_common.db import Database


@pytest.fixture
def db(pg_url):
    return Database.fresh(pg_url("common"), None)


def test_duplicate_delivery_is_applied_once(db):
    seen = []
    handlers = {"x": lambda s, p: seen.append(p["n"])}
    events.dispatch(db, handlers, "e1", "x", {"n": 1})
    events.dispatch(db, handlers, "e1", "x", {"n": 1})
    assert seen == [1]


def test_failing_handler_leaves_nothing_behind_and_can_be_retried(db):
    def boom(s, p):
        events.emit(s, "y", {})
        raise RuntimeError("no")

    with pytest.raises(RuntimeError):
        events.dispatch(db, {"x": boom}, "e2", "x", {})
    with db.session() as s:
        assert s.scalars(select(events.Outbox)).all() == []
        assert s.get(events.Processed, "e2") is None


def test_emitted_event_is_stored_only_when_the_transaction_commits(db):
    with pytest.raises(RuntimeError):
        with db.session() as s:
            events.emit(s, "a", {"k": 1})
            raise RuntimeError
    with db.session() as s:
        events.emit(s, "b", {"k": 2})
    with db.session() as s:
        assert [(e.type, e.payload) for e in s.scalars(select(events.Outbox))] == [("b", {"k": 2})]
