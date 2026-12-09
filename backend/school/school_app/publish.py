"""What the school tells the other services. Each event carries the whole current state."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common import events
from st_common.clock import hhmm

from .calendar import SUMMER_END, SUMMER_START, lesson_dates, summer_dates
from .models import Break, Child, Enrolment, Family, Lesson, SummerCourse, Teacher, Term


def breaks_of(db: Session, school_year: str) -> list[tuple]:
    rows = db.scalars(select(Break).where(Break.school_year == school_year))
    return [(b.start_date, b.end_date) for b in rows]


def course_of(thing) -> dict:
    """The course of a slot, lesson or application, in both languages."""
    group = thing.group_course
    return {
        "instrument": thing.instrument,
        "group": {"cs": group.name_cs, "en": group.name_en} if group else None,
        "group_course_id": group.id if group else None,
        "duration": thing.duration or (group.duration if group else None),
    }


def place_of(room) -> dict:
    return {"room": room.name, "building": room.building.name}


def term(db: Session, t: Term) -> None:
    events.publish(db, "school.term.upserted", {
        "id": t.id, "school_year": t.school_year, "number": t.number,
        "start": t.start_date.isoformat(), "end": t.end_date.isoformat(),
    })


def teacher(db: Session, t: Teacher) -> None:
    events.publish(db, "school.teacher.upserted", {"id": t.id, "name": t.name, "active": t.active})


def family(db: Session, f: Family) -> None:
    events.publish(db, "school.family.upserted", {
        "family_id": f.id, "email": f.email, "name": f.parent_name, "phone": f.phone,
        "language": f.language, "address": f.address,
        "left_on": f.left_on.isoformat() if f.left_on else None,
    })


def child(db: Session, c: Child) -> None:
    events.publish(db, "school.child.upserted", {"child_id": c.id, "family_id": c.family_id, "name": c.name,
                                                 "birth_date": c.birth_date.isoformat()})


def summer_course(db: Session, c: SummerCourse) -> None:
    days = summer_dates(c.start_date)
    events.publish(db, "school.summer_course.upserted", {
        "id": c.id, "start": days[0].isoformat(), "end": days[-1].isoformat(),
        "start_time": hhmm(SUMMER_START), "end_time": hhmm(SUMMER_END), **place_of(c.room),
    })


def enrolment_data(db: Session, e: Enrolment) -> dict:
    slot, t = e.slot, e.term
    breaks = breaks_of(db, t.school_year)
    total = len(lesson_dates(slot.weekday, t.start_date, t.end_date, breaks))
    first = max(e.start_date, t.start_date)
    last = min(e.end_date or t.end_date, t.end_date)
    price_code = slot.group_course.kind if slot.group_course else f"individual-{slot.duration}"
    return {
        "enrolment_id": e.id, "family_id": e.child.family_id, "child_id": e.child_id,
        "child_name": e.child.name, "term_id": e.term_id, "price_code": price_code,
        "course": course_of(slot), "teacher_id": slot.teacher_id, "teacher_name": slot.teacher.name,
        "lessons_total": total, "lessons_billable": len(lesson_dates(slot.weekday, first, last, breaks)),
        "start_date": first.isoformat(), "end_date": e.end_date.isoformat() if e.end_date else None,
        "term_end": t.end_date.isoformat(),
    }


def enrolment(db: Session, e: Enrolment) -> None:
    db.flush()
    events.publish(db, "school.enrolment.upserted", enrolment_data(db, e))


def lesson(db: Session, item: Lesson, deleted: bool = False) -> None:
    item.version = (item.version or 0) + 1
    db.flush()
    events.publish(db, "school.lesson.upserted", {
        "lesson_id": item.id, "version": item.version, "deleted": deleted, "term_id": item.term_id,
        "date": item.date.isoformat(), "start": item.start_min, "duration": item.duration,
        "teacher_id": item.teacher_id, "kind": item.kind, "course": course_of(item),
        "cancelled": item.cancelled_by is not None, "marked": item.marked_at is not None,
        "original_lesson_id": item.original_lesson_id,
        "marks": [{"child_id": a.child_id, "family_id": a.child.family_id, "child_name": a.child.name,
                   "enrolment_id": a.enrolment_id, "mark": a.mark} for a in item.attendances],
    })


def notify(db: Session, type: str, child: Child, item, **extra) -> None:
    """A message for the parents of one child about a lesson-like thing."""
    events.publish(db, type, {
        "family_id": child.family_id, "child_name": child.name, "course": course_of(item),
        "teacher_name": item.teacher.name, **place_of(item.room), "start": hhmm(item.start_min), **extra,
    })
