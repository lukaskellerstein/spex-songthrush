"""Dated lessons, each role seeing only its own (FR-005, FR-020)."""

import uuid
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Building,
    Contact,
    Course,
    Excuse,
    Lesson,
    Participant,
    Room,
    Student,
    Teacher,
)
from app.domain import attendance
from common import clock
from common.api import Tx
from common.auth import Identity, require
from common.web import ApiError

router = APIRouter()


def listing_of(
    session: Session, condition: Any, identity: Identity | None = None
) -> list[dict[str, Any]]:
    """Lessons meeting the condition, as the office sees them unless an identity narrows it."""
    query = (
        select(Lesson, Course, Teacher.name, Room.name, Building.name)
        .join(Course, Course.id == Lesson.course_id)
        .join(Teacher, Teacher.id == Lesson.teacher_id)
        .join(Room, Room.id == Lesson.room_id)
        .join(Building, Building.id == Room.building_id)
        .where(condition)
        .order_by(Lesson.starts_at, Room.name)
    )
    own_students: set[uuid.UUID] = set()
    role = identity.role if identity else "office"
    if identity and role == "teacher":
        query = query.where(Lesson.teacher_id == uuid.UUID(identity.teacher_id))
    elif identity and role == "parent":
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
    if role == "parent":
        joined = joined.where(Participant.student_id.in_(own_students))
    rows = session.execute(joined).all()
    excused = set(
        session.scalars(
            select(Excuse.participant_id).where(Excuse.participant_id.in_([p.id for p, _ in rows]))
        )
    )
    for participant, name in rows:
        people.setdefault(participant.lesson_id, []).append(
            {
                "participant_id": participant.id,
                "student_id": participant.student_id,
                "name": name,
                "mark": participant.mark,
                "note": participant.note,
                "excused": participant.id in excused,
            }
        )
    if role == "teacher":
        _add_contacts(session, [s for group in people.values() for s in group])
    # Said by the server, so that the screens follow the same clock as the rules.
    now = clock.now()
    return [
        {
            "id": lesson.id,
            "started": lesson.starts_at <= now,
            "short_notice": not attendance.in_time(lesson.starts_at, now),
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


def _add_contacts(session: Session, students: list[dict[str, Any]]) -> None:
    """A teacher may phone or write to the parents of their own students (IDEA.md)."""
    query = (
        select(Student.id, Contact.name, Contact.email, Contact.phone)
        .join(Contact, Contact.family_id == Student.family_id)
        .where(Student.id.in_([s["student_id"] for s in students]))
        .order_by(Contact.name)
    )
    found: dict[uuid.UUID, list[dict[str, str]]] = {}
    for ident, name, email, phone in session.execute(query):
        found.setdefault(ident, []).append({"name": name, "email": email, "phone": phone})
    for student in students:
        student["contacts"] = found.get(student["student_id"], [])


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
    return listing_of(session, Lesson.day.between(first, last), identity)
