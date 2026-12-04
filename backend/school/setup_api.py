"""Rooms, the school year, courses, prices and teachers."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row
from school import times, timetable
from school.models import (
    Availability,
    Building,
    Closure,
    Course,
    OpeningHours,
    Price,
    Room,
    SchoolYear,
    Teacher,
    TeacherCourse,
    Term,
)
from school.times import TimeOfDay

router = APIRouter()
staff = require("director", "office", "teacher")
office = require("director", "office")
director = require("director")

INSTRUMENTS = ("piano", "violin", "cello", "guitar", "flute", "drums", "singing")
INDIVIDUAL_MINUTES = (30, 45, 60)


class Hours(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start: TimeOfDay
    end: TimeOfDay


class BuildingIn(BaseModel):
    name: str = Field(min_length=1)


class RoomIn(BaseModel):
    building_id: str
    name: str = Field(min_length=1)
    capacity: int = Field(ge=1)
    has_piano: bool = False
    has_grand: bool = False
    is_drum: bool = False


def hours_out(item: Any) -> dict[str, Any]:
    return {**row(item), "start": times.text(item.start), "end": times.text(item.end)}


@router.get("/setup/buildings", dependencies=[Depends(staff)])
def buildings(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [
        {
            **row(b),
            "rooms": [
                row(r)
                for r in session.scalars(
                    select(Room).where(Room.building_id == b.id).order_by(Room.name)
                )
            ],
            "hours": [
                hours_out(h)
                for h in session.scalars(
                    select(OpeningHours)
                    .where(OpeningHours.building_id == b.id)
                    .order_by(OpeningHours.weekday)
                )
            ],
        }
        for b in session.scalars(select(Building).order_by(Building.name))
    ]


@router.post("/setup/buildings", status_code=201, dependencies=[Depends(office)])
def add_building(body: BuildingIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    building = Building(name=body.name)
    session.add(building)
    session.commit()
    return row(building)


@router.put("/setup/buildings/{building_id}/hours", dependencies=[Depends(office)])
def set_opening_hours(
    building_id: str, body: list[Hours], session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    found(session, Building, building_id)
    if any(h.start >= h.end for h in body):
        raise fail("end_before_start")
    session.execute(delete(OpeningHours).where(OpeningHours.building_id == building_id))
    items = [
        OpeningHours(building_id=building_id, weekday=h.weekday, start=h.start, end=h.end)
        for h in body
    ]
    session.add_all(items)
    session.commit()
    return [hours_out(i) for i in items]


def save_room(session: Session, room: Room, body: RoomIn) -> dict[str, Any]:
    found(session, Building, body.building_id)
    for key, value in body.model_dump().items():
        setattr(room, key, value)
    room.has_piano = body.has_piano or body.has_grand
    session.add(room)
    session.commit()
    return row(room)


@router.post("/setup/rooms", status_code=201, dependencies=[Depends(office)])
def add_room(body: RoomIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    return save_room(session, Room(), body)


@router.put("/setup/rooms/{room_id}", dependencies=[Depends(office)])
def change_room(
    room_id: str, body: RoomIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    return save_room(session, found(session, Room, room_id), body)


class YearIn(BaseModel):
    name: str = Field(min_length=1)
    term1_start: date
    term1_end: date
    term2_start: date
    term2_end: date


class ClosureIn(BaseModel):
    name: str = Field(min_length=1)
    kind: Literal["holiday", "break"] = "break"
    start: date
    end: date


def year_out(session: Session, year: SchoolYear) -> dict[str, Any]:
    terms = session.scalars(select(Term).where(Term.year_id == year.id).order_by(Term.number))
    closures = session.scalars(
        select(Closure).where(Closure.year_id == year.id).order_by(Closure.start)
    )
    return {**row(year), "terms": [row(t) for t in terms], "closures": [row(c) for c in closures]}


def announce_year(session: Session, year: SchoolYear) -> None:
    terms = session.scalars(select(Term).where(Term.year_id == year.id).order_by(Term.number))
    publish(
        session,
        "year.saved",
        {
            "id": year.id,
            "name": year.name,
            "terms": [
                {"id": t.id, "number": t.number, "start": str(t.start), "end": str(t.end)}
                for t in terms
            ],
        },
    )


def create_year(session: Session, body: YearIn, year_id: str | None = None) -> SchoolYear:
    """A new year already holds the Czech public holidays; the office adds the breaks."""
    if not body.term1_start < body.term1_end < body.term2_start < body.term2_end:
        raise fail("terms_out_of_order")
    if session.scalar(select(SchoolYear).where(SchoolYear.name == body.name)):
        raise fail("name_taken")
    year = SchoolYear(name=body.name, **({"id": year_id} if year_id else {}))
    session.add(year)
    session.flush()
    session.add_all(
        [
            Term(year_id=year.id, number=1, start=body.term1_start, end=body.term1_end),
            Term(year_id=year.id, number=2, start=body.term2_start, end=body.term2_end),
        ]
    )
    for calendar_year in range(body.term1_start.year, body.term2_end.year + 1):
        for day, name in sorted(times.czech_holidays(calendar_year).items()):
            if body.term1_start <= day <= body.term2_end:
                session.add(
                    Closure(year_id=year.id, name=name, kind="holiday", start=day, end=day)
                )
    session.flush()
    announce_year(session, year)
    return year


@router.get("/setup/years", dependencies=[Depends(staff)])
def years(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [year_out(session, y) for y in session.scalars(select(SchoolYear).order_by(
        SchoolYear.name))]


@router.post("/setup/years", status_code=201, dependencies=[Depends(office)])
def add_year(body: YearIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    year = create_year(session, body)
    session.commit()
    return year_out(session, year)


@router.post("/setup/years/{year_id}/closures", status_code=201, dependencies=[Depends(office)])
def add_closure(
    year_id: str, body: ClosureIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    found(session, SchoolYear, year_id)
    if body.end < body.start:
        raise fail("end_before_start")
    closure = Closure(year_id=year_id, **body.model_dump())
    session.add(closure)
    session.flush()
    timetable.calendar_changed(session, year_id)
    session.commit()
    return row(closure)


@router.delete("/setup/closures/{closure_id}", status_code=204, dependencies=[Depends(office)])
def remove_closure(closure_id: str, session: Session = Depends(get_session)) -> None:
    closure = found(session, Closure, closure_id)
    session.delete(closure)
    session.flush()
    timetable.calendar_changed(session, closure.year_id)
    session.commit()


class CourseIn(BaseModel):
    kind: Literal["individual", "group"]
    name_cs: str = Field(min_length=1)
    name_en: str = Field(min_length=1)
    instrument: str | None = None
    price_group: str | None = None
    minutes: int | None = Field(default=None, ge=15, le=180)
    size_limit: int | None = Field(default=None, ge=1)
    min_age: int | None = Field(default=None, ge=0)
    max_age: int | None = Field(default=None, ge=0)


def announce_course(session: Session, course: Course) -> None:
    publish(session, "course.saved", row(course))


def create_course(session: Session, body: CourseIn, course_id: str | None = None) -> Course:
    data = body.model_dump()
    if body.kind == "group":
        if None in (body.minutes, body.size_limit, body.min_age, body.max_age):
            raise fail("group_needs_limits")
        if body.min_age > body.max_age:  # type: ignore[operator]
            raise fail("end_before_start")
        data["instrument"] = None
    else:
        if body.instrument not in INSTRUMENTS:
            raise fail("unknown_instrument")
        data.update(minutes=None, size_limit=None, min_age=None, max_age=None)
        data["price_group"] = "individual"
    course = Course(**data, **({"id": course_id} if course_id else {}))
    if not course.price_group:
        course.price_group = body.name_en.lower()[:40]
    session.add(course)
    session.flush()
    announce_course(session, course)
    return course


@router.get("/setup/courses", dependencies=[Depends(staff)])
def courses(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [row(c) for c in session.scalars(select(Course).order_by(Course.kind, Course.name_cs))]


@router.post("/setup/courses", status_code=201, dependencies=[Depends(office)])
def add_course(body: CourseIn, session: Session = Depends(get_session)) -> dict[str, Any]:
    course = create_course(session, body)
    session.commit()
    return row(course)


class PriceIn(BaseModel):
    price_group: str
    minutes: int
    amount: int = Field(ge=0)


def set_price(session: Session, year_id: str, body: PriceIn) -> Price:
    query = select(Course).where(Course.price_group == body.price_group)
    course = session.scalars(query).first()
    allowed = INDIVIDUAL_MINUTES if body.price_group == "individual" else (
        (course.minutes,) if course else ()
    )
    if body.minutes not in allowed:
        raise fail("unknown_price")
    price = session.scalar(
        select(Price).where(
            Price.year_id == year_id,
            Price.price_group == body.price_group,
            Price.minutes == body.minutes,
        )
    ) or Price(year_id=year_id, price_group=body.price_group, minutes=body.minutes)
    price.amount = body.amount
    session.add(price)
    session.flush()
    publish(session, "price.saved", row(price))
    return price


@router.get("/setup/years/{year_id}/prices", dependencies=[Depends(office)])
def prices(year_id: str, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    query = select(Price).where(Price.year_id == year_id)
    return [row(p) for p in session.scalars(query.order_by(Price.price_group, Price.minutes))]


@router.put("/setup/years/{year_id}/prices", dependencies=[Depends(director)])
def put_price(
    year_id: str, body: PriceIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    found(session, SchoolYear, year_id)
    price = set_price(session, year_id, body)
    session.commit()
    return row(price)


class Teaches(BaseModel):
    course_id: str
    building_id: str


class TeacherHours(Hours):
    building_id: str


def own_or_office(principal: Principal, teacher_id: str) -> str:
    """ "me" means the signed-in teacher. A teacher reaches only their own record."""
    if teacher_id == "me":
        teacher_id = principal.id
    if principal.role == "teacher" and principal.id != teacher_id:
        raise fail("not_allowed", 403)
    return teacher_id


def teacher_out(session: Session, teacher: Teacher) -> dict[str, Any]:
    teaches = session.scalars(select(TeacherCourse).where(TeacherCourse.teacher_id == teacher.id))
    hours = session.scalars(
        select(Availability)
        .where(Availability.teacher_id == teacher.id)
        .order_by(Availability.weekday, Availability.start)
    )
    return {
        **row(teacher),
        "teaches": [{"course_id": t.course_id, "building_id": t.building_id} for t in teaches],
        "hours": [hours_out(h) for h in hours],
    }


@router.get("/teachers", dependencies=[Depends(office)])
def teachers(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    return [teacher_out(session, t) for t in session.scalars(select(Teacher).order_by(
        Teacher.name))]


@router.get("/teachers/{teacher_id}")
def one_teacher(
    teacher_id: str,
    principal: Principal = Depends(staff),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    teacher_id = own_or_office(principal, teacher_id)
    return teacher_out(session, found(session, Teacher, teacher_id))


@router.put("/teachers/{teacher_id}/courses", dependencies=[Depends(office)])
def set_teaches(
    teacher_id: str, body: list[Teaches], session: Session = Depends(get_session)
) -> dict[str, Any]:
    teacher = found(session, Teacher, teacher_id)
    session.execute(delete(TeacherCourse).where(TeacherCourse.teacher_id == teacher_id))
    for course_id, building_id in {(t.course_id, t.building_id) for t in body}:
        found(session, Course, course_id)
        found(session, Building, building_id)
        session.add(
            TeacherCourse(teacher_id=teacher_id, course_id=course_id, building_id=building_id)
        )
    session.commit()
    return teacher_out(session, teacher)


def save_hours(session: Session, teacher_id: str, body: list[TeacherHours]) -> None:
    for h in body:
        if h.start >= h.end:
            raise fail("end_before_start")
        opening = session.scalars(
            select(OpeningHours).where(
                OpeningHours.building_id == h.building_id, OpeningHours.weekday == h.weekday
            )
        )
        if not any(o.start <= h.start and h.end <= o.end for o in opening):
            raise fail("outside_opening_hours")
    session.execute(delete(Availability).where(Availability.teacher_id == teacher_id))
    session.add_all(
        Availability(
            teacher_id=teacher_id,
            building_id=h.building_id,
            weekday=h.weekday,
            start=h.start,
            end=h.end,
        )
        for h in body
    )


@router.put("/teachers/{teacher_id}/hours")
def set_hours(
    teacher_id: str,
    body: list[TeacherHours],
    principal: Principal = Depends(staff),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    teacher_id = own_or_office(principal, teacher_id)
    teacher = found(session, Teacher, teacher_id)
    save_hours(session, teacher_id, body)
    session.commit()
    return teacher_out(session, teacher)
