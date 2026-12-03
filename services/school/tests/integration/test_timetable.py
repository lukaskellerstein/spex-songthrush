from datetime import timedelta

import pytest

from app.db.models import shared
from common import testing
from tests.school import OFFICE, School

pytestmark = pytest.mark.integration


@pytest.fixture
def school(client):
    return School(client)


def test_a_lesson_creates_every_date_of_the_term_except_closed_days(school, db):
    closed = school.first + timedelta(weeks=2)
    school.post(
        "/closed-days",
        school_year_id=school.year,
        day=str(closed),
        kind="holiday",
        name_cs="Svátek",
        name_en="Holiday",
    )
    student, family = school.student()
    school.post("/enrolments", **school.lesson_request(student))
    days = [x["day"] for x in school.lessons()]
    assert len(days) == 9 and str(closed) not in days
    event = testing.published(db, shared, "enrolment_changed")[-1]
    assert (event["n"], event["k"], event["state"], event["family_id"]) == (9, 9, "active", family)
    assert event["any_lesson_taken"] is False


def test_a_later_start_is_charged_for_the_lessons_left(school, db):
    student, _ = school.student()
    later = school.first + timedelta(weeks=4)
    school.post("/enrolments", **school.lesson_request(student, starts_on=str(later)))
    assert len(school.lessons()) == 6
    event = testing.published(db, shared, "enrolment_changed")[-1]
    assert (event["n"], event["k"]) == (10, 6)


def test_clashes_and_rule_breaches_are_refused_with_the_reason(school, client):
    one, _ = school.student()
    two, _ = school.student()
    school.post("/enrolments", **school.lesson_request(one))

    def refused(**change) -> str:
        body = school.lesson_request(two, **change)
        answer = client.post("/enrolments", json=body, headers=OFFICE)
        assert answer.status_code == 409, answer.text
        return answer.json()["code"]

    assert refused(start="15:30", room_id=school.other_piano) == "teacher_busy"
    assert refused(start="15:30", teacher_id=school.teacher_b) == "room_busy"
    assert refused(start="16:00", room_id=school.garden_room) == "travel_time"
    assert refused(start="19:30") == "outside_opening_hours"
    # A refused request leaves nothing behind.
    assert len(school.lessons()) == 10


def test_group_limit_and_age(school, client):
    group = school.group()
    young, _ = school.student(born="2024-01-01")
    answer = client.post(
        "/enrolments", json={"student_id": young, "group_id": group["id"]}, headers=OFFICE
    )
    assert answer.json()["code"] == "age_outside_range"
    for _ in range(2):
        student, _ = school.student()
        school.post("/enrolments", student_id=student, group_id=group["id"])
    third, _ = school.student()
    answer = client.post(
        "/enrolments", json={"student_id": third, "group_id": group["id"]}, headers=OFFICE
    )
    assert answer.json()["code"] == "group_full"
    assert len(school.lessons()) == 10 and len(school.lessons()[0]["students"]) == 2


def test_each_role_sees_only_its_own_lessons(school):
    group = school.group()
    mine, family = school.student()
    other, _ = school.student()
    for student in (mine, other):
        school.post("/enrolments", student_id=student, group_id=group["id"])
    school.post("/enrolments", **school.lesson_request(other))
    parent = testing.headers("parent", family_id=family)
    seen = school.lessons(parent)
    assert len(seen) == 10
    assert {s["student_id"] for x in seen for s in x["students"]} == {mine}
    teacher = testing.headers("teacher", teacher_id=school.teacher)
    assert len(school.lessons(teacher)) == 10


def test_change_moves_only_future_lessons(school, client):
    student, _ = school.student()
    enrolment = school.post("/enrolments", **school.lesson_request(student))
    body = {
        "teacher_id": school.teacher_b,
        "room_id": school.other_piano,
        "weekday": 1,
        "start": "17:00",
    }
    answer = client.patch(f"/enrolments/{enrolment['id']}", json=body, headers=OFFICE)
    assert answer.status_code == 200, answer.text
    lessons = school.lessons()
    assert len(lessons) == 10 and {x["start"] for x in lessons} == {"17:00:00"}
