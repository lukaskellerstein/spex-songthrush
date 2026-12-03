from datetime import timedelta

import pytest

from app.db.models import shared
from common import clock, testing
from tests.school import School, monday

pytestmark = pytest.mark.integration


def test_leaving_before_the_term_starts(client, db):
    school = School(client)
    student, _ = school.student()
    enrolment = school.post("/enrolments", **school.lesson_request(student))
    left = school.post(f"/enrolments/{enrolment['id']}/leave", expect=200)
    assert left["state"] == "ended"
    assert school.lessons() == []
    last = testing.published(db, shared, "enrolment_changed")[-1]
    assert last["state"] == "ended" and last["any_lesson_taken"] is False


def test_leaving_in_the_middle_keeps_the_past_and_frees_the_place(client, db, monkeypatch):
    school = School(client, first=monday(1), weeks=6)
    student, _ = school.student()
    enrolment = school.post("/enrolments", **school.lesson_request(student))
    group = school.group(size_limit=1)
    member, _ = school.student()
    grouped = school.post("/enrolments", student_id=member, group_id=group["id"])
    school.post(
        "/lessons/cancel",
        lesson_ids=[next(x["id"] for x in school.lessons() if x["day"] == str(monday(4)))],
        confirm=True,
    )
    newcomer, _ = school.student()
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(weeks=3))
    office = testing.headers("office")
    for ident in (enrolment["id"], grouped["id"]):
        assert client.post(f"/enrolments/{ident}/leave", headers=office).status_code == 200
    listing = client.get(f"/lessons?first={school.first}&last={school.last}", headers=office).json()
    own = [x for x in listing if x["enrolment_id"] == enrolment["id"]]
    assert all(x["started"] or x["state"] != "planned" for x in own)
    assert any(x["started"] for x in own)
    # Money back for a lesson the school had cancelled still applies, so it stays.
    assert any(x["state"] == "cancelled_school" and not x["started"] for x in own)
    ahead = [x for x in listing if x["group_id"] and not x["started"]]
    assert ahead and all(x["students"] == [] for x in ahead)
    last = testing.published(db, shared, "enrolment_changed")[-1]
    assert last["state"] == "ended" and last["any_lesson_taken"] is True
    body = {
        "student_id": newcomer,
        "group_id": group["id"],
        "starts_on": str(school.first + timedelta(weeks=4)),
    }
    assert client.post("/enrolments", json=body, headers=office).status_code == 201
    again = client.post(f"/enrolments/{enrolment['id']}/leave", headers=office)
    assert again.json()["code"] == "cannot_change"
