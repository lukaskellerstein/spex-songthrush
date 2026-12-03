"""Room, course and opening-hours edits may not break what is booked ahead.

What occupies a room from now on is checked before the edit and after it; an edit that
newly breaks something is refused with the list.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.errors import ApiError

from . import joining, lesson_rules, rules, timetable
from .models import (
    Application,
    ClassGroup,
    Concert,
    Course,
    Lesson,
    MakeupTime,
    Offer,
    OpeningHours,
    Room,
    Teacher,
    Term,
    Trial,
)

LISTED = 20


def _broken(session: Session) -> dict[tuple[str, uuid.UUID, str], dict]:
    """(kind, id, what is wrong) -> a row naming it, for everything ahead."""
    today, now = clock.today(), clock.now()
    rooms = {room.id: room for room in session.scalars(select(Room))}
    courses = {course.id: course for course in session.scalars(select(Course))}
    hours: dict = {}
    for row in session.scalars(select(OpeningHours)):
        hours.setdefault(row.building_id, {})[row.weekday] = (row.opens, row.closes)
    found: dict = {}

    def add(kind, key, problem, *, day: date, start: time, teacher_id, room_id, name):
        teacher = session.get(Teacher, teacher_id) if teacher_id else None
        found.setdefault(
            (kind, key, problem),
            {
                "kind": kind,
                "date": day.isoformat(),
                "weekday": day.weekday(),
                "start": start.strftime("%H:%M"),
                "teacher": teacher.name if teacher else "",
                "room": rooms[room_id].name,
                "course": name,
            },
        )

    def check(kind, key, needs, minutes, day, start, teacher_id, room_id, name):
        room = rooms[room_id]
        end = timetable.end_time(start, minutes)
        where = dict(day=day, start=start, teacher_id=teacher_id, room_id=room_id, name=name)
        if needs and not rules.room_suits(needs, room):
            add(kind, key, "room", **where)
        building = hours.get(room.building_id, {})
        if end is None or not rules.within_hours(building, day.weekday(), start, end):
            add(kind, key, "hours", **where)

    def needs_of(course: Course) -> timetable.Needs:
        return timetable.Needs(course.kind, course.instrument, course.size_limit)

    def ahead(day: date, start: time) -> bool:
        return not lesson_rules.has_started(day, start, now)

    for lesson in session.scalars(
        select(Lesson)
        .where(Lesson.status == "scheduled", Lesson.date >= today)
        .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
    ):
        if not ahead(lesson.date, lesson.starts_at):
            continue
        course = courses[lesson.course_id]
        check(
            "lesson", lesson.id, needs_of(course), lesson.minutes, lesson.date,
            lesson.starts_at, lesson.teacher_id, lesson.room_id, course.name_cs,
        )

    trials = (
        select(Trial, Application)
        .join(Application, Application.id == Trial.application_id)
        .where(Trial.cancelled.is_(False), Trial.date >= today)
        .order_by(Trial.date, Trial.starts_at, Trial.id)
    )
    for trial, application in session.execute(trials).all():
        if not ahead(trial.date, trial.starts_at):
            continue
        course = courses.get(application.course_id)
        needs = (
            timetable.Needs("group", None, course.size_limit)
            if course
            else timetable.Needs("individual", application.instrument, None)
        )
        check(
            "trial", trial.id, needs, trial.minutes, trial.date, trial.starts_at,
            trial.teacher_id, trial.room_id,
            joining.course_name(course, application.instrument, "cs"),
        )

    for offered in session.scalars(
        select(MakeupTime)
        .where(MakeupTime.status == "open", MakeupTime.date >= today)
        .order_by(MakeupTime.date, MakeupTime.starts_at, MakeupTime.id)
    ):
        if ahead(offered.date, offered.starts_at):
            check(
                "makeup_time", offered.id, None, offered.minutes, offered.date,
                offered.starts_at, offered.teacher_id, offered.room_id, "",
            )

    for offer in session.scalars(select(Offer).where(Offer.status == "open")):
        term = session.get(Term, offer.term_id)
        dates = timetable.weekly_dates(
            session, term, offer.weekday, max(offer.start_date, today)
        )
        if dates:
            course = courses[offer.course_id]
            check(
                "offer", offer.id, needs_of(course), offer.minutes, dates[0], offer.starts_at,
                offer.teacher_id, offer.room_id, course.name_cs,
            )

    minutes = dict(session.execute(select(ClassGroup.id, ClassGroup.minutes)).all())
    for shape in timetable.group_shapes(session):
        dates = sorted(day for day in shape.dates if day >= today)
        if not dates:
            continue
        course = courses[shape.course_id]
        length = minutes[shape.id]
        where = dict(
            day=dates[0], start=shape.start, teacher_id=shape.teacher_id,
            room_id=shape.room_id, name=course.name_cs,
        )
        check(
            "group", shape.id, needs_of(course), length, dates[0], shape.start,
            shape.teacher_id, shape.room_id, course.name_cs,
        )
        if length != course.minutes:
            add("group", shape.id, "minutes", **where)
        if course.size_limit is not None and (
            joining.seats_taken(session, shape.id) > course.size_limit
        ):
            add("group", shape.id, "seats", **where)

    for concert in session.scalars(
        select(Concert).where(Concert.status == "planned", Concert.date >= today)
    ):
        if ahead(concert.date, concert.starts_at) and not rooms[concert.room_id].hall:
            add(
                "concert", concert.id, "room", day=concert.date, start=concert.starts_at,
                teacher_id=None, room_id=concert.room_id, name=concert.title,
            )
    return found


@contextmanager
def guarded(session: Session) -> Iterator[None]:
    """Around an edit: raise `change_blocked` if it newly breaks something ahead."""
    timetable.lock(session)
    before = set(_broken(session))
    yield
    session.flush()
    new: dict = {}
    for (kind, key, problem), row in _broken(session).items():
        if (kind, key, problem) not in before:
            new.setdefault((kind, key), row)
    if new:
        rows = sorted(new.values(), key=lambda row: (row["date"], row["start"], row["room"]))
        raise ApiError(
            409,
            "change_blocked",
            "Lessons booked ahead would become impossible",
            lessons=rows[:LISTED],
            total=len(rows),
        )
