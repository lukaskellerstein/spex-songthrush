"""Families, their parents and students."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row
from school.models import Family, Parent, Student, Teacher

router = APIRouter()
office = require("director", "office")
parent_only = require("parent")


class ParentIn(BaseModel):
    id: str | None = None
    name: str = Field(min_length=1)
    email: str = Field(pattern=r"^\s*[^@\s]+@[^@\s]+\s*$")
    phone: str = ""


class StudentIn(BaseModel):
    id: str | None = None
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    birth_date: date
    photo_consent: bool | None = None


class FamilyIn(BaseModel):
    name: str = Field(min_length=1)
    language: Literal["cs", "en"] = "cs"
    parents: list[ParentIn] = Field(min_length=1, max_length=2)
    students: list[StudentIn] = []


def parents_of(session: Session, family_id: str) -> list[Parent]:
    query = select(Parent).where(Parent.family_id == family_id).order_by(Parent.email)
    return list(session.scalars(query))


def students_of(session: Session, family_id: str) -> list[Student]:
    query = select(Student).where(Student.family_id == family_id)
    return list(session.scalars(query.order_by(Student.birth_date, Student.first_name)))


def family_out(session: Session, family: Family) -> dict[str, Any]:
    return {
        **row(family),
        "parents": [row(p) for p in parents_of(session, family.id)],
        "students": [
            {**row(s), "birth_date": str(s.birth_date)} for s in students_of(session, family.id)
        ],
    }


def announce(session: Session, family: Family) -> None:
    """The whole family each time; other services keep their own copy of it."""
    session.flush()
    publish(
        session,
        "family.saved",
        {
            "id": family.id,
            "name": family.name,
            "language": family.language,
            "parents": [
                {"id": p.id, "name": p.name, "email": p.email, "phone": p.phone}
                for p in parents_of(session, family.id)
            ],
            "students": [
                {"id": s.id, "name": f"{s.first_name} {s.last_name}"}
                for s in students_of(session, family.id)
            ],
        },
    )


def check_email_free(session: Session, email: str, family_id: str) -> None:
    other = session.scalar(select(Parent).where(Parent.email == email))
    teacher = session.scalar(select(Teacher).where(Teacher.email == email))
    if teacher or (other and other.family_id != family_id):
        raise fail("email_taken")


def save_family(session: Session, family: Family, body: FamilyIn) -> Family:
    family.name, family.language = body.name, body.language
    session.add(family)
    session.flush()
    emails = [p.email.strip().lower() for p in body.parents]
    if len(set(emails)) != len(emails):
        raise fail("email_taken")
    current = {p.id: p for p in parents_of(session, family.id)}
    by_email = {p.email: p for p in current.values()}
    kept = set()
    for given, email in zip(body.parents, emails, strict=True):
        check_email_free(session, email, family.id)
        parent = current.get(given.id or "") or by_email.get(email) or Parent(family_id=family.id)
        parent.name, parent.email, parent.phone = given.name, email, given.phone.strip()
        session.add(parent)
        session.flush()
        kept.add(parent.id)
    for parent_id, parent in current.items():
        if parent_id not in kept:
            session.delete(parent)
    for child in body.students:
        student = session.get(Student, child.id) if child.id else None
        if student and student.family_id != family.id:
            raise fail("not_found", 404)
        student = student or Student(family_id=family.id)
        for key, value in child.model_dump(exclude={"id"}).items():
            setattr(student, key, value)
        session.add(student)
    announce(session, family)
    return family


@router.get("/families", dependencies=[Depends(office)])
def families(q: str = "", session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    found_ = [
        family_out(session, f) for f in session.scalars(select(Family).order_by(Family.name))
    ]
    needle = q.strip().lower()
    if not needle:
        return found_
    return [
        f
        for f in found_
        if needle
        in " ".join(
            [f["name"]]
            + [f"{p['name']} {p['email']}" for p in f["parents"]]
            + [f"{s['first_name']} {s['last_name']}" for s in f["students"]]
        ).lower()
    ]


@router.get("/families/{family_id}", dependencies=[Depends(office)])
def family(family_id: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    return family_out(session, found(session, Family, family_id))


@router.post("/families", status_code=201, dependencies=[Depends(office)])
def add_family(body: FamilyIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    saved = save_family(session, Family(), body)
    session.commit()
    return family_out(session, saved)


@router.put("/families/{family_id}", dependencies=[Depends(office)])
def change_family(
    family_id: str, body: FamilyIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    saved = save_family(session, found(session, Family, family_id), body)
    session.commit()
    return family_out(session, saved)


def own_family(session: Session, principal: Principal) -> Family:
    parent = session.get(Parent, principal.id)
    if parent is None:
        raise fail("not_found", 404)
    return found(session, Family, parent.family_id)


def own_student(session: Session, principal: Principal, student_id: str) -> Student:
    student = session.get(Student, student_id)
    if student is None or student.family_id != own_family(session, principal).id:
        raise fail("not_found", 404)
    return student


class ContactIn(BaseModel):
    id: str
    name: str = Field(min_length=1)
    phone: str = ""


class ConsentIn(BaseModel):
    id: str
    photo_consent: bool


class MyFamilyIn(BaseModel):
    language: Literal["cs", "en"]
    parents: list[ContactIn] = []
    students: list[ConsentIn] = []


@router.get("/my/family")
def my_family(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    return family_out(session, own_family(session, principal))


@router.put("/my/family")
def change_my_family(
    body: MyFamilyIn,
    principal: Principal = Depends(parent_only),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    mine = own_family(session, principal)
    mine.language = body.language
    for contact in body.parents:
        parent = session.get(Parent, contact.id)
        if parent is None or parent.family_id != mine.id:
            raise fail("not_found", 404)
        parent.name, parent.phone = contact.name, contact.phone.strip()
    for consent in body.students:
        own_student(session, principal, consent.id).photo_consent = consent.photo_consent
    announce(session, mine)
    session.commit()
    return family_out(session, mine)
