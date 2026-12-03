"""A parent downloads everything that all services keep about their family, as one ZIP:
a data file from each service and the invoice PDFs."""

import io
import json
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth
from songthrush.common.db import Base, get_db
from songthrush.school.models import (
    Application,
    Concert,
    ConcertItem,
    ConfirmationAnswer,
    ConfirmationRound,
    Debt,
    Family,
    GroupCourse,
    Instrument,
    Lesson,
    LessonStudent,
    MoneyBack,
    Place,
    Rental,
    RentalInstrument,
    Staff,
    Student,
    WeeklyLesson,
)
from songthrush.school.timetable import where

router = APIRouter(prefix="/api/school/my")


def _values(row: Base, *without: str) -> dict[str, Any]:
    return {
        column.key: getattr(row, column.key)
        for column in row.__table__.columns
        if column.key not in without
    }


def _name(db: Session, model: type[Base], key: Any) -> Any:
    row: Any = db.get(model, key) if key is not None else None
    return row.name if row else None


def _course(db: Session, instrument_id: int | None, group_id: int | None) -> str:
    if group_id is not None:
        return _name(db, GroupCourse, group_id)
    return _name(db, Instrument, instrument_id)


def _weekly(db: Session, weekly_id: int) -> dict[str, Any]:
    weekly = db.get(WeeklyLesson, weekly_id)
    if weekly is None:  # the time was removed since
        return {}
    return {
        **{key: getattr(weekly, key) for key in ("year", "term", "weekday", "start", "end")},
        **where(db, weekly, weekly.room_id),
        "teacher": _name(db, Staff, weekly.teacher_id),
    }


def _lessons(db: Session, ids: list[int]) -> list[dict[str, Any]]:
    query = (
        select(LessonStudent, Lesson, WeeklyLesson)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .where(LessonStudent.student_id.in_(ids))
        .order_by(Lesson.date, Lesson.start, Lesson.id)
    )
    return [
        {
            "student_id": row.student_id,
            "date": lesson.date,
            "start": lesson.start,
            "end": lesson.end,
            "teacher": _name(db, Staff, lesson.teacher_id),
            **where(db, weekly, lesson.room_id),
            "status": lesson.status,
            "mark": row.mark,
            "note": row.note,
            "excused_at": row.excused_at,
            "moved_from": lesson.moved_from,
            "make_up": lesson.makeup_for is not None,
        }
        for row, lesson, weekly in db.execute(query).all()
    ]


def _applications(db: Session, ids: list[int]) -> list[dict[str, Any]]:
    query = select(Application).where(Application.student_id.in_(ids)).order_by(Application.id)
    hidden = ("trial_teacher_id", "trial_room_id", "offer_teacher_id", "offer_room_id")
    return [
        {
            **_values(row, *hidden),
            "course": _course(db, row.instrument_id, row.group_id),
            "trial_teacher": _name(db, Staff, row.trial_teacher_id),
            "offer_teacher": _name(db, Staff, row.offer_teacher_id),
        }
        for row in db.scalars(query)
    ]


def _confirmations(db: Session, ids: list[int]) -> list[dict[str, Any]]:
    query = (
        select(ConfirmationAnswer, ConfirmationRound)
        .join(ConfirmationRound, ConfirmationRound.id == ConfirmationAnswer.round_id)
        .where(ConfirmationAnswer.student_id.in_(ids))
        .order_by(ConfirmationAnswer.id)
    )
    return [
        {
            "student_id": answer.student_id,
            "year": asked.year,
            "term": asked.term,
            "confirmed": answer.confirmed,
            "place_before": _weekly(db, answer.weekly_id),
        }
        for answer, asked in db.execute(query).all()
    ]


def _rentals(db: Session, ids: list[int]) -> list[dict[str, Any]]:
    query = (
        select(Rental, RentalInstrument)
        .join(RentalInstrument, RentalInstrument.id == Rental.rental_instrument_id)
        .where(Rental.student_id.in_(ids))
        .order_by(Rental.id)
    )
    return [
        {
            **_values(rental, "rental_instrument_id"),
            "number": owned.number,
            "instrument": _name(db, Instrument, owned.instrument_id),
            "size": owned.size,
        }
        for rental, owned in db.execute(query).all()
    ]


def _concerts(db: Session, ids: list[int]) -> list[dict[str, Any]]:
    query = (
        select(ConcertItem, Concert)
        .join(Concert, Concert.id == ConcertItem.concert_id)
        .where(ConcertItem.student_id.in_(ids))
        .order_by(Concert.date, ConcertItem.position)
    )
    return [
        {
            "student_id": item.student_id,
            "date": concert.date,
            "start": concert.start,
            "end": concert.end,
            "piece": item.piece,
            "teacher": _name(db, Staff, item.teacher_id),
        }
        for item, concert in db.execute(query).all()
    ]


def _school_data(db: Session, family: Family) -> dict[str, Any]:
    students = list(
        db.scalars(select(Student).where(Student.family_id == family.id).order_by(Student.id))
    )
    ids = [s.id for s in students]
    places = db.scalars(select(Place).where(Place.student_id.in_(ids)).order_by(Place.id))
    money_back = db.execute(
        select(MoneyBack, Lesson)
        .join(Lesson, Lesson.id == MoneyBack.lesson_id)
        .where(MoneyBack.student_id.in_(ids))
        .order_by(MoneyBack.id)
    ).all()
    debt = db.get(Debt, family.id)
    return {
        "family": _values(family, "account_id", "stopped"),
        "students": [_values(s, "family_id") for s in students],
        "places": [
            {
                "student_id": p.student_id,
                "starts_on": p.starts_on,
                **_weekly(db, p.weekly_id),
            }
            for p in places
        ],
        "lessons": _lessons(db, ids),
        "applications": _applications(db, ids),
        "confirmations": _confirmations(db, ids),
        "rentals": _rentals(db, ids),
        "concerts": _concerts(db, ids),
        "money_back": [
            {"student_id": row.student_id, "lesson_date": lesson.date} for row, lesson in money_back
        ],
        "oldest_unpaid_due_date": debt.oldest_due if debt else None,
    }


def _json(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str).encode()


@router.get("/download")
def download(
    request: Request,
    principal: auth.Principal = Depends(auth.require("parent")),
    db: Session = Depends(get_db),
) -> Response:
    family = db.scalar(select(Family).where(Family.account_id == principal.id))
    if family is None:
        raise HTTPException(404, "not_found")
    cookie = f"{auth.COOKIE}={request.cookies[auth.COOKIE]}"
    fetch = request.app.state.fetch

    def ask(service: str, path: str) -> bytes:
        return fetch(service, f"/api/{service}/{path}", cookie)

    files = {"school.json": _json(_school_data(db, family))}
    try:
        files["account.json"] = _json(json.loads(ask("identity", "my/data")))
        files["messages.json"] = _json(json.loads(ask("messages", "my/data")))
        billing = json.loads(ask("billing", "my/data"))
        files["billing.json"] = _json(billing)
        for invoice in billing["invoices"]:
            path = f"my/invoices/{invoice['id']}/pdf?lang={family.language}"
            files[f"invoices/{invoice['number']}.pdf"] = ask("billing", path)
    except OSError as error:  # a part would be missing: better none than a part
        raise HTTPException(503, "try_again") from error

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="songthrush-data.zip"'},
    )
