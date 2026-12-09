"""Where and when lessons may be, and the lessons that follow from the weekly times."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock, db as database
from st_common.errors import AppError, not_found

from . import publish
from .calendar import SUMMER_DAYS, SUMMER_END, SUMMER_START, lesson_dates, summer_dates
from .conflicts import Busy, first_clash
from .models import (Attendance, Availability, ClosedMonth, Concert, Continuation, Enrolment, FreeTime,
                     GroupCourse, Lesson, Offer, Room, Slot, SummerCourse, Teacher, Term)


def lock(db: Session) -> None:
    """Two people must not take the same place at the same moment."""
    database.lock(db, 1)


def get(db: Session, model, id: str):
    item = db.get(model, id) if id else None
    if item is None:
        raise not_found(model.__name__.lower())
    return item


def ensure_open(db: Session, day: date) -> None:
    month = day.strftime("%Y-%m")
    if db.get(ClosedMonth, month):
        raise AppError("month_closed", month=month)


def check_room(room: Room, instrument: str | None, course: GroupCourse | None) -> None:
    if instrument == "drums" and not room.drum_room:
        raise AppError("needs_drum_room")
    if instrument == "piano" and not room.has_piano:
        raise AppError("needs_piano")
    if course and room.capacity < course.capacity:
        raise AppError("room_too_small", capacity=room.capacity, needed=course.capacity)


def check_opening_hours(room: Room, weekday: int, start: int, duration: int) -> None:
    hours = room.building.hours.get(str(weekday))
    if not hours or start < hours[0] or start + duration > hours[1]:
        raise AppError("building_closed", building=room.building.name)


def check_teaches(teacher: Teacher, instrument: str | None, course: GroupCourse | None) -> None:
    what = course.kind if course else instrument
    if not teacher.active:
        raise AppError("teacher_inactive")
    if what not in teacher.teaches:
        raise AppError("teacher_does_not_teach", what=what)


def check_availability(db: Session, teacher: Teacher, room: Room, weekday: int, start: int, duration: int) -> None:
    """The office puts lessons only into the hours the teacher gave for that building."""
    rows = db.scalars(select(Availability).where(
        Availability.teacher_id == teacher.id, Availability.building_id == room.building_id,
        Availability.weekday == weekday).order_by(Availability.start_min))
    covered = start
    for row in rows:
        if row.start_min <= covered:
            covered = max(covered, row.end_min)
    if covered < start + duration:
        raise AppError("teacher_not_available")


def _busy(day, start, duration, teacher_id, room, children, source) -> Busy:
    return Busy(day, start, start + duration, teacher_id, room.id if room else None,
                room.building_id if room else None, frozenset(children), source)


def concert_busy(concert: Concert) -> list[Busy]:
    end = concert.start_min + concert.duration
    building = concert.room.building_id
    performers = frozenset(i.child_id for i in concert.items)
    source = ("concert", concert.id)
    hall = Busy(concert.date, concert.start_min, end, None, concert.room_id, building, performers, source)
    teachers = [Busy(concert.date, concert.start_min, end, t, None, building, frozenset(), source)
                for t in sorted({i.teacher_id for i in concert.items})]
    return [hall, *teachers]


def summer_busy(course: SummerCourse) -> list[Busy]:
    return [Busy(day, SUMMER_START, SUMMER_END, None, course.room_id, course.room.building_id, frozenset(),
                 ("summer", course.id)) for day in summer_dates(course.start_date)]


def busy(db: Session, dates: set[date], ignore: set[tuple] = frozenset(), concerts: bool = True) -> list[Busy]:
    """Everything that already takes a teacher, a room or a student on these dates.

    Includes what is only reserved: places offered to applicants and places kept for
    current students until they confirm.
    """
    db.flush()
    result: list[Busy] = []
    if not dates:
        return result
    for item in db.scalars(select(Lesson).where(Lesson.date.in_(dates), Lesson.cancelled_by.is_(None))):
        source = ("lesson", item.id)
        if source in ignore or ("slot", item.slot_id) in ignore:
            continue
        result.append(_busy(item.date, item.start_min, item.duration, item.teacher_id, item.room,
                            [a.child_id for a in item.attendances], source))
    first, last = min(dates), max(dates)
    for offer in db.scalars(select(Offer).join(Term, Offer.term_id == Term.id).where(
            Offer.status == "pending", Term.start_date <= last, Term.end_date >= first)):
        if ("offer", offer.id) in ignore:
            continue
        for day in dates:
            if day.weekday() != offer.weekday or not offer.start_date <= day <= offer.term.end_date:
                continue
            child = [offer.application.child_id]
            if offer.slot_id:  # the group's lessons already take the room; only the student is new
                result.append(_busy(day, offer.start_min, offer.duration, None, None, child, ("offer", offer.id)))
            else:
                result.append(_busy(day, offer.start_min, offer.duration, offer.teacher_id, offer.room,
                                    child, ("offer", offer.id)))
    for cont in db.scalars(select(Continuation).join(Term, Continuation.term_id == Term.id).where(
            Continuation.status == "pending", Term.start_date <= last, Term.end_date >= first)):
        slot = cont.enrolment.slot
        if cont.slot_id or ("continuation", cont.id) in ignore:
            continue
        for day in dates:
            if day.weekday() == slot.weekday and cont.term.start_date <= day <= cont.term.end_date:
                result.append(_busy(day, slot.start_min, slot.duration, slot.teacher_id, slot.room,
                                    [cont.enrolment.child_id], ("continuation", cont.id)))
    for free in db.scalars(select(FreeTime).where(FreeTime.date.in_(dates), FreeTime.lesson_id.is_(None))):
        if ("free", free.id) not in ignore:
            result.append(_busy(free.date, free.start_min, free.duration, free.teacher_id, free.room, [],
                                ("free", free.id)))
    for course in db.scalars(select(SummerCourse).where(
            SummerCourse.cancelled.is_(False), SummerCourse.start_date <= last,
            SummerCourse.start_date >= first - timedelta(days=SUMMER_DAYS - 1))):
        result.extend(b for b in summer_busy(course) if b.date in dates)
    if concerts:
        for concert in db.scalars(select(Concert).where(Concert.date.in_(dates), Concert.booked)):
            if ("concert", concert.id) not in ignore:
                result.extend(concert_busy(concert))
    return result


def ensure_free(db: Session, candidates: list[Busy], ignore: set[tuple] = frozenset(),
                concerts: bool = True) -> None:
    found = first_clash(candidates, busy(db, {c.date for c in candidates}, ignore, concerts))
    if found:
        reason, candidate, _ = found
        raise AppError(reason, date=candidate.date.isoformat())


def check_weekly(db: Session, term: Term, teacher: Teacher, room: Room, weekday: int, start: int,
                 duration: int, instrument: str | None, course: GroupCourse | None, children: list[str],
                 first: date, ignore: set[tuple] = frozenset(), availability: bool = True) -> None:
    """May this weekly time be used from `first` to the end of the term?"""
    check_teaches(teacher, instrument, course)
    check_room(room, instrument, course)
    check_opening_hours(room, weekday, start, duration)
    if availability:
        check_availability(db, teacher, room, weekday, start, duration)
    dates = lesson_dates(weekday, max(first, term.start_date), term.end_date,
                         publish.breaks_of(db, term.school_year))
    if not dates:
        raise AppError("no_lessons_left")
    # A concert does not block a weekly time: only that one lesson is cancelled.
    ensure_free(db, [_busy(d, start, duration, teacher.id, room, children, ("new", "")) for d in dates],
                ignore, concerts=False)


def covers(e: Enrolment, day: date) -> bool:
    return e.start_date <= day and (e.end_date is None or day <= e.end_date)


def generate(db: Session, slot: Slot, first: date | None = None) -> None:
    """Make the lessons of a weekly time that do not exist yet."""
    db.flush()
    term = slot.term
    last = min(slot.end_date or term.end_date, term.end_date)
    start = max(first or slot.start_date, slot.start_date, term.start_date)
    existing = set(db.scalars(select(Lesson.date).where(Lesson.slot_id == slot.id, Lesson.kind == "regular")))
    enrolments = db.scalars(select(Enrolment).where(Enrolment.slot_id == slot.id)).all()
    for day in lesson_dates(slot.weekday, start, last, publish.breaks_of(db, term.school_year)):
        if day in existing or db.get(ClosedMonth, day.strftime("%Y-%m")):
            continue
        item = Lesson(
            term_id=term.id, slot_id=slot.id, date=day, start_min=slot.start_min, duration=slot.duration,
            teacher_id=slot.teacher_id, room_id=slot.room_id, kind="regular", instrument=slot.instrument,
            group_course_id=slot.group_course_id, teacher=slot.teacher, room=slot.room,
            group_course=slot.group_course,
            attendances=[Attendance(child_id=e.child_id, enrolment_id=e.id, child=e.child)
                         for e in enrolments if covers(e, day)],
        )
        mine = _busy(day, slot.start_min, slot.duration, slot.teacher_id, slot.room,
                     [a.child_id for a in item.attendances], ("new", ""))
        for concert in db.scalars(select(Concert).where(Concert.date == day, Concert.booked)):
            if first_clash([mine], concert_busy(concert)):
                item.cancelled_by, item.cancel_reason = "school", concert.title
        db.add(item)
        publish.lesson(db, item)


def remove_lessons(db: Session, lessons: list[Lesson]) -> None:
    """Take lessons out of the timetable. Marked lessons and their make-ups stay."""
    for item in lessons:
        referenced = db.scalar(select(Lesson.id).where(Lesson.original_lesson_id == item.id).limit(1))
        if item.marked_at or referenced or db.get(ClosedMonth, item.date.strftime("%Y-%m")):
            continue
        publish.lesson(db, item, deleted=True)
        db.delete(item)
    db.flush()


def slot_lessons(db: Session, slot_id: str, first: date) -> list[Lesson]:
    return list(db.scalars(select(Lesson).where(
        Lesson.slot_id == slot_id, Lesson.kind == "regular", Lesson.date >= first)))


def apply_breaks(db: Session, school_year: str) -> None:
    """After the office changes the breaks: drop lessons in breaks and fill the days freed again."""
    breaks = publish.breaks_of(db, school_year)
    today = clock.today()
    for slot in db.scalars(select(Slot).join(Term, Slot.term_id == Term.id).where(
            Term.school_year == school_year, Term.end_date >= today)):
        term = slot.term
        wanted = set(lesson_dates(slot.weekday, term.start_date, term.end_date, breaks))
        remove_lessons(db, [x for x in slot_lessons(db, slot.id, today) if x.date not in wanted])
        generate(db, slot, today)
        for e in db.scalars(select(Enrolment).where(Enrolment.slot_id == slot.id)):
            publish.enrolment(db, e)
