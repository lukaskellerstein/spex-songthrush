"""Student concerts. A concert books the hall and the teachers in its program."""
from datetime import date, time

from sqlalchemy import delete, or_, select

from st_common import clock
from st_common.errors import ApiError, not_found

from . import lessons, scheduling
from .models import Concert, FreeTime, Lesson, ProgramItem, Student


def _book(s, c: Concert) -> int:
    """Cancel, in the school's name, every lesson the concert gets in the way of."""
    s.flush()
    teachers = set(s.scalars(select(ProgramItem.teacher_id).where(ProgramItem.concert_id == c.id)))
    length = scheduling.minutes(c.end) - scheduling.minutes(c.start)
    count = 0
    rows = s.scalars(select(Lesson).where(Lesson.date == c.date, Lesson.state == "scheduled",
                                          or_(Lesson.room_id == c.room_id, Lesson.teacher_id.in_(teachers))))
    for lesson in list(rows):
        if scheduling.overlaps(lesson.start, lesson.duration, c.start, length):
            count += lessons.cancel(s, lesson.id, by="school")
    for ft in list(s.scalars(select(FreeTime).where(FreeTime.date == c.date, FreeTime.lesson_id.is_(None)))):
        if (ft.room_id == c.room_id or ft.teacher_id in teachers) and scheduling.overlaps(
                ft.start, ft.duration, c.start, length):
            s.delete(ft)
    return count


def create(s, title: str, day: date, start: time, end: time, room_id: str) -> Concert:
    scheduling.lock(s)
    if end <= start or day < clock.today():
        raise ApiError("bad_dates")
    if not scheduling.get_room(s, room_id).is_hall:
        raise ApiError("room_unsuitable")
    if scheduling.concert_clash(s, day, start, scheduling.minutes(end) - scheduling.minutes(start), room_id, ""):
        raise ApiError("concert_booked", 409, date=str(day))
    if scheduling.summer_clash(s, day, start, scheduling.minutes(end) - scheduling.minutes(start), room_id):
        raise ApiError("summer_then", 409, date=str(day))
    c = Concert(title=title, date=day, start=start, end=end, room_id=room_id)
    s.add(c)
    _book(s, c)
    return c


def add_item(s, concert_id: str, student_id: str, teacher_id: str, piece: str) -> int:
    scheduling.lock(s)
    c = s.get(Concert, concert_id)
    if c is None or s.get(Student, student_id) is None:
        raise not_found()
    scheduling.get_teacher(s, teacher_id)
    s.add(ProgramItem(concert_id=c.id, student_id=student_id, teacher_id=teacher_id, piece=piece.strip()))
    return _book(s, c)


def remove(s, concert_id: str) -> None:
    """Lessons already cancelled stay cancelled (families have been told)."""
    s.execute(delete(ProgramItem).where(ProgramItem.concert_id == concert_id))
    s.execute(delete(Concert).where(Concert.id == concert_id))
