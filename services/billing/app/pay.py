"""Teachers' rates, closing a month and the accountant's file (A10).

Lessons come only from school's month endpoints. Writes run under `payments.lock`, taken
before anything is read; no transaction is open while school is asked.
"""

import logging
import uuid
from datetime import date

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush_common import clock
from songthrush_common.client import ServiceClient, ServiceError
from songthrush_common.db import Database
from songthrush_common.errors import ApiError

from . import payments, rules
from .models import ClosedMonth, PayRow, Teacher, TeacherRate

log = logging.getLogger("songthrush.billing.pay")

# School's refusals that are the office's to act on, passed on as they are.
_SCHOOL_REFUSALS = {"month_unmarked", "month_not_ended", "invalid_request"}


# --- rates -------------------------------------------------------------------------------


def _rates(session: Session, teacher_id: uuid.UUID | None = None) -> dict:
    """Each teacher's rates, oldest first."""
    query = select(TeacherRate).order_by(TeacherRate.valid_from)
    if teacher_id is not None:
        query = query.where(TeacherRate.teacher_id == teacher_id)
    found: dict[uuid.UUID, list[rules.Rate]] = {}
    for row in session.scalars(query):
        found.setdefault(row.teacher_id, []).append(
            rules.Rate(row.valid_from, row.individual_rate, row.group_rate)
        )
    return found


def _teacher_row(teacher: Teacher, rates: list[rules.Rate]) -> dict:
    return {
        "teacher_id": teacher.id,
        "name": teacher.name,
        "active": teacher.active,
        "rates": [
            {"valid_from": r.valid_from, "individual": r.individual, "group": r.group}
            for r in rates
        ],
    }


def teacher_rates(session: Session) -> list[dict]:
    rates = _rates(session)
    query = select(Teacher).order_by(Teacher.name, Teacher.id)
    return [_teacher_row(t, rates.get(t.id, [])) for t in session.scalars(query)]


def set_rate(
    session: Session, teacher_id: uuid.UUID, valid_from: date, individual: int, group: int
) -> dict:
    """A new rate from a date; one from the same date is replaced."""
    payments.lock(session)
    teacher = session.get(Teacher, teacher_id)
    if teacher is None:
        raise ApiError(404, "teacher_not_found", "No such teacher")
    row = session.get(TeacherRate, (teacher_id, valid_from))
    if row is None:
        row = TeacherRate(teacher_id=teacher_id, valid_from=valid_from)
        session.add(row)
    row.individual_rate, row.group_rate = individual, group
    session.flush()
    return _teacher_row(teacher, _rates(session, teacher_id).get(teacher_id, []))


# --- closed months -----------------------------------------------------------------------


def _pay_of(session: Session, month: str) -> list[rules.Pay]:
    query = (
        select(PayRow)
        .where(PayRow.month == month)
        .order_by(PayRow.teacher_name, PayRow.teacher_id)
    )
    return [
        rules.Pay(r.teacher_id, r.teacher_name, r.individual_minutes, r.group_minutes, r.pay)
        for r in session.scalars(query)
    ]


def _month(session: Session, closed: ClosedMonth) -> dict:
    return {
        "month": closed.month,
        "closed_on": closed.closed_at.astimezone(clock.PRAGUE).date(),
        "rows": [vars(row) for row in _pay_of(session, closed.month)],
    }


def months(session: Session) -> list[dict]:
    """The closed months, newest first."""
    query = select(ClosedMonth).order_by(ClosedMonth.month.desc())
    return [_month(session, closed) for closed in session.scalars(query)]


def _lessons_of(school: ServiceClient, month: str, lock: bool) -> list[rules.Taught]:
    """What was held in a month; with `lock`, ask school to lock it too."""
    try:
        if lock:
            answer = school.post(f"/internal/months/{month}/close")
        else:
            answer = school.get(f"/internal/months/{month}")
    except ServiceError as error:
        if error.status in (409, 422) and error.code in _SCHOOL_REFUSALS:
            raise ApiError(error.status, error.code, "school refused", **error.params) from None
        log.error("school refused to close %s: %s", month, error)
        raise _unavailable() from None
    except httpx.HTTPError as error:
        log.error("school cannot be reached: %s", type(error).__name__)
        raise _unavailable() from None
    return [
        rules.Taught(
            uuid.UUID(lesson["teacher_id"]),
            lesson["teacher_name"],
            date.fromisoformat(lesson["date"]),
            lesson["kind"],
            int(lesson["minutes"]),
        )
        for lesson in answer["lessons"]
        if lesson["status"] == "held"
    ]


def _unavailable() -> ApiError:
    return ApiError(503, "service_unavailable", "The school service cannot be reached")


def _month_pay(session: Session, lessons: list[rules.Taught]) -> list[rules.Pay]:
    """Each teacher's pay; refused while a rate is missing."""
    rows, missing = rules.month_pay(lessons, _rates(session))
    if missing:
        raise ApiError(
            409,
            "rate_not_set",
            "Some teachers have no rate",
            teachers=[
                {"teacher_id": str(teacher_id), "teacher_name": name}
                for teacher_id, name in missing
            ],
        )
    return rows


def close(db: Database, school: ServiceClient, month: str) -> dict:
    """Freeze each teacher's hours and pay of a month; again: the same stored figures."""
    with db.session() as session:
        closed = session.get(ClosedMonth, month)
        if closed is not None:
            return _month(session, closed)
    # Outside any transaction: no lock is held while school answers. The rates are
    # checked before school locks the month: a missing one leaves the marks editable.
    taught = _lessons_of(school, month, lock=False)
    with db.session() as session:
        _month_pay(session, taught)
    lessons = _lessons_of(school, month, lock=True)
    with db.session() as session:
        payments.lock(session)
        closed = session.get(ClosedMonth, month)
        if closed is not None:  # another request was first
            return _month(session, closed)
        rows = _month_pay(session, lessons)
        closed = ClosedMonth(month=month)
        session.add(closed)
        session.flush()
        session.add_all(PayRow(month=month, **vars(row)) for row in rows)
        session.flush()
        return _month(session, closed)


def csv_file(session: Session, month: str) -> bytes:
    if session.get(ClosedMonth, month) is None:
        raise ApiError(404, "month_not_closed", "The month is not closed")
    return rules.pay_csv(month, _pay_of(session, month))
