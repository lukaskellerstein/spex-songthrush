"""Concerts: the office plans and cancels them; the program is read by the office, by the
teachers in it and by the parents of those who perform."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep
from songthrush_common.errors import ApiError

from . import concerts, joining, lesson_rules, lessons
from .api import Name, Office, WallClock
from .models import (
    Building,
    Concert,
    ConcertItem,
    Enrolment,
    Family,
    MakeupTime,
    Room,
    Student,
    Teacher,
)

router = APIRouter()


class ItemBody(BaseModel):
    student_id: uuid.UUID
    piece: Name
    teacher_id: uuid.UUID


def _items(bodies: list[ItemBody]) -> list[concerts.Item]:
    return [concerts.Item(i.student_id, i.piece, i.teacher_id) for i in bodies]


class ProgramBody(BaseModel):
    items: list[ItemBody] = Field(min_length=1, max_length=100)


class EditBody(ProgramBody):
    title: Name
    cancel_lesson_ids: list[uuid.UUID] = Field(max_length=500)


class PlanBody(BaseModel):
    date: date
    start: WallClock
    minutes: int = Field(ge=1, le=600)
    room_id: uuid.UUID
    items: list[ItemBody] = Field(min_length=1, max_length=100)

    def plan(self) -> concerts.Plan:
        return concerts.Plan(
            self.date, self.start, self.minutes, self.room_id, _items(self.items)
        )


class ConcertBody(PlanBody):
    title: Name
    # The lessons the preview showed: planning cancels exactly these or nothing.
    cancel_lesson_ids: list[uuid.UUID] = Field(max_length=500)


def _lesson(session: Session, lesson) -> dict:
    students = [
        session.get(Student, entry.student_id).name
        for entry in lessons.students_of(session, lesson.id)
    ]
    return {**lessons.row(session, lesson), "students": students}


def _makeup_time(session: Session, offered: MakeupTime) -> dict:
    return {
        "id": str(offered.id),
        "start": offered.starts_at.strftime("%H:%M"),
        "minutes": offered.minutes,
        "teacher_name": session.get(Teacher, offered.teacher_id).name,
        "room": session.get(Room, offered.room_id).name,
    }


def _concert(session: Session, concert: Concert, program: list[dict]) -> dict:
    room = session.get(Room, concert.room_id)
    return {
        "id": str(concert.id),
        "date": concert.date,
        "start": concert.starts_at.strftime("%H:%M"),
        "minutes": concert.minutes,
        "room": room.name,
        "building": session.get(Building, room.building_id).name,
        "title": concert.title,
        "status": concert.status,
        "items": program,
    }


def _program(session: Session, concert: Concert) -> list[tuple[Student, dict]]:
    """Each entry as everyone who may see the concert sees it."""
    return [
        (
            student,
            {
                "student_name": student.name,
                "piece": item.piece,
                "teacher_name": session.get(Teacher, item.teacher_id).name,
            },
        )
        for item, student in concerts.items_of(session, concert.id)
    ]


def _office_concert(session: Session, concert: Concert) -> dict:
    program = [
        {
            **shown,
            # What the edit form is filled with.
            "student_id": str(student.id),
            "teacher_id": str(item.teacher_id),
            "photo_consent": student.photo_consent,
        }
        for (item, _), (student, shown) in zip(
            concerts.items_of(session, concert.id), _program(session, concert), strict=True
        )
    ]
    return {
        **_concert(session, concert, program),
        "started": lesson_rules.has_started(concert.date, concert.starts_at, clock.now()),
        "cancelled_lessons": [
            _lesson(session, lesson) for lesson in concerts.cancelled_for(session, concert.id)
        ],
    }


# --- the office --------------------------------------------------------------------------


@router.get("/concerts/options", dependencies=Office)
def options(session: SessionDep):
    """Halls, teachers, and the students who can be put into a program."""
    halls = session.execute(
        select(Room, Building.name)
        .join(Building, Building.id == Room.building_id)
        .where(Room.hall)
        .order_by(Building.name, Room.name)
    ).all()
    teachers = session.scalars(
        select(Teacher).where(Teacher.active).order_by(Teacher.name, Teacher.id)
    )
    theirs: dict[uuid.UUID, set[str]] = {}
    for student_id, teacher_id in session.execute(
        select(Enrolment.student_id, Enrolment.teacher_id).where(Enrolment.status == "active")
    ):
        theirs.setdefault(student_id, set()).add(str(teacher_id))
    students = session.execute(
        select(Student, Family.name)
        .join(Family, Family.id == Student.family_id)
        .where(Family.status == "active", Family.erased_at.is_(None))
        .order_by(Student.name, Student.id)
    ).all()
    return {
        "halls": [
            {"id": str(room.id), "name": room.name, "building": building}
            for room, building in halls
        ],
        "teachers": [{"id": str(t.id), "name": t.name} for t in teachers],
        "students": [
            {
                "id": str(student.id),
                "name": student.name,
                "family_name": family_name,
                "photo_consent": student.photo_consent,
                "teacher_ids": sorted(theirs.get(student.id, ())),
            }
            for student, family_name in students
        ],
    }


def _preview(session: Session, clashing: concerts.Clashing) -> dict:
    return {
        "lessons": [_lesson(session, lesson) for lesson in clashing.lessons],
        "makeup_times": [_makeup_time(session, t) for t in clashing.makeup_times],
    }


@router.post("/concerts/preview", dependencies=Office)
def preview(body: PlanBody, session: SessionDep):
    """Writes nothing."""
    return _preview(session, concerts.check(session, body.plan()))


@router.post("/concerts/{concert_id}/preview", dependencies=Office)
def preview_edit(concert_id: uuid.UUID, body: ProgramBody, session: SessionDep):
    """Writes nothing."""
    _, clashing = concerts.check_edit(session, concert_id, _items(body.items))
    return _preview(session, clashing)


@router.put("/concerts/{concert_id}", dependencies=Office)
def edit_concert(concert_id: uuid.UUID, body: EditBody, session: SessionDep):
    concert = concerts.edit_concert(
        session, concert_id, _items(body.items), body.title, body.cancel_lesson_ids
    )
    return _office_concert(session, concert)


@router.post("/concerts", status_code=201, dependencies=Office)
def plan_concert(body: ConcertBody, session: SessionDep):
    concert, _ = concerts.plan_concert(session, body.plan(), body.title, body.cancel_lesson_ids)
    return _office_concert(session, concert)


@router.post("/concerts/{concert_id}/cancel", dependencies=Office)
def cancel_concert(concert_id: uuid.UUID, session: SessionDep):
    """The answer lists the lessons that stay cancelled."""
    return _office_concert(session, concerts.cancel_concert(session, concert_id))


# --- reading -----------------------------------------------------------------------------


@router.get("/concerts")
def list_concerts(
    session: SessionDep, principal: Principal = Depends(require("office", "teacher"))
):
    """The office sees all; a teacher the coming ones they have an entry in."""
    query = select(Concert).order_by(Concert.date, Concert.starts_at, Concert.id)
    if principal.role != "teacher":
        return [_office_concert(session, concert) for concert in session.scalars(query)]
    query = query.where(
        Concert.date >= clock.today(),
        Concert.id.in_(
            select(ConcertItem.concert_id).where(ConcertItem.teacher_id == principal.id)
        ),
    )
    return [
        _concert(session, concert, [shown for _, shown in _program(session, concert)])
        for concert in session.scalars(query)
    ]


@router.get("/family/concerts")
def family_concerts(session: SessionDep, principal: Principal = Depends(require("parent"))):
    """The coming concerts in which a child of the family performs."""
    family = session.get(Family, principal.family_id) if principal.family_id else None
    if family is None or family.erased_at is not None:
        raise ApiError(404, "family_not_found", "No family for this account")
    mine = {student.id for student in joining.students_of(session, family.id)}
    query = (
        select(Concert)
        .where(
            Concert.date >= clock.today(),
            Concert.id.in_(
                select(ConcertItem.concert_id).where(ConcertItem.student_id.in_(mine))
            ),
        )
        .order_by(Concert.date, Concert.starts_at, Concert.id)
    )
    return [
        _concert(
            session,
            concert,
            [{**shown, "own": student.id in mine} for student, shown in _program(session, concert)],
        )
        for concert in session.scalars(query)
    ]
