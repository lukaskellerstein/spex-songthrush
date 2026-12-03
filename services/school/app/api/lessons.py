"""Dated lessons, each role seeing only its own (FR-005, FR-020)."""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Building, Course, Lesson, Participant, Room, Student, Teacher
from common import clock
from common.api import Tx
from common.auth import Identity, require
from common.web import ApiError

router = APIRouter()


def listing(session: Session, identity: Identity, first: date, last: date) -> list[dict[str, Any]]:
    query = (
        select(Lesson, Course, Teacher.name, Room.name, Building.name)
        .join(Course, Course.id == Lesson.course_id)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .join(Room, Room.id == Lesson.room_id)
        .join(Building, Building.id == Room.building_id)
        .where(Lesson.day.between(first, last))
        .order_by(Lesson.starts_at, Room.name)
    )
    own_students: set[uuid.UUID] = set()
    if identity.role == "teacher":
        query = query.where(Lesson.teacher_id == uuid.UUID(identity.teacher_id))
    elif identity.role == "parent":
        own_students = set(
            session.scalars(
                select(Student.id).where(Student.family_id == uuid.UUID(identity.family_id))
            )
        )
        theirs = select(Participant.lesson_id).where(Participant.student_id.in_(own_students))
        query = query.where(Lesson.id.in_(theirs))
    found = session.execute(query).all()
    people: dict[uuid.UUID, list[dict[str, Any]]] = {}
    joined = (
        select(Participant, Student.name)
        .join(Student, Student.id == Participant.student_id)
        .where(Participant.lesson_id.in_([x[0].id for x in found]))
        .order_by(Student.name)
    )
    # A parent never learns who else is in a group.
    if identity.role == "parent":
        joined = joined.where(Participant.student_id.in_(own_students))
    for participant, name in session.execute(joined):
        people.setdefault(participant.lesson_id, []).append(
            {
                "participant_id": participant.id,
                "student_id": participant.student_id,
                "name": name,
                "mark": participant.mark,
                "note": participant.note,
            }
        )
    return [
        {
            "id": lesson.id,
            "kind": lesson.kind,
            "state": lesson.state,
            "day": lesson.day,
            "start": lesson.start,
            "starts_at": lesson.starts_at,
            "minutes": lesson.minutes,
            "course_cs": course.name_cs,
            "course_en": course.name_en,
            "course_id": course.id,
            "teacher_id": lesson.teacher_id,
            "teacher": teacher,
            "room_id": lesson.room_id,
            "room": room,
            "building": building,
            "group_id": lesson.group_id,
            "enrolment_id": lesson.enrolment_id,
            "students": people.get(lesson.id, []),
        }
        for lesson, course, teacher, room, building in found
    ]


@router.get("/lessons")
def lessons(
    session: Tx,
    first: date | None = None,
    last: date | None = None,
    identity: Identity = Depends(require("office", "teacher", "parent")),
) -> list[dict[str, Any]]:
    first = first or clock.today()
    last = last or first + timedelta(days=6)
    if not 0 <= (last - first).days <= 200:
        raise ApiError(400, "invalid_input", fields=["first", "last"])
    return listing(session, identity, first, last)
