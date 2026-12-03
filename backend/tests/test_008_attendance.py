"""Spec 008 Attendance and cancellations."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from test_004_timetable import TUESDAY, School, at
from test_005_messages import emails, texts

from songthrush.common import clock

PRAGUE = ZoneInfo("Europe/Prague")


class Term(School):
    """The school of spec 004, with a clock that the test sets."""

    def __init__(self, world, monkeypatch):
        super().__init__(world)
        world.deliver("identity", "messages", source="school")
        self.monkeypatch = monkeypatch

    def now_is(self, moment):
        """Set the clock to a Prague time. Sessions end, so the office signs in again."""
        stamp = datetime.fromisoformat(moment).replace(tzinfo=PRAGUE).timestamp()
        self.monkeypatch.setattr(clock, "now", lambda: stamp)
        self.api = at(self.world, "school", self.world.login("reditel@example.com"))

    def teaching(self, email="ucitel@example.com"):
        return at(self.world, "school", self.world.login(email))

    def lesson_on(self, weekly, day):
        rows = self.api.get(f"/api/school/timetable/{weekly['id']}/lessons").json()
        [row] = [row for row in rows if row["date"] == day]
        return row

    def tiny_room(self):
        return self.room(self.main, "Komora", size=1)

    def solo(self, **changes):
        """Anna, Monday 15:00-15:45, the first teacher."""
        return self.planned([self.anna], **changes)

    def ensemble(self, **changes):
        """Cyril and Dana, Monday 16:00-17:00, the first teacher."""
        data = {"group_id": self.group, "room_id": self.piano_room, "start": "16:00", **changes}
        return self.planned([self.cyril, self.dana], **data)

    def cancel(self, first, last, teacher=None):
        data = {"teacher_id": teacher or self.teacher, "first": first, "last": last}
        response = self.api.post("/api/school/cancellations", json=data)
        assert response.status_code == 200, response.text
        return response.json()["lessons"]


@pytest.fixture
def term(world, monkeypatch):
    return Term(world, monkeypatch)


def mark(client, lesson, *marks):
    students = [{"student_id": s, "mark": m, "note": note} for s, m, note in marks]
    return client.put(f"/api/school/my/lessons/{lesson['id']}", json={"students": students})


def marks_in(client, lesson):
    [found] = [
        row for row in client.get("/api/school/my/lessons").json() if row["id"] == lesson["id"]
    ]
    return {s["student_id"]: (s["mark"], s["note"]) for s in found["students"]}


def excuse(parent, lesson, student):
    url = f"/api/school/my/lessons/{lesson['id']}/excuse"
    return parent.post(url, json={"student_id": student})


def test_a1_a_teacher_marks_each_of_their_past_lessons_per_student(term):
    violin, group = term.solo(), term.ensemble()
    foreign = term.planned([term.ben], teacher_id=term.other, room_id=term.far)
    term.now_is("2030-09-02T18:00")
    first = term.lesson_on(violin, "2030-09-02")
    together = term.lesson_on(group, "2030-09-02")
    next_week = term.lesson_on(violin, "2030-09-09")
    teacher = term.teaching()

    listed = teacher.get("/api/school/my/lessons").json()
    assert sorted(row["id"] for row in listed) == sorted([first["id"], together["id"]])

    marked = mark(
        teacher,
        together,
        (term.cyril, "attended", "Zahrát stupnici"),
        (term.dana, "excused", ""),
    )
    assert marked.status_code == 200, marked.text
    assert marks_in(teacher, together) == {
        term.cyril: ("attended", "Zahrát stupnici"),
        term.dana: ("excused", ""),
    }
    for value in ("not_excused", "cancelled_teacher", "attended"):
        assert mark(teacher, first, (term.anna, value, "")).status_code == 200
        assert marks_in(teacher, first) == {term.anna: (value, "")}
        status = "cancelled_teacher" if value == "cancelled_teacher" else "planned"
        assert term.lesson_on(violin, "2030-09-02")["status"] == status

    future = mark(teacher, next_week, (term.anna, "attended", ""))
    assert (future.status_code, future.json()["detail"]) == (422, "not_yet")
    theirs = term.lesson_on(foreign, "2030-09-02")
    assert mark(teacher, theirs, (term.ben, "attended", "")).status_code == 404
    assert mark(teacher, first, (term.ben, "attended", "")).status_code == 422
    assert mark(teacher, first, (term.anna, "late", "")).status_code == 422
    assert mark(term.api, first, (term.anna, "attended", "")).status_code == 403


def test_a2_parents_read_their_childrens_notes_and_teachers_only_their_students(term):
    group = term.ensemble()
    violin = term.solo()
    term.now_is("2030-09-02T18:00")
    teacher = term.teaching()
    together = term.lesson_on(group, "2030-09-02")
    assert mark(teacher, together, (term.cyril, "attended", "Scales")).status_code == 200
    own = term.lesson_on(violin, "2030-09-02")
    assert mark(teacher, own, (term.anna, "attended", "Etuda 3")).status_code == 200

    smith = term.sign_in_parent("smith@example.com")
    cyril, dana = smith.get("/api/school/my/timetable").json()
    [note] = cyril["notes"]
    assert (note["date"], note["course"], note["note"]) == ("2030-09-02", "Soubor", "Scales")
    assert (note["teacher"], note["mark"]) == ("ucitel@example.com", "attended")
    assert dana["notes"] == []
    assert "Etuda" not in smith.get("/api/school/my/timetable").text
    novak = term.sign_in_parent("novak@example.com")
    assert "Scales" not in novak.get("/api/school/my/timetable").text

    other = term.teaching("druhy@example.com")
    seen = other.get("/api/school/my/lessons")
    assert seen.status_code == 200
    assert "Scales" not in seen.text and "Etuda" not in seen.text
    assert mark(other, together, (term.cyril, "attended", "")).status_code == 404
    assert smith.get("/api/school/my/lessons").status_code == 403


def test_a3_an_excuse_24_hours_before_counts_as_excused_a_later_one_does_not(term):
    violin = term.solo()
    term.now_is("2030-09-01T15:00")  # exactly 24 hours before
    smith = term.sign_in_parent("smith@example.com")
    novak = term.sign_in_parent("novak@example.com")
    first = term.lesson_on(violin, "2030-09-02")
    assert excuse(smith, first, term.anna).status_code == 404  # not their child
    answer = excuse(novak, first, term.anna)
    assert (answer.status_code, answer.json()) == (200, {"mark": "excused"})
    again = excuse(novak, first, term.anna)
    assert (again.status_code, again.json()["detail"]) == (409, "already_marked")

    term.now_is("2030-09-08T15:01")  # 23 hours 59 minutes before
    novak = term.sign_in_parent("novak@example.com")
    second = term.lesson_on(violin, "2030-09-09")
    assert excuse(novak, second, term.anna).json() == {"mark": "not_excused"}
    late = excuse(novak, first, term.anna)
    assert late.status_code == 409

    # A coming lesson with an excuse still follows a change of the timetable.
    third = term.lesson_on(violin, "2030-09-16")
    assert excuse(novak, third, term.anna).json() == {"mark": "excused"}
    url = f"/api/school/timetable/{violin['id']}"
    assert term.api.put(url, json=term.lesson(start="16:00")).status_code == 200
    assert term.lesson_on(violin, "2030-09-16")["start"] == "16:00"
    [anna, _] = novak.get("/api/school/my/timetable").json()
    rows = {row["date"]: row for row in anna["lessons"]}
    assert (rows["2030-09-16"]["mark"], rows["2030-09-16"]["can_excuse"]) == ("excused", False)
    assert (rows["2030-09-23"]["mark"], rows["2030-09-23"]["can_excuse"]) == (None, True)

    term.now_is("2030-09-23T16:00")  # it has begun
    novak = term.sign_in_parent("novak@example.com")
    begun = excuse(novak, term.lesson_on(violin, "2030-09-23"), term.anna)
    assert (begun.status_code, begun.json()["detail"]) == (422, "past")


def test_a4_the_office_cancels_all_of_a_teachers_lessons_on_chosen_days(term):
    monday = term.solo()
    tuesday = term.ensemble(weekday=TUESDAY)
    foreign = term.planned([term.ben], teacher_id=term.other, room_id=term.far)
    assert term.cancel("2030-09-02", "2030-09-03") == 2

    for weekly, day in ((monday, "2030-09-02"), (tuesday, "2030-09-03")):
        assert term.lesson_on(weekly, day)["status"] == "cancelled_teacher"
    assert term.lesson_on(foreign, "2030-09-02")["status"] == "planned"
    assert term.lesson_on(monday, "2030-09-09")["status"] == "planned"
    assert term.lesson_on(tuesday, "2030-09-10")["status"] == "planned"
    assert term.cancel("2030-09-02", "2030-09-03") == 0

    term.now_is("2030-09-03T20:00")
    teacher = term.teaching()
    lesson = term.lesson_on(tuesday, "2030-09-03")
    assert marks_in(teacher, lesson) == {
        term.cyril: ("cancelled_teacher", ""),
        term.dana: ("cancelled_teacher", ""),
    }
    backwards = {"teacher_id": term.teacher, "first": "2030-09-10", "last": "2030-09-09"}
    assert term.api.post("/api/school/cancellations", json=backwards).status_code == 422
    assert teacher.post("/api/school/cancellations", json=backwards).status_code == 403


def test_a5_the_office_moves_a_cancelled_group_lesson_to_a_free_date(term):
    violin, group = term.solo(), term.ensemble()
    term.planned([term.ben], teacher_id=term.other, room_id=term.far, weekday=TUESDAY)
    term.planned(
        [term.cyril], teacher_id=term.other, room_id=term.plain, weekday=TUESDAY, start="17:00"
    )
    term.cancel("2030-09-02", "2030-09-02")
    lesson = term.lesson_on(group, "2030-09-02")
    [listed] = term.api.get("/api/school/cancelled-lessons").json()
    assert (listed["id"], listed["course"], listed["date"]) == (
        lesson["id"],
        "Soubor",
        "2030-09-02",
    )

    def move(day, start, room=None, which=lesson):
        data = {"date": day, "start": start, "room_id": room or term.piano_room}
        return term.api.post(f"/api/school/lessons/{which['id']}/move", json=data)

    def refused(rule, response):
        assert response.status_code in (409, 422), (rule, response.text)
        assert response.json()["detail"] == rule

    refused("teacher_busy", move("2030-09-09", "16:30"))  # its own next meeting
    refused("room_busy", move("2030-09-10", "15:00", term.far))
    refused("student_busy", move("2030-09-10", "17:00"))
    refused("outside_teacher_hours", move("2030-09-10", "19:00"))
    refused("room_too_small", move("2030-09-10", "18:00", term.tiny_room()))
    refused("no_teaching", move("2030-10-28", "16:00"))  # a break
    refused("invalid", move("2030-09-02", "18:00"))  # the same date
    own = term.lesson_on(violin, "2030-09-02")
    refused("group_only", move("2030-09-10", "14:00", which=own))
    refused("not_cancelled", move("2030-09-10", "14:00", which=term.lesson_on(group, "2030-09-09")))

    moved = move("2030-09-10", "14:00")
    assert moved.status_code == 200, moved.text
    row = term.lesson_on(group, "2030-09-10")
    assert (row["id"], row["start"], row["end"], row["status"]) == (
        lesson["id"],
        "14:00",
        "15:00",
        "planned",
    )
    assert term.api.get("/api/school/cancelled-lessons").json() == []

    smith = term.sign_in_parent("smith@example.com")
    for child in smith.get("/api/school/my/timetable").json():
        [seen] = [x for x in child["lessons"] if x["id"] == lesson["id"]]
        assert (seen["date"], seen["start"], seen["moved_from"], seen["mark"]) == (
            "2030-09-10",
            "14:00",
            "2030-09-02",
            None,
        )

    # What is planned later does not clash with the moved lesson either.
    term.refused("teacher_busy", [term.old], weekday=TUESDAY, start="14:30")
    # A change of the weekly lesson makes no new lesson on the old date.
    url = f"/api/school/timetable/{group['id']}"
    body = term.lesson(
        [term.cyril, term.dana], group_id=term.group, room_id=term.piano_room, start="16:15"
    )
    assert term.api.put(url, json=body).status_code == 200
    dates = [d.isoformat() for d in term.dates(group)]
    assert "2030-09-02" not in dates and "2030-09-10" in dates


def test_a6_a_cancellation_emails_the_parents_and_texts_them_on_the_same_day(term):
    world = term.world
    term.solo()
    term.now_is("2030-09-02T08:00")

    assert term.cancel("2030-09-09", "2030-09-09") == 1  # a later day
    world.deliver("messages", source="school")
    [mail] = emails(world)
    assert mail["To"] == "novak@example.com"
    assert "novak 0" in mail.get_content() and "9. 9. 2030" in mail.get_content()
    assert texts(world) == []

    assert term.cancel("2030-09-02", "2030-09-02") == 1  # today
    world.deliver("messages", source="school")
    assert len(emails(world)) == 2
    [text] = texts(world)
    assert text.startswith("To: +420 000 novak\n\n")
    assert "2. 9. 2030" in text and "15:00" in text


def test_a6_a_teachers_own_mark_tells_the_parents_once(term):
    world = term.world
    violin = term.solo()
    term.now_is("2030-09-03T09:00")
    teacher = term.teaching()
    lesson = term.lesson_on(violin, "2030-09-02")
    for _ in range(2):
        assert mark(teacher, lesson, (term.anna, "cancelled_teacher", "")).status_code == 200
    world.deliver("messages", source="school")
    assert len(emails(world)) == 1
    assert texts(world) == []  # marked the day after
