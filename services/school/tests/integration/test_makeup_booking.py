import threading
from datetime import timedelta

import pytest

from app.db import makeup
from app.db.models import shared
from app.events import blocks
from common import clock, testing
from tests.school import OFFICE, School

pytestmark = pytest.mark.integration


class Case:
    """Two students with weekly lessons of one teacher, the first lesson of each cancelled."""

    def __init__(self, client, db, cancel: bool = True) -> None:
        self.client, self.db = client, db
        self.school = School(client)
        self.parents, self.students = [], []
        for start in ("15:00", "16:00"):
            student, family = self.school.student()
            self.school.post("/enrolments", **self.school.lesson_request(student, start))
            self.students.append(student)
            self.parents.append(testing.headers("parent", family_id=family))
        self.firsts = [x for x in self.school.lessons() if x["day"] == str(self.school.first)]
        if cancel:
            self.school.post(
                "/lessons/cancel", lesson_ids=[x["id"] for x in self.firsts], confirm=True
            )

    def offer(self, day_offset: int = 8, start: str = "10:00", expect: int = 201):
        return self.client.post(
            "/makeup-offers",
            json={
                "room_id": self.school.piano_room,
                "day": str(self.school.first + timedelta(days=day_offset)),
                "start": start,
                "minutes": 45,
            },
            headers=testing.headers("teacher", teacher_id=self.school.teacher),
        )

    def rights(self, who: int) -> dict:
        return self.client.get("/my/makeup-rights", headers=self.parents[who]).json()

    def book(self, who: int, offer: str):
        right = self.rights(who)["rights"][0]
        body = {"participant_id": right["participant_id"], "offer_id": offer}
        return self.client.post("/makeup-bookings", json=body, headers=self.parents[who])


def test_an_offer_must_fit_the_timetable_and_occupies_its_time(client, db):
    case = Case(client, db, cancel=False)
    assert case.offer(day_offset=7, start="15:15").json()["code"] == "teacher_busy"
    assert case.offer(start="21:00").json()["code"] == "outside_opening_hours"
    assert case.offer().status_code == 201
    other, _ = case.school.student()
    body = case.school.lesson_request(other, "10:00", weekday=1)
    assert client.post("/enrolments", json=body, headers=OFFICE).json()["code"] == "teacher_busy"


def test_book_once_and_cancel_in_time_gives_the_right_back(client, db):
    case = Case(client, db)
    offer = case.offer().json()["id"]
    (right,) = case.rights(0)["rights"]
    assert [o["id"] for o in right["offers"]] == [offer]
    booked = case.book(0, offer)
    assert booked.status_code == 201, booked.text
    (event,) = testing.published(db, shared, "makeup_booked")
    assert event["start"] == "10:00"
    assert case.rights(0)["rights"] == []
    cancel = f"/makeup-bookings/{booked.json()['id']}/cancel"
    assert client.post(cancel, headers=case.parents[1]).status_code == 404
    assert client.post(cancel, headers=case.parents[0]).json() == {"state": "returned"}
    assert len(case.rights(0)["rights"]) == 1
    assert case.book(1, offer).status_code == 201


def test_the_teacher_cancelling_the_makeup_returns_the_right(client, db):
    case = Case(client, db)
    case.book(0, case.offer().json()["id"])
    (lesson,) = [x for x in case.school.lessons() if x["kind"] == "makeup"]
    case.school.post("/lessons/cancel", lesson_ids=[lesson["id"]], confirm=True)
    assert len(case.rights(0)["rights"]) == 1  # and the make-up itself gives no new one


def test_two_parents_book_one_offer_and_one_succeeds(client, db):
    case = Case(client, db)
    offer = case.offer().json()["id"]
    barrier, answers = threading.Barrier(2), []

    def book(who: int) -> None:
        barrier.wait()
        answers.append(case.book(who, offer).status_code)

    threads = [threading.Thread(target=book, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(answers) == [201, 409]


def test_blocked_family_cannot_book_but_still_gets_money_back(client, db, monkeypatch):
    case = Case(client, db)
    offer = case.offer().json()["id"]
    family = case.parents[0]
    family_id = client.get("/enrolments", headers=family).json()[0]["family_id"]
    testing.deliver(
        db,
        shared,
        blocks.family_block_changed,
        "family_block_changed",
        {"family_id": family_id, "blocked": True},
    )
    assert case.rights(0)["blocked"] is True
    assert case.book(0, offer).json()["code"] == "family_blocked"

    # Every lesson of the term is marked; then the term ends.
    real = clock.now
    monkeypatch.setattr(clock, "now", lambda: real() + timedelta(weeks=20))
    with db.transaction() as session:
        assert makeup.report_expired(session) == 0  # unmarked lessons: wait
    office = testing.headers("office")
    answer = client.get(
        f"/lessons?first={case.school.first}&last={case.school.last}", headers=office
    )
    for lesson in answer.json():
        if lesson["state"] != "planned":
            continue
        marks = [
            {"participant_id": s["participant_id"], "mark": "attended"} for s in lesson["students"]
        ]
        client.put(f"/lessons/{lesson['id']}/marks", json={"marks": marks}, headers=office)
    for expected in (2, 0):
        with db.transaction() as session:
            assert makeup.report_expired(session) == expected
    events = testing.published(db, shared, "makeup_expired")
    assert len(events) == 2 and all(len(e["lesson_ids"]) == 1 for e in events)
    assert clock.now() > real()
