from datetime import timedelta

import pytest

from app.db import applications
from app.db.models import Application, shared
from app.events import applications as application_events
from common import clock, testing
from tests.school import OFFICE, School, monday

pytestmark = pytest.mark.integration


def apply(client, school, email, course=None, name="Anička"):
    body = {
        "child_name": name,
        "birth_date": "2018-02-02",
        "course_id": course or school.course,
        "preferred_times": "Po odpoledne",
        "contact_name": "Maminka",
        "email": email,
    }
    answer = client.post("/public/applications", json=body, headers={"X-Requested-With": "x"})
    assert answer.status_code == 202 and answer.json() == {"accepted": True}, answer.text


def confirm(db):
    """The parent opens the link: identity tells school."""
    for event in testing.published(db, shared, "application_submitted"):
        testing.deliver(
            db,
            shared,
            application_events.email_confirmed,
            "application_email_confirmed",
            {"application_id": event["application_id"]},
            event_id=event["application_id"],
        )


def listed(client):
    return client.get("/applications", headers=OFFICE).json()


def act(client, ident, action, body=None, expect=200, headers=OFFICE):
    answer = client.post(f"/applications/{ident}/{action}", json=body or {}, headers=headers)
    assert answer.status_code == expect, answer.text
    return answer.json()


def individual_offer(school, start="15:00"):
    return {
        "term_id": school.term,
        "teacher_id": school.teacher,
        "room_id": school.piano_room,
        "weekday": 0,
        "start": start,
    }


def test_nothing_is_visible_before_the_link_and_a_known_email_joins_its_family(client, db):
    school = School(client)
    _, family = school.student()
    email = client.get(f"/families/{family}", headers=OFFICE).json()["contacts"][0]["email"]
    apply(client, school, email)
    assert listed(client) == []
    assert len(client.get(f"/families/{family}", headers=OFFICE).json()["students"]) == 1
    confirm(db)
    (found,) = listed(client)
    assert found["state"] == "new" and found["family_id"] == family
    assert len(client.get(f"/families/{family}", headers=OFFICE).json()["students"]) == 2


def test_unconfirmed_applications_are_deleted_after_seven_days(client, db, monkeypatch):
    school = School(client)
    apply(client, school, "x@example.test")
    real = clock.now
    for days, left in ((6, 1), (8, 0)):
        monkeypatch.setattr(clock, "now", lambda days=days: real() + timedelta(days=days))
        with db.transaction() as session:
            applications.drop_unconfirmed(session)
        with db.transaction() as session:
            assert session.query(Application).count() == left


def test_offer_holds_the_time_and_decline_frees_it(client, db):
    school = School(client)
    apply(client, school, "a@example.test")
    apply(client, school, "b@example.test", name="Bára")
    confirm(db)
    first, second = listed(client)
    offered = act(client, first["id"], "offer", individual_offer(school))
    assert offered["offer"]["teacher"] == "Učitelka A"
    (event,) = testing.published(db, shared, "place_offered")
    assert event["start"] == "15:00" and event["family_id"] == first["family_id"]
    refused = act(client, second["id"], "offer", individual_offer(school), expect=409)
    assert refused["code"] == "teacher_busy"
    act(client, second["id"], "wait")
    parent = testing.headers("parent", family_id=first["family_id"])
    stranger = testing.headers("parent", family_id=second["family_id"])
    assert client.post(f"/offers/{first['id']}/decline", headers=stranger).status_code == 404
    assert client.post(f"/offers/{first['id']}/decline", headers=parent).status_code == 200
    assert school.lessons() == []
    assert act(client, second["id"], "offer", individual_offer(school))["state"] == "offered"


def test_accepting_in_the_middle_of_a_term_gets_only_the_remaining_lessons(client, db):
    school = School(client, first=monday(-4))
    apply(client, school, "a@example.test")
    confirm(db)
    (application,) = listed(client)
    act(client, application["id"], "offer", individual_offer(school))
    parent = testing.headers("parent", family_id=application["family_id"])
    answer = client.post(f"/offers/{application['id']}/accept", headers=parent)
    assert answer.status_code == 200 and answer.json()["state"] == "accepted"
    lessons = school.lessons()
    assert 0 < len(lessons) <= 6 and all(x["day"] >= str(clock.today()) for x in lessons)
    event = testing.published(db, shared, "enrolment_changed")[-1]
    assert event["state"] == "active" and event["n"] == 10 and event["k"] == len(lessons)


def test_a_full_group_puts_the_next_one_on_the_waiting_list(client, db):
    school = School(client)
    group = school.group(size_limit=1)
    student, _ = school.student()
    enrolment = school.post("/enrolments", student_id=student, group_id=group["id"])
    assert enrolment["state"] == "active"
    apply(client, school, "a@example.test", course=school.group_course, name="Prvni")
    apply(client, school, "b@example.test", course=school.group_course, name="Druhy")
    confirm(db)
    assert [a["state"] for a in listed(client)] == ["waiting", "waiting"]
    (waiting,) = client.get("/waiting-lists", headers=OFFICE).json()
    assert [a["child_name"] for a in waiting["applications"]] == ["Prvni", "Druhy"]
    assert waiting["place_free"] is False


def test_group_trial_needs_and_holds_a_free_place(client, db):
    school = School(client)
    group = school.group(size_limit=1)
    apply(client, school, "a@example.test", course=school.group_course)
    apply(client, school, "b@example.test", course=school.group_course, name="Bára")
    confirm(db)
    first, second = listed(client)
    lesson = school.lessons()[0]["id"]
    assert act(client, first["id"], "trial", {"lesson_id": lesson})["state"] == "trial_booked"
    refused = act(client, second["id"], "trial", {"lesson_id": lesson}, expect=409)
    assert refused["code"] == "group_full"
    student, _ = school.student()
    answer = client.post(
        "/enrolments", json={"student_id": student, "group_id": group["id"]}, headers=OFFICE
    )
    assert answer.json()["code"] == "group_full"
    # The visitor takes the place that the trial was holding.
    assert act(client, first["id"], "offer", {"group_id": group["id"]})["state"] == "offered"


def test_a_free_trial_lesson_of_its_own(client, db):
    school = School(client)
    apply(client, school, "a@example.test")
    confirm(db)
    (application,) = listed(client)
    body = {
        "teacher_id": school.teacher,
        "room_id": school.piano_room,
        "day": str(school.first),
        "start": "14:00",
    }
    answer = act(client, application["id"], "trial", body)
    assert answer["trial"]["day"] == str(school.first)
    assert [x["kind"] for x in school.lessons()] == ["trial"]
    act(client, application["id"], "withdraw")
    assert school.lessons() == []
