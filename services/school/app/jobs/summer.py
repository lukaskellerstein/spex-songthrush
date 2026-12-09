"""The decision a week before the start, and tidying up after visitors."""

import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import publish, summer
from app.db.models import (
    Application,
    Enrolment,
    Family,
    Student,
    SummerBooking,
    SummerCourse,
    SummerSignup,
)
from common import clock
from common.db import Database
from common.web import ApiError

UNCONFIRMED_FOR = timedelta(days=7)

PaidBefore = Callable[[uuid.UUID, datetime], list[dict[str, Any]]]


def decide(db: Database, paid_before: PaidBefore) -> int:
    with db.transaction() as session:
        due = summer.undecided(session)
    decided = 0
    for course_id, at in due:
        try:
            paid = paid_before(course_id, at)
        except ApiError:
            continue  # billing is not answering: nothing is decided without it
        with db.transaction() as session:
            summer.decide(session, course_id, paid)
        decided += 1
    return decided


def _left_on(session: Session, family: Family) -> date | None:
    """The day a family that only came for summer courses was last here; None while a course
    is still ahead of it."""
    query = (
        select(SummerBooking, SummerCourse)
        .join(SummerCourse, SummerCourse.id == SummerBooking.course_id)
        .where(SummerBooking.family_id == family.id)
    )
    days = []
    for booking, course in session.execute(query):
        if booking.state in ("held", "booked") and course.state != "cancelled":
            days.append(summer.last_day(course))
        elif booking.closed_at:
            days.append(clock.prague_date(booking.closed_at))
    if not days:
        confirmed = select(SummerSignup.confirmed_at).where(
            SummerSignup.family_id == family.id, SummerSignup.confirmed_at.is_not(None)
        )
        days = [clock.prague_date(at) for at in session.scalars(confirmed) if at]
    latest = max(days, default=None)
    return latest if latest and latest <= clock.today() else None


def tidy(session: Session) -> None:
    session.execute(
        delete(SummerSignup).where(
            SummerSignup.family_id.is_(None),
            SummerSignup.submitted_at < clock.now() - UNCONFIRMED_FOR,
        )
    )
    visitors = select(Family).where(Family.came_for_summer, Family.erased_at.is_(None))
    for family in session.scalars(visitors):
        students = select(Student.id).where(Student.family_id == family.id)
        joined = session.scalar(
            select(Enrolment.id).where(Enrolment.student_id.in_(students)).limit(1)
        ) or session.scalar(
            select(Application.id).where(Application.family_id == family.id).limit(1)
        )
        if joined:
            family.came_for_summer = False  # an ordinary family from now on
            continue
        left_on = _left_on(session, family)
        if left_on != family.left_on:
            family.left_on = left_on
            publish.family_changed(session, family)
