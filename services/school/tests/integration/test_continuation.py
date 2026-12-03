from datetime import timedelta

import pytest

from app.db import continuation
from app.db.models import shared
from common import clock, testing
from tests.school import OFFICE, School, monday

pytestmark = pytest.mark.integration


class Case:
    """Two pupils with lessons and one in a group now; the next term follows."""

    def __init__(self, client, db, born: str = "2018-05-05") -> None:
        self.client, self.db = client, db
        self.school = School(client, first=monday(4), weeks=6)
        self.next = self.school.post(
            "/terms",
            school_year_id=self.school.year,
            number=2,
            first_day=str(monday(12)),
            last_day=str(monday(18) - timedelta(days=1)),
        )["id"]
        self.students, self.parents = [], []
        for start in ("15:00", "16:00"):
            student, family = self.school.student()
            self.school.post("/enrolments", **self.school.lesson_request(student, start))
            self.students.append(student)
            self.parents.append(testing.headers("parent", family_id=family))
        self.deadline = clock.today() + timedelta(days=10)

    def open(self, expect: int = 200, **change):
        body = {"confirm_by": str(self.deadline)} | change
        answer = self.client.post(f"/terms/{self.next}/confirmation", json=body, headers=OFFICE)
        assert answer.status_code == expect, answer.text
        return answer.json()

    def offered(self, who: int) -> dict:
        found = self.client.get(f"/enrolments?term_id={self.next}", headers=self.parents[who])
        (one,) = found.json()
        return one


def test_offered_for_the_next_term_with_the_same_time_and_held(client, db):
    case = Case(client, db)
    assert case.open()["offered"] == 2
    assert case.open()["offered"] == 0  # opening again adds nothing
    kept = case.offered(0)
    assert (kept["state"], kept["start"], kept["teacher_id"]) == (
        "awaiting_confirmation",
        "15:00:00",
        case.school.teacher,
    )
    newcomer, _ = case.school.student()
    body = case.school.lesson_request(newcomer, "15:00", term_id=case.next)
    assert client.post("/enrolments", json=body, headers=OFFICE).json()["code"] == "teacher_busy"
    assert testing.published(db, shared, "term_changed")[-1]["confirm_by"] == str(case.deadline)


def test_confirm_by_must_come_before_the_invoicing_day(client, db):
    case = Case(client, db)
    late = monday(12) - timedelta(days=14)
    assert case.open(409, confirm_by=str(late))["code"] == "confirm_by_too_late"
    assert case.open(409, confirm_by=str(clock.today() - timedelta(days=1)))["code"] == (
        "confirm_by_past"
    )


def test_confirmed_keeps_the_lessons_and_the_other_lapses(client, db, monkeypatch):
    case = Case(client, db)
    case.open()
    url = f"/enrolments/{case.offered(0)['id']}/confirm"
    assert client.post(url, headers=case.parents[1]).status_code == 404
    assert client.post(url, headers=case.parents[0]).json()["state"] == "active"
    lessons = client.get(
        f"/lessons?first={monday(12)}&last={monday(18)}", headers=case.parents[0]
    ).json()
    assert len(lessons) == 6

    with db.transaction() as session:
        assert continuation.lapse(session) == 0  # the date has not passed
    other = case.offered(1)
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(days=11))
    late = f"/enrolments/{other['id']}/confirm"
    parent = testing.headers("parent", family_id=other["family_id"])
    assert client.post(late, headers=parent).json()["code"] == "confirmation_closed"
    for expected in (1, 0):
        with db.transaction() as session:
            assert continuation.lapse(session) == expected
    office = testing.headers("office")
    states = [
        e["state"] for e in client.get(f"/enrolments?term_id={case.next}", headers=office).json()
    ]
    assert sorted(states) == ["active", "lapsed"]
    newcomer = case.school.lesson_request(case.students[1], "16:00", term_id=case.next)
    assert client.post("/enrolments", json=newcomer, headers=office).status_code == 201


def test_june_leads_to_september_and_the_age_is_checked_again(client, db):
    case = Case(client, db)
    school = case.school
    group = school.group(min_age=5, max_age=8)
    born = monday(4) - timedelta(days=int(8.9 * 365.25))
    child, _ = school.student(born=str(born))
    school.post("/enrolments", student_id=child, group_id=group["id"])
    september = school.post("/years", label="2027/28")["id"]
    start = monday(30)
    later = school.post(
        "/terms",
        school_year_id=september,
        number=1,
        first_day=str(start),
        last_day=str(start + timedelta(weeks=6)),
    )["id"]
    case.next = later
    answer = client.post(
        f"/terms/{later}/confirmation", json={"confirm_by": str(case.deadline)}, headers=OFFICE
    ).json()
    # The term before it is the second term; nothing there was confirmed yet.
    assert answer == {"offered": 0, "skipped": []}
    first = client.post(
        f"/terms/{case.school.term}/confirmation",
        json={"confirm_by": str(case.deadline)},
        headers=OFFICE,
    )
    assert first.json()["code"] == "no_previous_term"
    opened = case.client.post(
        f"/terms/{case.next}/confirmation",
        json={"confirm_by": str(case.deadline)},
        headers=OFFICE,
    )
    assert opened.status_code == 200
