"""Teachers: their subjects and the hours they can teach in each building.

A teacher is a teacher account. Identity tells school about every staff account.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.common.fields import Clock, Phone
from songthrush.school.models import Building, GroupCourse, Instrument, Staff

router = APIRouter(prefix="/api/school")
office = APIRouter(dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my")


class Span(BaseModel):
    building_id: int
    weekday: int = Field(ge=0, le=6)  # 0 is Monday
    start: Clock
    end: Clock

    @model_validator(mode="after")
    def in_order(self) -> "Span":
        if self.end <= self.start:
            raise ValueError("ends before it starts")
        return self


class HoursData(BaseModel):
    hours: list[Span]


class TeacherData(BaseModel):
    phone: Phone
    instruments: list[int]
    groups: list[int]


class TeacherView(TeacherData):
    id: str  # the account id
    email: str
    name: str
    active: bool
    hours: list[Span]


class Opening(BaseModel):
    weekday: int
    opens: str
    closes: str


class BuildingHours(BaseModel):
    id: int
    name: str
    hours: list[Opening]


class Teaching(BaseModel):
    teacher: TeacherView
    buildings: list[BuildingHours]


def new_staff(account_id: str) -> Staff:
    return Staff(id=account_id, phone="", instruments=[], groups=[], hours=[])


def on_account_saved(db: Session, event_id: str, data: dict[str, Any]) -> None:
    row = db.get(Staff, data["id"]) or new_staff(data["id"])
    row.email, row.name = data["email"], data["name"]
    row.role, row.active = data["role"], data["active"]
    db.add(row)


def _view(row: Staff) -> TeacherView:
    return TeacherView.model_validate(row, from_attributes=True)


def _teacher(db: Session, account_id: str) -> Staff:
    row = db.get(Staff, account_id)
    if row is None or row.role != "teacher":
        raise HTTPException(404, "not_found")
    return row


def _save_hours(db: Session, row: Staff, spans: list[Span]) -> TeacherView:
    if len({(s.building_id, s.weekday) for s in spans}) != len(spans):
        raise HTTPException(422, "invalid")
    for span in spans:
        building = db.get(Building, span.building_id)
        if building is None or not any(
            h["weekday"] == span.weekday and h["opens"] <= span.start and span.end <= h["closes"]
            for h in building.hours
        ):
            raise HTTPException(422, "hours_outside")
    ordered = sorted(spans, key=lambda s: (s.weekday, s.start, s.building_id))
    row.hours = [s.model_dump() for s in ordered]
    db.commit()
    return _view(row)


@office.get("/teachers")
def list_teachers(db: Session = Depends(get_db)) -> list[TeacherView]:
    query = select(Staff).where(Staff.role == "teacher").order_by(Staff.name, Staff.email)
    return [_view(row) for row in db.scalars(query)]


@office.put("/teachers/{account_id}")
def change_teacher(
    account_id: str, body: TeacherData, db: Session = Depends(get_db)
) -> TeacherView:
    row = _teacher(db, account_id)
    known_instruments = set(db.scalars(select(Instrument.id)))
    known_groups = set(db.scalars(select(GroupCourse.id)))
    if not (set(body.instruments) <= known_instruments and set(body.groups) <= known_groups):
        raise HTTPException(422, "invalid")
    row.phone = body.phone
    row.instruments = sorted(set(body.instruments))
    row.groups = sorted(set(body.groups))
    db.commit()
    return _view(row)


@office.put("/teachers/{account_id}/hours")
def change_hours(account_id: str, body: HoursData, db: Session = Depends(get_db)) -> TeacherView:
    return _save_hours(db, _teacher(db, account_id), body.hours)


@mine.get("/teaching")
def my_teaching(
    principal: auth.Principal = Depends(auth.require("teacher")), db: Session = Depends(get_db)
) -> Teaching:
    buildings = db.scalars(select(Building).order_by(Building.name))
    return Teaching(
        teacher=_view(_teacher(db, principal.id)),
        buildings=[BuildingHours.model_validate(b, from_attributes=True) for b in buildings],
    )


@mine.put("/hours")
def my_hours(
    body: HoursData,
    principal: auth.Principal = Depends(auth.require("teacher")),
    db: Session = Depends(get_db),
) -> TeacherView:
    return _save_hours(db, _teacher(db, principal.id), body.hours)


router.include_router(office)
router.include_router(mine)
