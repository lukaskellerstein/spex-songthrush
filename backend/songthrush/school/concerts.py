"""Student concerts: the office plans one with its program, which books the hall and the
program's teachers and students. The school cancels the lessons that clash."""

from datetime import date as Day
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock
from songthrush.common.db import get_db
from songthrush.common.fields import Clock
from songthrush.school import attendance, planning
from songthrush.school.models import (
    Application,
    Building,
    Concert,
    ConcertItem,
    Family,
    FreeTime,
    Lesson,
    LessonStudent,
    Room,
    SchoolYear,
    Staff,
    Student,
)

router = APIRouter(prefix="/api/school")
office = APIRouter(prefix="/concerts", dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my/concerts")

Piece = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ItemData(BaseModel):
    student_id: int
    piece: Piece
    teacher_id: str


class ConcertData(BaseModel):
    date: Day
    start: Clock
    end: Clock
    room_id: int  # the hall
    program: list[ItemData] = Field(min_length=1, max_length=200)  # in the order played

    @model_validator(mode="after")
    def in_order(self) -> "ConcertData":
        if self.end <= self.start:
            raise ValueError("ends before it starts")
        return self


class ItemView(BaseModel):
    student_id: int
    student: str
    piece: str
    teacher_id: str
    teacher: str


class OfficeItem(ItemView):
    photo: bool  # the answer to concert photos


class ConcertHead(BaseModel):
    id: int
    date: Day
    start: str
    end: str
    building: str
    room: str


class ConcertView(ConcertHead):
    room_id: int
    program: list[OfficeItem]


class MyConcert(ConcertHead):
    program: list[ItemView]  # only the parent's own children


def _head(db: Session, concert: Concert) -> dict:
    room = db.get(Room, concert.room_id)
    assert room is not None
    building = db.get(Building, room.building_id)
    assert building is not None
    keys = ("id", "date", "start", "end")
    values = {key: getattr(concert, key) for key in keys}
    return {**values, "building": building.name, "room": room.name}


def _program(db: Session, concert: Concert) -> list[tuple[Student, OfficeItem]]:
    found = []
    for item in planning.program_of(db, concert.id):
        student = db.get(Student, item.student_id)
        teacher = db.get(Staff, item.teacher_id)
        assert student is not None and teacher is not None
        view = OfficeItem(
            student_id=student.id,
            student=student.name,
            piece=item.piece,
            teacher_id=teacher.id,
            teacher=teacher.name,
            photo=student.photo,
        )
        found.append((student, view))
    return found


def _view(db: Session, concert: Concert) -> ConcertView:
    program = [view for _, view in _program(db, concert)]
    return ConcertView(**_head(db, concert), room_id=concert.room_id, program=program)


def _all(db: Session) -> list[Concert]:
    return list(db.scalars(select(Concert).order_by(Concert.date, Concert.start, Concert.id)))


def cancel_clashing(db: Session) -> None:
    """Cancel, as cancelled by the school, every planned lesson that clashes with a concert
    and has not begun, and tell the parents. Safe to run again. Callers commit."""
    db.flush()
    coming = select(Concert).where(Concert.date >= planning.today())
    for concert in db.scalars(coming.order_by(Concert.date, Concert.id)):
        parts = planning.concert_parts(db, concert)
        lessons = select(Lesson).where(Lesson.date == concert.date, Lesson.status == "planned")
        for lesson in db.scalars(lessons.order_by(Lesson.start, Lesson.id)).all():
            if planning.moment(lesson.date, lesson.start) <= clock.now():
                continue
            wanted = planning.dated(db, lesson)
            if not any(planning.clash(db, wanted, part) for part in parts):
                continue
            lesson.status = "cancelled_school"
            rows = select(LessonStudent).where(LessonStudent.lesson_id == lesson.id)
            for row in db.scalars(rows):
                attendance.tell_cancelled(db, lesson, row.student_id)
        db.flush()


def _book(db: Session, concert: Concert) -> None:
    """Refuse what clashes with something that cannot give way: another concert or a trial
    lesson. Free times for make-up lessons in the booked time are withdrawn."""
    parts = planning.concert_parts(db, concert)

    def first_clash(other: planning.Busy) -> str | None:
        return next((rule for part in parts if (rule := planning.clash(db, part, other))), None)

    others = select(Concert).where(Concert.date == concert.date, Concert.id != concert.id)
    for other_concert in db.scalars(others):
        for other in planning.concert_parts(db, other_concert):
            if rule := first_clash(other):
                raise HTTPException(409, rule)
    trials = select(Application).where(
        Application.status.in_(planning.OPEN), Application.trial_date == concert.date
    )
    if any(first_clash(planning.trial_busy(row)) for row in db.scalars(trials)):
        raise HTTPException(409, "trial_there")
    for time in db.scalars(select(FreeTime).where(FreeTime.date == concert.date)).all():
        if first_clash(planning.offered_time(time)):
            db.delete(time)


@office.get("")
def list_concerts(db: Session = Depends(get_db)) -> list[ConcertView]:
    return [_view(db, concert) for concert in _all(db)]


@office.post("", status_code=201)
def add_concert(body: ConcertData, db: Session = Depends(get_db)) -> ConcertView:
    # No lesson, booking or trial is planned while the concert takes its place.
    for year in db.scalars(select(SchoolYear.year).order_by(SchoolYear.year)).all():
        planning.lock_year(db, year)
    if planning.moment(body.date, body.start) <= clock.now():
        raise HTTPException(422, "past")
    if db.get(Room, body.room_id) is None:
        raise HTTPException(422, "invalid")
    for item in body.program:
        teacher = db.get(Staff, item.teacher_id)
        if teacher is None or teacher.role != "teacher" or not teacher.active:
            raise HTTPException(422, "invalid")
        if db.get(Student, item.student_id) is None:
            raise HTTPException(422, "invalid")
    concert = Concert(date=body.date, start=body.start, end=body.end, room_id=body.room_id)
    db.add(concert)
    db.flush()
    for position, item in enumerate(body.program):
        db.add(ConcertItem(concert_id=concert.id, position=position, **item.model_dump()))
    db.flush()
    _book(db, concert)
    cancel_clashing(db)
    db.commit()
    return _view(db, concert)


@mine.get("")
def my_concerts(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[MyConcert]:
    """The concerts from today on in which a child of the parent plays."""
    children = set(
        db.scalars(
            select(Student.id)
            .join(Family, Family.id == Student.family_id)
            .where(Family.account_id == principal.id)
        )
    )
    found = []
    for concert in _all(db):
        if concert.date < planning.today():
            continue
        program = [
            ItemView(**view.model_dump(exclude={"photo"}))
            for student, view in _program(db, concert)
            if student.id in children
        ]
        if program:
            found.append(MyConcert(**_head(db, concert), program=program))
    return found


router.include_router(office)
router.include_router(mine)
