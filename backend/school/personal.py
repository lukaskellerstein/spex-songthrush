"""Personal data: what a teacher sees, what a family can download, and deleting it."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from common import clock
from common.auth import Principal, require
from common.events import publish
from common.service import get_session
from common.web import fail, found, row
from school import families, summer
from school.models import (
    Application,
    ConcertItem,
    Confirmation,
    Course,
    Family,
    Lesson,
    LessonStudent,
    MoneyBack,
    Place,
    Right,
    Slot,
    Student,
    SummerBooking,
    Term,
)
from school.views import student_name

router = APIRouter()
office = require("director", "office")
teacher_only = require("teacher")
parent_only = require("parent")
Day = date


@router.get("/my/students")
def my_students(
    principal: Principal = Depends(teacher_only), session: Session = Depends(get_session)
) -> list[dict[str, Any]]:
    """A teacher's own students: name, parents' phone and email, and this teacher's notes."""
    rows = session.execute(
        select(Student, Lesson, LessonStudent, Place.status)
        .join(LessonStudent, LessonStudent.student_id == Student.id)
        .join(Lesson, Lesson.id == LessonStudent.lesson_id)
        .outerjoin(Place, Place.id == LessonStudent.place_id)
        .where(Lesson.teacher_id == principal.id)
        .order_by(Student.last_name, Student.first_name, Lesson.date)
    ).all()
    current = clock.today() - timedelta(days=14)
    mine = {s.id: s for s, lesson, _, status in rows if lesson.date >= current and status != "held"}
    return [
        {
            "student_id": student.id,
            "name": student_name(student),
            "parents": [
                {"name": p.name, "phone": p.phone, "email": p.email}
                for p in families.parents_of(session, student.family_id)
            ],
            "notes": [
                {"date": str(lesson.date), "note": entry.note}
                for s, lesson, entry, _ in rows
                if s.id == student.id and entry.note
            ],
        }
        for student in mine.values()
    ]


@router.get("/my/data")
def my_data(
    principal: Principal = Depends(parent_only), session: Session = Depends(get_session)
) -> dict[str, Any]:
    family = families.own_family(session, principal)
    students = families.students_of(session, family.id)
    names = {s.id: student_name(s) for s in students}

    def of_students(model: Any) -> list[Any]:
        return list(session.scalars(select(model).where(model.student_id.in_(names))))

    def course(course_id: str) -> str:
        return found(session, Course, course_id).name_cs

    places = []
    for place in of_students(Place):
        slot = found(session, Slot, place.slot_id)
        term = found(session, Term, slot.term_id)
        places.append({**row(place), "student": names[place.student_id],
                       "course": course(slot.course_id), "term_start": term.start})
    lessons = [
        {"student": names[e.student_id], "date": lesson.date, "course": course(lesson.course_id),
         "kind": lesson.kind, "status": lesson.status, "mark": e.mark, "note": e.note,
         "excused_at": e.excused_at}
        for e, lesson in session.execute(
            select(LessonStudent, Lesson)
            .join(Lesson, Lesson.id == LessonStudent.lesson_id)
            .where(LessonStudent.student_id.in_(names))
            .order_by(Lesson.date)
        )
    ]
    return {
        "family": families.family_out(session, family),
        "applications": [row(x) for x in of_students(Application)],
        "places": places,
        "lessons": lessons,
        "makeup_rights": [row(x) for x in of_students(Right)],
        "money_back": [row(x) for x in of_students(MoneyBack)],
        "next_term_answers": [row(x) for x in of_students(Confirmation)],
        "concert_pieces": [row(x) for x in of_students(ConcertItem)],
        "summer_bookings": summer.download(session, family.id),
    }


class Left(BaseModel):
    date: Day | None = None  # None takes the mark back


@router.post("/families/{family_id}/left", dependencies=[Depends(office)])
def mark_left(
    family_id: str, body: Left, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Starts the one-year clock."""
    family = found(session, Family, family_id)
    if body.date:
        running = session.scalar(
            select(Place.id)
            .join(Student, Student.id == Place.student_id)
            .join(Slot, Slot.id == Place.slot_id)
            .join(Term, Term.id == Slot.term_id)
            .where(Student.family_id == family.id, Place.status == "active",
                   Term.end >= body.date)
            .limit(1)
        )
        if running:
            raise fail("has_active_places")
    family.left_on = body.date
    session.commit()
    return families.family_out(session, family)


def a_year_before(day: date) -> date:
    return day.replace(year=day.year - 1, day=28 if (day.month, day.day) == (2, 29) else day.day)


def delete_family(session: Session, family: Family) -> None:
    parents = families.parents_of(session, family.id)
    students = families.students_of(session, family.id)
    ids = [s.id for s in students]
    publish(session, "family.deleted", {
        "id": family.id,
        "parent_ids": [p.id for p in parents],
        "student_ids": ids,
        "emails": [p.email for p in parents],
        "phones": [p.phone for p in parents if p.phone],
    })
    # One by one and in this order, so that the changed lessons are announced.
    for model in (ConcertItem, LessonStudent, Right, MoneyBack, Confirmation, Application, Place):
        for item in session.scalars(select(model).where(model.student_id.in_(ids))):
            session.delete(item)
        session.flush()
    session.execute(delete(SummerBooking).where(SummerBooking.family_id == family.id))
    for item in [*students, *parents]:
        session.delete(item)
    session.flush()
    session.delete(family)


def delete_old_families(session: Session) -> None:
    """Daily: one year after a family left, or after the summer course it only came for."""
    limit = a_year_before(clock.today())
    recent = summer.came_since(session, limit)
    left = set(session.scalars(select(Family.id).where(Family.left_on <= limit)))
    for family_id in sorted((left | summer.only_summer(session)) - recent):
        delete_family(session, found(session, Family, family_id))
