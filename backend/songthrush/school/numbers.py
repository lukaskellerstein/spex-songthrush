"""The director's numbers: students, waiting lists, rooms, teaching hours and outcomes."""

from collections import Counter
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock
from songthrush.common.db import get_db
from songthrush.school import months, planning
from songthrush.school.models import (
    Application,
    Building,
    Family,
    GroupCourse,
    Instrument,
    Lesson,
    LessonStudent,
    Place,
    Room,
    SchoolYear,
    Student,
    WeeklyLesson,
)

router = APIRouter(prefix="/api/school/numbers", dependencies=[Depends(auth.require("office"))])

Term = Annotated[int, Path(ge=1, le=2)]

# An instrument id or a group course id; the other one is None.
CourseKey = tuple[int | None, int | None]


class Course(BaseModel):
    instrument_id: int | None
    group_id: int | None
    name: str


class CourseCount(Course):
    students: int
    waiting: int  # as the list is now: it has no term


class Outcomes(Course):
    took_place: int
    excused: int
    not_excused: int
    cancelled: int


class RoomUse(BaseModel):
    room_id: int
    building: str
    room: str
    booked_minutes: int
    open_minutes: int
    percent: int


class Week(BaseModel):
    first: date
    last: date
    rooms: list[RoomUse]


class TeacherHours(BaseModel):
    teacher_id: str
    name: str
    individual_minutes: int
    group_minutes: int


class Hours(BaseModel):
    unmarked: int  # lessons that have ended and are not counted yet
    teachers: list[TeacherHours]


def percent(booked: int, opened: int) -> int:
    return round(100 * booked / opened) if opened else 0


def _courses(db: Session) -> list[tuple[CourseKey, Course]]:
    instruments = db.scalars(select(Instrument).order_by(Instrument.id))
    groups = db.scalars(select(GroupCourse).order_by(GroupCourse.id))
    keys: list[tuple[CourseKey, str]] = [((i.id, None), i.name) for i in instruments]
    keys += [((None, g.id), g.name) for g in groups]
    return [(key, Course(instrument_id=key[0], group_id=key[1], name=name)) for key, name in keys]


def _term_start(db: Session, year: int, term: int) -> date:
    school_year = db.get(SchoolYear, year)
    if school_year is None:
        raise HTTPException(404, "not_found")
    return school_year.term1_start if term == 1 else school_year.term2_start


@router.get("/students/{year}/{term}")
def students(year: months.Year, term: Term, db: Session = Depends(get_db)) -> list[CourseCount]:
    first = _term_start(db, year, term)
    query = (
        select(WeeklyLesson.instrument_id, WeeklyLesson.group_id, Place.student_id)
        .join(Place, Place.weekly_id == WeeklyLesson.id)
        .join(Student, Student.id == Place.student_id)
        .join(Family, Family.id == Student.family_id)
        .where(
            WeeklyLesson.year == year,
            WeeklyLesson.term == term,
            Family.left_on.is_(None) | (Family.left_on > first),
        )
        .distinct()  # two weekly times of one course: one student
    )
    taking = Counter((instrument, group) for instrument, group, _ in db.execute(query).all())
    waiting = Counter(
        (row.instrument_id, row.group_id)
        for row in db.scalars(select(Application).where(Application.status == "waiting"))
    )
    return [
        CourseCount(**course.model_dump(), students=taking[key], waiting=waiting[key])
        for key, course in _courses(db)
    ]


def _outcome(status: str, marks: list[str | None], ended: bool) -> str | None:
    """The one outcome of a lesson, or None while it has none."""
    if status != "planned":  # cancelled ahead counts at once
        return "cancelled"
    if not ended or not marks or None in marks:
        return None
    if "attended" in marks:
        return "took_place"
    if "not_excused" in marks:
        return "not_excused"
    return "excused" if "excused" in marks else "cancelled"


@router.get("/outcomes/{year}/{term}")
def outcomes(year: months.Year, term: Term, db: Session = Depends(get_db)) -> list[Outcomes]:
    _term_start(db, year, term)
    in_term = (WeeklyLesson.year == year, WeeklyLesson.term == term)
    marks: dict[int, list[str | None]] = {}
    query = (
        select(LessonStudent.lesson_id, LessonStudent.mark)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(*in_term)
    )
    for lesson_id, mark in db.execute(query).all():
        marks.setdefault(lesson_id, []).append(mark)

    found: Counter[tuple[CourseKey, str]] = Counter()
    lessons = (
        select(Lesson, WeeklyLesson)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(*in_term)
    )
    now = clock.now()
    for lesson, weekly in db.execute(lessons).all():
        ended = planning.moment(lesson.date, lesson.end) <= now
        outcome = _outcome(lesson.status, marks.get(lesson.id, []), ended)
        if outcome:
            found[(weekly.instrument_id, weekly.group_id), outcome] += 1
    names = ("took_place", "excused", "not_excused", "cancelled")
    return [
        Outcomes.model_validate(course.model_dump() | {name: found[key, name] for name in names})
        for key, course in _courses(db)
    ]


@router.get("/rooms/{day}")
def rooms(day: date, db: Session = Depends(get_db)) -> Week:
    """The week, Monday to Sunday, that has this day."""
    first = day - timedelta(days=day.weekday())
    last = first + timedelta(days=6)
    booked_spans = [
        (lesson.room_id, lesson.date, lesson.start, lesson.end)
        for lesson in db.scalars(
            select(Lesson).where(
                Lesson.date >= first, Lesson.date <= last, Lesson.status == "planned"
            )
        )
    ]
    booked_spans += [
        (a.trial_room_id, a.trial_date, a.trial_start, a.trial_end)
        for a in db.scalars(
            select(Application).where(
                Application.trial_date >= first, Application.trial_date <= last
            )
        )
    ]
    found = []
    query = (
        select(Room, Building)
        .join(Building, Building.id == Room.building_id)
        .order_by(Building.name, Room.name)
    )
    for room, building in db.execute(query).all():
        hours = {
            span["weekday"]: (planning.minutes(span["opens"]), planning.minutes(span["closes"]))
            for span in building.hours
        }
        booked = 0
        for room_id, on, start, end in booked_spans:
            if room_id == room.id and on.weekday() in hours:
                opens, closes = hours[on.weekday()]
                # Only the part inside the opening hours, which may have changed since.
                inside = min(closes, planning.minutes(end)) - max(opens, planning.minutes(start))
                booked += max(inside, 0)
        opened = sum(closes - opens for opens, closes in hours.values())
        found.append(
            RoomUse(
                room_id=room.id,
                building=building.name,
                room=room.name,
                booked_minutes=booked,
                open_minutes=opened,
                percent=percent(booked, opened),
            )
        )
    return Week(first=first, last=last, rooms=found)


@router.get("/hours/{year}/{month}")
def hours(year: months.Year, month: months.Month, db: Session = Depends(get_db)) -> Hours:
    teachers, unmarked = months.count(db, *months.span(year, month), until=clock.now())
    return Hours(
        unmarked=unmarked,
        teachers=[TeacherHours(**row) for row in sorted(teachers, key=lambda r: r["name"])],
    )
