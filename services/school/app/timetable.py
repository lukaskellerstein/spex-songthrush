"""The one placement and clash module (AD-8). Lessons (story 4) go through it too.

Every write that occupies a teacher, a room or a student calls `place` first, in the same
transaction. A time already held (an accepted offer, a class group) is turned into lessons
after `clashing_dates` instead, which refuses clashes only.

What is occupied: scheduled lessons; class group slots on the dates in weeks that have no
regular lesson of the group (a cancelled one frees its week); open offers; trials; open make-up
times; and the places held for pending re-enrolments until their deadline. Time ranges are
half open; between two buildings a teacher and a student need `MOVE_MINUTES`.

A planned concert takes its hall, the teachers and the performers of its program for
one-off things only (a
trial, a make-up time or booking, a moved or restored lesson). Weekly times are not refused
for it: the lesson that falls on the evening is cancelled when it is made.

A weekly time can change from a date (`past_slots`): which time applies on a date is
`lesson_rules.slot_on`.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.db import advisory_xact_lock
from songthrush_common.errors import ApiError

from . import lesson_rules, rules
from .lesson_rules import Slot, week_of
from .models import (
    Application,
    Availability,
    ClassGroup,
    Concert,
    ConcertItem,
    Confirmation,
    Enrolment,
    Lesson,
    LessonStudent,
    MakeupTime,
    Offer,
    OpeningHours,
    PastSlot,
    ReenrolmentRound,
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
    """A teacher, a room and perhaps a student taken on one date.

    A place held for a student only has no teacher and no room.
    """

    day: date
    start: time
    end: time
    teacher_id: uuid.UUID | None
    room_id: uuid.UUID | None  # a concert's performer: neither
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
    same_teacher = new.teacher_id is not None and new.teacher_id == other.teacher_id
    if not shared and same_teacher and too_close(new, other):
        found.add("teacher_busy")
    same_room = new.room_id is not None and new.room_id == other.room_id
    if not shared and same_room and overlaps(new, other):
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
    needs: Needs | None,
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
    weekday of `weekdays`. Without `needs` (a make-up time, not yet of any course) the
    instrument and the room's equipment are not checked.
    """
    if not teacher_active or (
        needs and needs.instrument and needs.instrument not in teacher_instruments
    ):
        return "teacher_not_suitable"
    if needs and not rules.room_suits(needs, room):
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


def slot_of(row) -> Slot:
    """The weekly time a class group, enrolment or past slot row holds."""
    return Slot(row.teacher_id, row.room_id, row.weekday, row.starts_at)


def past_slots(
    session: Session,
    *,
    group_id: uuid.UUID | None = None,
    enrolment_id: uuid.UUID | None = None,
) -> list[tuple[date, Slot]]:
    """Of a class group if `group_id` is given, else of an individual enrolment."""
    owner = PastSlot.group_id == group_id if group_id else PastSlot.enrolment_id == enrolment_id
    rows = session.scalars(select(PastSlot).where(owner).order_by(PastSlot.until))
    return [(row.until, slot_of(row)) for row in rows]


def history_of(session: Session, row: Enrolment | ClassGroup) -> tuple[list, Slot]:
    """(past, current) weekly times; a group member's history is the group's."""
    if isinstance(row, ClassGroup):
        return past_slots(session, group_id=row.id), slot_of(row)
    if row.group_id is not None:
        return history_of(session, session.get(ClassGroup, row.group_id))
    return past_slots(session, enrolment_id=row.id), slot_of(row)


def slot_on(session: Session, row: Enrolment | ClassGroup, day: date) -> Slot:
    return lesson_rules.slot_on(day, *history_of(session, row))


def slot_dates(
    session: Session, term: Term, row: Enrolment | ClassGroup, since: date
) -> dict[date, Slot]:
    """The lesson dates in `term` from `since`, each with the weekly time of that date."""
    return lesson_rules.slot_dates(
        max(since, term.starts_on),
        term.ends_on,
        breaks_of(session, term.year_id),
        *history_of(session, row),
    )


def _end(row) -> time:
    # Stored rows passed `place`, so they end before midnight.
    return end_time(row.starts_at, row.minutes) or time.max


def group_shapes(session: Session) -> list[GroupShape]:
    """Each class group's weekly times with the dates each applies on."""
    shapes = []
    for group in session.scalars(select(ClassGroup)):
        term = session.get(Term, group.term_id)
        dates: dict[Slot, set[date]] = defaultdict(set)
        for day, slot in slot_dates(session, term, group, term.starts_on).items():
            dates[slot].add(day)
        for slot, days in dates.items():
            shapes.append(
                GroupShape(
                    group.id,
                    group.course_id,
                    slot.teacher_id,
                    slot.room_id,
                    slot.start,
                    end_time(slot.start, group.minutes) or time.max,
                    frozenset(days),
                )
            )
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
    students: set[uuid.UUID],
    *,
    new_group: GroupShape | None = None,
    new_lesson: bool = False,
    replaces_trials_of: uuid.UUID | None = None,
    ignore_makeup_time: uuid.UUID | None = None,
    ignore_confirmation: uuid.UUID | None = None,
    ignore_lessons: Collection[uuid.UUID] = (),
    ignore_group: uuid.UUID | None = None,
    concerts: bool = False,
) -> list[Booking]:
    """What already takes this teacher, room or one of these students on one of `dates`."""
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

    def touches(model, student_column):
        wanted = [model.teacher_id == teacher_id, model.room_id == room_id]
        if students:
            wanted.append(student_column.in_(students))
        return or_(*wanted)

    # A new lesson row never shares another row's teacher and room, not even its group's.
    def shared(lesson):
        return None if new_lesson else lesson.group_id

    scheduled = (
        Lesson.status == "scheduled",
        Lesson.date.in_(dates),
        Lesson.id.not_in(ignore_lessons),
    )
    for lesson in session.scalars(
        select(Lesson).where(
            *scheduled, or_(Lesson.teacher_id == teacher_id, Lesson.room_id == room_id)
        )
    ):
        add(lesson, lesson.date, group_id=shared(lesson))
    if students:
        for lesson, student in session.execute(
            select(Lesson, LessonStudent.student_id)
            .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
            .where(*scheduled, LessonStudent.student_id.in_(students))
        ).all():
            add(lesson, lesson.date, student, shared(lesson))

    # What became of a class group's regular lesson on a date: (group, date) -> status.
    regular = {
        (group_id, day): status
        for group_id, day, status in session.execute(
            select(Lesson.group_id, Lesson.date, Lesson.status).where(
                Lesson.group_id.is_not(None),
                Lesson.origin == "regular",
                Lesson.date >= week_of(min(dates)),
                Lesson.date < week_of(max(dates)) + timedelta(days=7),
            )
        )
    }
    held_weeks = {(group_id, week_of(day)) for group_id, day in regular}
    groups = group_shapes(session)
    for shape in groups:
        if shape.id == ignore_group:
            continue
        for day in shape.dates & dates:
            if (shape.id, week_of(day)) not in held_weeks:
                found.append(
                    Booking(
                        day,
                        shape.start,
                        shape.end,
                        shape.teacher_id,
                        shape.room_id,
                        buildings[shape.room_id],
                        group_id=shape.id,
                    )
                )

    offers = session.execute(
        select(Offer, Application.student_id)
        .join(Application, Application.id == Offer.application_id)
        .where(Offer.status == "open", touches(Offer, Application.student_id))
    ).all()
    for offer, student in offers:
        term = session.get(Term, offer.term_id)
        for day in set(weekly_dates(session, term, offer.weekday, offer.start_date)) & dates:
            if regular.get((offer.group_id, day)) != "cancelled":
                add(offer, day, student, offer.group_id)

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
    shapes = groups + ([new_group] if new_group else [])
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

    for offered in session.scalars(
        select(MakeupTime).where(
            MakeupTime.status == "open",
            MakeupTime.date.in_(dates),
            or_(MakeupTime.teacher_id == teacher_id, MakeupTime.room_id == room_id),
        )
    ):
        if offered.id != ignore_makeup_time:
            add(offered, offered.date)

    if concerts:
        found += [
            booking
            for booking in concert_bookings(session, dates)
            if booking.room_id == room_id
            or booking.teacher_id == teacher_id
            or booking.student_id in students
        ]

    pending = session.execute(
        select(Confirmation, Enrolment)
        .join(Enrolment, Enrolment.id == Confirmation.enrolment_id)
        .join(ReenrolmentRound, ReenrolmentRound.term_id == Confirmation.term_id)
        .where(Confirmation.status == "pending", ReenrolmentRound.deadline >= clock.today())
    ).all()
    for confirmation, held in pending:
        if confirmation.id == ignore_confirmation:
            continue
        own = held.student_id in students
        if confirmation.group_id is not None:
            # A group's place is at the time of its group of the next term.
            if own:
                found += [
                    Booking(
                        day,
                        shape.start,
                        shape.end,
                        None,
                        None,
                        buildings[shape.room_id],
                        held.student_id,
                        shape.id,
                    )
                    for shape in groups
                    if shape.id == confirmation.group_id
                    for day in shape.dates & dates
                ]
            continue
        # A group's teacher and room are held by its slot of the next term.
        individual = held.group_id is None
        if not own and not (
            individual and (held.teacher_id == teacher_id or held.room_id == room_id)
        ):
            continue
        term = session.get(Term, confirmation.term_id)
        for day in set(weekly_dates(session, term, held.weekday, term.starts_on)) & dates:
            found.append(
                Booking(
                    day,
                    held.starts_at,
                    _end(held),
                    held.teacher_id if individual else None,
                    held.room_id if individual else None,
                    buildings[held.room_id],
                    held.student_id,
                    confirmation.group_id,
                )
            )
    return found


def concert_bookings(
    session: Session, dates: Collection[date], ignore: uuid.UUID | None = None
) -> list[Booking]:
    """What planned concerts take on `dates`: the hall, and each teacher and performer of
    the program. `ignore` is a concert being edited."""
    found = []
    rows = session.execute(
        select(Concert, Room.building_id)
        .join(Room, Room.id == Concert.room_id)
        .where(Concert.status == "planned", Concert.date.in_(dates))
    ).all()
    for concert, building in rows:
        if concert.id == ignore:
            continue
        items = session.execute(
            select(ConcertItem.teacher_id, ConcertItem.student_id).where(
                ConcertItem.concert_id == concert.id
            )
        ).all()
        found += [
            Booking(concert.date, concert.starts_at, _end(concert), teacher, concert.room_id,
                    building)
            for teacher in [None, *{teacher for teacher, _ in items}]
        ]
        found += [
            Booking(concert.date, concert.starts_at, _end(concert), None, None, building, student)
            for student in {student for _, student in items}
        ]
    return found


def _wanted(
    day: date,
    start: time,
    end: time,
    teacher_id: uuid.UUID,
    room: Room,
    students: Collection[uuid.UUID],
    group_id: uuid.UUID | None,
) -> list[Booking]:
    return [
        Booking(day, start, end, teacher_id, room.id, room.building_id, student, group_id)
        for student in (students or [None])
    ]


def clashing_dates(
    session: Session,
    *,
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
    start: time,
    minutes: int,
    dates: Sequence[date],
    student_ids: Collection[uuid.UUID] = (),
    group_id: uuid.UUID | None = None,
    new_lesson: bool = True,
    concerts: bool = False,
) -> dict[date, str]:
    """The dates on which a time already held would clash, each with the code.

    Availability, hours and equipment are not checked again. `new_lesson` is False only
    when students join a lesson that exists.
    """
    lock(session)
    if not dates:
        return {}
    room = session.get(Room, room_id)
    end = end_time(start, minutes) or time.max
    existing = _bookings(
        session,
        set(dates),
        teacher_id,
        room_id,
        set(student_ids),
        new_lesson=new_lesson,
        concerts=concerts,
    )
    problems = {}
    for day in dates:
        wanted = _wanted(day, start, end, teacher_id, room, student_ids, group_id)
        if problem := first_clash(wanted, existing):
            problems[day] = problem
    return problems


def place(
    session: Session,
    needs: Needs | None,
    *,
    teacher_id: uuid.UUID,
    room_id: uuid.UUID,
    start: time,
    minutes: int,
    dates: Sequence[date],
    course_id: uuid.UUID | None = None,
    student_ids: Collection[uuid.UUID] = (),
    group_id: uuid.UUID | None = None,
    new_group: bool = False,
    new_lesson: bool = False,
    trial: bool = False,
    replaces_trials_of: uuid.UUID | None = None,
    ignore_makeup_time: uuid.UUID | None = None,
    ignore_confirmation: uuid.UUID | None = None,
    ignore_lessons: Collection[uuid.UUID] = (),
    ignore_group: uuid.UUID | None = None,
    concerts: bool | None = None,
) -> tuple[Teacher, Room]:
    """Check that teacher, room and students can be taken on `dates`, else raise `ApiError`.

    The caller then writes the row in the same transaction. `dates` share one weekday.
    `group_id` is the class group being joined, or with `new_group` the one being made;
    a `trial` finds the group it joins by itself. `new_lesson` is a lesson row of its own,
    which may not share another's time. The `ignore_` ids are holds this one replaces
    (`ignore_group`: that group's weekly slot). Concerts are asked about for one-off things
    unless `concerts` says otherwise.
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
        group_id = joined_group(
            group_shapes(session), course_id, dates[0], start, end, teacher.id, room.id
        )
    # Nobody attends a cancelled lesson: joining a group does not ask for its time then.
    cancelled = set()
    if group_id is not None and not (new_group or new_lesson or trial):
        cancelled = set(
            session.scalars(
                select(Lesson.date).where(
                    Lesson.group_id == group_id,
                    Lesson.origin == "regular",
                    Lesson.status == "cancelled",
                )
            )
        )
    wanted = [
        booking
        for day in dates
        if day not in cancelled
        for booking in _wanted(day, start, end, teacher.id, room, student_ids, group_id)
    ]
    existing = _bookings(
        session,
        set(dates),
        teacher.id,
        room.id,
        set(student_ids),
        new_group=shape,
        new_lesson=new_lesson,
        replaces_trials_of=replaces_trials_of,
        ignore_makeup_time=ignore_makeup_time,
        ignore_confirmation=ignore_confirmation,
        ignore_lessons=ignore_lessons,
        ignore_group=ignore_group,
        concerts=(trial or new_lesson) if concerts is None else concerts,
    )
    if problem := first_clash(wanted, existing):
        raise ApiError(409, problem, "Already taken at this time")
    return teacher, room
