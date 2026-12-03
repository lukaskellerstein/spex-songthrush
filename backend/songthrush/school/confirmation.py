"""Before a term, current students confirm that they go on."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import get_db
from songthrush.school import planning, timetable
from songthrush.school.models import (
    Application,
    ConfirmationAnswer,
    ConfirmationRound,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

router = APIRouter(prefix="/api/school")
office = APIRouter(prefix="/confirmation", dependencies=[Depends(auth.require("office"))])
mine = APIRouter(prefix="/my/confirmations")


class Opening(BaseModel):
    last_date: date


class NextTerm(BaseModel):
    year: int
    term: int
    starts_on: date


class AskedPlace(BaseModel):
    student: str
    family: str
    course: str
    weekday: int
    start: str
    teacher: str
    answer: Literal["confirmed", "declined", "released"] | None  # none: not answered yet
    first_waiting: str | None  # who is first for a place that became free


class RoundView(BaseModel):
    year: int
    term: int
    last_date: date
    open: bool
    places: list[AskedPlace]


class Overview(BaseModel):
    next: NextTerm | None  # the term that confirmation can be opened for
    round: RoundView | None  # the latest one whose term is not over


class MyPlace(BaseModel):
    id: int
    student: str
    course: str
    weekday: int
    start: str
    end: str
    teacher: str
    building: str
    room: str
    year: int
    term: int
    last_date: date
    answer: Literal["confirmed", "declined"] | None


def _next_term(db: Session) -> NextTerm | None:
    """The first term that has not begun and that follows a term of the school."""
    years = {y.year: y for y in db.scalars(select(SchoolYear))}
    coming = [
        NextTerm(year=year.year, term=term, starts_on=planning.term_span(year, term)[0])
        for year in years.values()
        for term in (1, 2)
        if (term == 2 or year.year - 1 in years)
        and planning.term_span(year, term)[0] > planning.today()
    ]
    return min(coming, key=lambda one: one.starts_on, default=None)


def _round_of(db: Session, year: int, term: int) -> ConfirmationRound | None:
    return db.scalar(
        select(ConfirmationRound).where(
            ConfirmationRound.year == year, ConfirmationRound.term == term
        )
    )


def _latest(db: Session) -> ConfirmationRound | None:
    query = select(ConfirmationRound).order_by(
        ConfirmationRound.year.desc(), ConfirmationRound.term.desc()
    )
    for row in db.scalars(query):
        year = db.get(SchoolYear, row.year)
        assert year is not None
        if planning.term_span(year, row.term)[1] >= planning.today():
            return row
    return None


def _is_open(round_: ConfirmationRound) -> bool:
    return planning.today() <= round_.last_date


def _teacher(db: Session, teacher_id: str) -> str:
    teacher = db.get(Staff, teacher_id)
    assert teacher is not None
    return teacher.name


def _first_waiting(db: Session, weekly: WeeklyLesson) -> str | None:
    return db.scalar(
        select(Student.name)
        .join(Application, Application.student_id == Student.id)
        .where(
            Application.status == "waiting",
            Application.instrument_id == weekly.instrument_id,
            Application.group_id == weekly.group_id,
        )
        .order_by(Application.created_at, Application.id)
        .limit(1)
    )


def _asked(db: Session, round_: ConfirmationRound, current: planning.Current) -> AskedPlace:
    answer: Literal["confirmed", "declined", "released"] | None = None
    if current.confirmed is not None:
        answer = "confirmed" if current.confirmed else "declined"
    elif not _is_open(round_):
        answer = "released"
    free = answer in ("declined", "released")
    weekly = current.weekly
    return AskedPlace(
        student=current.student.name,
        family=current.family.name,
        course=timetable.where(db, weekly, weekly.room_id)["course"],
        weekday=weekly.weekday,
        start=weekly.start,
        teacher=_teacher(db, weekly.teacher_id),
        answer=answer,
        first_waiting=_first_waiting(db, weekly) if free else None,
    )


def _overview(db: Session) -> Overview:
    round_ = _latest(db)
    view = None
    if round_ is not None:
        view = RoundView(
            year=round_.year,
            term=round_.term,
            last_date=round_.last_date,
            open=_is_open(round_),
            places=[_asked(db, round_, c) for c in planning.current_places(db, round_)],
        )
    return Overview(next=_next_term(db), round=view)


@office.get("")
def overview(db: Session = Depends(get_db)) -> Overview:
    return _overview(db)


@office.post("")
def open_confirmation(body: Opening, db: Session = Depends(get_db)) -> Overview:
    """Open confirmation for the next term, or change its last date while it is open."""
    term = _next_term(db)
    if term is None:
        raise HTTPException(422, "no_next_term")
    planning.lock_year(db, term.year)
    round_ = _round_of(db, term.year, term.term)
    if round_ is not None and not _is_open(round_):
        raise HTTPException(409, "confirmation_closed")
    if not planning.today() <= body.last_date < term.starts_on:
        raise HTTPException(422, "bad_date")
    if round_ is None:
        round_ = ConfirmationRound(year=term.year, term=term.term, released=False)
        db.add(round_)
    round_.last_date = body.last_date
    db.commit()
    return _overview(db)


def release(db: Session) -> None:
    """The date has passed: the waiting lists show the places that nobody confirmed."""
    query = select(ConfirmationRound).where(
        ConfirmationRound.released.is_(False), ConfirmationRound.last_date < planning.today()
    )
    for round_ in db.scalars(query):
        planning.lock_year(db, round_.year)
        for current in planning.current_places(db, round_):
            if current.confirmed is None:
                planning.free(db, planning.next_slot(round_, current.weekly))
        round_.released = True


def _own(db: Session, account_id: str) -> list[tuple[ConfirmationRound, planning.Current]]:
    """The parent's places in the rounds that are open."""
    query = select(ConfirmationRound).where(ConfirmationRound.last_date >= planning.today())
    return [
        (round_, current)
        for round_ in db.scalars(query.order_by(ConfirmationRound.year, ConfirmationRound.term))
        for current in planning.current_places(db, round_)
        if current.family.account_id == account_id
    ]


@mine.get("")
def my_places(
    principal: auth.Principal = Depends(auth.require("parent")), db: Session = Depends(get_db)
) -> list[MyPlace]:
    places = []
    for round_, current in _own(db, principal.id):
        weekly = current.weekly
        answer: Literal["confirmed", "declined"] | None = None
        if current.confirmed is not None:
            answer = "confirmed" if current.confirmed else "declined"
        places.append(
            MyPlace(
                id=current.place.id,
                student=current.student.name,
                weekday=weekly.weekday,
                start=weekly.start,
                end=weekly.end,
                teacher=_teacher(db, weekly.teacher_id),
                year=round_.year,
                term=round_.term,
                last_date=round_.last_date,
                answer=answer,
                **timetable.where(db, weekly, weekly.room_id),
            )
        )
    return places


@mine.post("/{place_id}/{what}", status_code=204)
def answer_place(
    place_id: int,
    what: Literal["confirm", "decline"],
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Response:
    """Confirm: the same time and teacher in the next term. Decline: the place is free."""

    def find() -> tuple[ConfirmationRound, planning.Current] | None:
        return next((p for p in _own(db, principal.id) if p[1].place.id == place_id), None)

    found = find()
    if found is not None:
        planning.lock_year(db, found[0].year)
        db.expire_all()  # read again after the lock: the answer may have just come
        found = find()
    if found is None:
        # A place of this parent that no open round asks about: the date has passed.
        if timetable.own_place(db, place_id, principal.id):
            raise HTTPException(409, "confirmation_closed")
        raise HTTPException(404, "not_found")
    round_, current = found
    if current.confirmed is not None:
        raise HTTPException(409, "already_answered")
    db.add(
        ConfirmationAnswer(
            round_id=round_.id,
            weekly_id=current.weekly.id,
            student_id=current.student.id,
            confirmed=what == "confirm",
        )
    )
    db.flush()  # answered: the place is no longer held against itself
    slot = planning.next_slot(round_, current.weekly)
    if what == "confirm":
        year = db.get(SchoolYear, round_.year)
        assert year is not None
        starts_on = max(planning.term_span(year, round_.term)[0], planning.today())
        timetable.join(db, slot, current.student.id, starts_on)
        planning.take_freed(db, slot)
    else:
        planning.free(db, slot)
    db.commit()
    return Response(status_code=204)


router.include_router(office)
router.include_router(mine)
