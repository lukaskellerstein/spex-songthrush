from datetime import timedelta

import pytest

from app.db.models import shared
from app.events.audience import replier
from common import clock, testing
from tests.school import OFFICE, School, monday

pytestmark = pytest.mark.integration


def test_all_of_a_teachers_lessons_on_chosen_days_in_one_step(client, db):
    school = School(client)
    students = [school.student()[0] for _ in range(2)]
    school.post("/enrolments", **school.lesson_request(students[0], "15:00"))
    school.post("/enrolments", **school.lesson_request(students[1], "16:00"))
    days = [str(school.first), str(school.first + timedelta(weeks=1))]
    url = f"/teachers/{school.teacher}/cancel-days"

    preview = client.post(url, json={"days": days}, headers=OFFICE).json()
    assert len(preview["lessons"]) == 4 and not preview["cancelled"]
    assert testing.published(db, shared, "lessons_cancelled") == []

    done = client.post(url, json={"days": days, "confirm": True}, headers=OFFICE).json()
    assert done["cancelled"]
    (event,) = testing.published(db, shared, "lessons_cancelled")
    assert len(event["lessons"]) == 4 and len(event["families"]) == 2
    assert event["by"] == "teacher" and event["same_day"] is False
    states = [x["state"] for x in school.lessons()]
    assert states.count("cancelled_teacher") == 4
    marks = {s["mark"] for x in school.lessons() for s in x["students"] if x["day"] in days}
    assert marks == {"cancelled_teacher"}


def test_cancelling_today_is_marked_same_day(client, db):
    today = clock.today()
    school = School(client, first=monday(-2))
    student, _ = school.student()
    school.post("/enrolments", **school.lesson_request(student, weekday=today.weekday()))
    url = f"/teachers/{school.teacher}/cancel-days"
    client.post(url, json={"days": [str(today)], "confirm": True}, headers=OFFICE)
    assert testing.published(db, shared, "lessons_cancelled")[-1]["same_day"] is True


def test_chosen_lessons_cancelled_by_the_school_and_a_group_lesson_moved(client, db):
    school = School(client)
    group = school.group()
    student, _ = school.student()
    school.post("/enrolments", student_id=student, group_id=group["id"])
    first = school.lessons()[0]
    body = {"lesson_ids": [first["id"]], "confirm": True}
    assert client.post("/lessons/cancel", json=body, headers=OFFICE).status_code == 200
    assert testing.published(db, shared, "lessons_cancelled")[-1]["by"] == "school"
    assert school.lessons()[0]["state"] == "cancelled_school"

    new_day = school.first + timedelta(days=4)  # a Friday
    move = {"day": str(new_day), "start": "21:00"}
    refused = client.post(f"/lessons/{first['id']}/move", json=move, headers=OFFICE)
    assert refused.json()["code"] == "outside_opening_hours"
    move["start"] = "17:00"
    assert client.post(f"/lessons/{first['id']}/move", json=move, headers=OFFICE).status_code == 200
    states = {x["day"]: x["state"] for x in school.lessons()}
    assert states[first["day"]] == "moved" and states[str(new_day)] == "planned"


def test_a_break_added_later_removes_or_cancels_depending_on_the_invoice(client, db):
    from app.db.models import Enrolment

    school = School(client)
    paid, not_paid = school.student()[0], school.student()[0]
    enrolment = school.post("/enrolments", **school.lesson_request(paid, "15:00"))
    school.post("/enrolments", **school.lesson_request(not_paid, "16:00"))
    with db.transaction() as session:
        session.query(Enrolment).filter_by(id=enrolment["id"]).update({"invoiced": True})
    day = str(school.first + timedelta(weeks=3))
    preview = client.post("/closed-days/preview", json={"day": day}, headers=OFFICE).json()
    assert len(preview) == 2
    school.post(
        "/closed-days",
        school_year_id=school.year,
        day=day,
        kind="break",
        name_cs="Volno",
        name_en="Break",
    )
    left = [(x["start"], x["state"]) for x in school.lessons() if x["day"] == day]
    assert left == [("15:00:00", "cancelled_school")]
    assert testing.published(db, shared, "enrolment_changed")[-1] is not None


def test_announcement_audience_of_a_teacher_a_course_and_the_school(client, db):
    school = School(client)
    student, family = school.student()
    _, other = school.student()
    school.post("/enrolments", **school.lesson_request(student, "15:00"))
    audience = replier(db)
    for kind, ident in (("teacher", school.teacher), ("course", school.course)):
        assert audience({"audience": kind, "id": ident}) == {"family_ids": [family]}
    everyone = audience({"audience": "school", "id": None})["family_ids"]
    assert everyone == sorted([family, other])
