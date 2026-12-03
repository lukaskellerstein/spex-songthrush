"""The director's numbers, computed when asked from the school's own rows (R8).

Unpaid invoices and what is owed are billing's (`GET /numbers/unpaid` there).
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from songthrush_common import clock

from . import joining, lesson_rules, rules, timetable
from .models import (
    Application,
    Building,
    Concert,
    Course,
    Enrolment,
    Lesson,
    LessonStudent,
    OpeningHours,
    Room,
    SchoolBreak,
    SchoolYear,
    Teacher,
    Term,
    Trial,
)

# --- pure --------------------------------------------------------------------------------


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def taken_minutes(slots: Iterable[tuple[time, int]], opens: time, closes: time) -> int:
    """Minutes of the opening hours that (start, length) slots cover, no minute twice."""
    low, high = _minutes(opens), _minutes(closes)
    covered, reached = 0, low
    for start, minutes in sorted((_minutes(start), minutes) for start, minutes in slots):
        first, last = max(start, reached), min(start + minutes, high)
        if last > first:
            covered += last - first
            reached = last
    return covered


def default_term(terms: list[tuple[uuid.UUID, date, date]], today: date) -> uuid.UUID | None:
    """The current term, else the next one, else the latest; (id, first, last) by date."""
    if not terms:
        return None
    ahead = [term_id for term_id, _, last in terms if last >= today]
    return ahead[0] if ahead else terms[-1][0]


# --- the database ------------------------------------------------------------------------


def _students(session: Session, term: Term) -> tuple[list[dict], list[dict]]:
    """Distinct students in the term, per instrument and per group course, and who waits.

    An enrolment counts if it is active or any lesson of it was kept.
    """
    attended = select(LessonStudent.enrolment_id)
    rows = session.execute(
        select(Course, Enrolment.student_id)
        .join(Enrolment, Enrolment.course_id == Course.id)
        .where(
            Enrolment.term_id == term.id,
            (Enrolment.status == "active") | Enrolment.id.in_(attended),
        )
    ).all()
    taking: dict[object, set[uuid.UUID]] = defaultdict(set)
    for course, student in rows:
        taking[course.instrument if course.kind == "individual" else course.id].add(student)
    waiting: dict[object, int] = defaultdict(int)
    for instrument, course_id, count in session.execute(
        select(Application.instrument, Application.course_id, func.count())
        .where(Application.status == "waiting")
        .group_by(Application.instrument, Application.course_id)
    ):
        waiting[course_id or instrument] += count
    instruments = [
        {"instrument": name, "students": len(taking[name]), "waiting": waiting[name]}
        for name in rules.INSTRUMENTS
    ]
    groups = [
        {
            "course_id": str(course.id),
            "name_cs": course.name_cs,
            "students": len(taking[course.id]),
            "waiting": waiting[course.id],
        }
        for course in session.scalars(
            select(Course).where(Course.kind == "group").order_by(Course.position)
        )
    ]
    return instruments, groups


def _rooms(session: Session, monday: date) -> list[dict]:
    """How full each room is in the week: booked and open minutes.

    Nothing is open on a public holiday or in a break. Booked are scheduled lessons,
    trials and planned concerts, within the opening hours.
    """
    days = [monday + timedelta(days=offset) for offset in range(7)]
    breaks = session.execute(select(SchoolBreak.starts_on, SchoolBreak.ends_on)).all()
    teaching = [
        day
        for day in days
        if day not in rules.public_holidays(day.year)
        and not any(first <= day <= last for first, last in breaks)
    ]
    slots: dict[tuple[uuid.UUID, date], list[tuple[time, int]]] = defaultdict(list)
    for model, kept in (
        (Lesson, Lesson.status == "scheduled"),
        (Trial, Trial.cancelled.is_(False)),
        (Concert, Concert.status == "planned"),
    ):
        for row in session.scalars(select(model).where(model.date.in_(teaching), kept)):
            slots[row.room_id, row.date].append((row.starts_at, row.minutes))
    hours = {
        (row.building_id, row.weekday): (row.opens, row.closes)
        for row in session.scalars(select(OpeningHours))
    }
    found = []
    for room, building in session.execute(
        select(Room, Building.name)
        .join(Building, Building.id == Room.building_id)
        .order_by(Building.name, Room.name)
    ):
        booked = opened = 0
        for day in teaching:
            span = hours.get((room.building_id, day.weekday()))
            if span:
                opened += _minutes(span[1]) - _minutes(span[0])
                booked += taken_minutes(slots[room.id, day], *span)
        found.append(
            {
                "room_id": str(room.id),
                "room": room.name,
                "building": building,
                "booked_minutes": booked,
                "open_minutes": opened,
            }
        )
    return found


def _teachers(session: Session, term: Term) -> list[dict]:
    """Minutes taught by each teacher in each month of the term: scheduled lessons that
    have started."""
    now = clock.now()
    taught: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for lesson in session.scalars(
        select(Lesson).where(
            Lesson.status == "scheduled",
            Lesson.date >= term.starts_on,
            Lesson.date <= term.ends_on,
        )
    ):
        if lesson_rules.has_started(lesson.date, lesson.starts_at, now):
            taught[lesson.teacher_id][lesson_rules.month_of(lesson.date)] += lesson.minutes
    return [
        {"teacher_id": str(teacher.id), "name": teacher.name, "minutes": dict(taught[teacher.id])}
        for teacher in session.scalars(select(Teacher).order_by(Teacher.name, Teacher.id))
        if teacher.active or teacher.id in taught
    ]


def _lessons(session: Session, term: Term) -> list[dict]:
    """Per course: lessons that took place (someone attended), student marks excused and
    not excused, and lessons cancelled by the teacher or the school."""
    counts: dict[uuid.UUID, dict[str, int]] = defaultdict(
        lambda: {"held": 0, "excused": 0, "not_excused": 0, "cancelled": 0}
    )
    marks: dict[uuid.UUID, list[str]] = defaultdict(list)
    for lesson_id, mark in session.execute(
        select(LessonStudent.lesson_id, LessonStudent.mark)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .where(Lesson.term_id == term.id, LessonStudent.mark.is_not(None))
    ):
        marks[lesson_id].append(mark)
    for lesson in session.scalars(select(Lesson).where(Lesson.term_id == term.id)):
        row = counts[lesson.course_id]
        if lesson.status == "cancelled":
            if lesson.cancelled_by != "parent":
                row["cancelled"] += 1
            continue
        theirs = marks[lesson.id]
        row["held"] += "attended" in theirs
        row["excused"] += theirs.count("excused")
        row["not_excused"] += theirs.count("not_excused")
    return [
        {"course": joining.course_brief(course), **counts[course.id]}
        for course in session.scalars(select(Course).order_by(Course.position))
        if course.id in counts
    ]


def collect(session: Session, term_id: uuid.UUID | None, week: date) -> dict:
    """Everything for one term and the week that holds `week`; the term must exist."""
    rows = session.execute(
        select(Term, SchoolYear.name)
        .join(SchoolYear, SchoolYear.id == Term.year_id)
        .order_by(Term.starts_on)
    ).all()
    chosen = term_id or default_term(
        [(t.id, t.starts_on, t.ends_on) for t, _ in rows], clock.today()
    )
    term = next((t for t, _ in rows if t.id == chosen), None)
    monday = week - timedelta(days=week.weekday())
    shown = {
        "terms": [
            {
                "id": str(t.id),
                "year": year,
                "number": t.number,
                "start": t.starts_on,
                "end": t.ends_on,
            }
            for t, year in rows
        ],
        "term_id": str(term.id) if term else None,
        "week": monday,
        "rooms": _rooms(session, monday),
        "instruments": [],
        "groups": [],
        "teachers": [],
        "lessons": [],
    }
    if term is not None:
        shown["instruments"], shown["groups"] = _students(session, term)
        shown["teachers"] = _teachers(session, term)
        shown["lessons"] = _lessons(session, term)
    return shown
