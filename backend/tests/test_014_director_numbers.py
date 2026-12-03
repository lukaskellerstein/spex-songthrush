"""Spec 014 Director's numbers."""

import pytest
from test_004_timetable import at
from test_010_invoices import Billing
from test_011_payments import load, row, two_invoices
from test_013_teachers_pay import Pay

from songthrush.school.numbers import percent


@pytest.fixture
def school(world, monkeypatch):
    return Pay(world, monkeypatch)


def numbers(school, path, by=None):
    response = (by or school.as_office("school")).get(f"/api/school/numbers/{path}")
    assert response.status_code == 200, response.text
    return response.json()


def test_a1_students_and_waiting_list_per_instrument_and_course_for_each_term(school):
    school.solo()
    school.ensemble()
    school.applied()  # Eva waits for the violin
    school.applied("Filip Malý", instrument_id=None, group_id=school.group)

    def counts(term):
        found = numbers(school, f"students/2030/{term}")
        return {c["name"]: (c["students"], c["waiting"]) for c in found}

    assert counts(1) == {"Klavír": (0, 0), "Housle": (1, 1), "Bicí": (0, 0), "Soubor": (2, 1)}
    # The waiting list has no term: it is the same beside each one.
    assert counts(2) == {"Klavír": (0, 0), "Housle": (0, 1), "Bicí": (0, 0), "Soubor": (0, 1)}
    # The director sees them too; a teacher does not.
    assert numbers(school, "students/2030/1", by=school.api)
    teacher = school.teaching()
    assert teacher.get("/api/school/numbers/students/2030/1").status_code == 403
    assert school.api.get("/api/school/numbers/students/2041/1").status_code == 404


def test_a2_how_full_each_room_is_in_a_week(school):
    assert percent(420, 840) == 50
    assert percent(0, 0) == 0

    school.solo()  # Mondays 15:00-15:45 in the plain room
    eva = school.applied()
    assert school.trial(eva, date="2030-09-09", start="17:00").status_code == 200  # 30 minutes

    def week(day):
        found = numbers(school, f"rooms/{day}")
        rooms = {r["room_id"]: r for r in found["rooms"]}
        return found, rooms[school.plain]

    found, plain = week("2030-09-11")
    assert (found["first"], found["last"]) == ("2030-09-09", "2030-09-15")
    # Open Monday and Tuesday 13:00-20:00.
    assert (plain["booked_minutes"], plain["open_minutes"], plain["percent"]) == (75, 840, 9)
    assert len(found["rooms"]) == 4

    school.cancel("2030-09-16", "2030-09-16")
    assert week("2030-09-16")[1]["booked_minutes"] == 0


def test_a3_the_hours_of_each_teacher_in_each_month_as_pay_counts_them(school):
    school.solo()
    school.ensemble()
    school.now_is("2030-09-10T09:00")
    # Four lessons have ended and none is marked yet.
    assert numbers(school, "hours/2030/9") == {"unmarked": 4, "teachers": []}

    school.now_is("2030-10-01T09:00")
    school.mark_all({("2030-09-23", "15:00"): "cancelled_teacher"})
    found = numbers(school, "hours/2030/9")
    assert found == {
        "unmarked": 0,
        "teachers": [
            {
                "teacher_id": school.teacher,
                "name": "ucitel@example.com",
                "individual_minutes": 4 * 45,
                "group_minutes": 5 * 60,
            }
        ],
    }
    assert school.rates(600, 900).status_code == 200
    school.closed()
    assert school.lines()["ucitel@example.com"][:2] == ["3.00", "5.00"]
    assert numbers(school, "hours/2030/9") == found
    assert numbers(school, "hours/2030/10") == {"unmarked": 0, "teachers": []}


def test_a4_the_unpaid_invoices_and_the_total_owed(world, monkeypatch):
    billing = Billing(world, monkeypatch)
    mine, theirs = two_invoices(billing)

    def owed():
        response = billing.office.get("/api/billing/owed")
        assert response.status_code == 200, response.text
        found = response.json()
        return found["total"], [(i["number"], i["owed"]) for i in found["invoices"]]

    assert owed() == (
        mine["total"] + theirs["total"],
        [(mine["number"], mine["total"]), (theirs["number"], theirs["total"])],
    )
    load(billing, row(f"{mine['total']}.00", mine["variable_symbol"]))
    assert owed() == (theirs["total"], [(theirs["number"], theirs["total"])])
    parent = at(world, "billing", billing.sign_in_parent("novak@example.com"))
    assert parent.get("/api/billing/owed").status_code == 403


def test_a5_for_each_course_how_many_lessons_had_each_outcome(school):
    school.solo()
    school.ensemble()
    school.now_is("2030-10-01T09:00")
    school.mark_all(
        {
            ("2030-09-09", "15:00"): "excused",
            ("2030-09-16", "15:00"): "not_excused",
            ("2030-09-23", "15:00"): "cancelled_teacher",
            ("2030-09-02", "16:00"): ["attended", "excused"],
            ("2030-09-09", "16:00"): ["excused", "not_excused"],
            ("2030-09-16", "16:00"): ["excused", "excused"],
        }
    )
    school.cancel("2030-10-07", "2030-10-07")  # ahead: both lessons of that day

    found = {c["name"]: c for c in numbers(school, "outcomes/2030/1")}
    keys = ("took_place", "excused", "not_excused", "cancelled")
    assert [found["Housle"][k] for k in keys] == [2, 1, 1, 2]
    assert [found["Soubor"][k] for k in keys] == [3, 1, 1, 1]
    assert [found["Klavír"][k] for k in keys] == [0, 0, 0, 0]
