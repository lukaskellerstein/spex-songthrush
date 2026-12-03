"""Spec 017 Concerts."""

import pytest
from test_004_timetable import TUESDAY, at
from test_005_messages import emails
from test_008_attendance import Term

from songthrush.school.models import ConcertItem

MONDAY_DATE = "2030-12-09"


class Concerts(Term):
    def concert(self, program=None, **changes):
        """In the garden hall on a Monday, 15:30 to 18:00; Ben plays with the first teacher."""
        data = {
            "date": MONDAY_DATE,
            "start": "15:30",
            "end": "18:00",
            "room_id": self.far,
            "program": program or [self.item(self.ben)],
        }
        data.update(changes)
        return self.api.post("/api/school/concerts", json=data)

    def item(self, student, teacher=None, piece="Menuet"):
        return {"student_id": student, "piece": piece, "teacher_id": teacher or self.teacher}

    def planned_concert(self, program=None, **changes):
        response = self.concert(program, **changes)
        assert response.status_code == 201, response.text
        return response.json()

    def status(self, weekly, day=MONDAY_DATE):
        return self.lesson_on(weekly, day)["status"]

    def free_time(self, day=MONDAY_DATE, start="17:00", email="ucitel@example.com", **changes):
        data = {"date": day, "start": start, "length_minutes": 45, "room_id": self.plain}
        data.update(changes)
        return self.teaching(email).post("/api/school/my/free-times", json=data)


@pytest.fixture
def term(world, monkeypatch):
    return Concerts(world, monkeypatch)


def refused(rule, response):
    assert response.status_code in (409, 422), (rule, response.text)
    assert response.json()["detail"] == rule


def test_a1_the_office_plans_a_concert_with_its_program(term):
    term.now_is("2030-09-01T10:00")
    program = [term.item(term.ben, piece="Menuet"), term.item(term.anna, term.other, "Gavota")]
    made = term.planned_concert(program)
    assert (made["date"], made["start"], made["end"]) == (MONDAY_DATE, "15:30", "18:00")
    assert (made["building"], made["room"]) == ("Zahrada", "Zahradní")
    assert [(row["student"], row["piece"], row["teacher"]) for row in made["program"]] == [
        ("novak 1", "Menuet", "ucitel@example.com"),
        ("novak 0", "Gavota", "druhy@example.com"),
    ]
    assert term.api.get("/api/school/concerts").json() == [made]

    # D1: also outside the building's opening hours.
    term.planned_concert(date="2030-12-14", start="19:00", end="21:30")

    refused("past", term.concert(date="2030-08-31"))
    refused(
        "invalid",
        term.concert(
            date="2030-12-16", teacher_id=None, program=[term.item(term.ben, teacher="nobody")]
        ),
    )
    assert term.concert(date="2030-12-16", end="15:30").status_code == 422
    assert (
        term.concert(date="2030-12-16", program=[term.item(term.ben, piece=" ")]).status_code == 422
    )
    teacher = at(term.world, "school", term.world.login("ucitel@example.com"))
    assert teacher.get("/api/school/concerts").status_code == 403


def test_a2_the_hall_and_the_program_teachers_are_booked_for_that_evening(term):
    group = term.ensemble(teacher_id=term.other, weekday=TUESDAY)
    term.now_is("2030-09-01T10:00")
    inside = term.free_time(start="17:00")
    outside = term.free_time(start="14:00")
    assert (inside.status_code, outside.status_code) == (201, 201)
    term.planned_concert()

    # The free time during the concert is gone, the other one stays.
    left = term.teaching().get("/api/school/my/free-times").json()["free"]
    assert [t["id"] for t in left] == [outside.json()["id"]]

    # Nothing else can be put there: the teacher, the hall or a student of the program.
    refused("teacher_busy", term.free_time(start="16:00"))
    refused("travel_time", term.free_time(start="14:45"))  # no time to get across
    other = {"email": "druhy@example.com"}
    refused("room_busy", term.free_time(start="16:00", room_id=term.far, **other))
    term.refused("teacher_busy", [term.old], start="16:00")
    term.refused("room_busy", [term.old], teacher_id=term.other, room_id=term.far, start="16:00")
    term.refused("student_busy", [term.ben], teacher_id=term.other, start="16:00")
    refused("teacher_busy", term.concert(start="17:00", end="19:00", room_id=term.piano_room))
    refused("room_busy", term.concert([term.item(term.anna, term.other)]))

    # A cancelled group lesson cannot be moved there.
    term.cancel("2030-09-10", "2030-09-10", teacher=term.other)
    moved = term.api.post(
        f"/api/school/lessons/{term.lesson_on(group, '2030-09-10')['id']}/move",
        json={"date": MONDAY_DATE, "start": "16:00", "room_id": term.far},
    )
    refused("room_busy", moved)

    # What does not touch the concert is planned; the Monday time is for the whole term.
    term.planned([term.old], teacher_id=term.other, start="16:00")

    # A trial lesson that is already there has to be moved first.
    wish = {
        "email": "nova@example.com",
        "parent_name": "Nová",
        "phone": "+420 1",
        "language": "cs",
        "child_name": "Nela",
        "birth_date": "2020-01-01",
        "instrument_id": term.violin,
        "days": [0],
        "times": "",
        "plays": "",
        "notice_seen": True,
    }
    assert term.world.client("school").post("/api/school/apply", json=wish).status_code == 202
    [application] = term.api.get("/api/school/applications").json()
    trial = {"date": "2030-12-16", "start": "17:00", "teacher_id": term.teacher}
    url = f"/api/school/applications/{application['id']}/trial"
    response = term.api.post(url, json={**trial, "room_id": term.plain})
    assert response.status_code == 200, response.text
    refused("trial_there", term.concert(date="2030-12-16"))


def test_a3_clashing_lessons_are_cancelled_by_the_school_and_parents_are_told(term):
    violin = term.solo()  # the program teacher, until 15:45
    group = term.ensemble()  # the program teacher
    in_hall = term.planned([term.old], teacher_id=term.other, room_id=term.far, start="17:00")
    free = term.planned([term.ben], teacher_id=term.other, room_id=term.plain, start="13:00")
    term.now_is("2030-09-01T10:00")
    term.world.deliver("messages", source="school")
    before = {m["Message-ID"] or m.as_string() for m in emails(term.world)}

    term.planned_concert([term.item(term.anna)])
    assert [term.status(x) for x in (violin, group, in_hall)] == ["cancelled_school"] * 3
    assert term.status(free) == "planned"
    assert term.status(violin, "2030-12-02") == "planned"
    term.world.deliver("messages", source="school")
    told = [m for m in emails(term.world) if (m["Message-ID"] or m.as_string()) not in before]
    cancelled = [m for m in told if m["Subject"] in ("Zrušená hodina", "Lesson cancelled")]
    # Anna's violin, Cyril and Dana in the ensemble, and the lesson in the hall.
    assert sorted(m["To"] for m in cancelled) == [
        "novak@example.com",
        "smith@example.com",
        "smith@example.com",
        "stary@example.com",
    ]

    # The make-up rules: a right for the individual lesson, none for the group.
    parent = term.sign_in_parent("novak@example.com")
    anna, _ben = parent.get("/api/school/my/makeups").json()
    assert [(r["date"], r["reason"]) for r in anna["rights"]] == [(MONDAY_DATE, "cancelled")]
    smith = term.sign_in_parent("smith@example.com")
    assert [c["rights"] for c in smith.get("/api/school/my/makeups").json()] == [[], []]


def test_a3_a_lesson_of_a_program_student_and_one_planned_later_are_cancelled(term):
    own = term.planned([term.ben], teacher_id=term.other, start="17:00")
    term.now_is("2030-09-01T10:00")
    term.planned_concert()
    assert term.status(own) == "cancelled_school"

    # A group that a program student joins at that time loses that evening.
    group = term.ensemble(
        teacher_id=term.other, room_id=term.piano_room, start="16:00", weekday=TUESDAY
    )
    term.planned_concert([term.item(term.cyril)], date="2030-12-10", start="16:30")
    assert term.status(group, "2030-12-10") == "cancelled_school"
    # The weekly time itself can still be changed.
    response = term.api.put(f"/api/school/timetable/{group['id']}", json=group)
    assert response.status_code == 200, response.text
    assert term.status(group, "2030-12-10") == "cancelled_school"


def test_a4_parents_see_their_childs_concerts_and_the_office_the_photo_answer(term):
    term.now_is("2030-09-01T10:00")
    novak = term.sign_in_parent("novak@example.com")
    url = f"/api/school/my/students/{term.anna}/photo"
    assert novak.put(url, json={"photo": True}).status_code == 200
    term.planned_concert([term.item(term.anna), term.item(term.cyril, term.other, "Polka")])

    [seen] = novak.get("/api/school/my/concerts").json()
    assert (seen["date"], seen["start"], seen["room"]) == (MONDAY_DATE, "15:30", "Zahradní")
    assert [(r["student"], r["piece"]) for r in seen["program"]] == [("novak 0", "Menuet")]
    stary = term.sign_in_parent("stary@example.com")
    assert stary.get("/api/school/my/concerts").json() == []

    [concert] = term.api.get("/api/school/concerts").json()
    assert [(r["student"], r["photo"]) for r in concert["program"]] == [
        ("novak 0", True),
        ("smith 0", False),
    ]


def test_a_program_is_part_of_the_familys_data_and_goes_with_it(term):
    from songthrush.school import download, retention
    from songthrush.school.models import Family

    term.now_is("2030-09-01T10:00")
    term.planned_concert([term.item(term.anna)])
    with term.world.db("school") as db:
        family = db.query(Family).filter_by(email="novak@example.com").one()
        [row] = download._school_data(db, family)["concerts"]
        assert (row["piece"], str(row["date"])) == ("Menuet", MONDAY_DATE)
        retention.delete_family(db, family)
        assert db.query(ConcertItem).count() == 0
