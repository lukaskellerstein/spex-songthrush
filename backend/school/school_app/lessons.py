"""What happens to single lessons: marks, cancellations, excuses, make-up lessons."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.errors import AppError, forbidden

from . import publish, rules, timetable
from .conflicts import Busy
from .models import Attendance, Child, FreeTime, Lesson, Room, Teacher, Term

MARKS = {"attended", "excused", "not_excused"}


def starts(item: Lesson):
    return clock.at(item.date, item.start_min)


def cancel(db: Session, item: Lesson, by: str, reason: str = "") -> None:
    timetable.ensure_open(db, item.date)
    if item.cancelled_by:
        return
    item.cancelled_by, item.cancel_reason = by, reason
    item.marked_at = None
    for a in item.attendances:
        if not a.excused_at:
            a.mark = None
        publish.notify(db, "school.lesson.cancelled", a.child, item, date=item.date.isoformat(),
                       same_day=item.date == clock.today(), by=by)
    publish.lesson(db, item)


def restore(db: Session, item: Lesson) -> None:
    """Undo a cancellation made by mistake."""
    timetable.ensure_open(db, item.date)
    if not item.cancelled_by:
        return
    if db.scalar(select(Lesson.id).where(Lesson.original_lesson_id == item.id, Lesson.cancelled_by.is_(None))):
        raise AppError("already_replaced")
    timetable.ensure_free(db, [Busy(
        item.date, item.start_min, item.start_min + item.duration, item.teacher_id, item.room_id,
        item.room.building_id, frozenset(a.child_id for a in item.attendances))], {("lesson", item.id)})
    item.cancelled_by, item.cancel_reason = None, ""
    publish.lesson(db, item)
    if starts(item) > clock.now():  # the parents were told it is off; tell them it is on
        for a in item.attendances:
            publish.notify(db, "school.lesson.restored", a.child, item, date=item.date.isoformat(),
                           same_day=item.date == clock.today())


def mark(db: Session, item: Lesson, cancelled: bool, marks: dict[str, tuple[str | None, str]]) -> None:
    """The mark after a lesson: for each student attended / excused / not excused, or
    cancelled by the teacher for the whole lesson. `marks`: {child id: (mark, note)}."""
    timetable.ensure_open(db, item.date)
    for a in item.attendances:
        if a.child_id in marks:
            a.note = marks[a.child_id][1].strip()
    if cancelled:
        cancel(db, item, "teacher")
        return
    if item.cancelled_by:
        raise AppError("lesson_cancelled")
    if starts(item) > clock.now():
        raise AppError("lesson_not_started")
    for a in item.attendances:
        value = marks.get(a.child_id, (None, ""))[0]
        if value not in MARKS:
            raise AppError("mark_missing", 422, name=a.child.name)
        if a.excused_at and value != "attended" and value != ("excused" if a.excused_in_time else "not_excused"):
            raise AppError("excuse_decides", name=a.child.name)
        a.mark = value
    item.marked_at = clock.now()
    publish.lesson(db, item)


def excuse(db: Session, item: Lesson, child_id: str) -> bool:
    """A parent excuses a child. Returns whether the excuse came in time."""
    attendance = next((a for a in item.attendances if a.child_id == child_id), None)
    if not attendance:
        raise forbidden()
    if item.cancelled_by:
        raise AppError("lesson_cancelled")
    if item.marked_at or starts(item) <= clock.now():
        raise AppError("lesson_already_started")
    if attendance.excused_at:
        return attendance.excused_in_time
    attendance.excused_at = clock.now()
    attendance.excused_in_time = rules.in_time(starts(item), clock.now())
    attendance.mark = "excused" if attendance.excused_in_time else "not_excused"
    publish.lesson(db, item)
    return attendance.excused_in_time


def rights(db: Session, child_ids: list[str]) -> list[tuple[Lesson, str, str]]:
    """Lessons for which a make-up lesson can still be booked: (lesson, child id, why)."""
    rows = db.execute(
        select(Attendance, Lesson).join(Lesson, Attendance.lesson_id == Lesson.id)
        .join(Term, Lesson.term_id == Term.id)
        .where(Attendance.child_id.in_(child_ids), Lesson.kind == "regular", Lesson.instrument.is_not(None),
               Term.end_date >= clock.today())
        .order_by(Lesson.date)
    ).unique().all()
    replaced = set(db.execute(
        select(Lesson.original_lesson_id, Attendance.child_id)
        .join(Attendance, Attendance.lesson_id == Lesson.id)
        .where(Lesson.kind == "makeup", Lesson.cancelled_by.is_(None), Attendance.child_id.in_(child_ids))
    ).all())
    result = []
    for child_id in child_ids:
        mine = [(a, x) for a, x in rows if a.child_id == child_id]
        allowed = rules.makeup_rights([rules.Missed(
            x.id, (child_id, x.instrument, x.term_id), x.cancelled_by is not None,
            a.mark == "excused", (x.id, child_id) in replaced) for a, x in mine])
        result += [(x, child_id, allowed[x.id]) for _, x in mine if x.id in allowed]
    return result


def free_times_for(db: Session, original: Lesson) -> list[FreeTime]:
    """The times the child's own teacher offers that fit this lesson and are 24 hours ahead."""
    rows = db.scalars(select(FreeTime).where(
        FreeTime.teacher_id == original.teacher_id, FreeTime.term_id == original.term_id,
        FreeTime.duration == original.duration, FreeTime.lesson_id.is_(None),
        FreeTime.date >= clock.today()).order_by(FreeTime.date, FreeTime.start_min))
    result = []
    for free in rows:
        if not rules.in_time(clock.at(free.date, free.start_min), clock.now()):
            continue
        try:
            timetable.check_room(free.room, original.instrument, None)
        except AppError:
            continue
        result.append(free)
    return result


def book(db: Session, child: Child, original: Lesson, free_time_id: str) -> Lesson:
    timetable.lock(db)
    if child.family.makeup_blocked:
        raise AppError("unpaid_invoice")
    if (original.id, child.id) not in {(x.id, c) for x, c, _ in rights(db, [child.id])}:
        raise AppError("no_makeup_right")
    free = next((f for f in free_times_for(db, original) if f.id == free_time_id), None)
    if not free:
        raise AppError("time_not_available")
    timetable.ensure_free(db, [Busy(
        free.date, free.start_min, free.start_min + free.duration, free.teacher_id, free.room_id,
        free.room.building_id, frozenset([child.id]))], {("free", free.id)})
    enrolment_id = next((a.enrolment_id for a in original.attendances if a.child_id == child.id), None)
    item = Lesson(
        term_id=free.term_id, date=free.date, start_min=free.start_min, duration=free.duration,
        teacher_id=free.teacher_id, room_id=free.room_id, teacher=free.teacher, room=free.room,
        kind="makeup", instrument=original.instrument, original_lesson_id=original.id,
        attendances=[Attendance(child_id=child.id, enrolment_id=enrolment_id, child=child)])
    db.add(item)
    publish.lesson(db, item)
    free.lesson_id = item.id
    publish.notify(db, "school.makeup.booked", child, item, date=item.date.isoformat())
    return item


def add_free_time(db: Session, teacher: Teacher, room: Room, day: date, start: int, duration: int) -> FreeTime:
    timetable.lock(db)
    term = db.scalar(select(Term).where(Term.start_date <= day, Term.end_date >= day))
    if not term:
        raise AppError("outside_terms")
    if not rules.in_time(clock.at(day, start), clock.now()):
        raise AppError("needs_24_hours")
    timetable.ensure_open(db, day)
    timetable.check_opening_hours(room, day.weekday(), start, duration)
    timetable.ensure_free(db, [Busy(day, start, start + duration, teacher.id, room.id, room.building_id)])
    free = FreeTime(term_id=term.id, teacher_id=teacher.id, room_id=room.id, date=day, start_min=start,
                    duration=duration, teacher=teacher, room=room)
    db.add(free)
    db.flush()
    return free


def move_group_lesson(db: Session, original: Lesson, day: date, start: int, room: Room,
                      teacher: Teacher) -> Lesson:
    timetable.lock(db)
    if not original.group_course_id or not original.cancelled_by:
        raise AppError("only_cancelled_group_lesson")
    if db.scalar(select(Lesson.id).where(
            Lesson.original_lesson_id == original.id, Lesson.cancelled_by.is_(None))):
        raise AppError("already_replaced")
    term = db.get(Term, original.term_id)
    if not term.start_date <= day <= term.end_date:
        raise AppError("outside_terms")
    if clock.at(day, start) <= clock.now():
        raise AppError("in_the_past")
    timetable.ensure_open(db, day)
    timetable.check_teaches(teacher, None, original.group_course)
    timetable.check_room(room, None, original.group_course)
    timetable.check_opening_hours(room, day.weekday(), start, original.duration)
    children = frozenset(a.child_id for a in original.attendances)
    timetable.ensure_free(db, [Busy(day, start, start + original.duration, teacher.id, room.id,
                                    room.building_id, children)])
    item = Lesson(
        term_id=term.id, slot_id=original.slot_id, date=day, start_min=start, duration=original.duration,
        teacher_id=teacher.id, room_id=room.id, teacher=teacher, room=room, kind="moved",
        group_course_id=original.group_course_id, group_course=original.group_course,
        original_lesson_id=original.id,
        attendances=[Attendance(child_id=a.child_id, enrolment_id=a.enrolment_id, child=a.child)
                     for a in original.attendances])
    db.add(item)
    publish.lesson(db, item)
    for a in item.attendances:
        publish.notify(db, "school.lesson.moved", a.child, item, date=day.isoformat(),
                       old_date=original.date.isoformat())
    return item


def cancel_teacher_days(db: Session, teacher: Teacher, first: date, last: date, reason: str) -> int:
    """The teacher is ill: cancel all their lessons for these days in one step."""
    timetable.lock(db)
    rows = db.scalars(select(Lesson).where(
        Lesson.teacher_id == teacher.id, Lesson.date.between(first, last), Lesson.cancelled_by.is_(None),
        Lesson.marked_at.is_(None)).order_by(Lesson.date, Lesson.start_min)).all()
    for item in rows:
        cancel(db, item, "teacher", reason)
    for free in db.scalars(select(FreeTime).where(
            FreeTime.teacher_id == teacher.id, FreeTime.date.between(first, last), FreeTime.lesson_id.is_(None))):
        db.delete(free)
    return len(rows)
