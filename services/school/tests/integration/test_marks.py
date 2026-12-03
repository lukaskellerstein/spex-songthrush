from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db.models import shared
from common import clock, testing
from tests.school import OFFICE, School, monday

pytestmark = pytest.mark.integration


@pytest.fixture
def past(client):
    """A school whose term started two weeks ago, with a group of two."""
    school = School(client, first=monday(-2))
    group = school.group()
    families = []
    for _ in range(2):
        student, family = school.student()
        school.post("/enrolments", student_id=student, group_id=group["id"])
        families.append(family)
    return school, families


def teacher_of(school):
    return testing.headers("teacher", teacher_id=school.teacher_b)


def put(client, lesson, marks, headers):
    return client.put(f"/lessons/{lesson['id']}/marks", json={"marks": marks}, headers=headers)


def test_each_student_has_their_own_mark_and_note(client, db, past):
    school, families = past
    lesson = school.lessons()[0]
    one, two = (s["participant_id"] for s in lesson["students"])
    marks = [
        {"participant_id": one, "mark": "attended", "note": "Stupnice C dur"},
        {"participant_id": two, "mark": "not_excused"},
    ]
    assert put(client, lesson, marks, teacher_of(school)).status_code == 200
    seen = {}
    for family in families:
        parent = testing.headers("parent", family_id=family)
        (child,) = school.lessons(parent)[0]["students"]
        seen[child["participant_id"]] = (child["mark"], child["note"])
    assert seen == {one: ("attended", "Stupnice C dur"), two: ("not_excused", "")}
    put(client, lesson, [{"participant_id": two, "mark": "excused"}], OFFICE)
    with db.transaction() as session:
        audit = session.execute(select(shared.audit).order_by(shared.audit.c.seq)).all()
    assert len(audit) == 2 and audit[1].before[two] == "not_excused"
    assert "Stupnice" not in str([(a.before, a.after) for a in audit])


def test_only_own_lessons_and_not_before_they_start(client, past):
    school, _ = past
    lessons = school.lessons()
    first, future = lessons[0], lessons[-1]
    mark = [{"participant_id": first["students"][0]["participant_id"], "mark": "attended"}]
    stranger = testing.headers("teacher", teacher_id=school.teacher)
    assert put(client, first, mark, stranger).status_code == 404
    early = [{"participant_id": future["students"][0]["participant_id"], "mark": "attended"}]
    assert put(client, future, early, teacher_of(school)).json()["code"] == "lesson_not_started"


def test_excuse_by_the_parent_fixes_the_mark(client, db, past, monkeypatch):
    school, families = past
    lesson = next(x for x in school.lessons() if x["starts_at"] > str(clock.now() + timedelta(2)))
    mine, other = lesson["students"][0], lesson["students"][1]
    parents = [testing.headers("parent", family_id=f) for f in families]
    (child,) = school.lessons(parents[0])[0]["students"]
    owner = parents[0] if child["student_id"] == mine["student_id"] else parents[1]
    stranger = parents[1] if owner is parents[0] else parents[0]
    url = f"/participants/{mine['participant_id']}/excuse"
    assert client.post(url, headers=stranger).status_code == 404
    answer = client.post(url, headers=owner)
    assert answer.status_code == 201 and answer.json() == {"in_time": True, "mark": "excused"}
    assert client.post(url, headers=owner).status_code == 409

    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(weeks=6))
    # Identity tokens live 60 seconds: sign a new one at the new time.
    office = testing.headers("office")
    refused = [{"participant_id": mine["participant_id"], "mark": "not_excused"}]
    assert put(client, lesson, refused, office).json()["code"] == "excuse_fixes_mark"
    allowed = [
        {"participant_id": mine["participant_id"], "mark": "attended"},
        {"participant_id": other["participant_id"], "mark": "excused"},
    ]
    assert put(client, lesson, allowed, office).status_code == 200


def test_teacher_cancelling_tells_the_parents(client, db, past):
    school, _ = past
    lesson = school.lessons()[-1]  # still ahead
    marks = [
        {"participant_id": s["participant_id"], "mark": "cancelled_teacher"}
        for s in lesson["students"]
    ]
    answer = put(client, lesson, marks, teacher_of(school))
    assert answer.status_code == 200 and answer.json()["state"] == "cancelled_teacher"
    event = testing.published(db, shared, "lessons_cancelled")[-1]
    assert event["by"] == "teacher" and len(event["families"]) == 2


def test_unmarked_and_never_moved_group_lessons_are_listed(client, past):
    school, _ = past
    first = school.lessons()[0]
    school.post("/lessons/cancel", lesson_ids=[first["id"]], confirm=True)
    found = client.get("/lessons/unmarked", headers=OFFICE).json()
    assert [x["id"] for x in found["cancelled_group_lessons"]] == [first["id"]]
    assert found["unmarked"] and all(x["state"] == "planned" for x in found["unmarked"])
    parent = testing.headers("parent")
    assert client.get("/lessons/unmarked", headers=parent).status_code == 403
