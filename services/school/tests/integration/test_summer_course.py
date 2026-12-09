"""User story 1: publishing, and what the five mornings occupy."""

from datetime import timedelta

import pytest

from app.events import freeze
from tests.camp import Camp, at
from tests.school import OFFICE

pytestmark = pytest.mark.integration


def publish(camp, course, expect=200, **body):
    answer = camp.client.post(f"/summer/courses/{course}/publish", json=body, headers=OFFICE)
    assert answer.status_code == expect, answer.text
    return answer.json()


def test_the_owners_values_are_filled_in(client, db):
    camp = Camp(client, db)
    course = camp.detail(camp.draft())
    assert (course["start"], course["minutes"], course["room_id"]) == ("09:00:00", 180, camp.hall)
    assert (course["min_age"], course["max_age"]) == (7, 12)
    assert (course["min_children"], course["max_children"]) == (6, 12)


def test_publishing_needs_a_price_and_a_teacher(client, db):
    camp = Camp(client, db)
    assert publish(camp, camp.draft(price=None), 409)["code"] == "price_missing"
    assert publish(camp, camp.draft(teacher_id=None), 409)["code"] == "teacher_missing"


def test_publishing_is_too_late_from_the_decision_time(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.draft()
    at(monkeypatch, camp.decide_at())
    assert publish(camp, course, 409)["code"] == "too_late"


def test_a_weekend_or_closed_day_is_asked_about(client, db):
    camp = Camp(client, db)
    camp.school.post(
        "/closed-days",
        school_year_id=camp.school.year,
        day=str(camp.first),
        kind="holiday",
        name_cs="Svátek",
        name_en="Holiday",
    )
    course = camp.draft()
    assert publish(camp, course, 409)["code"] == "check_days"
    assert publish(camp, course, accept_warnings=True)["state"] == "published"


def test_the_room_must_hold_everybody(client, db):
    camp = Camp(client, db)
    answer = camp.school.post(
        "/summer/courses",
        expect=409,
        name_cs="x",
        name_en="x",
        first_day=str(camp.first),
        room_id=camp.school.piano_room,
    )
    assert answer["code"] == "room_too_small"


def test_the_hall_and_the_teacher_are_booked_for_the_five_mornings(client, db):
    camp = Camp(client, db)
    camp.course()
    other = camp.draft(teacher_id=camp.school.teacher_b)
    assert publish(camp, other, 409)["code"] == "room_busy"
    elsewhere = camp.draft(room_id=camp.school.piano_room, max_children=8)
    assert publish(camp, elsewhere, 409)["code"] == "teacher_busy"
    # A weekly group of the term that would fall on the last morning is refused too.
    assert camp.first <= camp.school.last
    answer = camp.school.group(room_id=camp.hall, weekday=4, start="11:00", expect=409)
    assert answer["code"] == "room_busy", answer


def test_a_concert_cannot_be_confirmed_over_a_summer_morning(client, db):
    camp = Camp(client, db)
    camp.course()
    concert = camp.school.post(
        "/concerts", day=str(camp.first), start="11:00", end="13:00", items=[]
    )
    answer = client.post(f"/concerts/{concert['id']}/confirm", json={}, headers=OFFICE)
    assert answer.json()["code"] == "summer_course_then"


def test_after_the_first_place_only_names_price_and_teacher_change(client, db):
    camp = Camp(client, db)
    course = camp.course()
    _, headers, student = camp.family()
    camp.hold(course, headers, student)
    change = lambda **body: client.patch(f"/summer/courses/{course}", json=body, headers=OFFICE)  # noqa: E731
    assert change(max_children=10).json()["code"] == "has_bookings"
    assert change(first_day=str(camp.first + timedelta(days=7))).json()["code"] == "has_bookings"
    assert change(price=3500, teacher_id=camp.school.teacher_b).status_code == 200


def test_anybody_sees_the_course_and_no_people(client, db):
    camp = Camp(client, db)
    course = camp.course()
    camp.book(course)
    camp.draft(name_cs="Koncept", first_day=str(camp.first + timedelta(days=14)))
    (shown,) = client.get("/public/summer").json()
    assert (shown["id"], shown["price"], shown["free"], shown["open"]) == (course, 3000, 11, True)
    assert "Dítě" not in str(shown) and "@" not in str(shown)


def test_july_pays_the_teacher_fifteen_group_hours(client, db, monkeypatch):
    camp = Camp(client, db)
    camp.course()
    month = f"{camp.first:%Y-%m}"
    at(monkeypatch, camp.decide_at() + timedelta(days=60))
    lessons = freeze.freezer(db)({"month": month})["lessons"]
    mine = [x for x in lessons if x["teacher_id"] == camp.school.teacher]
    assert {x["kind"] for x in mine} == {"group"}
    in_month = sum(1 for n in range(5) if f"{camp.first + timedelta(days=n):%Y-%m}" == month)
    assert sum(x["minutes"] for x in mine) == 180 * in_month
    # The month is now locked.
    (course,) = client.get("/summer/courses", headers=OFFICE).json()
    answer = client.patch(
        f"/summer/courses/{course['id']}",
        json={"teacher_id": camp.school.teacher_b},
        headers=OFFICE,
    )
    assert answer.status_code == 423


def test_a_cancelled_course_pays_nothing(client, db, monkeypatch):
    camp = Camp(client, db)
    course = camp.course()
    camp.school.post(f"/summer/courses/{course}/cancel", confirm_bookings=0)
    at(monkeypatch, camp.decide_at() + timedelta(days=60))
    assert freeze.freezer(db)({"month": f"{camp.first:%Y-%m}"})["lessons"] == []
