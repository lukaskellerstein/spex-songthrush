"""Closing a month: its lessons are counted once, for teachers' pay, and stay as they are."""

import calendar
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, clock, events
from songthrush.common.db import get_db
from songthrush.common.fields import MONTH_CLOSED
from songthrush.school import planning
from songthrush.school.models import (
    Application,
    ClosedMonth,
    Lesson,
    LessonStudent,
    PastTrial,
    SchoolYear,
    Staff,
    WeeklyLesson,
)

# The teacher was there.
COUNTED = ("attended", "excused", "not_excused")

router = APIRouter(prefix="/api/school/months", dependencies=[Depends(auth.require("office"))])

Year = Annotated[int, Path(ge=2000, le=2100)]
Month = Annotated[int, Path(ge=1, le=12)]


class Closed(BaseModel):
    year: int
    month: int


def span(year: int, month: int) -> tuple[date, date]:
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def is_closed(db: Session, day: date) -> bool:
    return db.get(ClosedMonth, (day.year, day.month)) is not None


def refuse_closed(db: Session, *days: date) -> None:
    """Call with the school year locked, so that the month cannot close meanwhile."""
    if any(is_closed(db, day) for day in days):
        raise HTTPException(409, "month_closed")


def count(db: Session, first: date, last: date, until: float) -> tuple[list[dict[str, Any]], int]:
    """Each teacher's counted minutes between these days, of the lessons that have ended
    by `until`, and how many of those lessons are not marked."""
    unmarked = 0
    totals: dict[str, dict[str, int]] = {}

    def add(teacher_id: str, kind: str, start: str, end: str) -> None:
        row = totals.setdefault(teacher_id, {"individual_minutes": 0, "group_minutes": 0})
        row[kind] += planning.minutes(end) - planning.minutes(start)

    query = (
        select(Lesson, WeeklyLesson)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(Lesson.date >= first, Lesson.date <= last, Lesson.status != "cancelled_school")
    )
    for lesson, weekly in db.execute(query).all():
        if planning.moment(lesson.date, lesson.end) > until:
            continue
        marks = db.scalars(
            select(LessonStudent.mark).where(LessonStudent.lesson_id == lesson.id)
        ).all()
        if None in marks:
            unmarked += 1
        elif any(mark in COUNTED for mark in marks):  # a group lesson counts once
            kind = "individual_minutes" if weekly.group_id is None else "group_minutes"
            add(lesson.teacher_id, kind, lesson.start, lesson.end)

    # Trial lessons have no marks; each counts, at the individual rate.
    trials = select(Application).where(
        Application.trial_date >= first, Application.trial_date <= last
    )
    for trial in db.scalars(trials):
        if planning.moment(trial.trial_date, trial.trial_end) > until:
            continue
        add(trial.trial_teacher_id, "individual_minutes", trial.trial_start, trial.trial_end)
    earlier = select(PastTrial).where(PastTrial.date >= first, PastTrial.date <= last)
    for past in db.scalars(earlier):
        if planning.moment(past.date, past.end) > until:
            continue
        add(past.teacher_id, "individual_minutes", past.start, past.end)

    found = []
    for teacher_id, row in totals.items():
        teacher = db.get(Staff, teacher_id)
        assert teacher is not None
        found.append({"teacher_id": teacher_id, "name": teacher.name, **row})
    return found, unmarked


@router.get("")
def closed_months(db: Session = Depends(get_db)) -> list[Closed]:
    query = select(ClosedMonth).order_by(ClosedMonth.year.desc(), ClosedMonth.month.desc())
    return [Closed(year=m.year, month=m.month) for m in db.scalars(query)]


@router.post("/{year}/{month}/close", status_code=204)
def close(year: Year, month: Month, db: Session = Depends(get_db)) -> None:
    first, last = span(year, month)
    if planning.today() <= last:
        raise HTTPException(422, "not_over")
    # Every change of a mark locks its school year first.
    for school_year in db.scalars(select(SchoolYear.year).order_by(SchoolYear.year)).all():
        planning.lock_year(db, school_year)
    if is_closed(db, first):
        raise HTTPException(409, "already_closed")
    # The month is over, so all its lessons have ended.
    teachers, unmarked = count(db, first, last, until=clock.now())
    if unmarked:
        raise HTTPException(422, "unmarked")
    db.add(ClosedMonth(year=year, month=month))
    events.publish(
        db,
        MONTH_CLOSED,
        {"year": year, "month": month, "closed_at": clock.now(), "teachers": teachers},
    )
    db.commit()
