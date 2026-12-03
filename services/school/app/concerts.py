"""Planning a concert: it takes the hall and each teacher of its program (A24).

Lessons that clash are shown first and then cancelled "by the school" through
`lessons.cancel`, so the make-up and money-back rules apply and the families are told.
Everything here that writes holds `timetable.lock`.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.errors import ApiError

from . import lesson_rules, lessons, timetable
from .models import (
    Concert,
    ConcertCancellation,
    ConcertItem,
    Family,
    Lesson,
    MakeupTime,
    Room,
    Student,
    Teacher,
    Trial,
)


@dataclass(frozen=True)
class Item:
    student_id: uuid.UUID
    piece: str
    teacher_id: uuid.UUID


@dataclass(frozen=True)
class Plan:
    date: date
    start: time
    minutes: int
    room_id: uuid.UUID
    items: Sequence[Item]


@dataclass(frozen=True)
class Clashing:
    """What planning would take away."""

    lessons: list[Lesson]
    makeup_times: list[MakeupTime]


def _check_program(session: Session, items: Sequence[Item]) -> None:
    for item in items:
        student = session.get(Student, item.student_id)
        family = session.get(Family, student.family_id) if student else None
        if family is None or family.erased_at is not None:
            raise ApiError(404, "student_not_found", "No such student")
        if family.status == "left":
            raise ApiError(409, "family_left", "The family has left")
        teacher = session.get(Teacher, item.teacher_id)
        if teacher is None:
            raise ApiError(404, "teacher_not_found", "No such teacher")
        if not teacher.active:
            raise ApiError(422, "teacher_not_suitable", "The teacher does not teach now")


def check(session: Session, plan: Plan) -> Clashing:
    """Refuse a concert that cannot be, and say what it would cancel and withdraw."""
    timetable.lock(session)
    room = session.get(Room, plan.room_id)
    if room is None:
        raise ApiError(404, "room_not_found", "No such room")
    if not room.hall:
        raise ApiError(422, "room_not_suitable", "A concert takes a hall")
    if lesson_rules.has_started(plan.date, plan.start, clock.now()):
        raise ApiError(422, "date_in_past", "The time has passed")
    end = timetable.end_time(plan.start, plan.minutes)
    if end is None:
        raise ApiError(422, "outside_hours", "It would end after midnight")
    _check_program(session, plan.items)

    wanted = [
        timetable.Booking(plan.date, plan.start, end, teacher, room.id, room.building_id)
        for teacher in {item.teacher_id for item in plan.items}
    ]
    buildings = dict(session.execute(select(Room.id, Room.building_id)).all())

    def booking(row) -> timetable.Booking:
        return timetable.Booking(
            plan.date,
            row.starts_at,
            timetable.end_time(row.starts_at, row.minutes) or time.max,
            row.teacher_id,
            row.room_id,
            buildings[row.room_id],
        )

    # Other concerts and trials are not cancelled for a concert: they refuse it.
    fixed = timetable.concert_bookings(session, [plan.date])
    trials = select(Trial).where(Trial.date == plan.date, Trial.cancelled.is_(False))
    fixed += [booking(trial) for trial in session.scalars(trials)]
    if problem := timetable.first_clash(wanted, fixed):
        raise ApiError(409, problem, "Already taken at this time")

    def clashes(row) -> bool:
        return timetable.first_clash(wanted, [booking(row)]) is not None

    scheduled = session.scalars(
        select(Lesson)
        .where(Lesson.date == plan.date, Lesson.status == "scheduled")
        .order_by(Lesson.starts_at, Lesson.room_id, Lesson.id)
    )
    cancelled = [lesson for lesson in scheduled if clashes(lesson)]
    if any(lessons.has_started(lesson) for lesson in cancelled):
        raise ApiError(409, "lesson_started", "A clashing lesson has started")
    open_times = session.scalars(
        select(MakeupTime)
        .where(MakeupTime.date == plan.date, MakeupTime.status == "open")
        .order_by(MakeupTime.starts_at, MakeupTime.id)
    )
    return Clashing(cancelled, [offered for offered in open_times if clashes(offered)])


def plan_concert(
    session: Session, plan: Plan, title: str, expected: Collection[uuid.UUID]
) -> tuple[Concert, Clashing]:
    """Make the concert if the lessons it cancels are still the ones the office saw."""
    clashing = check(session, plan)
    if set(expected) != {lesson.id for lesson in clashing.lessons}:
        raise ApiError(409, "concert_changed", "The lessons it would cancel have changed")
    concert = Concert(
        id=uuid.uuid4(),
        date=plan.date,
        starts_at=plan.start,
        minutes=plan.minutes,
        room_id=plan.room_id,
        title=title,
        status="planned",
    )
    session.add(concert)
    session.flush()
    session.add_all(
        ConcertItem(
            concert_id=concert.id,
            position=position,
            student_id=item.student_id,
            piece=item.piece,
            teacher_id=item.teacher_id,
        )
        for position, item in enumerate(plan.items, start=1)
    )
    for lesson in clashing.lessons:
        lessons.cancel(session, lesson, "school")
        session.add(ConcertCancellation(concert_id=concert.id, lesson_id=lesson.id))
    # After the lessons: a cancelled make-up leaves its time withdrawn already.
    for offered in clashing.makeup_times:
        offered.status = "withdrawn"
    session.flush()
    return concert, clashing


def cancel_concert(session: Session, concert_id: uuid.UUID) -> Concert:
    """Release the hall and the teachers. What was cancelled for it stays cancelled."""
    timetable.lock(session)
    concert = session.get(Concert, concert_id)
    if concert is None:
        raise ApiError(404, "concert_not_found", "No such concert")
    if concert.status == "cancelled":
        raise ApiError(409, "concert_cancelled", "The concert is cancelled")
    if lesson_rules.has_started(concert.date, concert.starts_at, clock.now()):
        raise ApiError(422, "date_in_past", "The concert has begun")
    concert.status = "cancelled"
    session.flush()
    return concert


# --- reading -----------------------------------------------------------------------------


def items_of(session: Session, concert_id: uuid.UUID) -> list[tuple[ConcertItem, Student]]:
    return session.execute(
        select(ConcertItem, Student)
        .join(Student, Student.id == ConcertItem.student_id)
        .where(ConcertItem.concert_id == concert_id)
        .order_by(ConcertItem.position)
    ).all()


def cancelled_for(session: Session, concert_id: uuid.UUID) -> list[Lesson]:
    return list(
        session.scalars(
            select(Lesson)
            .join(ConcertCancellation, ConcertCancellation.lesson_id == Lesson.id)
            .where(ConcertCancellation.concert_id == concert_id)
            .order_by(Lesson.date, Lesson.starts_at, Lesson.id)
        )
    )
