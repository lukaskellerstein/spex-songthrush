"""Teachers' pay: rates, closing a month and the file for the accountant."""

import calendar
import csv
import io
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from billing.models import Lesson, MonthClose, Rate, Teacher
from common import clock
from common.auth import require
from common.events import publish
from common.service import get_session
from common.web import fail, found

router = APIRouter()
office = require("director", "office")
director = require("director")


def month_days(month: str) -> tuple[date, date]:
    try:
        year, number = (int(x) for x in month.split("-"))
        if month != f"{year:04d}-{number:02d}":
            raise ValueError(month)
        return date(year, number, 1), date(year, number, calendar.monthrange(year, number)[1])
    except ValueError as error:
        raise fail("bad_month") from error


def lessons_of(session: Session, month: str) -> list[Lesson]:
    first, last = month_days(month)
    query = select(Lesson).where(Lesson.date >= first, Lesson.date <= last)
    return list(session.scalars(query.order_by(Lesson.date, Lesson.start)))


def counted(lesson: Lesson) -> bool:
    """The teacher was there: not cancelled, and marked. A group lesson counts once."""
    return lesson.status == "planned" and any(m is not None for m in lesson.marks)


def unmarked(lesson: Lesson) -> bool:
    return lesson.status == "planned" and any(m is None for m in lesson.marks)


def teacher_name(session: Session, teacher_id: str) -> str:
    teacher = session.get(Teacher, teacher_id)
    return teacher.name if teacher else teacher_id


def minutes_by_teacher(lessons: list[Lesson]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for lesson in filter(counted, lessons):
        sums = out.setdefault(lesson.teacher_id, {"individual": 0, "group": 0})
        sums[lesson.course_kind] += lesson.minutes
    return out


def pay_of(individual: int, group: int, rate_individual: int, rate_group: int) -> int:
    """Minutes and hourly rates to whole CZK, rounded down once per teacher and month."""
    return (individual * rate_individual + group * rate_group) // 60


def rows_of(session: Session, lessons: list[Lesson]) -> list[dict[str, Any]]:
    rows = []
    for teacher_id, sums in minutes_by_teacher(lessons).items():
        rate = session.get(Rate, teacher_id)
        rows.append({
            "teacher_id": teacher_id,
            "teacher": teacher_name(session, teacher_id),
            "individual_hours": round(sums["individual"] / 60, 2),
            "group_hours": round(sums["group"] / 60, 2),
            "individual_rate": rate.individual if rate else None,
            "group_rate": rate.group if rate else None,
            "pay": pay_of(sums["individual"], sums["group"], rate.individual, rate.group)
            if rate else None,
        })
    return sorted(rows, key=lambda r: r["teacher"])


@router.get("/rates", dependencies=[Depends(office)])
def rates(session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    result = []
    for teacher in session.scalars(select(Teacher).order_by(Teacher.name)):
        rate = session.get(Rate, teacher.id)
        result.append({
            "teacher_id": teacher.id, "teacher": teacher.name,
            "individual": rate.individual if rate else None,
            "group": rate.group if rate else None,
        })
    return result


class RateIn(BaseModel):
    individual: int = Field(ge=0, le=100_000)
    group: int = Field(ge=0, le=100_000)


@router.put("/rates/{teacher_id}", dependencies=[Depends(director)])
def set_rate(
    teacher_id: str, body: RateIn, session: Session = Depends(get_session)
) -> dict[str, Any]:
    found(session, Teacher, teacher_id)
    rate = session.get(Rate, teacher_id) or Rate(teacher_id=teacher_id)
    rate.individual, rate.group = body.individual, body.group
    session.add(rate)
    session.commit()
    return {"teacher_id": teacher_id, **body.model_dump()}


@router.get("/months/{month}", dependencies=[Depends(office)])
def month_view(month: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    month_days(month)
    closed = session.get(MonthClose, month)
    if closed:
        return {"month": month, "closed_on": closed.closed_on, "unmarked": [],
                "rows": closed.rows}
    lessons = lessons_of(session, month)
    return {
        "month": month,
        "closed_on": None,
        "unmarked": [
            {"id": x.id, "date": x.date, "start": f"{x.start // 60:02d}:{x.start % 60:02d}",
             "course": x.course_cs, "teacher": teacher_name(session, x.teacher_id)}
            for x in filter(unmarked, lessons)
        ],
        "rows": rows_of(session, lessons),
    }


@router.post("/months/{month}/close", dependencies=[Depends(office)])
def close_month(month: str, session: Session = Depends(get_session)) -> dict[str, Any]:
    _, last = month_days(month)
    if session.get(MonthClose, month):
        raise fail("month_closed")
    if clock.today() < last:
        raise fail("month_not_over")
    lessons = lessons_of(session, month)
    if any(unmarked(x) for x in lessons):
        raise fail("month_unmarked")
    rows = rows_of(session, lessons)
    if any(r["pay"] is None for r in rows):
        raise fail("rate_missing")
    session.add(MonthClose(month=month, closed_on=clock.today(), rows=rows))
    publish(session, "month.closed", {"month": month})
    session.commit()
    return month_view(month, session)


@router.get("/numbers/hours/{month}", dependencies=[Depends(office)])
def hours(month: str, session: Session = Depends(get_session)) -> list[dict[str, Any]]:
    """Teaching hours, counted the same way as for pay."""
    closed = session.get(MonthClose, month) if month_days(month) else None
    rows = closed.rows if closed else rows_of(session, lessons_of(session, month))
    return [
        {"teacher": r["teacher"], "individual_hours": r["individual_hours"],
         "group_hours": r["group_hours"],
         "hours": round(r["individual_hours"] + r["group_hours"], 2)}
        for r in rows
    ]


def decimal(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")  # Czech spreadsheets


@router.get("/months/{month}/csv", dependencies=[Depends(office)])
def month_csv(month: str, session: Session = Depends(get_session)) -> Response:
    closed = found(session, MonthClose, month)
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Měsíc", "Učitel", "Hodiny individuální", "Sazba individuální",
                     "Hodiny skupinové", "Sazba skupinová", "Odměna Kč"])
    for r in closed.rows:
        name = r["teacher"]
        if name.startswith(("=", "+", "-", "@")):
            name = "'" + name  # a spreadsheet must not run it
        writer.writerow([month, name, decimal(r["individual_hours"]), r["individual_rate"],
                         decimal(r["group_hours"]), r["group_rate"], r["pay"]])
    return Response(
        out.getvalue().encode("utf-8-sig"), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="odmeny-{month}.csv"'},
    )
