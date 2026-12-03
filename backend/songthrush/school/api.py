"""The school setup: buildings and rooms, school years, instruments and group courses."""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import Base, get_db
from songthrush.common.fields import Clock, Name
from songthrush.school import calendar, concerts, planning
from songthrush.school.models import Building, GroupCourse, Instrument, Room, SchoolYear

router = APIRouter(prefix="/api/school", dependencies=[Depends(auth.require("office"))])


class Hours(BaseModel):
    weekday: int = Field(ge=0, le=6)  # 0 is Monday
    opens: Clock
    closes: Clock

    @model_validator(mode="after")
    def in_order(self) -> "Hours":
        if self.closes <= self.opens:
            raise ValueError("closes before it opens")
        return self


class BuildingData(BaseModel):
    name: Name
    hours: list[Hours] = []

    @model_validator(mode="after")
    def one_per_weekday(self) -> "BuildingData":
        if len({h.weekday for h in self.hours}) != len(self.hours):
            raise ValueError("a weekday twice")
        self.hours.sort(key=lambda h: h.weekday)
        return self


class RoomData(BaseModel):
    name: Name
    piano: bool = False
    grand_piano: bool = False
    drum_room: bool = False
    size: int = Field(ge=1, le=1000)

    @model_validator(mode="after")
    def grand_is_a_piano(self) -> "RoomData":
        self.piano = self.piano or self.grand_piano
        return self


class RoomView(RoomData):
    id: int


class BuildingView(BuildingData):
    id: int
    rooms: list[RoomView]


class Break(BaseModel):
    name: Name
    start: date
    end: date


class YearData(BaseModel):
    term1_start: date
    term1_end: date
    term2_start: date
    term2_end: date
    breaks: list[Break] = []

    @model_validator(mode="after")
    def dates_in_order(self) -> "YearData":
        if not self.term1_start <= self.term1_end < self.term2_start <= self.term2_end:
            raise ValueError("the terms are out of order")
        if self.term2_end.year != self.term1_start.year + 1:
            raise ValueError("a school year ends in the next calendar year")
        for pause in self.breaks:
            if not self.term1_start <= pause.start <= pause.end <= self.term2_end:
                raise ValueError("a break is out of order or outside the school year")
        self.breaks.sort(key=lambda pause: pause.start)
        return self


class Holiday(BaseModel):
    date: date
    name: str


class YearView(YearData):
    year: int
    label: str
    holidays: list[Holiday]
    teaching_days: list[date]


class InstrumentData(BaseModel):
    name: Name
    # The room its lessons need. None: keep what it was, which is any room for a new one.
    needs: Literal["none", "piano", "drums"] | None = None


class InstrumentView(InstrumentData):
    id: int


class GroupData(BaseModel):
    name: Name
    kind: Literal["theory", "songbirds", "ensemble"]  # which price it has
    level: int | None = Field(default=None, ge=1, le=20)
    min_age: int = Field(ge=0, le=120)
    max_age: int = Field(ge=0, le=120)
    size_limit: int = Field(ge=1, le=1000)
    length_minutes: int = Field(ge=15, le=240)

    @model_validator(mode="after")
    def ages_in_order(self) -> "GroupData":
        if self.max_age < self.min_age:
            raise ValueError("the age range is out of order")
        return self


class GroupView(GroupData):
    id: int


class Courses(BaseModel):
    instruments: list[InstrumentView]
    lengths: list[int]
    groups: list[GroupView]


def _found[Row: Base](db: Session, model: type[Row], key: int) -> Row:
    row = db.get(model, key)
    if row is None:
        raise HTTPException(404, "not_found")
    return row


def _save(db: Session, row: Base, values: dict[str, Any], taken: str = "name_taken") -> None:
    for key, value in values.items():
        setattr(row, key, value)
    db.add(row)
    try:
        db.commit()
    except IntegrityError as error:
        raise HTTPException(409, taken) from error


def _room(room: Room) -> RoomView:
    return RoomView.model_validate(room, from_attributes=True)


def _building(db: Session, building: Building) -> BuildingView:
    rooms = db.scalars(select(Room).where(Room.building_id == building.id).order_by(Room.name))
    return BuildingView(
        id=building.id,
        name=building.name,
        hours=[Hours(**h) for h in building.hours],
        rooms=[_room(room) for room in rooms],
    )


@router.get("/buildings")
def list_buildings(db: Session = Depends(get_db)) -> list[BuildingView]:
    return [_building(db, b) for b in db.scalars(select(Building).order_by(Building.name))]


@router.post("/buildings", status_code=201)
def add_building(body: BuildingData, db: Session = Depends(get_db)) -> BuildingView:
    building = Building()
    _save(db, building, body.model_dump())
    return _building(db, building)


@router.put("/buildings/{building_id}")
def change_building(
    building_id: int, body: BuildingData, db: Session = Depends(get_db)
) -> BuildingView:
    building = _found(db, Building, building_id)
    _save(db, building, body.model_dump())
    return _building(db, building)


@router.post("/buildings/{building_id}/rooms", status_code=201)
def add_room(building_id: int, body: RoomData, db: Session = Depends(get_db)) -> RoomView:
    _found(db, Building, building_id)
    room = Room(building_id=building_id)
    _save(db, room, body.model_dump())
    return _room(room)


@router.put("/rooms/{room_id}")
def change_room(room_id: int, body: RoomData, db: Session = Depends(get_db)) -> RoomView:
    room = _found(db, Room, room_id)
    _save(db, room, body.model_dump())
    return _room(room)


def _year(row: SchoolYear) -> YearView:
    return YearView(
        year=row.year,
        label=f"{row.year}/{(row.year + 1) % 100:02d}",
        term1_start=row.term1_start,
        term1_end=row.term1_end,
        term2_start=row.term2_start,
        term2_end=row.term2_end,
        breaks=[Break.model_validate(pause) for pause in row.breaks],
        holidays=[Holiday(date=d, name=n) for d, n in calendar.holidays_of(row).items()],
        teaching_days=calendar.teaching_days(row),
    )


def _year_values(body: YearData) -> dict[str, Any]:
    return {**body.model_dump(), "breaks": [p.model_dump(mode="json") for p in body.breaks]}


@router.get("/years")
def list_years(db: Session = Depends(get_db)) -> list[YearView]:
    return [_year(row) for row in db.scalars(select(SchoolYear).order_by(SchoolYear.year))]


@router.get("/years/{year}")
def one_year(year: int, db: Session = Depends(get_db)) -> YearView:
    return _year(_found(db, SchoolYear, year))


@router.post("/years", status_code=201)
def add_year(body: YearData, db: Session = Depends(get_db)) -> YearView:
    row = SchoolYear(year=body.term1_start.year)
    _save(db, row, _year_values(body), taken="year_exists")
    return _year(row)


@router.put("/years/{year}")
def change_year(year: int, body: YearData, db: Session = Depends(get_db)) -> YearView:
    row = _found(db, SchoolYear, year)
    if body.term1_start.year != year:
        raise HTTPException(422, "invalid")
    planning.lock_year(db, year)
    for key, value in _year_values(body).items():
        setattr(row, key, value)
    planning.calendar_changed(db, row)
    concerts.cancel_clashing(db)
    db.commit()
    return _year(row)


@router.get("/courses")
def courses(db: Session = Depends(get_db)) -> Courses:
    instruments = db.scalars(select(Instrument).order_by(Instrument.name))
    groups = db.scalars(select(GroupCourse).order_by(GroupCourse.name))
    return Courses(
        instruments=[InstrumentView.model_validate(i, from_attributes=True) for i in instruments],
        lengths=list(planning.LENGTHS),
        groups=[GroupView.model_validate(g, from_attributes=True) for g in groups],
    )


@router.post("/instruments", status_code=201)
def add_instrument(body: InstrumentData, db: Session = Depends(get_db)) -> InstrumentView:
    row = Instrument()
    _save(db, row, body.model_dump(exclude_none=True))
    return InstrumentView.model_validate(row, from_attributes=True)


@router.put("/instruments/{instrument_id}")
def change_instrument(
    instrument_id: int, body: InstrumentData, db: Session = Depends(get_db)
) -> InstrumentView:
    row = _found(db, Instrument, instrument_id)
    _save(db, row, body.model_dump(exclude_none=True))
    return InstrumentView.model_validate(row, from_attributes=True)


@router.post("/groups", status_code=201)
def add_group(body: GroupData, db: Session = Depends(get_db)) -> GroupView:
    row = GroupCourse()
    _save(db, row, body.model_dump())
    return GroupView.model_validate(row, from_attributes=True)


@router.put("/groups/{group_id}")
def change_group(group_id: int, body: GroupData, db: Session = Depends(get_db)) -> GroupView:
    row = _found(db, GroupCourse, group_id)
    _save(db, row, body.model_dump())
    return GroupView.model_validate(row, from_attributes=True)
