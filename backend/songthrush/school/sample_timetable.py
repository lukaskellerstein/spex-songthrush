"""A made-up timetable for term 1 of 2026/27, with the made-up teachers and families only.

Every lesson goes through the same rules as one typed in by the office. Adds what is
missing; never changes what is there.
"""

from collections.abc import Iterator
from typing import Literal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.school import planning
from songthrush.school.models import (
    Family,
    GroupCourse,
    Instrument,
    Place,
    Room,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)
from songthrush.school.timetable import PlaceData, WeeklyData, save

YEAR = 2026
TERM: Literal[1] = 1
GROUP_MEMBERS = 5


def _slots(db: Session, teacher: Staff) -> Iterator[tuple[int, str, int]]:
    """Every (weekday, start, room) inside the teacher's hours, on the quarter hour."""
    for span in teacher.hours:
        rooms = select(Room.id).where(Room.building_id == span["building_id"]).order_by(Room.id)
        room_ids = list(db.scalars(rooms))
        for begin in range(planning.minutes(span["start"]), planning.minutes(span["end"]), 15):
            for room_id in room_ids:
                yield span["weekday"], planning.clock_text(begin), room_id


def _place(
    db: Session,
    teachers: list[Staff],
    students: list[int],
    instrument_id: int | None = None,
    length: int | None = None,
    group_id: int | None = None,
) -> bool:
    """Plan the lesson in the first slot that passes every rule."""
    for teacher in teachers:
        for weekday, start, room_id in _slots(db, teacher):
            data = WeeklyData(
                year=YEAR,
                term=TERM,
                weekday=weekday,
                start=start,
                teacher_id=teacher.id,
                room_id=room_id,
                instrument_id=instrument_id,
                length_minutes=length,
                group_id=group_id,
                students=[PlaceData(student_id=key) for key in students],
            )
            trial = WeeklyLesson(
                year=YEAR,
                term=TERM,
                weekday=weekday,
                start=start,
                teacher_id=teacher.id,
                room_id=room_id,
                instrument_id=instrument_id,
                group_id=group_id,
            )
            try:
                planning.check(db, trial, students, length)
            except HTTPException:
                continue
            save(db, WeeklyLesson(), data)
            return True
    return False


def _busy(db: Session, group_id: int | None) -> set[int]:
    """The students who already have this group, or (none) an individual lesson."""
    query = (
        select(Place.student_id)
        .join(WeeklyLesson, WeeklyLesson.id == Place.weekly_id)
        .where(WeeklyLesson.year == YEAR, WeeklyLesson.term == TERM)
    )
    if group_id is None:
        return set(db.scalars(query.where(WeeklyLesson.instrument_id.is_not(None))))
    return set(db.scalars(query.where(WeeklyLesson.group_id == group_id)))


def load(db: Session) -> None:
    year = db.get(SchoolYear, YEAR)
    if year is None:
        return
    db.flush()
    teachers = list(
        db.scalars(
            select(Staff)
            .where(Staff.email.like("teacher%@example.com"), Staff.active)
            .order_by(Staff.email)
        )
    )
    sample_families = select(Family.id).where(Family.email.like("family%@example.com"))
    students = list(
        db.scalars(
            select(Student).where(Student.family_id.in_(sample_families)).order_by(Student.id)
        )
    )
    first_day = planning.term_span(year, TERM)[0]

    # Individual lessons first take one student each, in turn through the instruments.
    instruments = list(db.scalars(select(Instrument).order_by(Instrument.id)))
    taken = _busy(db, None)
    for n, student in enumerate(students):
        if student.id in taken or not instruments:
            continue
        for shift in range(len(instruments)):
            instrument = instruments[(n + shift) % len(instruments)]
            able = [t for t in teachers if instrument.id in t.instruments]
            able = able[n % len(able) :] + able[: n % len(able)] if able else []
            length = planning.LENGTHS[n % len(planning.LENGTHS)]
            if _place(db, able, [student.id], instrument_id=instrument.id, length=length):
                break

    for group in db.scalars(select(GroupCourse).order_by(GroupCourse.id)):
        planned = select(WeeklyLesson.id).where(
            WeeklyLesson.year == YEAR, WeeklyLesson.term == TERM, WeeklyLesson.group_id == group.id
        )
        if db.scalar(planned.limit(1)) is not None:
            continue
        able = [t for t in teachers if group.id in t.groups]
        fitting = [
            s.id
            for s in students
            if group.min_age <= planning.age_on(s.birth_date, first_day) <= group.max_age
        ]
        # Each group starts at another point of the list, so that they get different students.
        start = (group.id * GROUP_MEMBERS) % len(fitting) if fitting else 0
        members: list[int] = []
        for student_id in fitting[start:] + fitting[:start]:
            if len(members) == min(GROUP_MEMBERS, group.size_limit):
                break
            members.append(student_id)
        # Fewer members, if their own lessons leave no time that fits them all.
        while members and not _place(db, able, members, group_id=group.id):
            members.pop()
