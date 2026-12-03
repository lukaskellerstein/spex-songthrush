"""Lesson rows: made from enrolments, shown, marked, excused, cancelled, moved, closed."""

import uuid
from datetime import time

import pytest
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError

from app.handlers import SUBSCRIPTIONS
from app.jobs import JOBS
from app.models import Enrolment, Lesson
from songthrush_common import testing

from .conftest import MONDAY, TUESDAY, WEDNESDAY, at, created, refused
from .test_placing import outcomes, together

# The Mondays of term 1 of 2026/27 from 7.9.; 28.9. is a holiday.
MONDAYS = [
    "2026-09-07", "2026-09-14", "2026-09-21", "2026-10-05", "2026-10-12", "2026-10-19",
    "2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16", "2026-11-23", "2026-11-30",
    "2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28", "2027-01-04", "2027-01-11",
    "2027-01-18", "2027-01-25",
]


def dates(rows) -> list[str]:
    return [row["date"] for row in rows]


def job(town, name):
    with town.db.session() as session:
        next(j for j in JOBS if j.name == name).fn(session)


# --- accepting ---------------------------------------------------------------------------


def test_accepting_makes_every_lesson_of_the_term(town):
    town.prices()
    who = town.enrol()
    rows = town.lessons()
    assert dates(rows) == MONDAYS
    first = rows[0]
    assert (first["start"], first["minutes"], first["kind"], first["origin"], first["status"]) == (
        "15:00", 45, "individual", "regular", "scheduled",
    )
    assert [s["student_id"] for s in first["students"]] == [who["student"]]
    event = town.events("school.enrolment_changed")
    assert event == [
        {
            "enrolment_id": who["enrolment"],
            "family_id": who["family"],
            "student_id": who["student"],
            "student_name": "Dítě 1",
            "term_id": town.term1["id"],
            "term_name": "2026/27, 1. pololetí",
            "year_name": "2026/27",
            "term_number": 1,
            "term_start": "2026-09-01",
            "term_end": "2027-01-31",
            "course_id": town.course(),
            "course_name": event[0]["course_name"],
            "course_name_cs": "Housle 45 min",
            "course_name_en": "Violin 45 min",
            "kind": "individual",
            "teacher_id": town.petr,
            "term_price": 7810,
            "lessons_total": 20,
            "lessons_billable": 20,
            "status": "active",
            "instrument": "violin",
            "version": 1,
        }
    ]


def test_a_later_start_has_fewer_lessons_to_pay(town):
    town.enrol(start_date="2026-10-01")
    assert dates(town.lessons()) == MONDAYS[3:]
    event = town.events("school.enrolment_changed")[0]
    assert (event["lessons_total"], event["lessons_billable"], event["term_price"]) == (
        20, 17, None,
    )


def test_prices_set_later_and_a_renamed_child_are_republished(town):
    who = town.enrol()
    town.prices()
    town.prices()  # nothing differs
    child = {"name": "Nové Jméno", "birth_date": "2018-02-03", "photo_consent": False}
    created(town.as_parent(who["family"], "PUT", f"/family/students/{who['student']}", child), 200)
    events = town.events("school.enrolment_changed")
    assert [(e["version"], e["term_price"], e["student_name"]) for e in events] == [
        (1, None, "Dítě 1"),
        (2, 7810, "Dítě 1"),
        (3, 7810, "Nové Jméno"),
    ]


def test_accepting_twice_at_once_makes_one_set(town):
    application = town.applicant(1)
    created(town.offer(application))
    results = together(*[lambda: town.answer(application, "accept") for _ in range(4)])
    assert outcomes(results) == [(200, "")] + [(409, "offer_closed")] * 3
    assert dates(town.lessons()) == MONDAYS
    assert len(town.events("school.enrolment_changed")) == 1


def test_a_group_has_one_lesson_a_date_with_each_member_from_their_start(town):
    group = town.group()
    one = town.member(1, group)
    two = town.member(2, group, start_date="2026-10-01")
    rows = town.lessons()
    assert len({row["date"] for row in rows}) == len(rows)
    assert (rows[0]["date"], rows[0]["kind"]) == ("2026-09-08", "group")
    for row in rows:
        members = {s["student_id"] for s in row["students"]}
        expected = {one["student"]} | ({two["student"]} if row["date"] >= "2026-10-01" else set())
        assert members == expected, row["date"]
    # Neither sees the other.
    mine = town.family_lessons(one["family"])["lessons"]
    assert {row["student_id"] for row in mine} == {one["student"]}
    assert two["student"] not in town.as_parent(one["family"], "GET", "/family/lessons").text
    totals = [e["lessons_billable"] for e in town.events("school.enrolment_changed")]
    assert totals[0] == len(rows) > totals[1]


# --- the job: enrolments older than lessons ----------------------------------------------


def forget_lessons(town):
    """As story 3 left the database: enrolments without lessons or events."""
    with town.db.session() as session:
        session.execute(text("DELETE FROM lesson_students"))
        session.execute(text("DELETE FROM lessons"))
        session.execute(text("DELETE FROM outbox WHERE type = 'school.enrolment_changed'"))
        session.execute(
            update(Enrolment).values(lessons_generated=False, event_version=0, published=None)
        )


def test_the_job_backfills_once(town):
    town.enrol(1)
    ended = town.enrol(2, start="16:00")
    created(town.post(f"/families/{ended['family']}/left"), 200)
    forget_lessons(town)
    at("2026-10-06")  # some dates are past already: they are made too
    job(town, "sync-lessons")
    assert dates(town.lessons()) == MONDAYS
    events = town.events("school.enrolment_changed")
    assert sorted(e["status"] for e in events) == ["active", "ended"]
    ids = [row["id"] for row in town.lessons()]
    job(town, "sync-lessons")
    assert [row["id"] for row in town.lessons()] == ids
    assert town.events("school.enrolment_changed") == events


def test_backfill_makes_a_clashing_date_cancelled_by_the_school(town, caplog):
    town.enrol()
    forget_lessons(town)
    created(town.trial(town.applicant(2), date="2026-09-14"))
    job(town, "sync-lessons")
    assert dates(town.lessons()) == MONDAYS
    cancelled = [r for r in town.lessons() if r["status"] == "cancelled"]
    assert [(r["date"], r["cancelled_by"]) for r in cancelled] == [("2026-09-14", "school")]
    assert "2026-09-14" in caplog.text


# --- breaks (A15) ------------------------------------------------------------------------


def add_break(town, start, end) -> str:
    year = created(
        town.post(f"/years/{town.year_id}/breaks", {"name": "Volno", "start": start, "end": end})
    )
    return next(b["id"] for b in year["breaks"] if b["start"] == start)


def test_breaks_move_untouched_future_lessons_only(town):
    town.enrol()
    at("2026-09-15")
    by = {row["date"]: row for row in town.lessons()}
    created(town.mark(by["2026-09-07"]), 200)
    created(town.cancel(by["2026-10-05"]), 200)
    who = town.enrolled(town.applications()[0])
    created(town.excuse(who, by["2026-10-12"]), 200)

    break_id = add_break(town, "2026-09-07", "2026-10-23")
    left = {row["date"]: row for row in town.lessons()}
    # Past (14.9.), marked, cancelled and excused ones stay; the untouched future go.
    assert [d for d in MONDAYS if d not in left] == ["2026-09-21", "2026-10-19"]
    assert left["2026-10-05"]["status"] == "cancelled"
    assert town.events("school.enrolment_changed")[-1]["lessons_total"] == 20 - 6

    assert town.delete(f"/years/{town.year_id}/breaks/{break_id}").status_code == 204
    assert dates(town.lessons()) == MONDAYS
    assert town.events("school.enrolment_changed")[-1]["lessons_total"] == 20


def test_a_closed_month_is_left_alone_by_a_break(town):
    town.enrol()
    at("2026-10-01")
    for row in town.lessons(to="2026-09-30"):
        created(town.mark(row), 200)
    created(town.post("/internal/months/2026-09/close", role="service"), 200)
    before = town.lessons()
    add_break(town, "2026-09-01", "2026-09-30")
    assert town.lessons() == before


# --- double booking ----------------------------------------------------------------------


def test_lessons_hold_the_time_and_the_database_backs_it(town):
    town.enrol()
    other = town.applicant(2)
    refused(town.offer(other), 409, "teacher_busy")
    refused(town.offer(other, teacher_id=town.jana), 409, "room_busy")
    refused(town.trial(other, date="2026-09-14"), 409, "teacher_busy")
    refused(town.post("/groups", town.group_body(weekday=MONDAY, start="15:00",
                                                 teacher_id=town.petr)), 409, "teacher_busy")
    refused(
        town.post("/makeup-times", {"date": "2026-09-14", "start": "15:30", "minutes": 30,
                                    "teacher_id": town.petr, "room_id": town.hall}),
        409, "teacher_busy",
    )
    first = town.lessons()[0]
    for change in ({"room_id": uuid.UUID(town.hall)}, {"teacher_id": uuid.UUID(town.jana)}):
        with pytest.raises(IntegrityError), town.db.session() as session:
            original = session.get(Lesson, uuid.UUID(first["id"]))
            values = {c.name: getattr(original, c.key) for c in Lesson.__table__.columns}
            values.update(id=uuid.uuid4(), origin="moved", starts_at=time(15, 15), **change)
            session.add(Lesson(**values))


# --- views -------------------------------------------------------------------------------


def test_each_sees_their_timetable(town):
    one = town.enrol(1)
    two = town.enrol(2, teacher_id=town.jana, room_id=town.garden_room, weekday=WEDNESDAY)
    week = {"from": "2026-09-07", "to": "2026-09-13"}
    assert len(town.lessons(**week)) == 2
    assert dates(town.lessons(**week, teacher_id=town.jana)) == ["2026-09-09"]
    assert dates(town.lessons(**week, room_id=town.plain_room)) == ["2026-09-07"]
    assert dates(town.lessons(**week, building_id=town.garden["id"])) == ["2026-09-09"]

    mine = town.lessons(role="teacher", user_id=town.petr, teacher_id=town.jana, **week)
    assert dates(mine) == ["2026-09-07"]
    assert set(mine[0]["students"][0]) == {
        "student_id", "name", "phone", "email", "mark", "note", "marked_by",
    }
    students = created(town.get("/teaching/students", role="teacher", user_id=town.petr), 200)
    assert [(s["name"], s["email"], s["phone"]) for s in students] == [
        ("Dítě 1", "family1@home.test", "+420 111 222 333")
    ]
    assert set(students[0]) == {"student_id", "name", "phone", "email", "notes"}

    seen = town.family_lessons(one["family"])["lessons"]
    assert dates(seen) == MONDAYS and {r["student_id"] for r in seen} == {one["student"]}
    assert two["student"] not in town.as_parent(one["family"], "GET", "/family/lessons").text
    refused(town.get("/lessons", params={"from": "2026-09-02", "to": "2026-09-01"}), 422,
            "range_invalid")


def test_a_teacher_sees_nothing_before_the_current_year(town):
    town.enrol()
    at("2027-09-02")
    created(town.post("/years", {
        "name": "2027/28",
        "terms": [{"start": "2027-09-01", "end": "2028-01-31"},
                  {"start": "2028-02-01", "end": "2028-06-30"}],
    }))
    assert town.lessons(role="teacher", user_id=town.petr) == []
    assert created(town.get("/teaching/students", role="teacher", user_id=town.petr), 200) == []
    assert len(town.lessons()) == 20


# --- marking -----------------------------------------------------------------------------


def test_marking_a_started_lesson(town):
    who = town.enrol()
    lesson = town.lessons()[0]
    refused(town.mark(lesson), 409, "lesson_not_started")
    refused(town.cancel(lesson, role="teacher", user_id=town.petr), 409, "lesson_not_started")
    at("2026-09-07", "15:00")
    refused(town.mark(lesson, role="teacher", user_id=town.jana), 404, "lesson_not_found")
    refused(town.cancel(lesson, role="teacher", user_id=town.jana), 404, "lesson_not_found")
    refused(town.cancel(lesson, "school", role="teacher", user_id=town.petr), 403, "forbidden")
    marked = created(
        town.mark(lesson, role="teacher", user_id=town.petr, note="Stupnice C dur"), 200
    )
    assert marked["students"][0]["mark"] == "attended"
    seen = town.family_lessons(who["family"])["lessons"][0]
    assert (seen["mark"], seen["note"]) == ("attended", "Stupnice C dur")
    created(town.mark(lesson, "not_excused"), 200)  # again, keeping the note
    seen = town.family_lessons(who["family"])["lessons"][0]
    assert (seen["mark"], seen["note"]) == ("not_excused", "Stupnice C dur")
    other = {"students": [{"student_id": str(uuid.uuid4()), "mark": "attended"}]}
    refused(town.put(f"/lessons/{lesson['id']}/marks", other), 404, "student_not_found")


def test_a_cancelled_lesson_can_be_restored_by_marking(town):
    town.enrol()
    lesson = town.lessons()[0]
    at("2026-09-07", "16:00")
    cancelled = created(
        town.cancel(lesson, role="teacher", user_id=town.petr, note="Nemoc"), 200
    )
    assert (cancelled["status"], cancelled["cancelled_by"], cancelled["students"][0]["note"]) == (
        "cancelled", "teacher", "Nemoc",
    )
    refused(town.cancel(lesson), 409, "lesson_cancelled")
    restored = created(town.mark(lesson, role="teacher", user_id=town.petr), 200)
    assert (restored["status"], restored["cancelled_by"]) == ("scheduled", None)


def test_no_restore_when_the_time_was_taken_or_it_was_made_up(town):
    who = town.enrol()
    first, second = town.lessons()[:2]
    # Cancelled ahead, and the time given to a trial.
    created(town.cancel(first), 200)
    created(town.trial(town.applicant(2), date="2026-09-07"))
    created(town.cancel(second), 200)
    offered = town.makeup_time("2026-09-15")
    created(town.book(who, second["id"], offered))
    at("2026-09-14", "16:00")
    refused(town.mark(first), 409, "teacher_busy")
    refused(town.mark(second), 409, "makeup_booked")


# --- excusing ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "now, mark",
    [(("2026-09-06", "15:00"), "excused"), (("2026-09-06", "15:01"), "not_excused")],
)
def test_the_parent_excuses(town, now, mark):
    who = town.enrol()
    lesson = town.lessons()[0]
    at(*now)
    assert created(town.excuse(who, lesson), 200)["mark"] == mark
    seen = town.lesson("2026-09-07", role="teacher", user_id=town.petr)
    assert (seen["students"][0]["mark"], seen["students"][0]["marked_by"]) == (mark, "parent")
    refused(town.excuse(who, lesson), 409, "already_excused")


def test_what_cannot_be_excused(town):
    who, stranger = town.enrol(1), town.enrol(2, start="16:00")
    first, second = [r for r in town.lessons() if r["start"] == "15:00"][:2]
    refused(town.excuse(stranger, first), 404, "lesson_not_found")
    refused(
        town.as_parent(stranger["family"], "POST", f"/family/lessons/{first['id']}/excuse",
                       {"student_id": who["student"]}),
        404, "lesson_not_found",
    )
    created(town.cancel(second), 200)
    refused(town.excuse(who, second), 409, "lesson_cancelled")
    at("2026-09-07", "15:00")
    refused(town.excuse(who, first), 409, "lesson_started")


# --- cancelling many ---------------------------------------------------------------------


def bulk(town, first, last, by="teacher", **extra):
    body = {"from": first, "to": last, "by": by, **extra}
    if by == "teacher":
        body.setdefault("teacher_id", town.petr)
    return town.post("/cancellations", body)


def test_an_ill_teacher_cancels_two_days_in_one_step(town):
    one = town.enrol(1)
    town.enrol(2, weekday=TUESDAY)
    town.enrol(3, teacher_id=town.jana, room_id=town.piano_room)
    open_time = town.makeup_time("2026-09-08", start="18:00")
    later = town.makeup_time("2026-09-16", start="18:00")
    at("2026-09-07", "08:00")
    assert created(bulk(town, "2026-09-07", "2026-09-08"), 200) == {
        "cancelled": 2, "withdrawn": 1, "trials": 0, "started_skipped": 0,
    }
    rows = town.lessons(to="2026-09-08")
    assert sorted((r["teacher_id"] == town.petr, r["status"], r["cancelled_by"]) for r in rows) == [
        (False, "scheduled", None),
        (True, "cancelled", "teacher"),
        (True, "cancelled", "teacher"),
    ]
    times = created(town.get("/makeup-times"), 200)
    assert [t["id"] for t in times] == [later["id"]] != [open_time["id"]]
    events = town.events("school.lesson_cancelled")
    assert [(e["starts_at"], e["same_day"]) for e in events] == [
        ("2026-09-07T15:00:00+02:00", True),
        ("2026-09-08T15:00:00+02:00", False),
    ]
    assert events[0]["teacher_name"] == "Petr Dvořák"
    assert events[0]["families"] == [
        {"family_id": one["family"], "student_name": "Dítě 1",
         "course_name": events[0]["families"][0]["course_name"]}
    ]
    entitled = town.family_lessons(one["family"])["entitlements"]
    assert [(e["date"], e["reason"]) for e in entitled] == [("2026-09-07", "cancelled")]


def test_staff_marked_lessons_stay_and_a_closed_month_refuses_all(town):
    town.enrol()
    at("2026-09-30")
    rows = town.lessons(to="2026-09-30")
    for row in rows:
        created(town.mark(row), 200)
    assert created(bulk(town, "2026-09-07", "2026-09-30", "school"), 200)["cancelled"] == 0
    at("2026-10-01")
    created(town.post("/internal/months/2026-09/close", role="service"), 200)
    before = town.lessons()
    refused(bulk(town, "2026-09-30", "2026-10-31", "school"), 409, "month_closed")
    assert town.lessons() == before and town.events("school.lesson_cancelled") == []
    assert created(bulk(town, "2026-10-01", "2026-10-12", "school"), 200)["cancelled"] == 2
    assert {e["same_day"] for e in town.events("school.lesson_cancelled")} == {False}
    refused(town.post("/cancellations", {"from": "2026-10-01", "to": "2026-10-02",
                                         "by": "teacher"}), 422, "invalid_request")


# --- moving group lessons ----------------------------------------------------------------


def move(town, lesson, day="2026-09-09", start="17:00", room=None):
    body = {"date": day, "start": start, "room_id": room or town.hall}
    return town.post(f"/lessons/{lesson['id']}/move", body)


def to_move(town) -> list[dict]:
    return created(town.get("/lessons/to-move"), 200)


def test_a_cancelled_group_lesson_is_moved(town):
    group = town.group()
    one = town.member(1, group)
    town.member(2, group)
    first, second = town.lessons(to="2026-09-15")
    assert to_move(town) == []
    refused(move(town, first), 409, "not_movable")
    created(town.cancel(first, "school"), 200)
    assert [(r["id"], r["movable"]) for r in to_move(town)] == [(first["id"], True)]
    assert town.family_lessons(one["family"])["entitlements"] == []

    refused(move(town, first, day="2026-08-19"), 422, "date_in_past")
    refused(move(town, first, day="2026-09-28"), 422, "not_teaching_day")
    refused(move(town, first, start="12:00"), 422, "outside_hours")
    refused(move(town, first, room=town.plain_room, day="2026-09-15", start="16:00"), 409,
            "teacher_busy")  # the group's own next lesson
    town.enrol(3, teacher_id=town.petr, room_id=town.hall, weekday=WEDNESDAY, start="18:00")
    refused(move(town, first, start="18:00"), 409, "room_busy")

    moved = created(move(town, first))
    assert (moved["origin"], moved["date"], moved["start"], len(moved["students"])) == (
        "moved", "2026-09-09", "17:00", 2,
    )
    assert to_move(town) == []
    refused(move(town, first, day="2026-09-10"), 409, "not_movable")
    event = town.events("school.lesson_moved")[-1]
    assert (event["old_starts_at"], event["new_starts_at"], event["room"]) == (
        "2026-09-08T16:00:00+02:00", "2026-09-09T17:00:00+02:00", "Sál",
    )
    assert len(event["families"]) == 2
    # A member who joins later has the moved lesson too, from their start date.
    created(town.put(f"/courses/{town.songbirds}", {
        "name_cs": "Zpěváčci", "name_en": "Little Songbirds", "minutes": 45, "size_limit": 3,
        "min_age": None, "max_age": None,
    }), 200)
    third = town.member(4, group, start_date="2026-09-09")
    seen = town.family_lessons(third["family"])["lessons"]
    assert (seen[0]["date"], seen[0]["origin"]) == ("2026-09-09", "moved")
    at("2026-09-09", "18:00")
    refused(town.mark(first), 409, "makeup_booked")


def test_a_moved_lesson_clashes_for_its_students(town):
    group = town.group()
    who = town.member(1, group)
    # The same child again, with an individual place on Wednesdays.
    wanted = {"student_id": who["student"], "instrument": "violin"}
    own = created(town.post(f"/families/{who['family']}/applications", wanted))
    created(town.offer(own, weekday=WEDNESDAY, start="17:00"))
    first = town.lessons(to="2026-09-08")[0]
    created(town.cancel(first, "school"), 200)
    refused(move(town, first, room=town.hall), 409, "student_busy")


def test_a_group_lesson_of_a_closed_month_cannot_be_moved(town):
    group = town.group()
    town.member(1, group)
    rows = town.lessons(to="2026-09-30")
    created(town.cancel(rows[0], "school"), 200)
    at("2026-10-01")
    for row in rows[1:]:
        created(town.mark(row), 200)
    created(town.post("/internal/months/2026-09/close", role="service"), 200)
    assert [r["movable"] for r in to_move(town)] == [False]
    refused(move(town, rows[0], day="2026-10-07"), 409, "month_closed")


def test_a_cancelled_date_does_not_keep_new_members_out(town):
    group = town.group()
    town.member(1, group)
    first = town.lessons(to="2026-09-08")[0]
    created(town.cancel(first, "school"), 200)
    # The freed time is given to somebody else that day.
    created(town.trial(town.applicant(2), date="2026-09-08", start="16:00",
                       teacher_id=town.jana, room_id=town.hall))
    third = town.member(3, group)
    seen = town.family_lessons(third["family"])["lessons"]
    assert (seen[0]["date"], seen[0]["status"]) == ("2026-09-08", "cancelled")
    refused(town.mark(first), 409, "lesson_not_started")
    at("2026-09-08", "17:00")
    refused(town.mark(first), 409, "teacher_busy")  # the trial has the time now


# --- a family leaves ---------------------------------------------------------------------


def test_a_family_that_left_keeps_only_what_happened(town):
    town.prices()
    who = town.enrol()
    first, second, third, fourth = town.lessons()[:4]
    created(town.cancel(second), 200)
    offered = town.makeup_time("2026-09-23")
    booked = created(town.book(who, second["id"], offered))
    created(town.excuse(who, fourth), 200)
    at("2026-09-08")
    created(town.mark(first), 200)
    created(town.post(f"/families/{who['family']}/left"), 200)
    left = {row["id"]: row for row in town.lessons()}
    assert set(left) == {first["id"], second["id"], booked["id"]}
    assert not {third["id"], fourth["id"]} & set(left)  # the parent's excuse does not hold it
    assert (left[booked["id"]]["status"], left[booked["id"]]["cancelled_by"]) == (
        "cancelled", "parent",
    )
    assert town.events("school.enrolment_changed")[-1]["status"] == "ended"
    assert town.family_lessons(who["family"])["entitlements"] == []
    refused(town.book(who, second["id"], offered), 409, "family_left")
    # The cancelled lesson is dated after the day of leaving: it is not billed, and
    # gives no money back (A37).
    at("2027-02-01")
    job(town, "refunds-due")
    assert town.events("school.refund_due") == []


def test_a_family_that_left_still_gets_back_for_a_lesson_before_that(town):
    town.prices()
    who = town.enrol()
    first = town.lessons()[0]
    created(town.cancel(first), 200)
    at("2026-09-08")
    created(town.post(f"/families/{who['family']}/left"), 200)
    at("2027-02-01")
    job(town, "refunds-due")
    assert [e["lesson_id"] for e in town.events("school.refund_due")] == [first["id"]]


# --- closing a month ---------------------------------------------------------------------


def test_the_slot_of_a_family_that_left_is_offered_again_despite_excuses(town):
    who = town.enrol()
    created(town.excuse(who, town.lessons()[1]), 200)
    created(town.post(f"/families/{who['family']}/left"), 200)
    assert town.lessons() == []
    created(town.offer(town.applicant(2)))


def test_no_group_lesson_is_moved_outside_the_terms(town):
    group = town.group()
    town.member(1, group)
    first = town.lessons(to="2026-09-08")[0]
    created(town.cancel(first, "school"), 200)
    refused(move(town, first, day="2027-07-07"), 422, "not_teaching_day")
    assert [r["id"] for r in to_move(town)] == [first["id"]]


def close(town, month="2026-09"):
    return town.post(f"/internal/months/{month}/close", role="service")


def test_closing_a_month(town):
    town.enrol()
    first, second, third = town.lessons(to="2026-09-30")
    at("2026-09-30")
    refused(close(town), 409, "month_not_ended")
    for wrong in ("2026-13", "september"):
        refused(close(town, wrong), 422, "invalid_request")
    for role in ("office", "director", "teacher", "parent"):
        refused(town.post("/internal/months/2026-09/close", role=role), 403, "forbidden")
    created(town.mark(first, "not_excused"), 200)
    created(town.cancel(second), 200)
    at("2026-10-01")
    response = close(town)
    refused(response, 409, "month_unmarked")
    assert [r["lesson_id"] for r in response.json()["params"]["lessons"]] == [third["id"]]
    created(town.mark(third), 200)

    closed = created(close(town), 200)
    assert closed["month"] == "2026-09"
    assert [(r["lesson_id"], r["kind"], r["minutes"], r["status"], r["teacher_id"])
            for r in closed["lessons"]] == [
        (first["id"], "individual", 45, "held", town.petr),
        (second["id"], "individual", 45, "cancelled", town.petr),
        (third["id"], "individual", 45, "held", town.petr),
    ]
    assert created(close(town), 200) == closed

    refused(town.mark(first), 409, "month_closed")
    refused(town.mark(second), 409, "month_closed")
    refused(town.cancel(third), 409, "month_closed")
    who = town.enrolled(town.applications()[0])
    refused(town.excuse(who, first), 409, "month_closed")
    assert created(close(town), 200) == closed
    empty = created(close(town, "2026-07"), 200)
    assert empty["lessons"] == []


def test_the_block_of_billing_is_remembered_by_version(town):
    who = town.enrol()

    def deliver(blocked, version):
        data = {"family_id": who["family"], "blocked": blocked, "version": version}
        testing.deliver(
            town.db, SUBSCRIPTIONS, testing.envelope("billing.family_block_changed", data)
        )
        return town.family_lessons(who["family"])["blocked"]

    assert town.family_lessons(who["family"])["blocked"] is False
    assert deliver(True, 2) is True
    assert deliver(False, 1) is True  # older
    assert deliver(False, 3) is False


def test_the_jobs_are_there():
    assert {j.name for j in JOBS} >= {"sync-lessons", "refunds-due", "expire-reenrolments"}
