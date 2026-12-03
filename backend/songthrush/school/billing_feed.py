"""What billing needs to know about each family, and the button that sends term invoices.

School and billing have separate databases.
Rentals and returns of instruments go the same way. Once the office has sent a term's invoices,
school tells billing all of a family's courses in such terms, and its money back, whenever
they change. Billing decides what is new and has to be invoiced.
"""

from datetime import date, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, events
from songthrush.common.db import get_db
from songthrush.common.fields import BILLING_FACTS
from songthrush.school import calendar, makeups, planning
from songthrush.school.models import (
    BillingTold,
    Family,
    GroupCourse,
    Instrument,
    InvoiceRun,
    Lesson,
    LessonStudent,
    MoneyBack,
    Place,
    Rental,
    RentalInstrument,
    SchoolYear,
    Student,
    WeeklyLesson,
)

AHEAD = timedelta(days=14)  # term invoices go out this long before the term, at the earliest
CANCELLED = ("cancelled_teacher", "cancelled_school")

router = APIRouter(
    prefix="/api/school/term-invoices", dependencies=[Depends(auth.require("office"))]
)


def _course(db: Session, weekly: WeeklyLesson) -> tuple[str, str, str]:
    """The course's key, name and price item."""
    if weekly.group_id is not None:
        group = db.get(GroupCourse, weekly.group_id)
        assert group is not None
        return f"group:{group.id}", group.name, group.kind
    instrument = db.get(Instrument, weekly.instrument_id)
    assert instrument is not None
    length = planning.minutes(weekly.end) - planning.minutes(weekly.start)
    return f"instrument:{instrument.id}", instrument.name, f"individual-{length}"


def _first_lesson(db: Session, weekly_id: int, student_id: int) -> date | None:
    query = (
        select(Lesson)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .where(
            Lesson.weekly_id == weekly_id,
            LessonStudent.student_id == student_id,
            Lesson.makeup_for.is_(None),
        )
    )
    return min((row.moved_from or row.date for row in db.scalars(query)), default=None)


def _courses(db: Session, family: Family, runs: list[InvoiceRun]) -> list[dict[str, Any]]:
    found = []
    for run in runs:
        year = db.get(SchoolYear, run.year)
        assert year is not None
        first, last = planning.term_span(year, run.term)
        if family.left_on is not None and family.left_on <= first:
            continue
        query = (
            select(Place, WeeklyLesson, Student)
            .join(WeeklyLesson, WeeklyLesson.id == Place.weekly_id)
            .join(Student, Student.id == Place.student_id)
            .where(
                Student.family_id == family.id,
                WeeklyLesson.year == run.year,
                WeeklyLesson.term == run.term,
            )
            .order_by(Student.id, Place.id)
        )
        days = [day for day in calendar.teaching_days(year) if first <= day <= last]
        for place, weekly, student in db.execute(query).all():
            dates = [day for day in days if day.weekday() == weekly.weekday]
            # No dated lesson, as for a student added after the last one: nothing to pay.
            starts = _first_lesson(db, weekly.id, student.id)
            key, name, item = _course(db, weekly)
            found.append(
                {
                    "year": run.year,
                    "term": run.term,
                    "student_id": student.id,
                    "student": student.name,
                    "key": key,
                    "course": name,
                    "item": item,
                    "lessons": len(dates),
                    "left": sum(day >= starts for day in dates) if starts else 0,
                    "starts": (starts or place.starts_on).isoformat(),
                }
            )
    return found


def _money_back(db: Session, family: Family) -> list[dict[str, Any]]:
    """Individual lessons recorded by the make-up rules, and cancelled group lessons that
    were never moved, in terms that are over."""
    base = (
        select(Lesson, WeeklyLesson, Student)
        .join(WeeklyLesson, WeeklyLesson.id == Lesson.weekly_id)
        .join(LessonStudent, LessonStudent.lesson_id == Lesson.id)
        .join(Student, Student.id == LessonStudent.student_id)
        .where(Student.family_id == family.id)
    )
    recorded = base.join(
        MoneyBack, (MoneyBack.lesson_id == Lesson.id) & (MoneyBack.student_id == Student.id)
    )
    groups = base.where(WeeklyLesson.group_id.is_not(None), Lesson.status.in_(CANCELLED))
    today = planning.today()
    rows = [(lesson, weekly, student) for lesson, weekly, student in db.execute(recorded).all()]
    for lesson, weekly, student in db.execute(groups).all():
        year = db.get(SchoolYear, weekly.year)
        assert year is not None
        if planning.term_span(year, weekly.term)[1] < today:
            rows.append((lesson, weekly, student))
    found = []
    for lesson, weekly, student in sorted(rows, key=lambda r: (r[0].date, r[0].id, r[2].id)):
        key, name, _ = _course(db, weekly)
        found.append(
            {
                "lesson_id": lesson.id,
                "student_id": student.id,
                "student": student.name,
                "key": key,
                "course": name,
                "year": weekly.year,
                "term": weekly.term,
                "date": lesson.date.isoformat(),
            }
        )
    return found


def _rentals(
    db: Session, family: Family, runs: list[InvoiceRun]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The terms of each rental to charge rent for, and the returns. A rental's first term
    is always charged; a later one when the instrument was still out on its first day."""
    query = (
        select(Rental, RentalInstrument, Student)
        .join(RentalInstrument, RentalInstrument.id == Rental.rental_instrument_id)
        .join(Student, Student.id == Rental.student_id)
        .where(Student.family_id == family.id)
        .order_by(Rental.id)
    )
    terms, returns = [], []
    for rental, owned, student in db.execute(query).all():
        kind = db.get(Instrument, owned.instrument_id)
        assert kind is not None
        item = {
            "rental_id": rental.id,
            "student_id": student.id,
            "student": student.name,
            "key": f"rental:{rental.id}",
            "course": f"{kind.name} ({owned.number})",
        }
        for run in runs:
            if (run.year, run.term) < (rental.year, rental.term):
                continue
            first_term = (run.year, run.term) == (rental.year, rental.term)
            if not first_term and rental.returned_on is not None:
                year = db.get(SchoolYear, run.year)
                assert year is not None
                if rental.returned_on < planning.term_span(year, run.term)[0]:
                    continue
            terms.append({**item, "year": run.year, "term": run.term, "first": first_term})
        if rental.returned_on is not None:
            returned = {"keep": rental.keep or 0, "reason": rental.reason}
            returns.append({**item, **returned, "returned_on": rental.returned_on.isoformat()})
    return terms, returns


def tell(db: Session, family_ids: set[int] | None = None, force: bool = False) -> None:
    """Tell billing about the families (none: all) whose facts changed. Callers commit."""
    runs = list(db.scalars(select(InvoiceRun).order_by(InvoiceRun.year, InvoiceRun.term)))
    returned = select(Rental.id).where(Rental.returned_on.is_not(None)).limit(1)
    # A deposit is paid back also when no term invoices were sent here.
    if not runs and db.scalar(returned) is None:
        return
    query = select(Family).order_by(Family.id)
    if family_ids is not None:
        query = query.where(Family.id.in_(family_ids))
    for family in db.scalars(query):
        rentals, returns = _rentals(db, family, runs)
        facts = {
            "family_id": family.id,
            "account_id": family.account_id,
            "name": family.name,
            "language": family.language,
            "courses": _courses(db, family, runs),
            "money_back": _money_back(db, family),
            "rentals": rentals,
            "returns": returns,
            "sent": [[run.year, run.term] for run in runs],
            "gone": family.left_on is not None and family.left_on <= planning.today(),
        }
        told = db.get(BillingTold, family.id)
        news = ("courses", "money_back", "rentals", "returns")
        if told is None and not any(facts[key] for key in news):
            continue
        if told is not None and told.facts == facts and not force:
            continue
        db.merge(BillingTold(family_id=family.id, facts=facts))
        events.publish(db, BILLING_FACTS, facts)


def families_of(db: Session, student_ids: set[int]) -> set[int]:
    query = select(Student.family_id).where(Student.id.in_(student_ids))
    return set(db.scalars(query))


def refresh(db: Session) -> None:
    """The hourly job: money back and changes that no single action tells."""
    tell(db)


class TermView(BaseModel):
    year: int
    term: int
    starts_on: date
    can_send_from: date
    sent_on: date | None


class TermChoice(BaseModel):
    year: int
    term: Literal[1, 2]


class Sent(BaseModel):
    families: int  # with a course or a rented instrument in the term


@router.get("")
def terms(db: Session = Depends(get_db)) -> list[TermView]:
    """The terms that are not over."""
    today = planning.today()
    found = []
    for year in db.scalars(select(SchoolYear).order_by(SchoolYear.year)):
        for term in (1, 2):
            first, last = planning.term_span(year, term)
            if last < today:
                continue
            run = db.get(InvoiceRun, (year.year, term))
            found.append(
                TermView(
                    year=year.year,
                    term=term,
                    starts_on=first,
                    can_send_from=first - AHEAD,
                    sent_on=run.sent_on if run else None,
                )
            )
    return found


@router.post("")
def send(body: TermChoice, db: Session = Depends(get_db)) -> Sent:
    """Send the term invoices. Pressing again makes none for what is already invoiced."""
    year = planning.lock_year(db, body.year)
    if year is None:
        raise HTTPException(422, "invalid")
    first, last = planning.term_span(year, body.term)
    if planning.today() < first - AHEAD:
        raise HTTPException(422, "too_early")
    if planning.today() > last:
        raise HTTPException(422, "term_over")
    if db.get(InvoiceRun, (body.year, body.term)) is None:
        db.add(InvoiceRun(year=body.year, term=body.term, sent_on=planning.today()))
        db.flush()
    makeups.settle(db)  # the money back of the last term goes with these invoices
    db.flush()
    tell(db, force=True)
    families = {
        row.family_id
        for row in db.scalars(select(BillingTold))
        if any(
            (c["year"], c["term"]) == (body.year, body.term)
            for c in row.facts["courses"] + row.facts.get("rentals", [])
        )
    }
    db.commit()
    return Sent(families=len(families))
