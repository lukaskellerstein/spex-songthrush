"""Cancel, then move; each destructive step can be previewed first (FR-019)."""

import uuid
from datetime import date, time
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.db import calendar_changes, cancellations
from app.db.models import Lesson, Teacher
from common.api import Tx, get_or_404
from common.auth import Identity, require

router = APIRouter()
office = require("office")


class Days(BaseModel):
    days: list[date] = Field(min_length=1, max_length=100)
    confirm: bool = False


class Chosen(BaseModel):
    lesson_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    confirm: bool = False


class MoveIn(BaseModel):
    day: date
    start: time
    teacher_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None


class ClosedDayPreview(BaseModel):
    day: date


class HoursPreview(BaseModel):
    building_id: uuid.UUID
    weekday: int = Field(ge=0, le=6)
    opens: time | None = None
    closes: time | None = None


def answer(
    session: Tx, lessons: list[Lesson], by: cancellations.By, confirm: bool, who: str
) -> dict:
    if confirm:
        return {"cancelled": True, "lessons": cancellations.cancel(session, lessons, by, who)}
    return {"cancelled": False, "lessons": [cancellations.describe(session, x) for x in lessons]}


@router.post("/teachers/{ident}/cancel-days")
def cancel_days(
    ident: uuid.UUID, body: Days, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    get_or_404(session, Teacher, ident)
    query = (
        select(Lesson)
        .where(Lesson.teacher_id == ident, Lesson.day.in_(body.days), Lesson.state == "planned")
        .order_by(Lesson.starts_at)
    )
    lessons = list(session.scalars(query))
    return answer(session, lessons, "teacher", body.confirm, identity.account_id)


@router.post("/lessons/cancel")
def cancel_by_school(
    body: Chosen, session: Tx, identity: Identity = Depends(office)
) -> dict[str, Any]:
    lessons = [get_or_404(session, Lesson, i) for i in body.lesson_ids]
    return answer(session, lessons, "school", body.confirm, identity.account_id)


@router.post("/lessons/{ident}/move")
def move(
    ident: uuid.UUID, body: MoveIn, session: Tx, _: Identity = Depends(office)
) -> dict[str, Any]:
    lesson = get_or_404(session, Lesson, ident)
    new = cancellations.move(session, lesson, body.day, body.start, body.teacher_id, body.room_id)
    return cancellations.describe(session, new)


@router.post("/closed-days/preview")
def preview_closed_day(
    body: ClosedDayPreview, session: Tx, _: Identity = Depends(office)
) -> list[dict[str, Any]]:
    return [cancellations.describe(session, x) for x in calendar_changes.on_day(session, body.day)]


@router.post("/opening-hours/preview")
def preview_hours(
    body: HoursPreview, session: Tx, _: Identity = Depends(office)
) -> list[dict[str, Any]]:
    window = (body.opens, body.closes) if body.opens and body.closes else None
    found = calendar_changes.outside_hours(session, body.building_id, body.weekday, window)
    return [cancellations.describe(session, x) for x in found]
