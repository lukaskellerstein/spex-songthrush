from datetime import timedelta

import pytest

from common import clock, testing
from tests.school import School, monday

pytestmark = pytest.mark.integration


def get(client, path: str):
    # A fresh identity each time, since the test moves the clock.
    answer = client.get(path, headers=testing.headers("office"))
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_students_rooms_outcomes_and_hours(client, db, monkeypatch):
    school = School(client, first=monday(1), weeks=2)
    one, _ = school.student()
    school.post("/enrolments", **school.lesson_request(one))
    group = school.group()
    for _ in range(2):
        member, _ = school.student()
        school.post("/enrolments", student_id=member, group_id=group["id"])

    students = {x["course_cs"]: x for x in get(client, f"/reports/students?term_id={school.term}")}
    assert (
        students["Klavír 45"] | {"students": 1, "waiting": 0, "instrument": "piano"}
        == (students["Klavír 45"])
    )
    assert students["Přípravka"]["students"] == 2

    rooms = {x["room"]: x for x in get(client, f"/reports/rooms?week={school.first}")}
    assert rooms["Klavírní"]["open_minutes"] == 7 * 12 * 60
    assert sum(x["booked_minutes"] for x in rooms.values()) == 45 + 60

    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=30))
    office = testing.headers("office")
    lessons = client.get(
        f"/lessons?first={school.first}&last={school.first + timedelta(days=13)}", headers=office
    ).json()
    individual = sorted((x for x in lessons if len(x["students"]) == 1), key=lambda x: x["day"])
    groups = sorted((x for x in lessons if len(x["students"]) == 2), key=lambda x: x["day"])

    def mark(lesson, *marks):
        body = [
            {"participant_id": s["participant_id"], "mark": m}
            for s, m in zip(lesson["students"], marks, strict=True)
        ]
        answer = client.put(f"/lessons/{lesson['id']}/marks", json={"marks": body}, headers=office)
        assert answer.is_success, answer.text

    mark(individual[0], "attended")
    mark(individual[1], "not_excused")
    mark(groups[0], "attended", "excused")
    client.post(
        "/lessons/cancel", json={"lesson_ids": [groups[1]["id"]], "confirm": True}, headers=office
    )

    outcomes = {x["course_cs"]: x for x in get(client, f"/reports/lessons?term_id={school.term}")}
    piano, beginners = outcomes["Klavír 45"], outcomes["Přípravka"]
    assert (piano["held"], piano["excused"], piano["not_excused"], piano["cancelled"]) == (
        1,
        0,
        1,
        0,
    )
    assert (beginners["held"], beginners["excused"], beginners["cancelled"]) == (1, 1, 1)

    months = {school.first.strftime("%Y-%m"), (school.first + timedelta(days=13)).strftime("%Y-%m")}
    total = [0, 0]
    for month in months:
        for row in get(client, f"/reports/teacher-hours?month={month}"):
            total[0] += row["individual_minutes"]
            total[1] += row["group_minutes"]
    assert total == [90, 60]
    assert client.get("/reports/teacher-hours?month=x", headers=office).status_code == 400
    for role in ("teacher", "parent"):
        refused = client.get(f"/reports/rooms?week={school.first}", headers=testing.headers(role))
        assert refused.status_code == 403
