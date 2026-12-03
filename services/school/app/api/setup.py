"""The school's own data: buildings, rooms, years, courses, teachers (FR-007 to FR-010)."""

import uuid
from datetime import date, time
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import calendar_changes, publish
from app.db.models import (
    INSTRUMENTS,
    Availability,
    Building,
    ClosedDay,
    Course,
    Lesson,
    OpeningHours,
    Room,
    SchoolYear,
    Teacher,
    Term,
)
from common.api import Email, Name, resource
from common.auth import Identity
from common.web import conflict

router = APIRouter()
EVERYONE_STAFF = ("office", "teacher")


class BuildingIn(BaseModel):
    name: Name


class OpeningHoursIn(BaseModel):
    building_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    opens: time
    closes: time


class RoomIn(BaseModel):
    building_id: uuid.UUID
    name: Name
    capacity: int = Field(ge=1, le=500)
    has_piano: bool = False
    has_grand: bool = False
    is_drum_room: bool = False
    is_hall: bool = False


class SchoolYearIn(BaseModel):
    label: Name


class TermIn(BaseModel):
    school_year_id: uuid.UUID
    number: Literal[1, 2]
    first_day: date
    last_day: date


class ClosedDayIn(BaseModel):
    school_year_id: uuid.UUID
    day: date
    kind: Literal["holiday", "break"]
    name_cs: Name
    name_en: Name


class CourseIn(BaseModel):
    kind: Literal["individual", "group"]
    instrument: str | None = None
    level: int | None = Field(None, ge=1, le=10)
    name_cs: Name
    name_en: Name
    minutes: int = Field(ge=15, le=240)

    @model_validator(mode="after")
    def individual_rules(self):
        if self.kind == "individual":
            if self.instrument not in INSTRUMENTS or self.minutes not in (30, 45, 60):
                raise ValueError("an individual lesson needs an instrument and 30, 45 or 60 min")
        return self


class TeacherIn(BaseModel):
    name: Name
    email: Email
    phone: str = Field("", max_length=40)
    active: bool = True


class AvailabilityIn(BaseModel):
    teacher_id: uuid.UUID
    building_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    starts: time
    ends: time


def no_overlapping_terms(session: Session, term: Term, _: Identity) -> None:
    others = (
        session.scalars(select(Term).where(Term.id != term.id))
        if term.id
        else (session.scalars(select(Term)))
    )
    for other in others:
        if term.first_day <= other.last_day and other.first_day <= term.last_day:
            raise conflict("terms_overlap")


def lessons_stay_inside_the_term(session: Session, term: Term, identity: Identity) -> None:
    no_overlapping_terms(session, term, identity)
    if not term.id:
        return
    outside = select(Lesson.id).where(
        Lesson.term_id == term.id, (Lesson.day < term.first_day) | (Lesson.day > term.last_day)
    )
    if session.scalar(outside.limit(1)):
        raise conflict("term_has_lessons")


def closed_day_added(session: Session, day: ClosedDay, identity: Identity) -> None:
    lessons = calendar_changes.on_day(session, day.day)
    calendar_changes.apply(session, lessons, identity.account_id)


def hours_changed(session: Session, hours: OpeningHours, identity: Identity) -> None:
    calendar_changes.apply_opening_hours(
        session, hours.building_id, hours.weekday, identity.account_id
    )


resource(router, "/buildings", Building, BuildingIn, order=Building.name)
resource(
    router,
    "/opening-hours",
    OpeningHours,
    OpeningHoursIn,
    changed=hours_changed,
    removed=hours_changed,
    order=OpeningHours.weekday,
)
resource(router, "/rooms", Room, RoomIn, order=Room.name)
resource(router, "/years", SchoolYear, SchoolYearIn, order=SchoolYear.label)
resource(
    router,
    "/terms",
    Term,
    TermIn,
    check=lessons_stay_inside_the_term,
    changed=lambda s, t, _: publish.term_changed(s, t),
    order=Term.first_day,
)
resource(
    router,
    "/closed-days",
    ClosedDay,
    ClosedDayIn,
    changed=closed_day_added,
    order=ClosedDay.day,
)
resource(
    router,
    "/courses",
    Course,
    CourseIn,
    changed=lambda s, c, _: publish.course_changed(s, c),
    order=Course.name_cs,
)
resource(
    router,
    "/teachers",
    Teacher,
    TeacherIn,
    read=("office",),
    changed=lambda s, t, _: publish.teacher_changed(s, t),
    order=Teacher.name,
)
resource(router, "/availability", Availability, AvailabilityIn, order=Availability.weekday)
