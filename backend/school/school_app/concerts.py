"""Student concerts in the hall. Booking one books the hall and the teachers of the program;
lessons that clash are cancelled by the school, so the make-up rules apply to them."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.errors import AppError

from . import lessons, timetable
from .conflicts import first_clash
from .models import Concert, FreeTime, Lesson, SummerCourse


def clashing_lessons(db: Session, concert: Concert) -> list[Lesson]:
    taken = timetable.concert_busy(concert)
    result = []
    for item in db.scalars(select(Lesson).where(
            Lesson.date == concert.date, Lesson.cancelled_by.is_(None), Lesson.marked_at.is_(None))
            .order_by(Lesson.start_min)):
        mine = timetable.Busy(item.date, item.start_min, item.start_min + item.duration, item.teacher_id,
                              item.room_id, item.room.building_id,
                              frozenset(a.child_id for a in item.attendances))
        if first_clash([mine], taken):
            result.append(item)
    return result


def book(db: Session, concert: Concert) -> int:
    timetable.lock(db)
    if clock.at(concert.date, concert.start_min) <= clock.now():
        raise AppError("in_the_past")
    if not concert.items:
        raise AppError("empty_program")
    timetable.ensure_open(db, concert.date)
    for other in db.scalars(select(Concert).where(
            Concert.date == concert.date, Concert.booked, Concert.id != concert.id)):
        found = first_clash(timetable.concert_busy(concert), timetable.concert_busy(other))
        if found:
            raise AppError(found[0], date=concert.date.isoformat())
    # The summer course was promised to paying families: a concert does not push it out.
    for course in db.scalars(select(SummerCourse).where(SummerCourse.cancelled.is_(False))):
        found = first_clash(timetable.concert_busy(concert), timetable.summer_busy(course))
        if found:
            raise AppError(found[0], date=concert.date.isoformat())
    concert.booked = True
    cancelled = clashing_lessons(db, concert)
    for item in cancelled:
        lessons.cancel(db, item, "school", concert.title)
    for free in db.scalars(select(FreeTime).where(FreeTime.date == concert.date, FreeTime.lesson_id.is_(None))):
        mine = timetable.Busy(free.date, free.start_min, free.start_min + free.duration, free.teacher_id,
                              free.room_id, free.room.building_id)
        if first_clash([mine], timetable.concert_busy(concert)):
            db.delete(free)
    return len(cancelled)
