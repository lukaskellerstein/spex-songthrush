"""State events other services keep copies from (contracts/events.md)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Contact, Course, Family, SchoolYear, Student, Teacher, Term, shared
from common import events


def teacher_changed(session: Session, teacher: Teacher) -> None:
    events.publish(
        session,
        shared,
        "teacher_changed",
        {
            "teacher_id": teacher.id,
            "name": teacher.name,
            "email": teacher.email,
            "active": teacher.active,
        },
        object_key=f"teacher:{teacher.id}",
    )


def course_changed(session: Session, course: Course) -> None:
    events.publish(
        session,
        shared,
        "course_changed",
        {
            "course_id": course.id,
            "kind": course.kind,
            "instrument": course.instrument,
            "level": course.level,
            "minutes": course.minutes,
            "name_cs": course.name_cs,
            "name_en": course.name_en,
        },
        object_key=f"course:{course.id}",
    )


def term_changed(session: Session, term: Term) -> None:
    year = session.get(SchoolYear, term.school_year_id)
    assert year
    events.publish(
        session,
        shared,
        "term_changed",
        {
            "term_id": term.id,
            "school_year_id": year.id,
            "year_label": year.label,
            "number": term.number,
            "first_day": term.first_day,
            "last_day": term.last_day,
            "confirm_by": term.confirm_by,
        },
        object_key=f"term:{term.id}",
    )


def family_changed(session: Session, family: Family) -> None:
    session.flush()
    contacts = session.scalars(
        select(Contact).where(Contact.family_id == family.id).order_by(Contact.email)
    )
    students = session.scalars(
        select(Student).where(Student.family_id == family.id).order_by(Student.birth_date)
    )
    events.publish(
        session,
        shared,
        "family_changed",
        {
            "family_id": family.id,
            "language": family.language,
            "left_on": family.left_on,
            "contacts": [{"name": c.name, "email": c.email, "phone": c.phone} for c in contacts],
            "students": [
                {"id": s.id, "name": s.name, "birth_date": s.birth_date} for s in students
            ],
        },
        object_key=f"family:{family.id}",
    )
