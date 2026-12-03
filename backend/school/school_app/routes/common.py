"""Shared input types and the shapes of answers."""
from datetime import date
from typing import Annotated

from fastapi import Depends
from pydantic import AfterValidator, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from st_common.auth import User
from st_common.clock import hhmm, parse_hhmm
from st_common.db import get_db

from .. import publish
from ..models import Lesson, Teacher, Term

DB = Depends(get_db, scope="function")


def _time(value: str) -> int:
    minute = parse_hhmm(value)
    if minute % 5:
        raise ValueError("times are in steps of 5 minutes")
    return minute


# "14:30" in, minutes after midnight out
Time = Annotated[str, AfterValidator(_time)]
Weekday = Annotated[int, Field(ge=0, le=6)]
Text = Annotated[str, Field(max_length=2000)]


class MarkRow(BaseModel):
    child_id: str
    mark: str | None = None
    note: Text = ""


class MarkBody(BaseModel):
    cancelled: bool = False
    marks: list[MarkRow] = []


def term_view(t: Term) -> dict:
    return {"id": t.id, "school_year": t.school_year, "number": t.number,
            "start": t.start_date.isoformat(), "end": t.end_date.isoformat()}


def slot_view(slot) -> dict:
    return {"id": slot.id, "term_id": slot.term_id, "weekday": slot.weekday, "start": hhmm(slot.start_min),
            "duration": slot.duration, "course": publish.course_of(slot), "teacher_id": slot.teacher_id,
            "teacher_name": slot.teacher.name, "room_id": slot.room_id, **publish.place_of(slot.room),
            "start_date": slot.start_date.isoformat(),
            "end_date": slot.end_date.isoformat() if slot.end_date else None}


def lesson_view(item: Lesson, only_children: set[str] | None = None, contacts: bool = False) -> dict:
    """`only_children` limits the students shown: a parent sees only their own."""
    students = []
    for a in sorted(item.attendances, key=lambda a: a.child.name):
        if only_children is not None and a.child_id not in only_children:
            continue
        row = {"child_id": a.child_id, "name": a.child.name, "mark": a.mark, "note": a.note,
               "excused": a.excused_at is not None, "excused_in_time": a.excused_in_time,
               "trial": item.kind == "trial" or a.enrolment_id is None and item.group_course_id is not None}
        if contacts:
            family = a.child.family
            row |= {"parent": family.parent_name, "phone": family.phone, "email": family.email}
        students.append(row)
    return {"id": item.id, "date": item.date.isoformat(), "start": hhmm(item.start_min),
            "duration": item.duration, "kind": item.kind, "course": publish.course_of(item),
            "teacher_id": item.teacher_id, "teacher_name": item.teacher.name, "room_id": item.room_id,
            **publish.place_of(item.room), "cancelled_by": item.cancelled_by,
            "cancel_reason": item.cancel_reason, "marked": item.marked_at is not None, "students": students}


def lessons_between(db: Session, first: date, last: date, *where) -> list[Lesson]:
    return list(db.scalars(select(Lesson).where(Lesson.date.between(first, last), *where)
                           .order_by(Lesson.date, Lesson.start_min)))


def teacher_of(db: Session, user: User) -> Teacher:
    from ..timetable import get

    return get(db, Teacher, user.id)
