import json
import uuid
from datetime import UTC, date, datetime, time, timedelta

import httpx
import pytest
from sqlalchemy import text

from songthrush_common import auth, clock
from songthrush_common.client import ServiceClient, ServiceError
from songthrush_common.scheduler import Job, Scheduler, run_job

NOON = datetime(2026, 12, 3, 11, 0, tzinfo=UTC)  # 12:00 in Prague


def test_clock_can_be_set_and_moved():
    with clock.freeze(NOON):
        assert clock.now() == NOON
        clock.advance(timedelta(minutes=5))
        assert clock.now() == NOON + timedelta(minutes=5)
    assert clock.now() != NOON
    with pytest.raises(ValueError):
        clock.set_now(datetime(2026, 1, 1))


def test_today_is_the_prague_date():
    with clock.freeze(datetime(2026, 12, 3, 23, 30, tzinfo=UTC)):
        assert clock.today() == date(2026, 12, 4)


def note(text_: str):
    return lambda session: session.execute(
        text("INSERT INTO effects (note) VALUES (:n)"), {"n": text_}
    )


def notes(db) -> list[str]:
    with db.session() as session:
        return list(session.scalars(text("SELECT note FROM effects ORDER BY id")))


def test_every_job_runs_on_its_interval(db):
    scheduler = Scheduler(db, [Job("tick", note("tick"), every=timedelta(minutes=10))])
    clock.set_now(NOON)
    assert scheduler.tick() == ["tick"]
    clock.advance(timedelta(minutes=9))
    assert scheduler.tick() == []
    clock.advance(timedelta(minutes=1))
    assert scheduler.tick() == ["tick"]
    assert notes(db) == ["tick", "tick"]


def test_daily_job_runs_once_a_day_at_prague_time(db):
    scheduler = Scheduler(db, [Job("daily", note("d"), daily_at=time(13, 0))])
    clock.set_now(NOON)
    assert scheduler.tick() == []
    clock.advance(timedelta(hours=1))
    assert scheduler.tick() == ["daily"]
    clock.advance(timedelta(hours=2))
    assert scheduler.tick() == []
    clock.advance(timedelta(hours=22))
    assert scheduler.tick() == ["daily"]


def test_job_needs_exactly_one_schedule():
    with pytest.raises(ValueError):
        Job("x", note("x"))
    with pytest.raises(ValueError):
        Job("x", note("x"), every=timedelta(1), daily_at=time(1))


def test_a_running_job_cannot_run_twice(db):
    inner = []
    job = Job("slow", lambda session: inner.append(run_job(db, job_again)), every=timedelta(1))
    job_again = Job("slow", note("second"), every=timedelta(1))
    assert run_job(db, job) is True
    assert inner == [False]
    assert notes(db) == []
    assert run_job(db, job_again) is True  # the lock was released


def test_failed_job_rolls_back_and_is_retried(db):
    attempts = []

    def flaky(session):
        note("flaky")(session)
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("first time")

    scheduler = Scheduler(db, [Job("flaky", flaky, every=timedelta(hours=1))])
    clock.set_now(NOON)
    assert scheduler.tick() == []
    assert notes(db) == []
    assert scheduler.tick() == []  # not at once
    clock.advance(timedelta(minutes=5))
    assert scheduler.tick() == ["flaky"]
    assert notes(db) == ["flaky"]


def test_service_client_sends_a_service_token(settings):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/internal/no":
            return httpx.Response(
                409, json={"code": "month_open", "message": "m", "params": {"n": 1}}
            )
        return httpx.Response(200, content=json.dumps({"id": str(uuid.uuid4())}))

    client = ServiceClient("http://school:8000", settings, transport=httpx.MockTransport(handler))
    assert "id" in client.post("/internal/yes", json={})
    claims = auth.verify_token(settings.internal_token_secret, seen[0].headers["X-Internal-Token"])
    assert (claims["role"], claims["sub"]) == ("service", "common")
    assert seen[0].headers["X-Requested-With"] == "songthrush"
    with pytest.raises(ServiceError) as error:
        client.get("/internal/no")
    assert (error.value.status, error.value.code, error.value.params) == (
        409,
        "month_open",
        {"n": 1},
    )
