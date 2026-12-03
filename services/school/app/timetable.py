"""The one placement and clash module (AD-8). Lessons (story 4) go through it too.

Every write that occupies a teacher, a room or a student calls `place` first, in the same
transaction. There are no lesson rows yet: class groups, open offers, active enrolments
and trials are expanded to dated bookings and compared date by date. Time ranges are half
open; between two buildings a teacher and a student need `MOVE_MINUTES`.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from songthrush_common.db import advisory_xact_lock
from songthrush_common.errors import ApiError

from . import rules
from .models import (
    Application,
    Availability,
    ClassGroup,
    Enrolment,
    Offer,
    OpeningHours,
    Room,
    SchoolBreak,
    Teacher,
    Term,
    Trial,
)

LOCK = "school:timetable"
MOVE_MINUTES = 30
_BUSY = ("teacher_busy", "room_busy", "student_busy")


@dataclass(frozen=True)
class Booking:
    """A teacher, a room and perhaps a student taken on one date."""

    day: date
    start: time
    end: time
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    building_id: uuid.UUID
    student_id: uuid.UUID | None = None
    # Members of one class group share its booking: no teacher or room clash among them.
    group_id: uuid.UUID | None = None


@dataclass(frozen=True)
class Needs:
    """What a placement asks of teacher and room (`rules.room_suits`)."""

    kind: str  # "individual" | "group"
    instrument: str | None
    size_limit: int | None


@dataclass(frozen=True)
class GroupShape:
    """A class group's weekly time on its dates, to recognise the trials that join it."""

    id: uuid.UUID
    course_id: uuid.UUID
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    start: time
    end: time
    dates: frozenset[date]


# --- pure checks -------------------------------------------------------------------------


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def end_time(start: time, minutes: int) -> time | None:
    """When it ends, or None if that is not before midnight."""
    total = _minutes(start) + minutes
    return time(total // 60, total % 60) if total < 24 * 60 else None


def overlaps(one: Booking, other: Booking) -> bool:
    return one.start < other.end and other.start < one.end


def too_close(one: Booking, other: Booking) -> bool:
    """Whether one person cannot be at both: overlap, or no time to change buildings."""
    if one.building_id == other.building_id:
        return overlaps(one, other)
    return (
        _minutes(one.start) < _minutes(other.end) + MOVE_MINUTES
        and _minutes(other.start) < _minutes(one.end) + MOVE_MINUTES
    )


def clashes(new: Booking, other: Booking) -> set[str]:
    if new.day != other.day:
        return set()
    shared = new.group_id is not None and new.group_id == other.group_id
    found = set()
    if not shared and new.teacher_id == other.teacher_id and too_close(new, other):
        found.add("teacher_busy")
    if not shared and new.room_id == other.room_id and overlaps(new, other):
        found.add("room_busy")
    if new.student_id is not None and new.student_id == other.student_id and too_close(new, other):
        found.add("student_busy")
    return found


def first_clash(new: Iterable[Booking], existing: Iterable[Booking]) -> str | None:
    """The code of the clash, teacher before room before student, else None."""
    by_day: dict[date, list[Booking]] = defaultdict(list)
    for booking in existing:
        by_day[booking.day].append(booking)
    found: set[str] = set()
    for booking in new:
        for other in by_day.get(booking.day, ()):
            found |= clashes(booking, other)
    return next((code for code in _BUSY if code in found), None)


def within_availability(
    slots: Iterable[tuple[time, time]], start: time, end: time
) -> bool:
    """Whether `start`-`end` lies inside the slots; slots that touch count as one."""
    merged: list[list[time]] = []
    for slot_start, slot_end in sorted(slots):
        if merged and slot_start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], slot_end)
        else:
            merged.append([slot_start, slot_end])
    return any(a <= start and end <= b for a, b in merged)


def placement_problem(
    needs: Needs,
    *,
    teacher_active: bool,
    teacher_instruments: Collection[str],
    room: rules.RoomEquipment,
    hours: Mapping[int, tuple[time, time]],
    availability: Iterable[tuple[time, time]],
    weekdays: Collection[int],
    start: time,
    minutes: int,
) -> str | None:
    """Why teacher and room cannot have this time, clashes apart.

    `hours` are the room's building's; `availability` is the teacher's there on the one
    weekday of `weekdays`.
    """
    if not teacher_active or (needs.instrument and needs.instrument not in teacher_instruments):
        return "teacher_not_suitable"
    if not rules.room_suits(needs, room):
        return "room_not_suitable"
    end = end_time(start, minutes)
    if end is None or not all(rules.within_hours(hours, day, start, end) for day in weekdays):
        return "outside_hours"
    if not within_availability(availability, start, end):
        return "outside_availability"
    return None


# --- the database ------------------------------------------------------------------------


def lock(session: Session) -> None:
    """One change of what is occupied at a time, until the transaction ends.

    Also taken before offers and applications change state, so those cannot race.
    """
    advisory_xact_lock(session, LOCK)


def breaks_of(session: Session, year_id: uuid.UUID) -> list[tuple[date, date]]:
    rows = session.scalars(select(SchoolBreak).where(SchoolBreak.year_id == year_id))
    return [(row.starts_on, row.ends_on) for row in rows]


def weekly_dates(session: Session, term: Term, weekday: int, since: date) -> list[date]:
    """The lesson dates of a weekly time in `term` from `since`."""
    return rules.lesson_dates(
        max(since, term.starts_on), term.ends_on, weekday, breaks_of(session, term.year_id)
    )


def _end(row) -> time:
    # Stored rows passed `place`, so they end before midnight.
    return end_time(row.starts_at, row.minutes) or time.max


def _group_shapes(session: Session) -> list[tuple[ClassGroup, GroupShape]]:
    shapes = []
    for group in session.scalars(select(ClassGroup)):
        term = session.get(Term, group.term_id)
        dates = frozenset(weekly_dates(session, term, group.weekday, term.starts_on))
        shape = GroupShape(
            group.id,
            group.course_id,
            group.teacher_id,
            group.room_id,
            group.starts_at,
            _end(group),
            dates,
        )
        shapes.append((group, shape))
    return shapes


def joined_group(
    shapes: Iterable[GroupShape],
    course_id: uuid.UUID | None,
    day: date,
    start: time,
    end: time,
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
) -> uuid.UUID | None:
    """The group a trial for `course_id` joins: same course, date, time, teacher and room."""
    wanted = (course_id, teacher_id, room_id, start, end)
    return next(
        (
            s.id
            for s in shapes
            if (s.course_id, s.teacher_id, s.room_id, s.start, s.end) == wanted and day in s.dates
        ),
        None,
    )


def _bookings(
    session: Session,
    dates: set[date],
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
    student_id: uuid.UUID | None,
    new_group: GroupShape | None,
    replaces_trials_of: uuid.UUID | None,
) -> list[Booking]:
    """What already takes this teacher, room or student on one of `dates`."""
    buildings = dict(session.execute(select(Room.id, Room.building_id)).all())
    found: list[Booking] = []

    def add(row, day, student=None, group_id=None):
        found.append(
            Booking(
                day,
                row.starts_at,
                _end(row),
                row.teacher_id,
                row.room_id,
                buildings[row.room_id],
                student,
                group_id,
            )
        )

    groups = _group_shapes(session)
    for group, shape in groups:
        for day in shape.dates & dates:
            add(group, day, group_id=group.id)

    def touches(model, student_column):
        wanted = [model.teacher_id == teacher_id, model.room_id == room_id]
        if student_id is not None:
            wanted.append(student_column == student_id)
        return or_(*wanted)

    weekly = [
        *session.execute(
            select(Offer, Application.student_id)
            .join(Application, Application.id == Offer.application_id)
            .where(Offer.status == "open", touches(Offer, Application.student_id))
        ).all(),
        *session.execute(
            select(Enrolment, Enrolment.student_id).where(
                Enrolment.status == "active", touches(Enrolment, Enrolment.student_id)
            )
        ).all(),
    ]
    for row, student in weekly:
        term = session.get(Term, row.term_id)
        for day in set(weekly_dates(session, term, row.weekday, row.start_date)) & dates:
            add(row, day, student, row.group_id)

    trials = (
        select(Trial, Application.student_id, Application.course_id)
        .join(Application, Application.id == Trial.application_id)
        .where(
            Trial.cancelled.is_(False),
            Trial.date.in_(dates),
            touches(Trial, Application.student_id),
        )
    )
    if replaces_trials_of is not None:
        trials = trials.where(Trial.application_id != replaces_trials_of)
    shapes = [shape for _, shape in groups] + ([new_group] if new_group else [])
    for trial, student, course_id in session.execute(trials).all():
        group_id = joined_group(
            shapes,
            course_id,
            trial.date,
            trial.starts_at,
            _end(trial),
            trial.teacher_id,
            trial.room_id,
        )
        add(trial, trial.date, student, group_id)
    return found


def place(
    session: Session,
    needs: Needs,
    *,
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
    start: time,
    minutes: int,
    dates: Sequence[date],
    course_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    new_group: bool = False,
    trial: bool = False,
    replaces_trials_of: uuid.UUID | None = None,
) -> tuple[Teacher, Room]:
    """Check that teacher, room and student can be taken on `dates`, else raise `ApiError`.

    The caller then writes the row in the same transaction. `dates` share one weekday.
    `group_id` is the class group being joined, or with `new_group` the one being made;
    a `trial` finds the group it joins by itself.
    """
    lock(session)
    teacher = session.get(Teacher, teacher_id)
    if teacher is None:
        raise ApiError(404, "teacher_not_found", "No such teacher")
    room = session.get(Room, room_id)
    if room is None:
        raise ApiError(404, "room_not_found", "No such room")
    hours = {
        row.weekday: (row.opens, row.closes)
        for row in session.scalars(
            select(OpeningHours).where(OpeningHours.building_id == room.building_id)
        )
    }
    weekdays = {day.weekday() for day in dates}
    availability = [
        (row.starts_at, row.ends_at)
        for row in session.scalars(
            select(Availability).where(
                Availability.teacher_id == teacher.id,
                Availability.building_id == room.building_id,
                Availability.weekday.in_(weekdays),
            )
        )
    ]
    if problem := placement_problem(
        needs,
        teacher_active=teacher.active,
        teacher_instruments=teacher.instruments,
        room=room,
        hours=hours,
        availability=availability,
        weekdays=weekdays,
        start=start,
        minutes=minutes,
    ):
        raise ApiError(422, problem, "The teacher or room cannot be used at this time")

    end = end_time(start, minutes)
    shape = (
        GroupShape(group_id, course_id, teacher.id, room.id, start, end, frozenset(dates))
        if new_group
        else None
    )
    if trial:
        shapes = [s for _, s in _group_shapes(session)]
        group_id = joined_group(shapes, course_id, dates[0], start, end, teacher.id, room.id)
    wanted = [
        Booking(day, start, end, teacher.id, room.id, room.building_id, student_id, group_id)
        for day in dates
    ]
    existing = _bookings(
        session, set(dates), teacher.id, room.id, student_id, shape, replaces_trials_of
    )
    if problem := first_clash(wanted, existing):
        raise ApiError(409, problem, "Already taken at this time")
    return teacher, room
