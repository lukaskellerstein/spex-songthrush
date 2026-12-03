"""The rules of the weekly timetable, and the dated lessons that follow from it."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import clock
from songthrush.school import calendar
from songthrush.school.models import (
    Building,
    GroupCourse,
    Instrument,
    Lesson,
    LessonStudent,
    Place,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

LENGTHS = (30, 45, 60)  # of an individual lesson, in minutes
TRAVEL_MINUTES = 30  # between two buildings
PRAGUE = ZoneInfo("Europe/Prague")


def today() -> date:
    return datetime.fromtimestamp(clock.now(), PRAGUE).date()


def minutes(clock_time: str) -> int:
    hours, rest = clock_time.split(":")
    return int(hours) * 60 + int(rest)


def clock_text(total: int) -> str:
    return f"{total // 60:02d}:{total % 60:02d}"


def term_span(year: SchoolYear, term: int) -> tuple[date, date]:
    if term == 1:
        return year.term1_start, year.term1_end
    return year.term2_start, year.term2_end


def age_on(born: date, day: date) -> int:
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def _refuse(rule: str, status: int = 422) -> HTTPException:
    return HTTPException(status, rule)


def places_of(db: Session, weekly_id: int) -> list[Place]:
    return list(db.scalars(select(Place).where(Place.weekly_id == weekly_id).order_by(Place.id)))


def check(
    db: Session,
    weekly: WeeklyLesson,
    student_ids: list[int],
    length_minutes: int | None,
) -> None:
    """Refuse a weekly lesson that breaks a rule, and fill in its end.

    `weekly` may be new or changed; it is compared with every other lesson of its term.
    """
    with db.no_autoflush:
        _check(db, weekly, student_ids, length_minutes)


def _check(
    db: Session, weekly: WeeklyLesson, student_ids: list[int], length_minutes: int | None
) -> None:
    year = db.get(SchoolYear, weekly.year)
    teacher = db.get(Staff, weekly.teacher_id)
    room = db.get(Room, weekly.room_id)
    students = [db.get(Student, key) for key in student_ids]
    if (
        year is None
        or room is None
        or teacher is None
        or teacher.role != "teacher"
        or not teacher.active
        or len(set(student_ids)) != len(student_ids)
        or any(student is None for student in students)
        or (weekly.instrument_id is None) == (weekly.group_id is None)
    ):
        raise _refuse("invalid")

    instrument = group = None
    if weekly.group_id is not None:
        group = db.get(GroupCourse, weekly.group_id)
        if group is None:
            raise _refuse("invalid")
        length = group.length_minutes
    else:
        instrument = db.get(Instrument, weekly.instrument_id)
        if instrument is None or length_minutes not in LENGTHS or len(student_ids) != 1:
            raise _refuse("invalid")
        length = length_minutes
    begin = minutes(weekly.start)
    end = begin + length
    if end >= 24 * 60:
        raise _refuse("outside_opening_hours")
    weekly.end = clock_text(end)

    building = db.get(Building, room.building_id)
    assert building is not None  # a room always has its building
    if not any(
        h["weekday"] == weekly.weekday and h["opens"] <= weekly.start and weekly.end <= h["closes"]
        for h in building.hours
    ):
        raise _refuse("outside_opening_hours")
    if not any(
        h["building_id"] == building.id
        and h["weekday"] == weekly.weekday
        and h["start"] <= weekly.start
        and weekly.end <= h["end"]
        for h in teacher.hours
    ):
        raise _refuse("outside_teacher_hours")

    if instrument is not None:
        if instrument.needs == "drums" and not room.drum_room:
            raise _refuse("needs_drum_room")
        if instrument.needs == "piano" and not room.piano:
            raise _refuse("needs_piano")
    if group is not None:
        if len(student_ids) > group.size_limit:
            raise _refuse("group_full")
        if len(student_ids) > room.size:
            raise _refuse("room_too_small")
        first_day = term_span(year, weekly.term)[0]
        for student in students:
            assert student is not None
            if not group.min_age <= age_on(student.birth_date, first_day) <= group.max_age:
                raise _refuse("wrong_age")

    _check_clashes(db, weekly, set(student_ids), building.id)


def _check_clashes(
    db: Session, weekly: WeeklyLesson, student_ids: set[int], building_id: int
) -> None:
    query = select(WeeklyLesson, Room.building_id).join(Room, Room.id == WeeklyLesson.room_id)
    query = query.where(
        WeeklyLesson.year == weekly.year,
        WeeklyLesson.term == weekly.term,
        WeeklyLesson.weekday == weekly.weekday,
    )
    if weekly.id is not None:
        query = query.where(WeeklyLesson.id != weekly.id)
    for other, other_building in db.execute(query).all():
        # Minutes between the two lessons; below zero they overlap.
        gap = max(
            minutes(other.start) - minutes(weekly.end), minutes(weekly.start) - minutes(other.end)
        )
        same_teacher = other.teacher_id == weekly.teacher_id
        if gap < 0:
            if same_teacher:
                raise _refuse("teacher_busy", 409)
            if other.room_id == weekly.room_id:
                raise _refuse("room_busy", 409)
            if student_ids & {place.student_id for place in places_of(db, other.id)}:
                raise _refuse("student_busy", 409)
        elif same_teacher and other_building != building_id and gap < TRAVEL_MINUTES:
            raise _refuse("travel_time", 409)


def lock_year(db: Session, year: int) -> SchoolYear | None:
    """Plan one change at a time in a school year, so that two cannot clash unseen."""
    return db.scalar(select(SchoolYear).where(SchoolYear.year == year).with_for_update())


def _untouched(db: Session, lesson: Lesson) -> bool:
    """Nobody has marked, noted, cancelled or moved it, and it is no make-up lesson."""
    if lesson.status != "planned" or lesson.moved_from or lesson.makeup_for:
        return False
    rows = db.scalars(select(LessonStudent).where(LessonStudent.lesson_id == lesson.id))
    return all(row.mark is None and not row.note for row in rows)


def lessons_of(db: Session, weekly_id: int) -> list[Lesson]:
    query = select(Lesson).where(Lesson.weekly_id == weekly_id)
    return list(db.scalars(query.order_by(Lesson.date, Lesson.start, Lesson.id)))


def _drop(db: Session, lesson: Lesson) -> None:
    for row in db.scalars(select(LessonStudent).where(LessonStudent.lesson_id == lesson.id)):
        db.delete(row)
    db.flush()
    db.delete(lesson)


def _set_students(db: Session, lesson: Lesson, places: list[Place]) -> None:
    wanted = [p.student_id for p in places if p.starts_on <= lesson.date]
    query = select(LessonStudent).where(LessonStudent.lesson_id == lesson.id)
    present = {row.student_id: row for row in db.scalars(query)}
    for student_id, row in present.items():
        if student_id not in wanted and row.mark is None and not row.note:
            db.delete(row)
    for student_id in wanted:
        if student_id not in present:
            db.add(LessonStudent(lesson_id=lesson.id, student_id=student_id, note=""))


def sync(db: Session, weekly: WeeklyLesson, since: date | None) -> None:
    """Make the dated lessons follow the weekly lesson, from `since` on (none: all).

    A weekly lesson has one dated lesson for every teaching day of its term on its
    weekday; an individual one only from the day its student starts. Lessons that
    someone has marked or changed stay as they are. Callers commit.
    """
    year = db.get(SchoolYear, weekly.year)
    assert year is not None
    db.flush()
    places = places_of(db, weekly.id)
    first, last = term_span(year, weekly.term)
    if weekly.instrument_id is not None and places:
        first = max(first, min(p.starts_on for p in places))
    wanted = {
        day
        for day in calendar.teaching_days(year)
        if first <= day <= last and day.weekday() == weekly.weekday
    }
    have = set()
    for lesson in lessons_of(db, weekly.id):
        if lesson.makeup_for:  # an extra lesson, not one of the weekly ones
            continue
        day = lesson.moved_from or lesson.date
        if since is not None and lesson.date < since:
            have.add(day)
            continue
        if _untouched(db, lesson):
            if day not in wanted:
                _drop(db, lesson)
                continue
            lesson.start, lesson.end = weekly.start, weekly.end
            lesson.teacher_id, lesson.room_id = weekly.teacher_id, weekly.room_id
        have.add(day)
        _set_students(db, lesson, places)
    for day in sorted(wanted - have):
        if since is not None and day < since:
            continue
        lesson = Lesson(
            weekly_id=weekly.id,
            date=day,
            start=weekly.start,
            end=weekly.end,
            teacher_id=weekly.teacher_id,
            room_id=weekly.room_id,
            status="planned",
        )
        db.add(lesson)
        db.flush()
        _set_students(db, lesson, places)


def calendar_changed(db: Session, year: SchoolYear) -> None:
    """The office changed the terms or breaks: no lesson stays on a day without teaching.

    Days that become teaching days get their lessons from today on.
    """
    db.flush()
    teaching = set(calendar.teaching_days(year))
    for weekly in db.scalars(select(WeeklyLesson).where(WeeklyLesson.year == year.year)):
        first, last = term_span(year, weekly.term)
        for lesson in lessons_of(db, weekly.id):
            off = lesson.date not in teaching or not first <= lesson.date <= last
            if off and _untouched(db, lesson):
                _drop(db, lesson)
        sync(db, weekly, since=today())


def remove(db: Session, weekly: WeeklyLesson) -> None:
    lessons = lessons_of(db, weekly.id)
    if not all(_untouched(db, lesson) for lesson in lessons):
        raise _refuse("lesson_used", 409)
    for lesson in lessons:
        _drop(db, lesson)
    for place in places_of(db, weekly.id):
        db.delete(place)
    db.flush()
    db.delete(weekly)
