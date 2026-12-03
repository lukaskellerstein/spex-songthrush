"""Spec 006 Joining the school."""

from datetime import date
from email import message_from_bytes, policy

import pytest
from test_004_timetable import MONDAY, TUESDAY, School, at, weekdays


class Joining(School):
    def __init__(self, world):
        super().__init__(world)
        self.public = world.client("school")
        world.deliver("identity", "messages", source="school")

    def apply(self, child="Eva Malá", email="mala@example.com", **changes):
        data = {
            "parent_name": "Petra Malá",
            "email": email,
            "phone": "+420 111",
            "language": "en",
            "child_name": child,
            "birth_date": "2021-05-05",
            "instrument_id": self.violin,
            "days": [MONDAY],
            "times": "after 15:00",
            "plays": "a little recorder",
            "notice_seen": True,
        }
        data.update(changes)
        return self.public.post("/api/school/apply", json=data)

    def applied(self, child="Eva Malá", email="mala@example.com", **changes):
        response = self.apply(child, email, **changes)
        assert response.status_code == 202, response.text
        return next(a for a in reversed(self.applications()) if a["student"]["name"] == child)

    def applications(self):
        response = self.api.get("/api/school/applications")
        assert response.status_code == 200, response.text
        return response.json()

    def act(self, application, what, **data):
        return self.api.post(f"/api/school/applications/{application['id']}/{what}", json=data)

    def trial(self, application, **changes):
        data = {
            "date": "2030-09-09",
            "start": "16:00",
            "teacher_id": self.teacher,
            "room_id": self.plain,
        }
        return self.act(application, "trial", **{**data, **changes})

    def offer(self, application, **changes):
        data = {
            "year": 2030,
            "term": 1,
            "weekday": MONDAY,
            "start": "16:00",
            "teacher_id": self.teacher,
            "room_id": self.plain,
            "length_minutes": 45,
        }
        data.update(changes)
        return self.act(application, "offer", **data)

    def waiting(self):
        response = self.api.get("/api/school/waiting")
        assert response.status_code == 200, response.text
        return response.json()

    def emails(self, to):
        """The (subject, body) of every email written for this address."""
        self.world.deliver("identity", "messages", source="school")
        found = []
        for path in sorted((self.world.outbox / "email").glob("*.eml")):
            mail = message_from_bytes(path.read_bytes(), policy=policy.default)
            if mail["To"] == to:
                found.append((mail["Subject"], mail.get_content()))
        return found

    def answer(self, parent, application, what):
        return parent.post(f"/api/school/my/offers/{application['id']}/{what}")


@pytest.fixture
def school(world):
    return Joining(world)


def test_a1_a_parent_applies_without_signing_in_and_gets_an_account(school):
    options = school.public.get("/api/school/apply")
    assert options.status_code == 200, options.text
    assert {"id": school.violin, "name": "Housle"} in options.json()["instruments"]
    assert [g["id"] for g in options.json()["groups"]] == [school.group]

    assert school.apply(notice_seen=False).status_code == 422  # the privacy notice first
    assert school.apply(group_id=school.group).status_code == 422  # one course, not two
    assert school.apply(days=[]).status_code == 422
    assert school.apply(email="ucitel@example.com").status_code == 409  # a staff address
    assert school.applications() == []

    first = school.applied()
    assert (first["course"], first["status"], first["days"]) == ("Housle", "waiting", [MONDAY])
    assert (first["times"], first["plays"]) == ("after 15:00", "a little recorder")
    assert first["family"]["language"] == "en"

    # A second application with the same email joins the family and changes nothing in it.
    school.applied(
        "Filip Malý", parent_name="Someone Else", instrument_id=None, group_id=school.group
    )
    school.apply()  # sent twice: one application
    assert len(school.applications()) == 2
    [family] = [
        f for f in school.api.get("/api/school/families").json() if f["email"] == "mala@example.com"
    ]
    assert family["name"] == "Petra Malá"
    assert [s["name"] for s in family["students"]] == ["Eva Malá", "Filip Malý"]

    parent = school.sign_in_parent("mala@example.com")
    assert parent.get("/api/school/my/family").json()["name"] == "Petra Malá"
    assert parent.get("/api/school/applications").status_code == 403
    assert school.public.get("/api/school/applications").status_code == 401


def test_a2_the_waiting_list_is_first_come_first_served(school):
    held = school.planned([school.anna], start="16:00")
    school.applied("Eva Malá")
    school.applied("Ota Pozdní", "pozdni@example.com")
    school.applied(
        "Gita Skupinová", "skupina@example.com", instrument_id=None, group_id=school.group
    )

    lists = {(w["instrument_id"], w["group_id"]): w for w in school.waiting()}
    violin = lists[school.violin, None]
    assert [a["student"] for a in violin["applications"]] == ["Eva Malá", "Ota Pozdní"]
    assert (violin["first"]["student"], violin["freed"]) == ("Eva Malá", [])
    assert lists[None, school.group]["first"]["student"] == "Gita Skupinová"

    # The office removes the lesson: its place is free, and the list says who is first.
    assert school.api.delete(f"/api/school/timetable/{held['id']}").status_code == 204
    [violin] = [w for w in school.waiting() if w["instrument_id"] == school.violin]
    [free] = violin["freed"]
    assert (free["weekday"], free["start"], free["teacher_id"]) == (
        MONDAY,
        "16:00",
        school.teacher,
    )
    assert violin["first"]["student"] == "Eva Malá"

    # Offering that place takes it, and the next one moves up.
    assert school.offer(school.applications()[0]).status_code == 200
    [violin] = [w for w in school.waiting() if w["instrument_id"] == school.violin]
    assert (violin["first"]["student"], violin["freed"]) == ("Ota Pozdní", [])


def test_a3_a_trial_lesson_clashes_with_nothing_and_the_parent_is_emailed(school):
    school.planned([school.anna])  # Monday 15:00-15:45, first teacher, plain room
    eva = school.applied()
    ota = school.applied("Ota Pozdní", "pozdni@example.com")

    def refused(rule, **changes):
        response = school.trial(eva, **changes)
        assert response.status_code in (409, 422), (rule, response.text)
        assert response.json()["detail"] == rule

    refused("teacher_busy", start="15:30", room_id=school.piano_room)
    refused("room_busy", start="15:30", teacher_id=school.other)
    refused("outside_teacher_hours", start="13:00")
    refused("travel_time", start="16:00", room_id=school.far)
    refused("no_teaching", date="2030-10-28")  # a break
    refused("past", date="2020-09-07")
    assert school.emails("mala@example.com") == []

    assert school.trial(eva).status_code == 200
    assert school.trial(eva).status_code == 200  # the same again: no second email
    [(subject, body)] = school.emails("mala@example.com")
    assert subject == "Invitation to a trial lesson"
    for part in ("Eva Malá", "9 September 2030", "16:00", "Obyčejná", "ucitel@example.com"):
        assert part in body

    # The trial now holds the teacher and the room on that day, for others too.
    assert school.trial(ota).json()["detail"] == "teacher_busy"
    assert school.plan([school.ben], start="16:00").json()["detail"] == "teacher_busy"
    assert school.offer(ota).json()["detail"] == "teacher_busy"
    assert school.trial(ota, date="2030-09-16").status_code == 200


def test_a4_an_offer_passes_the_rules_holds_the_place_and_is_emailed(school):
    eva = school.applied()
    ota = school.applied("Ota Pozdní", "pozdni@example.com")
    assert school.offer(eva, start="13:00").json()["detail"] == "outside_teacher_hours"
    assert school.offer(eva, length_minutes=None).json()["detail"] == "invalid"

    response = school.offer(eva)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "offered"
    [(subject, body)] = school.emails("mala@example.com")
    assert subject == "A place for you"
    for part in ("Eva Malá", "Housle", "Monday", "16:00", "Obyčejná", "ucitel@example.com"):
        assert part in body

    # Nobody else gets the held time: not by an offer, not by the timetable.
    assert school.offer(ota).json()["detail"] == "teacher_busy"
    assert school.offer(ota, teacher_id=school.other).json()["detail"] == "room_busy"
    assert school.plan([school.ben], start="16:30").json()["detail"] == "teacher_busy"

    # Held places count in a group's size limit (3), and a held group time keeps its place.
    group = {"group_id": school.group, "room_id": school.far, "weekday": TUESDAY, "start": "17:00"}
    meeting = school.planned([school.anna, school.ben], **group)
    mia, nik = (
        school.applied(name, f"{name}@example.com", instrument_id=None, group_id=school.group)
        for name in ("mia", "nik")
    )
    slot = {"weekday": TUESDAY, "start": "17:00", "room_id": school.far, "length_minutes": None}
    assert school.offer(mia, **slot).status_code == 200
    assert school.offer(nik, **slot).json()["detail"] == "group_full"
    url = f"/api/school/timetable/{meeting['id']}"
    full = school.lesson([school.anna, school.ben, school.cyril], **group)
    assert school.api.put(url, json=full).json()["detail"] == "group_full"
    moved = school.lesson([school.anna], **{**group, "start": "18:00"})
    assert school.api.put(url, json=moved).json()["detail"] == "offer_held"
    assert school.api.delete(url).json()["detail"] == "offer_held"

    # The office can withdraw an offer: the time is free again.
    assert school.act(eva, "withdraw").json()["status"] == "waiting"
    assert school.offer(ota).status_code == 200


def test_a5_accepting_puts_the_student_in_the_timetable_and_declining_frees_it(school):
    eva = school.applied()
    ota = school.applied("Ota Pozdní", "pozdni@example.com")
    assert school.offer(eva).status_code == 200
    parent = school.sign_in_parent("mala@example.com")
    stranger = school.sign_in_parent("pozdni@example.com")

    [offer] = parent.get("/api/school/my/offers").json()
    assert (offer["student"], offer["course"], offer["start"], offer["end"]) == (
        "Eva Malá",
        "Housle",
        "16:00",
        "16:45",
    )
    assert stranger.get("/api/school/my/offers").json() == []
    assert school.answer(stranger, eva, "accept").status_code == 404

    assert school.answer(parent, eva, "decline").status_code == 204
    assert parent.get("/api/school/my/offers").json() == []
    assert school.applications()[0]["status"] == "declined"
    assert school.answer(parent, eva, "accept").status_code == 409
    [violin] = school.waiting()
    assert (violin["first"]["student"], violin["freed"][0]["start"]) == ("Ota Pozdní", "16:00")

    # The declined time goes to the next one, who accepts.
    assert school.offer(ota).status_code == 200
    assert school.answer(stranger, ota, "accept").status_code == 204
    [weekly] = school.api.get("/api/school/timetable?year=2030&term=1").json()
    assert (weekly["start"], weekly["teacher_id"]) == ("16:00", school.teacher)
    assert school.dates(weekly) == weekdays(
        "2030-09-02", "2031-01-31", MONDAY, without=("2030-10-28",)
    )
    [child] = stranger.get("/api/school/my/timetable").json()
    assert child["lessons"][0]["date"] == "2030-09-02"
    assert school.waiting() == []

    # The office can open a declined application again.
    assert school.act(eva, "reopen").json()["status"] == "waiting"

    # Accepting a group offer joins the meeting that is there.
    group = {"group_id": school.group, "room_id": school.far, "weekday": TUESDAY, "start": "17:00"}
    meeting = school.planned([school.anna], **group)
    mia = school.applied("Mia", "mia@example.com", instrument_id=None, group_id=school.group)
    slot = {"weekday": TUESDAY, "start": "17:00", "room_id": school.far, "length_minutes": None}
    assert school.offer(mia, **slot).status_code == 200
    assert school.answer(school.sign_in_parent("mia@example.com"), mia, "accept").status_code == 204
    lessons = school.api.get("/api/school/timetable?year=2030&term=1").json()
    [joined] = [w for w in lessons if w["group_id"]]
    assert joined["id"] == meeting["id"]
    assert [s["student_id"] for s in joined["students"]] == [school.anna, mia["student"]["id"]]


def test_a6_a_place_accepted_during_a_term_starts_on_its_date(school, monkeypatch):
    eva = school.applied()
    assert school.offer(eva, starts_on="2031-03-01").json()["detail"] == "bad_start"
    parent = school.sign_in_parent("mala@example.com")
    assert school.offer(eva, starts_on="2030-11-01").status_code == 200
    [offer] = parent.get("/api/school/my/offers").json()
    assert offer["starts_on"] == "2030-11-01"
    assert school.answer(parent, eva, "accept").status_code == 204

    [weekly] = school.api.get("/api/school/timetable?year=2030&term=1").json()
    expected = weekdays("2030-11-01", "2031-01-31", MONDAY)
    assert school.dates(weekly) == expected
    assert expected[0] == date(2030, 11, 4)

    # In a group, the others keep their dates and the newcomer joins from the start date.
    group = {"group_id": school.group, "room_id": school.far, "weekday": TUESDAY, "start": "17:00"}
    meeting = school.planned([school.anna], **group)
    mia = school.applied("Mia", "mia@example.com", instrument_id=None, group_id=school.group)
    slot = {"weekday": TUESDAY, "start": "17:00", "room_id": school.far, "length_minutes": None}
    assert school.offer(mia, starts_on="2030-11-01", **slot).status_code == 200
    mother = school.sign_in_parent("mia@example.com")
    assert school.answer(mother, mia, "accept").status_code == 204
    rows = school.api.get(f"/api/school/timetable/{meeting['id']}/lessons").json()
    assert {len(r["students"]) for r in rows if r["date"] < "2030-11-01"} == {1}
    assert {len(r["students"]) for r in rows if r["date"] >= "2030-11-01"} == {2}
    [child] = at(school.world, "school", mother).get("/api/school/my/timetable").json()
    assert child["lessons"][0]["date"] == "2030-11-05"
