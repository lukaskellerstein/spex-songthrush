"""Weekly times, the rules for them, and the single lessons that follow.

Every check works on dated lessons, so weekly times and one-off lessons (trial, make-up,
moved, concert) are held to the same rules.
"""

from collections.abc import Callable, Iterable
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common import clock
from common.events import publish
from common.web import fail, found
from school.models import (
    Availability,
    Closure,
    Course,
    Lesson,
    LessonStudent,
    OpeningHours,
    Place,
    Room,
    Slot,
    Student,
    Teacher,
    TeacherCourse,
    Term,
)

TRAVEL_MINUTES = 30
# Later specs add other things that book a teacher or a room (concerts).
Booking = Callable[[Session, date, int, int, str, str], None]
EXTRA_BOOKINGS: list[Booking] = []


def term_dates(session: Session, term: Term, weekday: int, since: date | None = None) -> list[date]:
    """The days of a weekly time in a term, without holidays and breaks."""
    closures = session.scalars(select(Closure).where(Closure.year_id == term.year_id)).all()
    day = max(term.start, since or term.start)
    day += timedelta(days=(weekday - day.weekday()) % 7)
    days = []
    while day <= term.end:
        if not any(c.start <= day <= c.end for c in closures):
            days.append(day)
        day += timedelta(days=7)
    return days


def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def check_room(session: Session, course: Course, teacher_id: str, room: Room) -> None:
    if course.instrument == "drums" and not room.is_drum:
        raise fail("needs_drum_room")
    if course.instrument == "piano" and not room.has_piano:
        raise fail("needs_piano")
    teaches = session.scalar(
        select(TeacherCourse).where(
            TeacherCourse.teacher_id == teacher_id,
            TeacherCourse.course_id == course.id,
            TeacherCourse.building_id == room.building_id,
        )
    )
    teacher = found(session, Teacher, teacher_id)
    if teaches is None or not teacher.active:
        raise fail("teacher_does_not_teach")


def check_hours(
    session: Session,
    teacher_id: str,
    room: Room,
    weekday: int,
    start: int,
    minutes: int,
    teacher_hours: bool = True,
) -> None:
    end = start + minutes
    opening = session.scalars(
        select(OpeningHours).where(
            OpeningHours.building_id == room.building_id, OpeningHours.weekday == weekday
        )
    )
    if not any(o.start <= start and end <= o.end for o in opening):
        raise fail("outside_opening_hours")
    if not teacher_hours:
        return
    available = session.scalars(
        select(Availability).where(
            Availability.teacher_id == teacher_id,
            Availability.building_id == room.building_id,
            Availability.weekday == weekday,
        )
    )
    if not any(a.start <= start and end <= a.end for a in available):
        raise fail("outside_teacher_hours")


# Rooms kept for something that is not a lesson. Every booking asks, weekly ones too.
HELD_ROOMS: list[Callable[[Session, date, int, int, str], None]] = []


def check_clashes(
    session: Session,
    dates: Iterable[date],
    start: int,
    minutes: int,
    teacher_id: str | None,
    room_id: str | None,
    student_ids: Iterable[str] = (),
    ignore: Iterable[str] = (),
    one_off: bool = True,
) -> None:
    """Nobody and nothing is in two places at once; a teacher needs time to travel."""
    dates = list(dates)
    end = start + minutes
    ignore = set(ignore)
    students = set(student_ids)
    building = found(session, Room, room_id).building_id if room_id else None
    others = session.execute(
        select(Lesson, Room.building_id)
        .join(Room, Room.id == Lesson.room_id)
        .where(Lesson.date.in_(dates), Lesson.status == "planned")
    ).all()
    for other, other_building in others:
        if other.id in ignore:
            continue
        overlap = start < other.start + other.minutes and other.start < end
        if teacher_id and other.teacher_id == teacher_id:
            if overlap:
                raise fail("teacher_busy")
            gap = max(other.start - end, start - (other.start + other.minutes))
            if building and other_building != building and gap < TRAVEL_MINUTES:
                raise fail("travel_time")
        if not overlap:
            continue
        if room_id and other.room_id == room_id:
            raise fail("room_busy")
        if students and session.scalar(
            select(LessonStudent.id).where(
                LessonStudent.lesson_id == other.id, LessonStudent.student_id.in_(students)
            )
        ):
            raise fail("student_busy")
    if room_id:
        for held in HELD_ROOMS:
            for day in dates:
                held(session, day, start, end, room_id)
    # A weekly time is not refused for one concert evening: that lesson gives way (018).
    if one_off and teacher_id and room_id:
        for booking in EXTRA_BOOKINGS:
            for day in dates:
                booking(session, day, start, end, teacher_id, room_id)


def places_on(session: Session, slot_id: str) -> list[Place]:
    query = select(Place).where(Place.slot_id == slot_id, Place.status != "ended")
    return list(session.scalars(query))


def slot_lessons(session: Session, slot_id: str) -> list[Lesson]:
    query = select(Lesson).where(Lesson.slot_id == slot_id, Lesson.kind == "regular")
    return list(session.scalars(query.order_by(Lesson.date)))


def new_slot(
    session: Session,
    term: Term,
    course: Course,
    teacher_id: str,
    room_id: str,
    weekday: int,
    start: int,
    minutes: int | None,
    first_date: date,
    student_ids: Iterable[str] = (),
) -> Slot:
    """Check a weekly time against every rule, then make it with its lessons."""
    room = found(session, Room, room_id)
    minutes = course.minutes if course.kind == "group" else minutes
    if course.kind == "individual" and minutes not in (30, 45, 60):
        raise fail("unknown_length")
    assert minutes is not None
    check_room(session, course, teacher_id, room)
    check_hours(session, teacher_id, room, weekday, start, minutes)
    days = term_dates(session, term, weekday, first_date)
    if not days:
        raise fail("no_lessons_left")
    check_clashes(
        session, days, start, minutes, teacher_id, room_id, student_ids, one_off=False
    )
    slot = Slot(
        term_id=term.id,
        course_id=course.id,
        teacher_id=teacher_id,
        room_id=room_id,
        weekday=weekday,
        start=start,
        minutes=minutes,
        first_date=max(first_date, term.start),
    )
    session.add(slot)
    session.flush()
    for day in days:
        session.add(lesson_for(slot, day))
    session.flush()
    return slot


def lesson_for(slot: Slot, day: date) -> Lesson:
    return Lesson(
        slot_id=slot.id,
        term_id=slot.term_id,
        course_id=slot.course_id,
        teacher_id=slot.teacher_id,
        room_id=slot.room_id,
        date=day,
        start=slot.start,
        minutes=slot.minutes,
    )


def moved_lessons(session: Session, originals: list[Lesson]) -> list[Lesson]:
    """The lessons that stand in for these, however often they were moved."""
    result: list[Lesson] = []
    ids = [x.id for x in originals]
    while ids:
        moved = session.scalars(select(Lesson).where(Lesson.moved_from_id.in_(ids))).all()
        result += moved
        ids = [x.id for x in moved]
    return result


def join_slot(
    session: Session, slot: Slot, student_id: str, start_date: date, status: str = "active"
) -> Place:
    """Put a student on a weekly time, from a date."""
    course = found(session, Course, slot.course_id)
    room = found(session, Room, slot.room_id)
    student = found(session, Student, student_id)
    term = found(session, Term, slot.term_id)
    start_date = max(start_date, slot.first_date)
    if start_date > term.end:
        raise fail("no_lessons_left")
    taken = places_on(session, slot.id)
    if any(p.student_id == student_id for p in taken):
        raise fail("already_placed")
    if course.kind == "individual":
        if taken:
            raise fail("group_full")
    else:
        if len(taken) >= course.size_limit:  # type: ignore[operator]
            raise fail("group_full")
        if len(taken) >= room.capacity:
            raise fail("room_too_small")
        age = age_on(student.birth_date, start_date)
        if not course.min_age <= age <= course.max_age:  # type: ignore[operator]
            raise fail("age_out_of_range")
    lessons = [x for x in slot_lessons(session, slot.id) if x.date >= start_date]
    # A moved lesson belongs to whoever pays for the day it was moved from.
    lessons += moved_lessons(session, lessons)
    for lesson in lessons:
        if lesson.status == "planned":
            check_clashes(
                session, [lesson.date], lesson.start, lesson.minutes, None, None,
                [student_id], ignore=[lesson.id],
            )
    place = Place(slot_id=slot.id, student_id=student_id, start_date=start_date, status=status)
    session.add(place)
    session.flush()
    for lesson in lessons:
        session.add(LessonStudent(lesson_id=lesson.id, student_id=student_id, place_id=place.id))
    session.flush()
    if status == "active":
        announce_place(session, place)
    return place


def announce_place(session: Session, place: Place) -> None:
    """What billing needs to price a place."""
    session.flush()
    slot = found(session, Slot, place.slot_id)
    term = found(session, Term, slot.term_id)
    course = found(session, Course, slot.course_id)
    student = found(session, Student, place.student_id)
    every = term_dates(session, term, slot.weekday)
    paid = [
        d for d in every
        if d >= place.start_date and (place.end_date is None or d < place.end_date)
    ]
    publish(
        session,
        "place.saved",
        {
            "id": place.id,
            "student_id": student.id,
            "student_name": f"{student.first_name} {student.last_name}",
            "family_id": student.family_id,
            "term_id": term.id,
            "year_id": term.year_id,
            "course_id": course.id,
            "course_cs": course.name_cs,
            "course_en": course.name_en,
            "price_group": course.price_group,
            "minutes": slot.minutes,
            "total_lessons": len(every),
            "lessons": len(paid),
            "start_date": str(place.start_date),
            "end_date": str(place.end_date) if place.end_date else None,
            "status": place.status,
        },
    )


def drop_if_empty(session: Session, slot: Slot, since: date) -> None:
    """An individual time without a student frees the teacher and the room."""
    course = found(session, Course, slot.course_id)
    if course.kind == "group" or places_on(session, slot.id):
        return
    for lesson in slot_lessons(session, slot.id):
        if lesson.date >= since and not marked(session, lesson.id):
            remove_lesson(session, lesson)


def marked(session: Session, lesson_id: str) -> bool:
    query = select(LessonStudent.id).where(
        LessonStudent.lesson_id == lesson_id, LessonStudent.mark.is_not(None)
    )
    return session.scalars(query).first() is not None


def remove_lesson(session: Session, lesson: Lesson) -> None:
    session.execute(delete(LessonStudent).where(LessonStudent.lesson_id == lesson.id))
    session.delete(lesson)
    session.flush()


def remove_from_lessons(session: Session, place: Place, since: date) -> None:
    rows = session.execute(
        select(LessonStudent)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .where(LessonStudent.place_id == place.id, Lesson.date >= since,
               LessonStudent.mark.is_(None))
    ).scalars()
    for entry in rows.all():
        session.delete(entry)
    session.flush()


def end_place(session: Session, place: Place, end_date: date) -> None:
    """The student has no lessons from end_date on."""
    slot = found(session, Slot, place.slot_id)
    place.end_date, place.status = end_date, "ended"
    remove_from_lessons(session, place, end_date)
    drop_if_empty(session, slot, end_date)
    announce_place(session, place)


def release_held(session: Session, place: Place) -> None:
    """A reservation that came to nothing leaves no trace."""
    slot = found(session, Slot, place.slot_id)
    remove_from_lessons(session, place, date.min)
    session.delete(place)
    session.flush()
    drop_if_empty(session, slot, date.min)


def activate(session: Session, place: Place) -> None:
    place.status = "active"
    announce_place(session, place)


def calendar_changed(session: Session, year_id: str) -> None:
    """After a holiday or break is added or removed: fix the lessons still to come."""
    today = clock.today()
    for term in session.scalars(select(Term).where(Term.year_id == year_id)).all():
        for slot in session.scalars(select(Slot).where(Slot.term_id == term.id)).all():
            places = places_on(session, slot.id)
            course = found(session, Course, slot.course_id)
            if course.kind == "individual" and not places:
                continue
            wanted = set(term_dates(session, term, slot.weekday, slot.first_date))
            have = slot_lessons(session, slot.id)
            for lesson in have:
                if (lesson.date >= today and lesson.date not in wanted
                        and lesson.status == "planned" and not marked(session, lesson.id)):
                    remove_lesson(session, lesson)
            for day in sorted(wanted - {x.date for x in have}):
                if day < today:
                    continue
                lesson = lesson_for(slot, day)
                session.add(lesson)
                session.flush()
                for place in places:
                    if place.start_date <= day:
                        session.add(LessonStudent(
                            lesson_id=lesson.id, student_id=place.student_id, place_id=place.id))
            for place in places:
                if place.status == "active":
                    announce_place(session, place)
