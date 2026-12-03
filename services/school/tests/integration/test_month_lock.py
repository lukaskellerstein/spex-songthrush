from datetime import date, timedelta

import pytest
from sqlalchemy import update

from app.db.models import Participant
from app.events import freeze as freezing
from common import clock, testing
from tests.school import School, monday

pytestmark = pytest.mark.integration


def month_of(day: date) -> str:
    return f"{day.year}-{day.month:02d}"


def test_unmarked_listed_then_frozen_the_same_and_no_change_after(client, db, monkeypatch):
    school = School(client, first=monday(1), weeks=12)
    student, _ = school.student()
    school.post("/enrolments", **school.lesson_request(student))
    group = school.group()
    member, _ = school.student()
    school.post("/enrolments", student_id=member, group_id=group["id"])
    month = month_of(school.first)
    freeze = freezing.freezer(db)
    assert freeze({"month": month}) == {"not_over": True}

    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=70))
    office = testing.headers("office")
    unmarked = freeze({"month": month})["unmarked"]
    assert unmarked and {"teacher", "day", "start"} <= set(unmarked[0])
    listing = client.get(
        f"/lessons?first={school.first}&last={school.first + timedelta(days=60)}", headers=office
    ).json()
    own = [x for x in listing if month_of(date.fromisoformat(x["day"])) == month]
    cancelled = own[0]["id"]
    client.post(
        "/lessons/cancel", json={"lesson_ids": [cancelled], "confirm": True}, headers=office
    )
    for lesson in own[1:]:
        marks = [
            {"participant_id": s["participant_id"], "mark": "attended"} for s in lesson["students"]
        ]
        answer = client.put(f"/lessons/{lesson['id']}/marks", json={"marks": marks}, headers=office)
        assert answer.is_success, answer.text
    frozen = freeze({"month": month})
    # A cancelled lesson is not paid; a group lesson counts once, at the group rate.
    assert len(frozen["lessons"]) == len(own) - 1
    assert {x["kind"] for x in frozen["lessons"]} <= {"individual", "group"}
    assert freeze({"month": month}) == frozen

    changed = own[1]
    marks = [
        {"participant_id": s["participant_id"], "mark": "not_excused"} for s in changed["students"]
    ]
    for answer in (
        client.put(f"/lessons/{changed['id']}/marks", json={"marks": marks}, headers=office),
        client.post(
            "/lessons/cancel",
            json={"lesson_ids": [changed["id"]], "confirm": True},
            headers=office,
        ),
    ):
        assert answer.status_code == 423, (answer.status_code, answer.text)
        assert answer.json()["code"] == "month_locked"

    # Erasing a family may still blank the notes of a locked month.
    with db.transaction() as session:
        session.execute(update(Participant).values(note=""))

    # A holiday entered afterwards changes only future lessons, so the month stays as it was.
    holiday = {
        "school_year_id": school.year,
        "day": changed["day"],
        "kind": "holiday",
        "name_cs": "Volno",
        "name_en": "Holiday",
    }
    assert client.post("/closed-days", json=holiday, headers=office).is_success
    assert freeze({"month": month}) == frozen
