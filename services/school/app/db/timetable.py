"""Every change to the timetable goes through here: one lock, check all rules, write (R6)."""

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import concerts
from app.db.models import (
    Availability,
    Building,
    ClosedDay,
    Course,
    Enrolment,
    Group,
    Lesson,
    MakeupOffer,
    OpeningHours,
    Participant,
    Room,
    Student,
    SummerSession,
    Teacher,
    Term,
    shared,
)
from app.domain import timetable as rules
from app.domain.calendar import lesson_dates
from common import clock, events
from common.web import conflict

LOCK = 726_001
# Enrolments in these states hold their time.
HOLDING = ("offered", "active", "awaiting_confirmation")


def lock(session: Session) -> None:
    """Held until the transaction ends, so that check and write happen as one."""
    session.execute(select(func.pg_advisory_xact_lock(LOCK)))


@dataclass(frozen=True)
class Slot:
    """Who, where and what time of day."""

    teacher_id: uuid.UUID
    room_id: uuid.UUID
    start: time


def term_closed_days(session: Session, term: Term) -> set[date]:
    query = select(ClosedDay.day).where(ClosedDay.day.between(term.first_day, term.last_day))
    return set(session.scalars(query))


def weekly_dates(
    session: Session, term: Term, weekday: int, first: date | None = None, last: date | None = None
) -> list[date]:
    return lesson_dates(
        weekday,
        max(first or term.first_day, term.first_day),
        min(last or term.last_day, term.last_day),
        term_closed_days(session, term),
    )


def bookings(
    session: Session, days: Collection[date], ignore: Collection[uuid.UUID] = ()
) -> list[rules.Booking]:
    """The lessons, free make-up times and summer mornings already planned on those days."""
    query = (
        select(Lesson, Room, Teacher.name)
        .join(Room, Room.id == Lesson.room_id)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .where(Lesson.day.in_(days), Lesson.state == "planned", Lesson.id.not_in(ignore))
    )
    found = session.execute(query).all()
    students: dict[uuid.UUID, set[uuid.UUID]] = {}
    ids = [lesson.id for lesson, _, _ in found]
    for lesson_id, student_id in session.execute(
        select(Participant.lesson_id, Participant.student_id).where(
            Participant.lesson_id.in_(ids), Participant.active
        )
    ):
        students.setdefault(lesson_id, set()).add(student_id)
    offers = session.execute(
        select(MakeupOffer, Room, Teacher.name)
        .join(Room, Room.id == MakeupOffer.room_id)
        .join(Teacher, Teacher.id == MakeupOffer.teacher_id)
        .where(
            MakeupOffer.day.in_(days),
            MakeupOffer.state == "free",
            MakeupOffer.id.not_in(ignore),
        )
    ).all()
    mornings = session.execute(
        select(SummerSession, Room, Teacher.name)
        .join(Room, Room.id == SummerSession.room_id)
        .join(Teacher, Teacher.id == SummerSession.teacher_id)
        .where(SummerSession.day.in_(days), SummerSession.id.not_in(ignore))
    ).all()
    occupied: list[Any] = [*found, *offers, *mornings]
    return [
        rules.Booking(
            day=lesson.day,
            start=lesson.start,
            minutes=lesson.minutes,
            teacher=lesson.teacher_id,
            room=lesson.room_id,
            building=room.building_id,
            students=frozenset(students.get(lesson.id, ())),  # none for a free offer
            label=f"{teacher}, {room.name}, {lesson.day:%d.%m.%Y} {lesson.start:%H:%M}",
        )
        for lesson, room, teacher in occupied
    ]


def refuse(violation: rules.Violation | None) -> None:
    if violation:
        details = {"clash": violation.clash} if violation.clash else {}
        raise conflict(violation.rule, **details)


def room_properties(room: Room) -> rules.Room:
    return rules.Room(room.capacity, room.has_piano, room.has_grand, room.is_drum_room)


def check(
    session: Session,
    course: Course | None,
    slot: Slot,
    days: list[date],
    students: Iterable[uuid.UUID] = (),
    size: int = 1,
    ignore: Collection[uuid.UUID] = (),
    minutes: int | None = None,
) -> None:
    """Refuses the lessons of one slot on these days if any FR-018 rule is broken."""
    if not days:
        raise conflict("no_lesson_dates")
    if minutes is None:
        assert course
        minutes = course.minutes
    room = session.get(Room, slot.room_id)
    teacher = session.get(Teacher, slot.teacher_id)
    if room is None or teacher is None:
        raise conflict("unknown_teacher_or_room")
    # A make-up offer has no course yet; the room is checked again when it is booked.
    if course:
        refuse(rules.room_rule(course.instrument, room_properties(room), size))
    for weekday in {d.weekday() for d in days}:
        availability = session.execute(
            select(Availability.starts, Availability.ends).where(
                Availability.teacher_id == teacher.id,
                Availability.building_id == room.building_id,
                Availability.weekday == weekday,
            )
        ).all()
        opening = session.execute(
            select(OpeningHours.opens, OpeningHours.closes).where(
                OpeningHours.building_id == room.building_id, OpeningHours.weekday == weekday
            )
        ).all()
        refuse(
            rules.hours_rule(
                slot.start,
                minutes,
                [(a, b) for a, b in availability],
                [(a, b) for a, b in opening],
            )
        )
    existing = bookings(session, days, ignore)
    # A single date cannot be put into a concert. A weekly time may run over one: that evening
    # is then cancelled by the school (db.concerts.enforce).
    if len(days) == 1:
        existing += concerts.bookings(session, days)
    for day in days:
        new = rules.Booking(
            day=day,
            start=slot.start,
            minutes=minutes,
            teacher=teacher.id,
            room=room.id,
            building=room.building_id,
            students=frozenset(students),
        )
        refuse(rules.clash(new, existing))


def interval(day: date, start: time, minutes: int) -> tuple[datetime, datetime]:
    starts_at = clock.prague_instant(day, start)
    return starts_at, starts_at + timedelta(minutes=minutes)


def new_lesson(
    session: Session,
    *,
    term_id: uuid.UUID,
    course: Course,
    slot: Slot,
    day: date,
    kind: str = "regular",
    enrolment_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    minutes: int | None = None,
) -> Lesson:
    minutes = minutes or course.minutes
    starts_at, ends_at = interval(day, slot.start, minutes)
    lesson = Lesson(
        kind=kind,
        term_id=term_id,
        course_id=course.id,
        teacher_id=slot.teacher_id,
        room_id=slot.room_id,
        day=day,
        start=slot.start,
        minutes=minutes,
        starts_at=starts_at,
        ends_at=ends_at,
        enrolment_id=enrolment_id,
        group_id=group_id,
    )
    session.add(lesson)
    session.flush()
    return lesson


def add_participant(
    session: Session, lesson: Lesson, student_id: uuid.UUID, enrolment_id: uuid.UUID | None
) -> Participant:
    participant = Participant(
        lesson_id=lesson.id,
        student_id=student_id,
        enrolment_id=enrolment_id,
        starts_at=lesson.starts_at,
        ends_at=lesson.ends_at,
    )
    session.add(participant)
    return participant


def publish_enrolment(session: Session, enrolment: Enrolment) -> None:
    """Billing charges from this: `n` lessons in the term, `k` of them from the start date."""
    session.flush()
    term = session.get(Term, enrolment.term_id)
    student = session.get(Student, enrolment.student_id)
    assert term and student
    group = session.get(Group, enrolment.group_id) if enrolment.group_id else None
    weekday = group.weekday if group else enrolment.weekday
    assert weekday is not None
    taken = session.scalar(
        select(Participant.id)
        .where(
            Participant.enrolment_id == enrolment.id,
            Participant.active,
            Participant.starts_at <= clock.now(),
        )
        .limit(1)
    )
    events.publish(
        session,
        shared,
        "enrolment_changed",
        {
            "enrolment_id": enrolment.id,
            "student_id": student.id,
            "family_id": student.family_id,
            "course_id": enrolment.course_id,
            "term_id": term.id,
            "state": enrolment.state,
            "n": len(weekly_dates(session, term, weekday)),
            "k": len(weekly_dates(session, term, weekday, enrolment.starts_on, enrolment.ends_on)),
            "starts_on": enrolment.starts_on,
            "ends_on": enrolment.ends_on,
            "any_lesson_taken": taken is not None,
        },
        object_key=f"enrolment:{enrolment.id}",
    )


def create_group(
    session: Session,
    *,
    course: Course,
    term: Term,
    slot: Slot,
    weekday: int,
    size_limit: int,
    min_age: int,
    max_age: int,
) -> Group:
    lock(session)
    if course.kind != "group":
        raise conflict("not_a_group_course")
    days = weekly_dates(session, term, weekday)
    check(session, course, slot, days, size=size_limit)
    group = Group(
        course_id=course.id,
        term_id=term.id,
        teacher_id=slot.teacher_id,
        room_id=slot.room_id,
        weekday=weekday,
        start=slot.start,
        size_limit=size_limit,
        min_age=min_age,
        max_age=max_age,
    )
    session.add(group)
    session.flush()
    for day in days:
        new_lesson(session, term_id=term.id, course=course, slot=slot, day=day, group_id=group.id)
    concerts.enforce(session)
    return group


def _start_date(term: Term, starts_on: date | None) -> date:
    starts_on = starts_on or term.first_day
    if not term.first_day <= starts_on <= term.last_day:
        raise conflict("outside_term")
    return starts_on


def _not_enrolled_yet(session: Session, student_id: uuid.UUID, **same) -> None:
    query = select(Enrolment.id).where(
        Enrolment.student_id == student_id, Enrolment.state.in_(HOLDING)
    )
    for column, value in same.items():
        query = query.where(getattr(Enrolment, column) == value)
    if session.scalar(query.limit(1)):
        raise conflict("already_enrolled")


def enrol_individual(
    session: Session,
    *,
    student: Student,
    course: Course,
    term: Term,
    slot: Slot,
    weekday: int,
    starts_on: date | None = None,
    state: str = "active",
    previous_id: uuid.UUID | None = None,
) -> Enrolment:
    lock(session)
    if course.kind != "individual":
        raise conflict("not_an_individual_course")
    starts_on = _start_date(term, starts_on)
    days = weekly_dates(session, term, weekday, starts_on)
    _not_enrolled_yet(session, student.id, course_id=course.id, term_id=term.id, weekday=weekday)
    check(session, course, slot, days, students=[student.id])
    enrolment = Enrolment(
        student_id=student.id,
        course_id=course.id,
        term_id=term.id,
        teacher_id=slot.teacher_id,
        room_id=slot.room_id,
        weekday=weekday,
        start=slot.start,
        starts_on=starts_on,
        state=state,
        previous_id=previous_id,
    )
    session.add(enrolment)
    session.flush()
    for day in days:
        lesson = new_lesson(
            session,
            term_id=term.id,
            course=course,
            slot=slot,
            day=day,
            enrolment_id=enrolment.id,
        )
        add_participant(session, lesson, student.id, enrolment.id)
    publish_enrolment(session, enrolment)
    concerts.enforce(session)
    return enrolment


def places_taken(
    session: Session, group_id: uuid.UUID, except_student: uuid.UUID | None = None
) -> int:
    """Members, plus children who still have a trial visit ahead."""
    members = set(
        session.scalars(
            select(Enrolment.student_id).where(
                Enrolment.group_id == group_id, Enrolment.state.in_(HOLDING)
            )
        )
    )
    visitors = set(
        session.scalars(
            select(Participant.student_id)
            .join(Lesson, Lesson.id == Participant.lesson_id)
            .where(
                Lesson.group_id == group_id,
                Participant.enrolment_id.is_(None),
                Participant.active,
                Participant.starts_at > clock.now(),
            )
        )
    )
    return len((members | visitors) - {except_student})


def enrol_group(
    session: Session,
    *,
    student: Student,
    group: Group,
    starts_on: date | None = None,
    state: str = "active",
    previous_id: uuid.UUID | None = None,
) -> Enrolment:
    lock(session)
    term = session.get(Term, group.term_id)
    assert term
    starts_on = _start_date(term, starts_on)
    _not_enrolled_yet(session, student.id, group_id=group.id)
    refuse(
        rules.group_rule(
            places_taken(session, group.id, except_student=student.id),
            group.size_limit,
            student.birth_date,
            group.min_age,
            group.max_age,
            term.first_day,
        )
    )
    lessons = list(
        session.scalars(
            select(Lesson).where(
                Lesson.group_id == group.id, Lesson.state == "planned", Lesson.day >= starts_on
            )
        )
    )
    if not lessons:
        raise conflict("no_lesson_dates")
    own = bookings(session, [x.day for x in lessons], ignore=[x.id for x in lessons])
    for lesson in lessons:
        room = session.get(Room, lesson.room_id)
        assert room
        new = rules.Booking(
            day=lesson.day,
            start=lesson.start,
            minutes=lesson.minutes,
            teacher=None,
            room=None,
            building=room.building_id,
            students=frozenset([student.id]),
        )
        refuse(rules.clash(new, own))
    enrolment = Enrolment(
        student_id=student.id,
        course_id=group.course_id,
        term_id=term.id,
        group_id=group.id,
        starts_on=starts_on,
        state=state,
        previous_id=previous_id,
    )
    session.add(enrolment)
    session.flush()
    for lesson in lessons:
        add_participant(session, lesson, student.id, enrolment.id)
    publish_enrolment(session, enrolment)
    return enrolment


def _week(day: date) -> tuple[int, int]:
    year, week, _ = day.isocalendar()
    return year, week


def _replace_future(
    session: Session,
    where,
    course: Course,
    term: Term,
    slot: Slot,
    weekday: int,
    first: date,
    students: list[uuid.UUID],
    size: int,
) -> tuple[list[date], list[Lesson]]:
    """Checks the new time for the future weeks, then removes the lessons it replaces."""
    now = clock.now()
    future = list(session.scalars(select(Lesson).where(where, Lesson.starts_at > now)))
    replaced = [x for x in future if x.state == "planned"]
    # A week already cancelled or moved stays as it is.
    kept_weeks = {_week(x.day) for x in future if x.state != "planned"}
    days = [
        d
        for d in weekly_dates(session, term, weekday, max(first, clock.today()))
        if interval(d, slot.start, course.minutes)[0] > now and _week(d) not in kept_weeks
    ]
    check(
        session,
        course,
        slot,
        days,
        students=students,
        size=size,
        ignore=[x.id for x in replaced],
    )
    return days, replaced


def _remove(session: Session, lessons: list[Lesson]) -> None:
    ids = [x.id for x in lessons]
    session.execute(delete(Participant).where(Participant.lesson_id.in_(ids)))
    session.execute(delete(Lesson).where(Lesson.id.in_(ids)))


def change_enrolment(session: Session, enrolment: Enrolment, slot: Slot, weekday: int) -> None:
    """A new time, teacher or room for the future lessons only."""
    lock(session)
    term = session.get(Term, enrolment.term_id)
    course = session.get(Course, enrolment.course_id)
    assert term and course
    if enrolment.group_id or enrolment.state not in HOLDING:
        raise conflict("cannot_change")
    days, replaced = _replace_future(
        session,
        Lesson.enrolment_id == enrolment.id,
        course,
        term,
        slot,
        weekday,
        enrolment.starts_on,
        [enrolment.student_id],
        1,
    )
    _remove(session, replaced)
    enrolment.teacher_id, enrolment.room_id = slot.teacher_id, slot.room_id
    enrolment.weekday, enrolment.start = weekday, slot.start
    for day in days:
        lesson = new_lesson(
            session,
            term_id=term.id,
            course=course,
            slot=slot,
            day=day,
            enrolment_id=enrolment.id,
        )
        add_participant(session, lesson, enrolment.student_id, enrolment.id)
    publish_enrolment(session, enrolment)
    concerts.enforce(session)


def change_group(session: Session, group: Group, slot: Slot, weekday: int, size_limit: int) -> None:
    lock(session)
    term = session.get(Term, group.term_id)
    course = session.get(Course, group.course_id)
    assert term and course
    members = list(
        session.scalars(
            select(Enrolment).where(Enrolment.group_id == group.id, Enrolment.state.in_(HOLDING))
        )
    )
    if len(members) > size_limit:
        raise conflict("group_full")
    days, replaced = _replace_future(
        session,
        Lesson.group_id == group.id,
        course,
        term,
        slot,
        weekday,
        term.first_day,
        [m.student_id for m in members],
        size_limit,
    )
    _remove(session, replaced)
    group.teacher_id, group.room_id = slot.teacher_id, slot.room_id
    group.weekday, group.start, group.size_limit = weekday, slot.start, size_limit
    for day in days:
        lesson = new_lesson(
            session, term_id=term.id, course=course, slot=slot, day=day, group_id=group.id
        )
        for member in members:
            if day >= member.starts_on:
                add_participant(session, lesson, member.student_id, member.id)
    for member in members:
        publish_enrolment(session, member)
    concerts.enforce(session)


def building_of(session: Session, room_id: uuid.UUID) -> Building:
    room = session.get(Room, room_id)
    assert room
    building = session.get(Building, room.building_id)
    assert building
    return building


def release(session: Session, enrolment: Enrolment, state: str) -> None:
    """Gives up an enrolment that never started: its lessons go and its time is free."""
    lock(session)
    own = list(session.scalars(select(Lesson).where(Lesson.enrolment_id == enrolment.id)))
    session.execute(delete(Participant).where(Participant.enrolment_id == enrolment.id))
    _remove(session, own)
    enrolment.state = state
    publish_enrolment(session, enrolment)


def start_from(session: Session, enrolment: Enrolment, day: date) -> None:
    """Moves the start later; the lessons before it are dropped."""
    lock(session)
    now = clock.now()
    early = session.execute(
        select(Participant.id, Participant.lesson_id).where(
            Participant.enrolment_id == enrolment.id, Participant.starts_at <= now
        )
    ).all()
    if not early:
        return
    session.execute(delete(Participant).where(Participant.id.in_([x.id for x in early])))
    if not enrolment.group_id:
        _remove(
            session,
            list(
                session.scalars(select(Lesson).where(Lesson.id.in_([x.lesson_id for x in early])))
            ),
        )
    enrolment.starts_on = max(enrolment.starts_on, day)
