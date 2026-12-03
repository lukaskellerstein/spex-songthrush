"""Teachers' pay: the director sets the rates; a month that school closed is kept with its
hours and rates, and the office downloads it as a file for the accountant."""

import csv
import io
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.billing.models import PayMonth, PayRow, TeacherRate
from songthrush.common import auth, clock
from songthrush.common.db import get_db

router = APIRouter(prefix="/api/billing")

Year = Annotated[int, Path(ge=2000, le=2100)]
Month = Annotated[int, Path(ge=1, le=12)]
Rate = Annotated[int, Field(ge=0, le=100_000, strict=True)]  # CZK for one hour
TeacherId = Annotated[str, Path(max_length=36)]


class Rates(BaseModel):
    individual: Rate
    group: Rate


class TeacherRates(Rates):
    teacher_id: str


class ClosedMonth(BaseModel):
    year: int
    month: int
    missing_rates: list[str]  # teachers without rates: the file waits for them


def pay(individual_minutes: int, group_minutes: int, individual: int, group: int) -> int:
    """A teacher's pay for a month in whole CZK, rounded down once."""
    return (individual_minutes * individual + group_minutes * group) // 60


def _in_force(db: Session, teacher_id: str, at: float) -> TeacherRate | None:
    """The rates when the month was closed; the first later ones if there were none."""
    query = select(TeacherRate).where(TeacherRate.teacher_id == teacher_id)
    before = query.where(TeacherRate.set_at <= at).order_by(
        TeacherRate.set_at.desc(), TeacherRate.id.desc()
    )
    first = query.order_by(TeacherRate.set_at, TeacherRate.id)
    return db.scalars(before.limit(1)).first() or db.scalars(first.limit(1)).first()


@router.get("/rates", dependencies=[Depends(auth.require("office"))])
def read_rates(db: Session = Depends(get_db)) -> list[TeacherRates]:
    latest = {}
    for row in db.scalars(select(TeacherRate).order_by(TeacherRate.set_at, TeacherRate.id)):
        latest[row.teacher_id] = TeacherRates(
            teacher_id=row.teacher_id, individual=row.individual, group=row.group
        )
    return list(latest.values())


@router.put("/rates/{teacher_id}", dependencies=[Depends(auth.require("director"))])
def set_rates(teacher_id: TeacherId, body: Rates, db: Session = Depends(get_db)) -> TeacherRates:
    db.add(
        TeacherRate(
            teacher_id=teacher_id,
            individual=body.individual,
            group=body.group,
            set_at=clock.now(),
        )
    )
    # A closed month that had no rates for the teacher takes these. Others stay.
    waiting = select(PayRow).where(
        PayRow.teacher_id == teacher_id, PayRow.individual_rate.is_(None)
    )
    for row in db.scalars(waiting):
        row.individual_rate, row.group_rate = body.individual, body.group
    db.commit()
    return TeacherRates(teacher_id=teacher_id, individual=body.individual, group=body.group)


def on_month_closed(db: Session, event_id: str, data: dict[str, Any]) -> None:
    key = (data["year"], data["month"])
    if db.get(PayMonth, key):
        return
    db.add(PayMonth(year=data["year"], month=data["month"]))
    for teacher in data["teachers"]:
        rates = _in_force(db, teacher["teacher_id"], data["closed_at"])
        db.add(
            PayRow(
                year=data["year"],
                month=data["month"],
                teacher_id=teacher["teacher_id"],
                teacher=teacher["name"],
                individual_minutes=teacher["individual_minutes"],
                group_minutes=teacher["group_minutes"],
                individual_rate=rates.individual if rates else None,
                group_rate=rates.group if rates else None,
            )
        )


def _rows(db: Session, year: int, month: int) -> list[PayRow]:
    query = select(PayRow).where(PayRow.year == year, PayRow.month == month)
    return list(db.scalars(query.order_by(PayRow.teacher, PayRow.teacher_id)))


@router.get("/pay", dependencies=[Depends(auth.require("office"))])
def closed_months(db: Session = Depends(get_db)) -> list[ClosedMonth]:
    query = select(PayMonth).order_by(PayMonth.year.desc(), PayMonth.month.desc())
    return [
        ClosedMonth(
            year=m.year,
            month=m.month,
            missing_rates=[
                r.teacher for r in _rows(db, m.year, m.month) if r.individual_rate is None
            ],
        )
        for m in db.scalars(query)
    ]


@router.get("/pay/{year}/{month}", dependencies=[Depends(auth.require("office"))])
def download(year: Year, month: Month, db: Session = Depends(get_db)) -> Response:
    if db.get(PayMonth, (year, month)) is None:
        raise HTTPException(404, "not_found")
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(
        [
            "teacher",
            "individual_hours",
            "group_hours",
            "individual_rate_czk",
            "group_rate_czk",
            "pay_czk",
        ]
    )
    for row in _rows(db, year, month):
        if row.individual_rate is None or row.group_rate is None:
            raise HTTPException(409, "no_rate")
        writer.writerow(
            [
                row.teacher,
                f"{row.individual_minutes / 60:.2f}",
                f"{row.group_minutes / 60:.2f}",
                row.individual_rate,
                row.group_rate,
                pay(
                    row.individual_minutes,
                    row.group_minutes,
                    row.individual_rate,
                    row.group_rate,
                ),
            ]
        )
    name = f"teachers-pay-{year}-{month:02d}.csv"
    return Response(
        out.getvalue().encode("utf-8-sig"),  # the mark lets spreadsheets read Czech letters
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
