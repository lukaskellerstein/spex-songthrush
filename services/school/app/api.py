"""The school API, served behind /api/school (AD-2). Every endpoint declares its access."""

import uuid
from collections import defaultdict
from datetime import date, time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush_common.auth import Principal, require
from songthrush_common.db import SessionDep, advisory_xact_lock
from songthrush_common.errors import ApiError

from . import rules, timetable
from .models import (
    Availability,
    Building,
    Course,
    OpeningHours,
    Price,
    Room,
    SchoolBreak,
    SchoolYear,
    Teacher,
    Term,
)

router = APIRouter()

# "office" admits the director.
Office = [Depends(require("office"))]
Read = [Depends(require("office", "teacher"))]
Director = [Depends(require("director"))]


# --- request bodies ----------------------------------------------------------------------


def _name(value: str) -> str:
    value = value.strip()
    if not value or "\x00" in value:
        raise ValueError("a name is required")
    return value


def _wall_clock(value: time) -> time:
    if value.tzinfo is not None or value.second or value.microsecond:
        raise ValueError("a time of day in whole minutes")
    return value


Name = Annotated[str, Field(max_length=200), AfterValidator(_name)]
WallClock = Annotated[time, AfterValidator(_wall_clock)]
Weekday = Annotated[int, Field(ge=0, le=6)]
Amount = Annotated[int, Field(ge=1, le=10_000_000, strict=True)]  # whole CZK
Age = Annotated[int, Field(ge=0, le=120)]
Instrument = Literal["piano", "violin", "cello", "guitar", "flute", "drums", "singing"]


class TermDates(BaseModel):
    start: date
    end: date


class YearBody(BaseModel):
    name: Name
    terms: list[TermDates] = Field(min_length=2, max_length=2)


class BreakBody(BaseModel):
    name: Name
    start: date
    end: date


class NewBuilding(BaseModel):
    name: Name


class HoursBody(BaseModel):
    weekday: Weekday
    opens: WallClock
    closes: WallClock


class BuildingBody(BaseModel):
    name: Name
    # More than seven is possible only with a weekday twice, which is `hours_invalid`.
    hours: list[HoursBody] = Field(max_length=50)


class RoomBody(BaseModel):
    name: Name
    capacity: int = Field(ge=1, le=10_000)
    piano: bool = False
    grand_piano: bool = False
    drum_kit: bool = False
    hall: bool = False


class CourseBody(BaseModel):
    name_cs: Name
    name_en: Name
    minutes: int = Field(ge=1, le=600)
    size_limit: int | None = Field(ge=1, le=10_000)
    min_age: Age | None
    max_age: Age | None


class IndividualPrices(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minutes_30: Amount | None = Field(None, alias="30")
    minutes_45: Amount | None = Field(None, alias="45")
    minutes_60: Amount | None = Field(None, alias="60")

    def by_minutes(self) -> dict[int, int | None]:
        return {30: self.minutes_30, 45: self.minutes_45, 60: self.minutes_60}


class PricesBody(BaseModel):
    individual: IndividualPrices
    groups: dict[uuid.UUID, Amount | None] = Field(max_length=100)


class InstrumentsBody(BaseModel):
    instruments: list[Instrument] = Field(max_length=50)


class SlotBody(BaseModel):
    building_id: uuid.UUID
    weekday: Weekday
    start: WallClock = Field(alias="from")
    end: WallClock = Field(alias="to")


class AvailabilityBody(BaseModel):
    availability: list[SlotBody] = Field(max_length=200)


# --- helpers -----------------------------------------------------------------------------


def _hhmm(value: time) -> str:
    return value.strftime("%H:%M")


def _flush(session: Session, error: ApiError) -> None:
    """Flush, turning a uniqueness violation (a duplicate name) into `error`."""
    try:
        session.flush()
    except IntegrityError:
        raise error from None


def _found(session: Session, model, key: uuid.UUID, code: str, lock: bool = False):
    found = session.get(model, key, with_for_update=True if lock else None)
    if found is None:
        raise ApiError(404, code, f"No such {model.__name__}")
    return found


def _hours_by_building(session: Session) -> dict[uuid.UUID, dict[int, tuple[time, time]]]:
    hours: dict = defaultdict(dict)
    for row in session.scalars(select(OpeningHours)):
        hours[row.building_id][row.weekday] = (row.opens, row.closes)
    return hours


# --- school years ------------------------------------------------------------------------


def _terms(session: Session, year_id: uuid.UUID) -> list[Term]:
    return list(session.scalars(select(Term).where(Term.year_id == year_id).order_by(Term.number)))


def _breaks(session: Session, year_id: uuid.UUID) -> list[SchoolBreak]:
    return list(
        session.scalars(
            select(SchoolBreak)
            .where(SchoolBreak.year_id == year_id)
            .order_by(SchoolBreak.starts_on, SchoolBreak.ends_on, SchoolBreak.name)
        )
    )


def _year_row(session: Session, year: SchoolYear) -> dict:
    """A year with its breaks; teaching dates are computed here, never stored."""
    breaks = _breaks(session, year.id)
    free = [(b.starts_on, b.ends_on) for b in breaks]
    weekdays = rules.teaching_weekdays(session.scalars(select(OpeningHours.weekday).distinct()))
    return {
        "id": str(year.id),
        "name": year.name,
        "terms": [
            {
                "id": str(term.id),
                "number": term.number,
                "start": term.starts_on,
                "end": term.ends_on,
                "teaching_dates": rules.teaching_dates(
                    term.starts_on, term.ends_on, free, weekdays
                ),
                "holidays": rules.holidays_between(term.starts_on, term.ends_on),
            }
            for term in _terms(session, year.id)
        ],
        "breaks": [
            {"id": str(b.id), "name": b.name, "start": b.starts_on, "end": b.ends_on}
            for b in breaks
        ],
    }


def _sync_lessons(session: Session, year_id: uuid.UUID) -> None:
    """Lessons and events follow a change of the year's calendar or prices."""
    from . import lessons  # it builds on this module's helpers

    lessons.sync_year(session, year_id)


def _lock_years(session: Session) -> None:
    """One change of the calendar at a time, so the overlap and break checks hold."""
    advisory_xact_lock(session, "school:years")


def _year_exists() -> ApiError:
    return ApiError(409, "year_exists", "A school year with this name exists")


def _checked_terms(
    session: Session, body: YearBody, year_id: uuid.UUID | None = None
) -> list[tuple[date, date]]:
    terms = [(term.start, term.end) for term in body.terms]
    if not rules.terms_valid(terms):
        raise ApiError(422, "terms_invalid", "The terms are reversed, overlap or are too long")
    other_years = SchoolYear.id != year_id if year_id else True
    if session.scalar(select(SchoolYear.id).where(SchoolYear.name == body.name, other_years)):
        raise _year_exists()
    span = (terms[0][0], terms[1][1])
    others: dict[uuid.UUID, list[Term]] = defaultdict(list)
    for term in session.scalars(select(Term).order_by(Term.number)):
        if term.year_id != year_id:
            others[term.year_id].append(term)
    if any(rules.ranges_overlap(span, (t[0].starts_on, t[-1].ends_on)) for t in others.values()):
        raise ApiError(409, "year_overlap", "The year overlaps another school year")
    return terms


@router.get("/years", dependencies=Read)
def list_years(session: SessionDep):
    years = session.scalars(
        select(SchoolYear)
        .join(Term, (Term.year_id == SchoolYear.id) & (Term.number == 1))
        .order_by(Term.starts_on)
    )
    return [_year_row(session, year) for year in years]


@router.post("/years", status_code=201, dependencies=Office)
def create_year(body: YearBody, session: SessionDep):
    timetable.lock(session)  # always before the years lock
    _lock_years(session)
    terms = _checked_terms(session, body)
    year = SchoolYear(name=body.name)
    session.add(year)
    _flush(session, _year_exists())
    for number, (start, end) in enumerate(terms, start=1):
        session.add(Term(year_id=year.id, number=number, starts_on=start, ends_on=end))
    session.flush()
    from . import lessons  # as in _sync_lessons: not at import time

    lessons.publish_terms(session)
    return _year_row(session, year)


@router.put("/years/{year_id}", dependencies=Office)
def update_year(year_id: uuid.UUID, body: YearBody, session: SessionDep):
    timetable.lock(session)  # always before the years lock
    _lock_years(session)
    year = _found(session, SchoolYear, year_id, "year_not_found")
    terms = _checked_terms(session, body, year.id)
    span = (terms[0][0], terms[1][1])
    if not all(
        rules.break_valid((b.starts_on, b.ends_on), span) for b in _breaks(session, year.id)
    ):
        raise ApiError(422, "break_invalid", "A break would fall outside the year")
    year.name = body.name
    # Term ids stay: later work refers to them.
    for term, (start, end) in zip(_terms(session, year.id), terms, strict=True):
        term.starts_on, term.ends_on = start, end
    _flush(session, _year_exists())
    _sync_lessons(session, year.id)
    return _year_row(session, year)


@router.post("/years/{year_id}/breaks", status_code=201, dependencies=Office)
def add_break(year_id: uuid.UUID, body: BreakBody, session: SessionDep):
    timetable.lock(session)
    _lock_years(session)
    year = _found(session, SchoolYear, year_id, "year_not_found")
    first, second = _terms(session, year.id)
    if not rules.break_valid((body.start, body.end), (first.starts_on, second.ends_on)):
        raise ApiError(422, "break_invalid", "The break is reversed or outside the year")
    overlapping = session.scalar(
        select(SchoolBreak.id)
        .where(
            SchoolBreak.year_id == year.id,
            SchoolBreak.starts_on <= body.end,
            SchoolBreak.ends_on >= body.start,
        )
        .limit(1)
    )
    if overlapping:
        raise ApiError(409, "break_overlap", "It overlaps a break of the year")
    session.add(
        SchoolBreak(year_id=year.id, name=body.name, starts_on=body.start, ends_on=body.end)
    )
    session.flush()
    from . import joining, makeups  # as in _sync_lessons: not at import time

    makeups.withdraw_times(session, body.start, body.end, None)
    joining.cancel_trials_ahead(session, body.start, body.end)
    _sync_lessons(session, year.id)
    return _year_row(session, year)


@router.delete("/years/{year_id}/breaks/{break_id}", status_code=204, dependencies=Office)
def delete_break(year_id: uuid.UUID, break_id: uuid.UUID, session: SessionDep):
    timetable.lock(session)
    _lock_years(session)
    school_break = _found(session, SchoolBreak, break_id, "break_not_found")
    if school_break.year_id != year_id:
        raise ApiError(404, "break_not_found", "No such break in this year")
    session.delete(school_break)
    session.flush()
    _sync_lessons(session, year_id)


# --- buildings and rooms -----------------------------------------------------------------


def _name_taken() -> ApiError:
    return ApiError(409, "name_taken", "The name is already used")


def _room_row(room: Room) -> dict:
    return {
        "id": str(room.id),
        "building_id": str(room.building_id),
        "name": room.name,
        "capacity": room.capacity,
        "piano": room.piano,
        "grand_piano": room.grand_piano,
        "drum_kit": room.drum_kit,
        "hall": room.hall,
    }


def _building_row(session: Session, building: Building) -> dict:
    hours = session.scalars(
        select(OpeningHours)
        .where(OpeningHours.building_id == building.id)
        .order_by(OpeningHours.weekday)
    )
    rooms = session.scalars(
        select(Room).where(Room.building_id == building.id).order_by(Room.name)
    )
    return {
        "id": str(building.id),
        "name": building.name,
        "hours": [
            {"weekday": h.weekday, "opens": _hhmm(h.opens), "closes": _hhmm(h.closes)}
            for h in hours
        ],
        "rooms": [_room_row(room) for room in rooms],
    }


@router.get("/buildings", dependencies=Read)
def list_buildings(session: SessionDep):
    buildings = session.scalars(select(Building).order_by(Building.name))
    return [_building_row(session, building) for building in buildings]


@router.post("/buildings", status_code=201, dependencies=Office)
def create_building(body: NewBuilding, session: SessionDep):
    building = Building(name=body.name)
    session.add(building)
    _flush(session, _name_taken())
    return _building_row(session, building)


@router.put("/buildings/{building_id}", dependencies=Office)
def update_building(building_id: uuid.UUID, body: BuildingBody, session: SessionDep):
    """Name and the whole opening hours. Availability outside new hours is kept; hours
    that no longer hold a booked lesson are refused."""
    from . import edits  # as in _sync_lessons: not at import time

    with edits.guarded(session):
        building = _found(session, Building, building_id, "building_not_found", lock=True)
        if not rules.hours_valid([(h.weekday, h.opens, h.closes) for h in body.hours]):
            raise ApiError(
                422, "hours_invalid", "Opening hours are reversed or a weekday is twice"
            )
        building.name = body.name
        _flush(session, _name_taken())
        session.execute(delete(OpeningHours).where(OpeningHours.building_id == building.id))
        session.add_all(
            OpeningHours(
                building_id=building.id, weekday=h.weekday, opens=h.opens, closes=h.closes
            )
            for h in body.hours
        )
    return _building_row(session, building)


@router.post("/buildings/{building_id}/rooms", status_code=201, dependencies=Office)
def create_room(building_id: uuid.UUID, body: RoomBody, session: SessionDep):
    building = _found(session, Building, building_id, "building_not_found")
    room = Room(building_id=building.id, **body.model_dump())
    session.add(room)
    _flush(session, _name_taken())
    return _room_row(room)


@router.put("/rooms/{room_id}", dependencies=Office)
def update_room(room_id: uuid.UUID, body: RoomBody, session: SessionDep):
    from . import edits  # as in _sync_lessons: not at import time

    with edits.guarded(session):
        room = _found(session, Room, room_id, "room_not_found", lock=True)
        for field, value in body.model_dump().items():
            setattr(room, field, value)
        _flush(session, _name_taken())
    return _room_row(room)


# --- courses -----------------------------------------------------------------------------


def _course_row(course: Course) -> dict:
    return {
        "id": str(course.id),
        "kind": course.kind,
        "instrument": course.instrument,
        "minutes": course.minutes,
        "name_cs": course.name_cs,
        "name_en": course.name_en,
        "size_limit": course.size_limit,
        "min_age": course.min_age,
        "max_age": course.max_age,
    }


def _courses(session: Session) -> list[Course]:
    return list(session.scalars(select(Course).order_by(Course.position)))


@router.get("/courses", dependencies=Office)
def list_courses(session: SessionDep):
    return [_course_row(course) for course in _courses(session)]


@router.put("/courses/{course_id}", dependencies=Office)
def update_course(course_id: uuid.UUID, body: CourseBody, session: SessionDep):
    """Group courses only: the individual ones are fixed."""
    from . import edits  # as in _sync_lessons: not at import time

    with edits.guarded(session):
        course = session.get(Course, course_id, with_for_update=True)
        if course is None or course.kind != "group":
            raise ApiError(404, "course_not_found", "No such group course")
        if not rules.age_range_valid(body.min_age, body.max_age):
            raise ApiError(422, "course_invalid", "The youngest age is above the oldest")
        for field, value in body.model_dump().items():
            setattr(course, field, value)
    return _course_row(course)


# --- prices ------------------------------------------------------------------------------


def _price_table(session: Session, year_id: uuid.UUID) -> dict:
    amounts = dict(
        session.execute(
            select(Price.course_id, Price.amount).where(Price.year_id == year_id)
        ).all()
    )
    courses = _courses(session)
    individual: dict[str, int | None] = {str(m): None for m in rules.LESSON_MINUTES}
    for course in courses:
        # Written by length only, so all instruments of a length agree.
        if course.kind == "individual" and course.id in amounts:
            individual[str(course.minutes)] = amounts[course.id]
    return {
        "individual": individual,
        "groups": {str(c.id): amounts.get(c.id) for c in courses if c.kind == "group"},
    }


def _replace_prices(session: Session, year_id: uuid.UUID, amounts: dict[uuid.UUID, int]) -> None:
    session.execute(delete(Price).where(Price.year_id == year_id))
    session.add_all(
        Price(year_id=year_id, course_id=course_id, amount=amount)
        for course_id, amount in amounts.items()
    )
    session.flush()


@router.get("/years/{year_id}/prices", dependencies=Office)
def get_prices(year_id: uuid.UUID, session: SessionDep):
    _found(session, SchoolYear, year_id, "year_not_found")
    return _price_table(session, year_id)


@router.put("/years/{year_id}/prices", dependencies=Director)
def set_prices(year_id: uuid.UUID, body: PricesBody, session: SessionDep):
    """Replaces all prices of the year; what is null or missing is "not set"."""
    timetable.lock(session)  # first: the events of the year's enrolments follow
    _found(session, SchoolYear, year_id, "year_not_found", lock=True)
    courses = _courses(session)
    groups = {c.id for c in courses if c.kind == "group"}
    if set(body.groups) - groups:
        raise ApiError(404, "course_not_found", "No such group course")
    by_minutes = body.individual.by_minutes()
    amounts = {c.id: by_minutes.get(c.minutes) for c in courses if c.kind == "individual"}
    amounts.update(body.groups)
    _replace_prices(session, year_id, {k: v for k, v in amounts.items() if v is not None})
    _sync_lessons(session, year_id)
    return _price_table(session, year_id)


@router.post("/years/{year_id}/prices/copy", dependencies=Director)
def copy_prices(year_id: uuid.UUID, session: SessionDep):
    """Take over the prices of the latest earlier year that has any."""
    timetable.lock(session)
    _found(session, SchoolYear, year_id, "year_not_found", lock=True)
    own_start = _terms(session, year_id)[0].starts_on
    previous = session.scalar(
        select(Term.year_id)
        .where(
            Term.number == 1,
            Term.starts_on < own_start,
            Term.year_id.in_(select(Price.year_id)),
        )
        .order_by(Term.starts_on.desc())
        .limit(1)
    )
    if previous is None:
        raise ApiError(409, "no_previous_prices", "No earlier year has prices")
    amounts = dict(
        session.execute(
            select(Price.course_id, Price.amount).where(Price.year_id == previous)
        ).all()
    )
    _replace_prices(session, year_id, amounts)
    _sync_lessons(session, year_id)
    return _price_table(session, year_id)


# --- teachers ----------------------------------------------------------------------------


def _teacher_row(session: Session, teacher: Teacher, hours: dict) -> dict:
    slots = session.scalars(
        select(Availability)
        .where(Availability.teacher_id == teacher.id)
        .order_by(Availability.weekday, Availability.starts_at, Availability.building_id)
    )
    return {
        "id": str(teacher.id),
        "name": teacher.name,
        "email": teacher.email,
        "active": teacher.active,
        "instruments": teacher.instruments,
        "availability": [
            {
                "building_id": str(s.building_id),
                "weekday": s.weekday,
                "from": _hhmm(s.starts_at),
                "to": _hhmm(s.ends_at),
                # Opening hours may have shrunk since this was saved.
                "outside_hours": not rules.within_hours(
                    hours.get(s.building_id, {}), s.weekday, s.starts_at, s.ends_at
                ),
            }
            for s in slots
        ],
    }


@router.get("/teachers", dependencies=Office)
def list_teachers(session: SessionDep):
    hours = _hours_by_building(session)
    teachers = session.scalars(select(Teacher).order_by(Teacher.name, Teacher.email))
    return [_teacher_row(session, teacher, hours) for teacher in teachers]


@router.get("/teachers/me")
def my_profile(session: SessionDep, principal: Principal = Depends(require("teacher"))):
    teacher = _found(session, Teacher, principal.id, "teacher_not_found")
    return _teacher_row(session, teacher, _hours_by_building(session))


@router.put("/teachers/{teacher_id}/instruments", dependencies=Office)
def set_instruments(teacher_id: uuid.UUID, body: InstrumentsBody, session: SessionDep):
    teacher = _found(session, Teacher, teacher_id, "teacher_not_found", lock=True)
    teacher.instruments = [code for code in rules.INSTRUMENTS if code in body.instruments]
    session.flush()
    return _teacher_row(session, teacher, _hours_by_building(session))


@router.put("/teachers/{teacher_id}/availability")
def set_availability(
    teacher_id: uuid.UUID,
    body: AvailabilityBody,
    session: SessionDep,
    principal: Principal = Depends(require("office", "teacher")),
):
    """Replaces the whole list. A teacher may change only their own."""
    if principal.role == "teacher" and principal.id != teacher_id:
        raise ApiError(403, "forbidden", "Not allowed")
    teacher = _found(session, Teacher, teacher_id, "teacher_not_found", lock=True)
    wanted = {slot.building_id for slot in body.availability}
    if wanted - set(session.scalars(select(Building.id))):
        raise ApiError(404, "building_not_found", "No such building")
    hours = _hours_by_building(session)
    if problem := rules.availability_problem(body.availability, hours):
        raise ApiError(422, problem, "The availability cannot be saved")
    session.execute(delete(Availability).where(Availability.teacher_id == teacher.id))
    session.add_all(
        Availability(
            teacher_id=teacher.id,
            building_id=slot.building_id,
            weekday=slot.weekday,
            starts_at=slot.start,
            ends_at=slot.end,
        )
        for slot in body.availability
    )
    session.flush()
    return _teacher_row(session, teacher, hours)
