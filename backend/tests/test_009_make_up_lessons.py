"""Spec 009 Make-up lessons."""

import pytest
from test_004_timetable import TUESDAY, at
from test_005_messages import emails
from test_008_attendance import Term, excuse, mark

from songthrush.school.models import Lesson


class MakeUps(Term):
    def offer(self, day, start="15:00", email="ucitel@example.com", **changes):
        data = {"date": day, "start": start, "length_minutes": 45, "room_id": self.plain}
        data.update(changes)
        return self.teaching(email).post("/api/school/my/free-times", json=data)

    def offered(self, day, start="15:00", **changes):
        response = self.offer(day, start, **changes)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def parent(self):
        """Anna's parent."""
        return self.sign_in_parent("novak@example.com")

    def rights(self, parent=None):
        anna, _ben = (parent or self.parent()).get("/api/school/my/makeups").json()
        return {right["date"]: right for right in anna["rights"]}

    def book(self, parent, lesson, time, student=None):
        data = {"student_id": student or self.anna, "lesson_id": lesson, "free_time_id": time}
        return parent.post("/api/school/my/makeups", json=data)

    def booked(self, lesson, time):
        response = self.book(self.parent(), lesson, time)
        assert response.status_code == 201, response.text
        return response.json()

    def school_cancels(self, lesson):
        with self.world.db("school") as db:
            db.get(Lesson, lesson["id"]).status = "cancelled_school"

    def money_back(self):
        app = self.world.app("school")
        for job in app.state.jobs:
            with app.state.sessions.begin() as db:
                job(db)
        response = self.api.get("/api/school/money-back")
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def term(world, monkeypatch):
    return MakeUps(world, monkeypatch)


def refused(rule, response):
    assert response.status_code in (409, 422), (rule, response.text)
    assert response.json()["detail"] == rule


def test_a1_which_missed_lessons_give_a_right_to_a_make_up(term):
    violin, group = term.solo(), term.ensemble()
    term.now_is("2030-09-01T10:00")
    parent = term.parent()
    for day in ("2030-09-09", "2030-09-16"):  # two excused: one right
        lesson = term.lesson_on(violin, day)
        assert excuse(parent, lesson, term.anna).json() == {"mark": "excused"}
    term.cancel("2030-09-23", "2030-09-23")  # the violin and the group
    term.cancel("2030-09-30", "2030-09-30")
    term.school_cancels(term.lesson_on(violin, "2030-10-07"))

    term.now_is("2030-10-14T20:00")
    missed = term.lesson_on(violin, "2030-10-14")
    assert mark(term.teaching(), missed, (term.anna, "not_excused", "")).status_code == 200

    found = {day: right["reason"] for day, right in term.rights().items()}
    assert found == {
        "2030-09-09": "excused",
        "2030-09-23": "cancelled",
        "2030-09-30": "cancelled",
        "2030-10-07": "cancelled",
    }
    # The group lessons, cancelled too, give nothing.
    assert term.lesson_on(group, "2030-09-23")["status"] == "cancelled_teacher"
    smith = term.sign_in_parent("smith@example.com")
    assert [c["rights"] for c in smith.get("/api/school/my/makeups").json()] == [[], []]


def test_a2_a_teacher_offers_free_times_that_clash_with_nothing(term):
    term.solo()
    term.planned([term.ben], teacher_id=term.other, room_id=term.far, weekday=TUESDAY)
    term.now_is("2030-09-03T09:00")

    refused("teacher_busy", term.offer("2030-09-09", "15:30"))
    refused("room_busy", term.offer("2030-09-10", "15:00", room_id=term.far))
    refused("outside_teacher_hours", term.offer("2030-09-10", "19:00"))
    refused("no_teaching", term.offer("2030-10-28"))  # a break
    refused("past", term.offer("2030-09-02", "18:00"))
    refused("invalid", term.offer("2030-09-10", length_minutes=40))
    made = term.offered("2030-09-10")
    refused("teacher_busy", term.offer("2030-09-10", "15:30"))
    term.offered("2030-09-09", "17:00")
    refused("room_busy", term.offer("2030-09-09", "17:30", email="druhy@example.com"))

    # What is planned later does not clash with the free time either.
    term.refused("teacher_busy", [term.old], weekday=TUESDAY, start="14:30")

    teacher = term.teaching()
    listed = teacher.get("/api/school/my/free-times").json()
    [_monday, tuesday] = listed["free"]
    assert (tuesday["id"], tuesday["start"], tuesday["end"]) == (made, "15:00", "15:45")
    url = f"/api/school/my/free-times/{made}"
    assert term.teaching("druhy@example.com").delete(url).status_code == 404
    assert teacher.delete(url).status_code == 204
    left = teacher.get("/api/school/my/free-times").json()["free"]
    assert made not in [t["id"] for t in left]
    assert term.parent().get("/api/school/my/free-times").status_code == 403


def test_a3_a_parent_books_with_the_own_teacher_a_day_ahead_in_the_same_term(term):
    violin = term.solo()
    term.now_is("2030-09-01T10:00")
    term.cancel("2030-09-02", "2030-09-02")
    own = term.offered("2030-09-10")
    second = term.offered("2030-09-17")
    foreign = term.offered("2030-09-10", email="druhy@example.com", room_id=term.far)
    next_term = term.offered("2031-02-04")
    short = term.offered("2030-09-10", "17:00", length_minutes=30)
    lesson = term.lesson_on(violin, "2030-09-02")["id"]

    parent = term.parent()
    right = term.rights(parent)["2030-09-02"]
    assert [t["id"] for t in right["times"]] == [own, second]
    refused("not_your_teacher", term.book(parent, lesson, foreign))
    refused("other_term", term.book(parent, lesson, next_term))
    refused("wrong_length", term.book(parent, lesson, short))
    smith = term.sign_in_parent("smith@example.com")
    assert term.book(smith, lesson, own).status_code == 404

    term.now_is("2030-09-09T16:00")  # 23 hours before
    refused("too_late", term.book(term.parent(), lesson, own))
    term.now_is("2030-09-09T15:00")  # exactly 24 hours before
    parent = term.parent()
    booked = term.book(parent, lesson, own)
    assert booked.status_code == 201, booked.text
    assert (booked.json()["date"], booked.json()["start"]) == ("2030-09-10", "15:00")
    refused("no_right", term.book(parent, lesson, second))
    assert term.rights(parent) == {}

    # A booked time is gone, also for another lesson.
    term.cancel("2030-09-16", "2030-09-16")
    other = term.lesson_on(violin, "2030-09-16")["id"]
    refused("time_taken", term.book(term.parent(), other, own))
    [anna, _] = term.parent().get("/api/school/my/timetable").json()
    assert booked.json()["id"] in [x["id"] for x in anna["lessons"]]
    [seen] = term.teaching().get("/api/school/my/free-times").json()["booked"]
    assert (seen["student"], seen["course"], seen["date"]) == ("novak 0", "Housle", "2030-09-10")


def test_a4_a_booking_emails_the_parent(term):
    violin = term.solo()
    term.now_is("2030-09-01T10:00")
    term.cancel("2030-09-02", "2030-09-02")
    time = term.offered("2030-09-10")
    term.world.deliver("messages", source="school")
    before = len(emails(term.world))

    term.booked(term.lesson_on(violin, "2030-09-02")["id"], time)
    term.world.deliver("messages", source="school")
    sent = emails(term.world)
    assert len(sent) == before + 1
    [mail] = [m for m in sent if "Náhradní" in m["Subject"]]
    assert mail["To"] == "novak@example.com"
    body = mail.get_content()
    assert "10. 9. 2030" in body and "15:00" in body and "Hlavní, Obyčejná" in body


def test_a5_a_make_up_is_marked_like_any_lesson_and_only_the_teachers_cancel_keeps_it(term):
    violin = term.solo()
    term.now_is("2030-09-01T10:00")
    term.cancel("2030-09-02", "2030-09-02")
    lesson = term.lesson_on(violin, "2030-09-02")["id"]
    days = ("2030-09-10", "2030-09-17", "2030-09-24")
    times = [term.offered(day) for day in days]

    # (the make-up's mark, whether the right is there again afterwards)
    for day, time, value, kept in zip(
        days,
        times,
        ("cancelled_teacher", "cancelled_teacher", "not_excused"),
        (True, True, False),
        strict=True,
    ):
        term.now_is(f"{day[:8]}{int(day[8:]) - 3:02d}T10:00")
        made = term.booked(lesson, time)
        term.now_is(f"{day}T18:00")
        answer = mark(term.teaching(), made, (term.anna, value, ""))
        assert answer.status_code == 200, answer.text
        assert ("2030-09-02" in term.rights()) is kept

    # An excuse for the make-up uses up the right as well.
    term.cancel("2030-10-07", "2030-10-07")
    other = term.lesson_on(violin, "2030-10-07")["id"]
    made = term.booked(other, term.offered("2030-10-15"))
    assert excuse(term.parent(), made, term.anna).json() == {"mark": "excused"}
    assert term.rights() == {}


def test_a6_what_was_not_made_up_by_the_end_of_the_term_is_recorded_for_money_back(term):
    violin = term.solo()
    term.ensemble()
    term.now_is("2030-09-01T10:00")
    for day in ("2030-09-02", "2030-09-09", "2030-09-16"):
        term.cancel(day, day)
    term.school_cancels(term.lesson_on(violin, "2030-09-30"))
    parent = term.parent()
    excused = term.lesson_on(violin, "2030-09-23")
    assert excuse(parent, excused, term.anna).status_code == 200
    first = term.booked(term.lesson_on(violin, "2030-09-02")["id"], term.offered("2030-10-08"))
    second = term.booked(term.lesson_on(violin, "2030-09-09")["id"], term.offered("2030-10-15"))
    term.now_is("2030-10-15T18:00")
    teacher = term.teaching()
    assert mark(teacher, first, (term.anna, "attended", "")).status_code == 200
    assert mark(teacher, second, (term.anna, "cancelled_teacher", "")).status_code == 200

    term.now_is("2031-01-31T23:00")  # the last day of the term
    assert term.money_back() == []
    term.now_is("2031-02-01T08:00")
    term.money_back()
    rows = term.money_back()  # a second run records nothing twice
    assert [row["date"] for row in rows] == ["2030-09-09", "2030-09-16", "2030-09-30"]
    assert {(r["student_id"], r["course"], r["term"], r["minutes"]) for r in rows} == {
        (term.anna, "Housle", 1, 45)
    }
    teacher = at(term.world, "school", term.world.login("ucitel@example.com"))
    assert teacher.get("/api/school/money-back").status_code == 403
