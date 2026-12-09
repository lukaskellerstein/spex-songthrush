"""User story 4 and the personal data rules: who sees what, and for how long."""

import json
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.api.privacy import own_data
from app.db.models import Family, SummerSignup
from app.jobs import erasure
from app.jobs import summer as jobs
from common import clock, testing
from tests.camp import Camp, at
from tests.school import OFFICE

pytestmark = pytest.mark.integration


def test_the_office_sees_everything_and_the_teacher_only_who_is_coming(client, db):
    camp = Camp(client, db)
    course = camp.course()
    camp.book(course)
    (row,) = camp.detail(course)["bookings"]
    assert (row["age"] in (9, 10), row["amount"], row["state"]) == (True, 3000, "booked")
    assert row["contacts"][0]["email"]
    teacher = testing.headers("teacher", teacher_id=camp.school.teacher)
    (mine,) = client.get("/my/summer-teaching", headers=teacher).json()
    assert mine["children"][0]["name"] == "Dítě"
    assert set(mine["children"][0]["contacts"][0]) == {"email", "phone"}
    assert "3000" not in json.dumps(mine)
    other = testing.headers("teacher", teacher_id=camp.school.teacher_b)
    assert client.get("/my/summer-teaching", headers=other).json() == []
    _, parent, _ = camp.family()
    for path in (f"/summer/courses/{course}", "/summer/courses"):
        assert client.get(path, headers=parent).status_code == 403
        assert client.get(path, headers=teacher).status_code == 403


def test_bookings_are_in_the_familys_download(client, db):
    camp = Camp(client, db)
    course = camp.course()
    _, _, family = camp.book(course)
    with db.transaction() as session:
        (found,) = own_data(session, uuid.UUID(family))["summer"]
    assert (found["amount"], found["state"], found["course"]) == (3000, "booked", "Letní kurz")


def test_a_family_that_only_came_for_summer_is_erased_a_year_later(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    body = {"course_id": course, "contact_name": "Léto", "email": "leto@example.test"}
    client.post("/public/summer/sign-up", json=body, headers={"X-Requested-With": "t"})
    signup = camp.published("summer_signup_submitted")[0]["signup_id"]
    from app.events import summer as events

    family = events.signup_replier(db)({"signup_id": signup})["family_id"]
    parent = testing.headers("parent", family_id=family)
    child = {"child_name": "Léťa", "birth_date": "2017-01-01"}
    booking = client.post(f"/summer/courses/{course}/bookings", json=child, headers=parent)
    camp.pay(booking.json()["booking_id"])
    ident = uuid.UUID(family)

    def left_on():
        with db.transaction() as session:
            jobs.tidy(session)
        with db.transaction() as session:
            return session.get(Family, ident).left_on

    assert left_on() is None
    last = camp.first + timedelta(days=4)
    at(monkeypatch, camp.decide_at() + timedelta(days=30))
    assert left_on() == last
    at(monkeypatch, camp.decide_at() + timedelta(days=400))
    erasure.run(db, lambda _: {"owed": "0", "credit": 0})
    with db.transaction() as session:
        assert session.get(Family, ident).erased_at
        assert session.scalar(select(func.count()).select_from(SummerSignup)) == 0
    assert camp.detail(course)["bookings"][0]["child"] == "—"


def test_unproven_sign_ups_go_after_a_week(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    body = {"course_id": course, "contact_name": "X", "email": "x@example.test"}
    client.post("/public/summer/sign-up", json=body, headers={"X-Requested-With": "t"})
    at(monkeypatch, clock.now() + timedelta(days=7, seconds=1))
    with db.transaction() as session:
        jobs.tidy(session)
    with db.transaction() as session:
        assert session.scalar(select(func.count()).select_from(SummerSignup)) == 0
    assert client.get("/summer/courses", headers=OFFICE).is_success
