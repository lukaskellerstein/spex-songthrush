"""Groups and individual weekly lessons (FR-017, FR-018)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import holds, timetable
from app.db.models import Course, Enrolment, Group, Room, Student, Teacher, Term
from common.api import Tx, get_or_404, row
from common.auth import Identity, require
from common.web import ApiError

router = APIRouter()
office = require("office")


class When(BaseModel):
    teacher_id: uuid.UUID
    room_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    start: time

    @property
    def slot(self) -> timetable.Slot:
        return timetable.Slot(self.teacher_id, self.room_id, self.start)


class GroupIn(When):
    course_id: uuid.UUID
    term_id: uuid.UUID
    size_limit: int = Field(ge=1, le=500)
    min_age: int = Field(ge=0, le=120)
    max_age: int = Field(ge=0, le=120)


class GroupChange(When):
    size_limit: int = Field(ge=1, le=500)


class EnrolmentIn(BaseModel):
    """Either a group, or a teacher, room, weekday and start for an individual lesson."""

    student_id: uuid.UUID
    course_id: uuid.UUID | None = None
    term_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    weekday: int | None = Field(None, ge=0, le=6)
    start: time | None = None
    starts_on: date | None = None

    @model_validator(mode="after")
    def one_of_two(self):
        own = (self.course_id, self.term_id, self.teacher_id, self.room_id, self.weekday)
        if self.group_id is None and (None in own or self.start is None):
            raise ValueError("give a group, or the course, term, teacher, room, day and time")
        return self


def describe_enrolment(session: Session, enrolment: Enrolment) -> dict[str, Any]:
    student = session.get(Student, enrolment.student_id)
    course = session.get(Course, enrolment.course_id)
    group = session.get(Group, enrolment.group_id) if enrolment.group_id else None
    when: Any = group or enrolment
    teacher = session.get(Teacher, when.teacher_id)
    room = session.get(Room, when.room_id)
    assert student and course and teacher and room
    return row(enrolment) | {
        "student": student.name,
        "family_id": student.family_id,
        "course_cs": course.name_cs,
        "course_en": course.name_en,
        "teacher_id": teacher.id,
        "teacher": teacher.name,
        "room_id": room.id,
        "room": room.name,
        "weekday": when.weekday,
        "start": when.start,
    }


@router.get("/groups")
def groups(session: Tx, _: Identity = Depends(require("office", "teacher"))) -> list[dict]:
    counts = dict(
        session.execute(
            select(Enrolment.group_id, func.count())
            .where(Enrolment.group_id.is_not(None), Enrolment.state.in_(timetable.HOLDING))
            .group_by(Enrolment.group_id)
        ).all()
    )
    return [row(g) | {"members": counts.get(g.id, 0)} for g in session.scalars(select(Group))]


@router.post("/groups", status_code=201)
def add_group(body: GroupIn, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    group = timetable.create_group(
        session,
        course=get_or_404(session, Course, body.course_id),
        term=get_or_404(session, Term, body.term_id),
        slot=body.slot,
        weekday=body.weekday,
        size_limit=body.size_limit,
        min_age=body.min_age,
        max_age=body.max_age,
    )
    return row(group)


@router.patch("/groups/{ident}")
def change_group(
    ident: uuid.UUID, body: GroupChange, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    group = get_or_404(session, Group, ident)
    timetable.change_group(session, group, body.slot, body.weekday, body.size_limit)
    return row(group)


@router.get("/enrolments")
def enrolments(
    session: Tx,
    term_id: uuid.UUID | None = None,
    identity: Identity = Depends(require("office", "parent")),
) -> list[dict[str, Any]]:
    query = select(Enrolment).join(Student, Student.id == Enrolment.student_id)
    if identity.role == "parent":
        query = query.where(Student.family_id == uuid.UUID(identity.family_id))
    if term_id:
        query = query.where(Enrolment.term_id == term_id)
    return [describe_enrolment(session, e) for e in session.scalars(query.order_by(Student.name))]


@router.post("/enrolments", status_code=201)
def enrol(body: EnrolmentIn, session: Tx, _: Identity = Depends(office)) -> dict[str, Any]:
    student = get_or_404(session, Student, body.student_id)
    group = get_or_404(session, Group, body.group_id) if body.group_id else None
    # Here and not in the booking itself: opening confirmation still reserves places (002 FR-007).
    term_id = group.term_id if group else body.term_id
    assert term_id
    holds.refuse_new_place(session, student.family_id, get_or_404(session, Term, term_id))
    if group:
        enrolment = timetable.enrol_group(
            session,
            student=student,
            group=group,
            starts_on=body.starts_on,
        )
    else:
        assert body.course_id and body.term_id and body.teacher_id and body.room_id
        assert body.weekday is not None and body.start
        enrolment = timetable.enrol_individual(
            session,
            student=student,
            course=get_or_404(session, Course, body.course_id),
            term=get_or_404(session, Term, body.term_id),
            slot=timetable.Slot(body.teacher_id, body.room_id, body.start),
            weekday=body.weekday,
            starts_on=body.starts_on,
        )
    return describe_enrolment(session, enrolment)


@router.patch("/enrolments/{ident}")
def change_enrolment(
    ident: uuid.UUID, body: When, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    enrolment = get_or_404(session, Enrolment, ident)
    if enrolment.group_id:
        raise ApiError(409, "cannot_change")
    timetable.change_enrolment(session, enrolment, body.slot, body.weekday)
    return describe_enrolment(session, enrolment)
