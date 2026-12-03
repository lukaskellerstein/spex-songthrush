"""The director's numbers."""

import uuid
from datetime import date, time

from app import numbers, numbers_api

from .conftest import MONDAY, at, created, refused
from .test_joining_access import declared


def read(town, **params) -> dict:
    return created(town.get("/numbers", role="director", params=params), 200)


def by(rows, key, value) -> dict:
    return next(row for row in rows if row[key] == value)


def test_minutes_taken_within_the_opening_hours():
    opens, closes = time(13), time(20)
    assert numbers.taken_minutes([], opens, closes) == 0
    # Before opening, over each other, past closing.
    slots = [(time(12, 30), 60), (time(15), 45), (time(15, 15), 45), (time(19, 30), 90)]
    assert numbers.taken_minutes(slots, opens, closes) == 30 + 60 + 30


def test_which_term_is_shown_first():
    terms = [("a", date(2026, 9, 1), date(2027, 1, 31)), ("b", date(2027, 2, 1), date(2027, 6, 30))]
    assert numbers.default_term(terms, date(2026, 8, 1)) == "a"
    assert numbers.default_term(terms, date(2027, 2, 1)) == "b"
    assert numbers.default_term(terms, date(2027, 8, 1)) == "b"
    assert numbers.default_term([], date(2027, 8, 1)) is None


def test_students_waiting_rooms_hours_and_lessons(town):
    town.prices()
    town.enrol(1)  # violin, Mondays 15:00 with Petr in the plain room
    town.enrol(2, start="17:00")
    group = town.group(weekday=MONDAY, start="18:00")
    town.member(3, group, start_date="2026-09-07")
    town.member(4, group, start_date="2026-09-07")
    for waiting in (town.applicant(5), town.songbird(6)):
        created(town.post(f"/applications/{waiting['id']}/queue"), 200)

    at("2026-09-08", "10:00")
    mondays = town.lessons(**{"from": "2026-09-07", "to": "2026-09-07"})
    mine = by(mondays, "start", "15:00")
    created(town.mark(mine, "excused"), 200)
    theirs = by(mondays, "start", "17:00")
    created(town.cancel(theirs, by="school"), 200)
    shared = by(mondays, "start", "18:00")
    created(
        town.put(
            f"/lessons/{shared['id']}/marks",
            {"students": [
                {"student_id": shared["students"][0]["student_id"], "mark": "attended"},
                {"student_id": shared["students"][1]["student_id"], "mark": "not_excused"},
            ]},
        ),
        200,
    )

    shown = read(town, week="2026-09-09")
    assert shown["term_id"] == town.term1["id"] and shown["week"] == "2026-09-07"
    assert [t["number"] for t in shown["terms"]] == [1, 2]
    assert by(shown["instruments"], "instrument", "violin") == {
        "instrument": "violin", "students": 2, "waiting": 1,
    }
    assert by(shown["instruments"], "instrument", "piano")["students"] == 0
    songbirds = by(shown["groups"], "course_id", town.songbirds)
    assert (songbirds["students"], songbirds["waiting"]) == (2, 1)
    assert len(shown["instruments"]) == 7 and len(shown["groups"]) == 7

    # Five days of 13:00-20:00; the cancelled lesson takes nothing.
    plain = by(shown["rooms"], "room_id", town.plain_room)
    assert (plain["booked_minutes"], plain["open_minutes"]) == (45, 5 * 420)
    assert by(shown["rooms"], "room_id", town.hall)["booked_minutes"] > 0

    petr = by(shown["teachers"], "teacher_id", town.petr)
    assert petr["minutes"] == {"2026-09": 45}  # only what has started and was not cancelled

    violin = next(r for r in shown["lessons"] if r["course"]["instrument"] == "violin")
    assert (violin["held"], violin["excused"], violin["cancelled"]) == (0, 1, 1)
    group_row = next(r for r in shown["lessons"] if r["course"]["id"] == town.songbirds)
    assert (group_row["held"], group_row["not_excused"]) == (1, 1)


def test_a_break_closes_the_rooms_and_another_term_is_chosen(town):
    town.prices()
    town.enrol(1)
    autumn = read(town, week="2026-10-28")  # a holiday and a two-day break
    plain = by(autumn["rooms"], "room_id", town.plain_room)
    assert plain["open_minutes"] == 2 * 420
    second = read(town, term_id=town.term2["id"])
    assert second["term_id"] == town.term2["id"] and second["lessons"] == []
    assert by(second["instruments"], "instrument", "violin")["students"] == 0
    refused(town.get("/numbers", params={"term_id": str(uuid.uuid4())}), 404, "term_not_found")


def test_with_no_school_year(school):
    shown = created(school.get("/numbers"), 200)
    assert (shown["terms"], shown["term_id"], shown["lessons"]) == ([], None, [])


def test_who_may_read(town):
    assert declared(numbers_api) == [("GET", "/numbers")]
    refused(town.call(None, "GET", "/numbers"), 401, "not_signed_in")
    for role in ("parent", "teacher"):
        refused(town.call(role, "GET", "/numbers"), 403, "forbidden")
    for role in ("office", "director"):
        assert town.call(role, "GET", "/numbers").status_code == 200
