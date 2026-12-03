import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.privacy import own_data
from app.db.models import Family, shared
from app.jobs import erasure
from common import testing
from tests.school import School, monday

pytestmark = pytest.mark.integration


def setup(client):
    school = School(client, first=monday(1), weeks=6)
    hall = school.room(school.main, "Sál", has_piano=True, is_hall=True)
    student, family = school.student()
    school.post("/enrolments", **school.lesson_request(student))
    day = school.first + timedelta(days=7)
    items = [{"student_id": student, "piece": "Menuet", "teacher_id": school.teacher}]
    concert = school.post(
        "/concerts", day=str(day), start="08:00", end="20:00", room_id=hall, items=items
    )
    return school, hall, student, family, day, concert


def lessons(client, day):
    return client.get(f"/lessons?first={day}&last={day}", headers=testing.headers("office")).json()


def test_preview_then_confirm_cancels_by_the_school_and_books_hall_and_teachers(client, db):
    school, hall, student, _, day, concert = setup(client)
    assert [x["state"] for x in lessons(client, day)] == ["planned"]
    url = f"/concerts/{concert['id']}"
    shown = school.post(f"/concerts/{concert['id']}/preview")
    assert len(shown["lessons"]) == 1
    assert [x["state"] for x in lessons(client, day)] == ["planned"]
    refused = client.post(f"{url}/confirm", json={}, headers=testing.headers("office"))
    assert refused.status_code == 409 and refused.json()["code"] == "lessons_affected"
    done = school.post(f"/concerts/{concert['id']}/confirm", confirm=True)
    assert done["state"] == "confirmed"
    (lesson,) = lessons(client, day)
    assert lesson["state"] == "cancelled_school"
    assert lesson["students"][0]["mark"] == "cancelled_school"
    told = [x for x in testing.published(db, shared) if "families" in x and x.get("by") == "school"]
    assert len(told) == 1
    with db.transaction() as session:
        who = session.execute(
            select(shared.audit.c.who).where(shared.audit.c.what == "cancellation")
        ).scalar()
    assert who and who != "system"
    # Neither the hall nor a program teacher can be booked then.
    other, _ = school.student()
    for room, teacher in ((hall, school.teacher_b), (school.other_piano, school.teacher)):
        offer = client.post(
            "/makeup-offers",
            json={
                "teacher_id": teacher,
                "room_id": room,
                "day": str(day),
                "start": "10:00",
                "minutes": 45,
            },
            headers=testing.headers("office"),
        )
        assert offer.status_code == 409, offer.text


def test_a_weekly_time_over_a_concert_is_booked_with_that_evening_cancelled(client):
    school, _, _, _, day, concert = setup(client)
    school.post(f"/concerts/{concert['id']}/confirm", confirm=True)
    other, _ = school.student()
    school.post("/enrolments", **school.lesson_request(other, start="11:00"))
    states = {x["day"]: x["state"] for x in lessons(client, day) if x["start"] == "11:00:00"}
    assert states == {str(day): "cancelled_school"}


def test_program_entries_are_in_the_export_and_go_with_the_family(client, db):
    _, _, student, family, _, concert = setup(client)
    with db.transaction() as session:
        data = own_data(session, uuid.UUID(family))
    assert [x["piece"] for x in data["concerts"]] == ["Menuet"]
    with db.transaction() as session:
        erasure.erase(session, session.get(Family, uuid.UUID(family)))
    (shown,) = client.get("/concerts", headers=testing.headers("office")).json()
    assert shown["items"] == []
