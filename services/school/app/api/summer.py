"""The summer course for the office, parents and the teacher (specs/003-summer-course)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import summer, timetable
from app.db.models import (
    Contact,
    Family,
    Student,
    SummerBooking,
    SummerCourse,
    SummerSession,
)
from app.domain import summer as rules
from app.domain.timetable import age_on
from common import clock
from common.api import Name, Text, Tx, get_or_404, row
from common.auth import Identity, require
from common.web import ApiError, conflict, not_found

router = APIRouter()
office = require("office")
parent = require("parent")
teacher = require("teacher")


class CourseIn(BaseModel):
    name_cs: Name
    name_en: Name
    description_cs: Text = ""
    description_en: Text = ""
    first_day: date
    start: time = time(9)
    minutes: int = Field(180, ge=30, le=480)
    room_id: uuid.UUID | None = None  # the hall, unless said otherwise
    teacher_id: uuid.UUID | None = None
    min_age: int = Field(7, ge=0, le=99)
    max_age: int = Field(12, ge=0, le=99)
    min_children: int = Field(6, ge=1, le=100)
    max_children: int = Field(12, ge=1, le=100)
    price: int | None = Field(None, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def in_order(self) -> "CourseIn":
        if self.min_age > self.max_age or self.min_children > self.max_children:
            raise ValueError("the smaller limit comes first")
        return self


class CourseChange(BaseModel):
    name_cs: Name | None = None
    name_en: Name | None = None
    description_cs: Text | None = None
    description_en: Text | None = None
    first_day: date | None = None
    start: time | None = None
    minutes: int | None = Field(None, ge=30, le=480)
    room_id: uuid.UUID | None = None
    teacher_id: uuid.UUID | None = None
    min_age: int | None = Field(None, ge=0, le=99)
    max_age: int | None = Field(None, ge=0, le=99)
    min_children: int | None = Field(None, ge=1, le=100)
    max_children: int | None = Field(None, ge=1, le=100)
    price: int | None = Field(None, gt=0, le=1_000_000)


class PublishIn(BaseModel):
    accept_warnings: bool = False


class CancelIn(BaseModel):
    confirm_bookings: int = Field(ge=0)


class BookingIn(BaseModel):
    student_id: uuid.UUID | None = None
    child_name: Name | None = None
    birth_date: date | None = None
    photo_consent: bool = False  # no answer is no

    @model_validator(mode="after")
    def one_child(self) -> "BookingIn":
        if self.student_id is None and (self.child_name is None or self.birth_date is None):
            raise ValueError("a child of the family, or a name and a birth date")
        return self


def offer(session: Session, course: SummerCourse) -> dict[str, Any]:
    """What anybody may see of a course: nothing about people."""
    free = course.max_children - summer.places_taken(session, course.id)
    return {
        "id": course.id,
        "name_cs": course.name_cs,
        "name_en": course.name_en,
        "description_cs": course.description_cs,
        "description_en": course.description_en,
        "first_day": course.first_day,
        "last_day": summer.last_day(course),
        "start": f"{course.start:%H:%M}",
        "end": summer.ends(course),
        "min_age": course.min_age,
        "max_age": course.max_age,
        "min_children": course.min_children,
        "price": course.price,
        "free": max(free, 0),
        "decide_on": course.first_day - rules.DECIDED_BEFORE,
        "state": course.state,
        "open": rules.booking_open(course.state, course.first_day, course.start, clock.now()),
    }


def on_sale(session: Session) -> list[dict[str, Any]]:
    query = (
        select(SummerCourse).where(SummerCourse.state != "draft").order_by(SummerCourse.first_day)
    )
    return [
        offer(session, c) for c in session.scalars(query) if summer.last_day(c) >= clock.today()
    ]


def _summary(session: Session, course: SummerCourse) -> dict[str, Any]:
    booked = [b for b in summer.bookings_of(session, course.id) if b.state == "booked"]
    return row(course) | {
        "last_day": summer.last_day(course),
        "booked": len(booked),
        "paid": sum(b.amount or 0 for b in booked),
        "families": len({b.family_id for b in booked}),
        "decide_on": course.first_day - rules.DECIDED_BEFORE,
        "decision_pending": course.state == "published"
        and clock.now() >= rules.decide_at(course.first_day, course.start),
        "started": clock.now() >= rules.starts_at(course.first_day, course.start),
    }


def _contacts(session: Session, family_id: uuid.UUID) -> list[dict[str, str]]:
    query = select(Contact).where(Contact.family_id == family_id).order_by(Contact.email)
    return [{"name": c.name, "email": c.email, "phone": c.phone} for c in session.scalars(query)]


def _children(session: Session, course: SummerCourse, states: tuple[str, ...]) -> list:
    query = (
        select(SummerBooking, Student)
        .join(Student, Student.id == SummerBooking.student_id)
        .where(SummerBooking.course_id == course.id, SummerBooking.state.in_(states))
        .order_by(Student.name, SummerBooking.id)
    )
    return list(session.execute(query).all())


@router.get("/summer/courses", dependencies=[Depends(office)])
def courses(session: Tx) -> list[dict[str, Any]]:
    query = select(SummerCourse).order_by(SummerCourse.first_day.desc())
    return [_summary(session, c) for c in session.scalars(query)]


@router.post("/summer/courses", status_code=201, dependencies=[Depends(office)])
def add(body: CourseIn, session: Tx) -> dict[str, Any]:
    return _summary(session, summer.create(session, body.model_dump()))


@router.patch("/summer/courses/{ident}", dependencies=[Depends(office)])
def change(ident: uuid.UUID, body: CourseChange, session: Tx) -> dict[str, Any]:
    course = get_or_404(session, SummerCourse, ident)
    values = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    summer.change(session, course, values)
    return _summary(session, course)


@router.post("/summer/courses/{ident}/publish", dependencies=[Depends(office)])
def publish(ident: uuid.UUID, body: PublishIn, session: Tx) -> dict[str, Any]:
    course = get_or_404(session, SummerCourse, ident)
    summer.publish_course(session, course, body.accept_warnings)
    return _summary(session, course)


@router.post("/summer/courses/{ident}/cancel")
def cancel(
    ident: uuid.UUID, body: CancelIn, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    timetable.lock(session)
    course = get_or_404(session, SummerCourse, ident)
    if course.state == "cancelled":
        raise conflict("course_cancelled")
    if clock.now() >= rules.starts_at(course.first_day, course.start):
        raise conflict("already_started")
    booked = _summary(session, course)["booked"]
    if booked != body.confirm_bookings:
        raise conflict("changed")
    summer.cancel(session, course, "school", identity.account_id)
    return _summary(session, course)


@router.get("/summer/courses/{ident}", dependencies=[Depends(office)])
def course_detail(ident: uuid.UUID, session: Tx) -> dict[str, Any]:
    course = get_or_404(session, SummerCourse, ident)
    states = ("booked", "given_up", "cancelled", "refused")
    return _summary(session, course) | {
        "bookings": [
            {
                "id": booking.id,
                "child": student.name,
                "age": age_on(student.birth_date, course.first_day),
                "photo_consent": student.photo_consent,
                "contacts": _contacts(session, booking.family_id),
                "state": booking.state,
                "amount": booking.amount,
                "paid_at": booking.paid_at,
            }
            for booking, student in _children(session, course, states)
        ]
    }


@router.get("/my/summer-teaching")
def teaching(session: Tx, identity: Identity = Depends(teacher)) -> list[dict[str, Any]]:
    """Who is coming: names and how to reach the parents, nothing about money."""
    own = select(SummerSession.course_id).where(
        SummerSession.teacher_id == uuid.UUID(identity.teacher_id)
    )
    query = select(SummerCourse).where(SummerCourse.id.in_(own)).order_by(SummerCourse.first_day)
    return [
        {
            "id": course.id,
            "name_cs": course.name_cs,
            "first_day": course.first_day,
            "last_day": summer.last_day(course),
            "start": f"{course.start:%H:%M}",
            "end": summer.ends(course),
            "state": course.state,
            "children": [
                {
                    "id": booking.id,
                    "name": student.name,
                    "contacts": [
                        {"email": c["email"], "phone": c["phone"]}
                        for c in _contacts(session, booking.family_id)
                    ],
                }
                for booking, student in _children(session, course, ("booked",))
            ],
        }
        for course in session.scalars(query)
        if summer.last_day(course) >= clock.today()
    ]


def _family(session: Session, identity: Identity) -> Family:
    return get_or_404(session, Family, uuid.UUID(identity.family_id))


@router.get("/my/summer")
def mine(session: Tx, identity: Identity = Depends(parent)) -> dict[str, Any]:
    family = _family(session, identity)
    children = session.scalars(
        select(Student).where(Student.family_id == family.id).order_by(Student.birth_date)
    )
    query = (
        select(SummerBooking, SummerCourse, Student.name)
        .join(SummerCourse, SummerCourse.id == SummerBooking.course_id)
        .join(Student, Student.id == SummerBooking.student_id)
        .where(SummerBooking.family_id == family.id)
        .order_by(SummerCourse.first_day, Student.name)
    )
    now = clock.now()
    bookings = []
    for booking, course, child in session.execute(query):
        live_hold = booking.state == "held" and booking.hold_until and booking.hold_until > now
        if booking.state == "lapsed" or (booking.state == "held" and not live_hold):
            continue
        bookings.append(
            {
                "id": booking.id,
                "course_id": course.id,
                "child": child,
                "name_cs": course.name_cs,
                "name_en": course.name_en,
                "first_day": course.first_day,
                "state": booking.state,
                "amount": booking.amount,
                "price": course.price,
                "can_give_up": rules.can_give_up(
                    booking.state, course.first_day, course.start, now
                ),
                "decide_on": course.first_day - rules.DECIDED_BEFORE,
            }
        )
    return {
        "children": [{"id": s.id, "name": s.name, "birth_date": s.birth_date} for s in children],
        "bookings": bookings,
    }


@router.post("/summer/courses/{ident}/bookings", status_code=201)
def book(
    ident: uuid.UUID, body: BookingIn, session: Tx, identity: Identity = Depends(parent)
) -> dict[str, Any]:
    """Holds the place; it is booked when the card payment succeeds."""
    course = get_or_404(session, SummerCourse, ident)
    if body.birth_date and body.birth_date >= clock.today():
        raise ApiError(400, "invalid_input", fields=["birth_date"])
    booking = summer.hold(session, course, _family(session, identity), **body.model_dump())
    return {"booking_id": booking.id, "hold_until": booking.hold_until}


@router.post("/summer/bookings/{ident}/give-up")
def give_up(ident: uuid.UUID, session: Tx, identity: Identity = Depends(parent)) -> dict[str, bool]:
    booking = get_or_404(session, SummerBooking, ident)
    if str(booking.family_id) != identity.family_id:
        raise not_found()
    summer.give_up(session, booking, identity.account_id)
    return {"given_up": True}
