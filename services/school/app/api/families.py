"""Families, their contacts and students (FR-005, FR-006)."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import publish
from app.db.models import Contact, Family, Student
from common.api import Email, Language, Name, Text, Tx, get_or_404, row
from common.auth import Identity, require
from common.web import conflict, not_found

router = APIRouter()


class ContactIn(BaseModel):
    name: Name
    email: Email
    phone: str = Field("", max_length=40)


class FamilyIn(BaseModel):
    language: Language = "cs"
    # One or two parent addresses, each able to sign in.
    contacts: list[ContactIn] = Field(min_length=1, max_length=2)


class StudentIn(BaseModel):
    name: Name
    birth_date: date
    plays: Text = ""


class NewStudent(StudentIn):
    family_id: uuid.UUID


def own_family(session: Session, ident: uuid.UUID, identity: Identity) -> Family:
    """A parent reaches only their own family; others look as if they do not exist."""
    if identity.role == "parent" and str(ident) != identity.family_id:
        raise not_found()
    return get_or_404(session, Family, ident)


def describe(session: Session, family: Family) -> dict[str, Any]:
    contacts = session.scalars(
        select(Contact).where(Contact.family_id == family.id).order_by(Contact.email)
    )
    students = session.scalars(
        select(Student).where(Student.family_id == family.id).order_by(Student.birth_date)
    )
    return row(family) | {
        "contacts": [row(c) for c in contacts],
        "students": [row(s) for s in students],
    }


def set_contacts(session: Session, family: Family, contacts: list[ContactIn]) -> None:
    emails = [c.email for c in contacts]
    taken = session.scalar(
        select(Contact).where(Contact.email.in_(emails), Contact.family_id != family.id)
    )
    if taken or len(set(emails)) != len(emails):
        raise conflict("email_in_use")
    session.execute(delete(Contact).where(Contact.family_id == family.id))
    for contact in contacts:
        session.add(Contact(family_id=family.id, **contact.model_dump()))
    session.flush()


def create_family(session: Session, body: FamilyIn) -> Family:
    family = Family(language=body.language)
    session.add(family)
    session.flush()
    set_contacts(session, family, body.contacts)
    return family


@router.get("/families")
def families(session: Tx, _: Identity = Depends(require("office"))) -> list[dict[str, Any]]:
    found = session.scalars(select(Family).where(Family.erased_at.is_(None)))
    return [describe(session, f) for f in found]


@router.get("/families/{ident}")
def family(
    ident: uuid.UUID, session: Tx, identity: Identity = Depends(require("office", "parent"))
) -> dict[str, Any]:
    return describe(session, own_family(session, ident, identity))


@router.post("/families", status_code=201)
def create(body: FamilyIn, session: Tx, _: Identity = Depends(require("office"))) -> dict[str, Any]:
    family = create_family(session, body)
    publish.family_changed(session, family)
    return describe(session, family)


@router.put("/families/{ident}")
def change(
    ident: uuid.UUID,
    body: FamilyIn,
    session: Tx,
    identity: Identity = Depends(require("office", "parent")),
) -> dict[str, Any]:
    family = own_family(session, ident, identity)
    family.language = body.language
    set_contacts(session, family, body.contacts)
    publish.family_changed(session, family)
    return describe(session, family)


@router.post("/students", status_code=201)
def add_student(
    body: NewStudent, session: Tx, _: Identity = Depends(require("office"))
) -> dict[str, Any]:
    family = get_or_404(session, Family, body.family_id)
    student = Student(**body.model_dump())
    session.add(student)
    publish.family_changed(session, family)
    return row(student)


@router.put("/students/{ident}")
def change_student(
    ident: uuid.UUID,
    body: StudentIn,
    session: Tx,
    _: Identity = Depends(require("office")),
) -> dict[str, Any]:
    student = get_or_404(session, Student, ident)
    for key, value in body.model_dump().items():
        setattr(student, key, value)
    publish.family_changed(session, get_or_404(session, Family, student.family_id))
    return row(student)
