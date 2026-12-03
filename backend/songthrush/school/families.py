"""Families and their students. The office keeps them; a parent sees their own."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.common import auth, events
from songthrush.common.db import get_db
from songthrush.common.fields import ACCOUNT_REQUESTED, FAMILY_SAVED, Email, Name, Phone
from songthrush.school import leaving, planning
from songthrush.school.models import Family, Place, Staff, Student, WeeklyLesson

router = APIRouter(prefix="/api/school")
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my")


class StudentData(BaseModel):
    id: int | None = None  # none: a new student
    name: Name
    birth_date: date
    photo: bool | None = None  # none: keep the answer, which is no for a new student

    @field_validator("birth_date")
    @classmethod
    def born(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("born in the future")
        return value


class FamilyData(BaseModel):
    email: Email  # the sign-in email
    name: Name  # of the person to contact
    phone: Phone
    language: Literal["cs", "en"]
    left_on: date | None = None
    students: list[StudentData] = Field(min_length=1)


class StudentView(BaseModel):
    id: int
    name: str
    birth_date: date
    photo: bool


class FamilyView(BaseModel):
    id: int
    email: str
    name: str
    phone: str
    language: str
    left_on: date | None
    students: list[StudentView]


class Photo(BaseModel):
    photo: bool


def _view(db: Session, family: Family) -> FamilyView:
    students = db.scalars(
        select(Student).where(Student.family_id == family.id).order_by(Student.id)
    )
    return FamilyView(
        id=family.id,
        email=family.email,
        name=family.name,
        phone=family.phone,
        language=family.language,
        left_on=family.left_on,
        students=[StudentView.model_validate(s, from_attributes=True) for s in students],
    )


def new_account_id() -> str:
    return str(uuid.uuid4())


def _free_places(db: Session, family: Family) -> None:
    """The family leaves: the waiting lists show the places of its students."""
    query = (
        select(WeeklyLesson)
        .join(Place, Place.weekly_id == WeeklyLesson.id)
        .join(Student, Student.id == Place.student_id)
        .where(Student.family_id == family.id)
    )
    for weekly in db.scalars(query):
        planning.free(db, weekly)


def save_family(db: Session, family: Family, body: FamilyData) -> None:
    """Save a new or changed family, ask identity for its parent account and tell messages
    how to reach it. Callers commit."""
    email = body.email.lower()
    taken = db.scalar(select(Staff.id).where(Staff.email == email)) or db.scalar(
        select(Family.id).where(Family.email == email, Family.account_id != family.account_id)
    )
    if taken:
        raise HTTPException(409, "email_taken")
    account_changed = (family.email, family.name) != (email, body.name)
    family.email = email
    family.name = body.name
    family.phone = body.phone
    family.language = body.language
    leaves = family.left_on is None and body.left_on is not None and family.id is not None
    family.left_on = body.left_on
    db.add(family)
    db.flush()
    if leaves:
        _free_places(db, family)
    present = {s.id: s for s in db.scalars(select(Student).where(Student.family_id == family.id))}
    for data in body.students:
        if data.id is None:
            student = Student(family_id=family.id, photo=False)
            db.add(student)
        elif data.id in present:
            student = present[data.id]
        else:
            raise HTTPException(422, "invalid")
        student.name = data.name
        student.birth_date = data.birth_date
        if data.photo is not None:
            student.photo = data.photo
    if account_changed:
        request = {"account_id": family.account_id, "email": email, "name": family.name}
        events.publish(db, ACCOUNT_REQUESTED, {**request, "role": "parent"})
    keys = ("account_id", "email", "name", "phone", "language")
    events.publish(db, FAMILY_SAVED, {key: getattr(family, key) for key in keys})
    leaving.sync(db, family)


def _save(db: Session, family: Family, body: FamilyData) -> FamilyView:
    try:
        save_family(db, family, body)
        db.commit()
    except IntegrityError as error:
        raise HTTPException(409, "email_taken") from error
    return _view(db, family)


@office.get("/families")
def list_families(db: Session = Depends(get_db)) -> list[FamilyView]:
    return [_view(db, f) for f in db.scalars(select(Family).order_by(Family.name, Family.id))]


@office.post("/families", status_code=201)
def add_family(body: FamilyData, db: Session = Depends(get_db)) -> FamilyView:
    return _save(db, Family(account_id=new_account_id()), body)


@office.put("/families/{family_id}")
def change_family(family_id: int, body: FamilyData, db: Session = Depends(get_db)) -> FamilyView:
    family = db.get(Family, family_id)
    if family is None:
        raise HTTPException(404, "not_found")
    return _save(db, family, body)


def _own(db: Session, principal: auth.Principal) -> Family:
    family = db.scalar(select(Family).where(Family.account_id == principal.id))
    if family is None:
        raise HTTPException(404, "not_found")
    return family


@mine.get("/family")
def my_family(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> FamilyView:
    return _view(db, _own(db, principal))


@mine.put("/students/{student_id}/photo")
def answer_photo(
    student_id: int,
    body: Photo,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> FamilyView:
    family = _own(db, principal)
    student = db.get(Student, student_id)
    if student is None or student.family_id != family.id:
        raise HTTPException(404, "not_found")
    student.photo = body.photo
    db.commit()
    return _view(db, family)


router.include_router(office)
router.include_router(mine)
