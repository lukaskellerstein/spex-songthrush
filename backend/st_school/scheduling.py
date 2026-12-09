"""Where and when a lesson may be: rooms, opening hours, teachers' hours, clashes."""
from datetime import date, time, timedelta

from sqlalchemy import or_, select, text

from st_common.errors import ApiError, not_found

from .models import (Availability, Concert, Course, Lesson, OpeningHours, Participant, ProgramItem, Room, SummerCourse, Teacher)

TRAVEL_MINUTES = 30


def lock(s) -> None:
    """One timetable change at a time, so two bookings cannot take the same place."""
    s.execute(text("SELECT pg_advisory_xact_lock(1)"))


def minutes(t: time) -> int:
    return t.hour * 60 + t.minute


def overlaps(a_start: time, a_dur: int, b_start: time, b_dur: int) -> bool:
    return minutes(a_start) < minutes(b_start) + b_dur and minutes(b_start) < minutes(a_start) + a_dur


def get_room(s, room_id: str) -> Room:
    r = s.get(Room, room_id)
    if r is None:
        raise not_found()
    return r


def get_teacher(s, teacher_id: str) -> Teacher:
    t = s.get(Teacher, teacher_id)
    if t is None or not t.active:
        raise ApiError("no_teacher")
    return t


def check_room(s, room: Room, course: Course) -> None:
    if course.kind == "group":
        ok = room.capacity >= course.capacity
    elif course.instrument == "drums":
        ok = room.drum_room
    elif course.instrument == "piano":
        ok = room.has_piano
    else:
        ok = True
    if not ok:
        raise ApiError("room_unsuitable")


def check_open(s, room: Room, weekday: int, start: time, duration: int) -> None:
    h = s.scalar(select(OpeningHours).where(OpeningHours.building_id == room.building_id,
                                            OpeningHours.weekday == weekday))
    if h is None or minutes(start) < minutes(h.opens) or minutes(start) + duration > minutes(h.closes):
        raise ApiError("building_closed")


def check_available(s, teacher_id: str, room: Room, weekday: int, start: time, duration: int) -> None:
    rows = s.scalars(select(Availability).where(Availability.teacher_id == teacher_id,
                                                Availability.building_id == room.building_id,
                                                Availability.weekday == weekday))
    if not any(minutes(a.starts) <= minutes(start) and minutes(start) + duration <= minutes(a.ends) for a in rows):
        raise ApiError("teacher_unavailable")


def concerts_on(s, day: date) -> list[tuple[Concert, set[str]]]:
    return [(c, set(s.scalars(select(ProgramItem.teacher_id).where(ProgramItem.concert_id == c.id))))
            for c in s.scalars(select(Concert).where(Concert.date == day))]


def concert_clash(s, day, start, duration, room_id, teacher_id) -> bool:
    return any(
        overlaps(start, duration, c.start, minutes(c.end) - minutes(c.start))
        and (c.room_id == room_id or teacher_id in teachers)
        for c, teachers in concerts_on(s, day))


def summer_clash(s, day: date, start: time, duration: int, room_id: str) -> bool:
    """The summer course has the hall on five mornings."""
    from .summer import DAYS, END, START

    return overlaps(start, duration, START, minutes(END) - minutes(START)) and s.scalar(
        select(SummerCourse.id).where(SummerCourse.room_id == room_id, SummerCourse.status != "cancelled",
                                      SummerCourse.first_day.between(day - timedelta(DAYS - 1), day)).limit(1)
    ) is not None


def check_clashes(s, day: date, start: time, duration: int, room_id: str, teacher_id: str,
                  student_ids=(), exclude: str | None = None) -> None:
    """A room, a teacher or a student is never in two places at once."""
    s.flush()
    room = get_room(s, room_id)
    others = select(Lesson).where(Lesson.date == day, Lesson.state == "scheduled")
    if exclude:
        others = others.where(Lesson.id != exclude)
    mine = or_(Lesson.room_id == room_id, Lesson.teacher_id == teacher_id)
    if student_ids:
        mine = or_(mine, Lesson.id.in_(select(Participant.lesson_id).where(Participant.student_id.in_(student_ids))))
    for other in s.scalars(others.where(mine)):
        here = overlaps(start, duration, other.start, other.duration)
        if here and other.room_id == room_id:
            raise ApiError("room_busy", 409, date=str(day))
        if here and other.teacher_id == teacher_id:
            raise ApiError("teacher_busy", 409, date=str(day))
        if here and student_ids and s.scalar(select(Participant.id).where(
                Participant.lesson_id == other.id, Participant.student_id.in_(student_ids)).limit(1)):
            raise ApiError("student_busy", 409, date=str(day))
        if other.teacher_id == teacher_id and get_room(s, other.room_id).building_id != room.building_id:
            # widened by the travel time on both sides
            if (minutes(start) < minutes(other.start) + other.duration + TRAVEL_MINUTES
                    and minutes(other.start) < minutes(start) + duration + TRAVEL_MINUTES):
                raise ApiError("travel_time", 409, date=str(day))
    if concert_clash(s, day, start, duration, room_id, teacher_id):
        raise ApiError("concert_booked", 409, date=str(day))
    if summer_clash(s, day, start, duration, room_id):
        raise ApiError("summer_then", 409, date=str(day))
