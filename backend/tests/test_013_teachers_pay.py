"""Spec 013 Teachers' pay."""

import csv
import io

import pytest
from test_004_timetable import at
from test_006_joining import Joining
from test_008_attendance import mark
from test_009_make_up_lessons import MakeUps

from songthrush.billing.pay import pay


class Pay(MakeUps, Joining):
    def __init__(self, world, monkeypatch):
        super().__init__(world, monkeypatch)
        director = world.login("reditel@example.com")
        world.staff(director, "office", "kancelar@example.com")
        self.money = at(world, "billing", director)

    def now_is(self, moment):
        super().now_is(moment)
        self.money = at(self.world, "billing", self.world.login("reditel@example.com"))

    def as_office(self, service):
        return at(self.world, service, self.world.login("kancelar@example.com"))

    def rates(self, individual, group, teacher=None, by=None):
        url = f"/api/billing/rates/{teacher or self.teacher}"
        return (by or self.money).put(url, json={"individual": individual, "group": group})

    def mark_all(self, marks=None, email="ucitel@example.com"):
        """Mark every unmarked past lesson of the teacher: by (date, start), else attended."""
        teacher = self.teaching(email)
        for lesson in teacher.get("/api/school/my/lessons").json():
            if all(s["mark"] for s in lesson["students"]):
                continue
            values = (marks or {}).get((lesson["date"], lesson["start"]), "attended")
            if isinstance(values, str):
                values = [values] * len(lesson["students"])
            pairs = zip(lesson["students"], values, strict=False)
            rows = [(s["student_id"], v, "") for s, v in pairs]
            assert mark(teacher, lesson, *rows).status_code == 200

    def close(self, month=9, year=2030, by=None):
        return (by or self.api).post(f"/api/school/months/{year}/{month}/close")

    def arrive(self):
        self.world.deliver("billing", source="school")

    def closed(self, month=9):
        response = self.close(month)
        assert response.status_code == 204, response.text
        self.arrive()

    def file(self, month=9, by=None):
        return (by or self.money).get(f"/api/billing/pay/2030/{month}")

    def lines(self, month=9):
        response = self.file(month)
        assert response.status_code == 200, response.text
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        return {row[0]: row[1:] for row in rows[1:]}


@pytest.fixture
def school(world, monkeypatch):
    return Pay(world, monkeypatch)


def refused(response):
    return response.status_code, response.json()["detail"]


def test_a1_only_the_director_sets_each_teachers_two_hourly_rates(school):
    office = school.as_office("billing")
    assert school.rates(600, 900, by=office).status_code == 403
    teacher = at(school.world, "billing", school.world.login("ucitel@example.com"))
    assert school.rates(600, 900, by=teacher).status_code == 403
    assert office.get("/api/billing/rates").json() == []

    assert school.rates(600, 900).status_code == 200
    assert school.rates(500, 800, teacher=school.other).status_code == 200
    assert school.rates(650, 900).status_code == 200
    found = {r["teacher_id"]: (r["individual"], r["group"]) for r in office.get(
        "/api/billing/rates"
    ).json()}  # fmt: skip
    assert found == {school.teacher: (650, 900), school.other: (500, 800)}
    assert teacher.get("/api/billing/rates").status_code == 403
    assert school.rates(-1, 900).status_code == 422
    url = f"/api/billing/rates/{school.teacher}"
    assert school.money.put(url, json={"individual": 600}).status_code == 422


def test_a2_which_lessons_count_and_pay_rounds_down_once_a_month(school):
    # Rounded down once: 451.5 + 451.5 is 903, not 451 + 451.
    assert pay(45, 45, 602, 602) == 903
    assert pay(45, 0, 599, 0) == 449

    violin = school.solo()  # Anna, Mondays 15:00-15:45
    school.ensemble()  # Cyril and Dana, Mondays 16:00-17:00
    eva = school.applied()
    assert school.trial(eva, date="2030-09-10", start="17:00").status_code == 200

    school.now_is("2030-09-03T09:00")
    school.cancel("2030-09-09", "2030-09-09")  # both lessons of that Monday
    school.now_is("2030-09-12T09:00")
    cancelled = school.lesson_on(violin, "2030-09-09")["id"]
    school.booked(cancelled, school.offered("2030-09-24"))  # a make-up lesson
    # A second trial for the same child: the one that already took place still counts.
    assert school.trial(eva, date="2030-10-07", start="17:00").status_code == 200

    school.now_is("2030-10-01T09:00")
    school.mark_all(
        {
            ("2030-09-16", "15:00"): "excused",
            ("2030-09-23", "15:00"): "not_excused",
            ("2030-09-02", "16:00"): ["attended", "excused"],
        }
    )
    assert school.rates(601, 899).status_code == 200
    school.closed()

    # Individual: 4 lessons of 45 minutes, a make-up of 45, a trial of 30. Group: 4 of 60.
    assert school.lines() == {
        "ucitel@example.com": ["4.25", "4.00", "601", "899", str((255 * 601 + 240 * 899) // 60)]
    }


def test_a3_a_month_closes_only_when_it_is_over_and_every_lesson_is_marked(school):
    school.solo()
    school.now_is("2030-09-30T18:00")
    school.mark_all()
    assert refused(school.close()) == (422, "not_over")

    school.now_is("2030-11-01T09:00")
    assert refused(school.close(10)) == (422, "unmarked")
    assert school.api.get("/api/school/months").json() == []
    teacher = at(school.world, "school", school.world.login("ucitel@example.com"))
    assert school.close(by=teacher).status_code == 403

    assert school.close(by=school.as_office("school")).status_code == 204
    assert refused(school.close()) == (409, "already_closed")
    assert school.api.get("/api/school/months").json() == [{"year": 2030, "month": 9}]
    school.mark_all()
    assert school.close(10).status_code == 204


def test_a4_a_closed_month_never_changes(school):
    violin, group = school.solo(), school.ensemble()
    school.now_is("2030-10-01T09:00")
    school.mark_all({("2030-09-30", "16:00"): "cancelled_teacher"})
    assert school.rates(600, 900).status_code == 200
    school.now_is("2030-10-01T09:05")
    assert school.close().status_code == 204

    # New rates before billing has even heard of the closed month.
    school.now_is("2030-10-01T09:10")
    assert school.rates(1000, 2000).status_code == 200
    school.arrive()
    before = school.lines()
    assert before["ucitel@example.com"] == ["3.75", "4.00", "600", "900", "5850"]

    lesson = school.lesson_on(violin, "2030-09-02")
    changed = mark(school.teaching(), lesson, (school.anna, "cancelled_teacher", ""))
    assert refused(changed) == (409, "month_closed")
    days = {"teacher_id": school.teacher, "first": "2030-09-30", "last": "2030-10-07"}
    assert refused(school.api.post("/api/school/cancellations", json=days)) == (409, "month_closed")
    cancelled = school.lesson_on(group, "2030-09-30")
    new = {"date": "2030-10-08", "start": "16:00", "room_id": school.piano_room}
    moved = school.api.post(f"/api/school/lessons/{cancelled['id']}/move", json=new)
    assert refused(moved) == (409, "month_closed")

    assert school.rates(1, 1).status_code == 200
    assert school.lines() == before


def test_a4_a_teacher_without_rates_gets_the_first_ones_set_and_keeps_them(school):
    school.solo()
    school.now_is("2030-10-01T09:00")
    school.mark_all()
    school.closed()
    assert refused(school.file()) == (409, "no_rate")
    [month] = school.money.get("/api/billing/pay").json()
    assert month == {"year": 2030, "month": 9, "missing_rates": ["ucitel@example.com"]}

    school.now_is("2030-10-02T09:00")
    assert school.rates(600, 900).status_code == 200
    assert school.rates(700, 900).status_code == 200
    assert school.lines()["ucitel@example.com"][-1] == "2250"  # 5 times 45 minutes at 600


def test_a5_the_office_downloads_hours_and_pay_of_each_teacher_for_a_closed_month(school):
    school.solo()
    school.planned([school.ben], teacher_id=school.other, room_id=school.far)
    assert school.rates(600, 900).status_code == 200
    assert school.rates(500, 800, teacher=school.other).status_code == 200
    school.now_is("2030-10-01T09:00")
    school.mark_all()
    school.mark_all(email="druhy@example.com")
    office = school.as_office("billing")
    assert school.file(by=office).status_code == 404  # not closed
    school.closed()

    response = school.file(by=office)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "teachers-pay-2030-09.csv" in response.headers["content-disposition"]
    header = response.content.decode("utf-8-sig").splitlines()[0]
    assert header.startswith("teacher;individual_hours;group_hours;")
    assert school.lines() == {
        "druhy@example.com": ["3.75", "0.00", "500", "800", "1875"],
        "ucitel@example.com": ["3.75", "0.00", "600", "900", "2250"],
    }
    teacher = at(school.world, "billing", school.world.login("ucitel@example.com"))
    assert school.file(by=teacher).status_code == 403
