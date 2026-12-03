"""Applications from the public website to a place in the timetable (FR-011 to FR-013)."""

import uuid
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import publish, timetable
from app.db.models import (
    Application,
    Contact,
    Course,
    Family,
    Group,
    Student,
    Term,
)
from app.domain import applications as states
from common import clock
from common.web import conflict

UNCONFIRMED_FOR = timedelta(days=7)


def move_to(application: Application, state: str) -> None:
    if not states.allowed(application.state, state):
        raise conflict("wrong_state", state=application.state)
    application.state = state
    if state in states.CLOSED:
        application.closed_at = clock.now()


def coming_groups(session: Session, course_id: uuid.UUID) -> list[Group]:
    query = (
        select(Group)
        .join(Term, Term.id == Group.term_id)
        .where(Group.course_id == course_id, Term.last_day >= clock.today())
    )
    return list(session.scalars(query))


def group_is_full(session: Session, course: Course) -> bool:
    """True when the course has groups and none of them has a free place."""
    groups = coming_groups(session, course.id)
    return bool(groups) and all(
        timetable.places_taken(session, g.id) >= g.size_limit for g in groups
    )


def _child(session: Session, family: Family, name: str, birth_date: date, plays: str) -> Student:
    for student in session.scalars(select(Student).where(Student.family_id == family.id)):
        if student.name.casefold() == name.casefold() and student.birth_date == birth_date:
            return student
    student = Student(family_id=family.id, name=name, birth_date=birth_date, plays=plays)
    session.add(student)
    session.flush()
    return student


def confirm(session: Session, ident: uuid.UUID) -> None:
    """Joins the family with that email, or makes one; only now does anything become visible."""
    application = session.get(Application, ident, with_for_update=True)
    if application is None or application.state != "unconfirmed":
        return
    contact = session.scalar(select(Contact).where(Contact.email == application.email))
    if contact:
        family = session.get(Family, contact.family_id)
        assert family
        family.left_on = None
    else:
        family = Family(language=application.language)
        session.add(family)
        session.flush()
        session.add(
            Contact(
                family_id=family.id,
                name=application.contact_name,
                email=application.email,
                phone=application.phone,
            )
        )
    student = _child(
        session, family, application.child_name, application.birth_date, application.experience
    )
    application.family_id, application.student_id = family.id, student.id
    course = session.get(Course, application.course_id)
    assert course
    full = course.kind == "group" and group_is_full(session, course)
    move_to(application, "waiting" if full else "new")
    publish.family_changed(session, family)


def waiting_lists(session: Session) -> list[dict]:
    """One list per instrument or group course, in order of arrival."""
    rows = session.execute(
        select(Application, Course)
        .join(Course, Course.id == Application.course_id)
        .where(Application.state == "waiting")
    ).all()
    lists: dict[str, dict] = {}
    for application, course in states.in_order(rows, key=lambda r: r[0].submitted_at):
        key = states.waiting_key(course.kind, course.instrument, course.id)
        found = lists.setdefault(
            key,
            {
                "key": key,
                "kind": course.kind,
                "instrument": course.instrument,
                "course_cs": course.name_cs,
                "course_en": course.name_en,
                # Unknown for individual lessons: that depends on the office's planning.
                "place_free": (
                    any(
                        timetable.places_taken(session, g.id) < g.size_limit
                        for g in coming_groups(session, course.id)
                    )
                    if course.kind == "group"
                    else None
                ),
                "applications": [],
            },
        )
        found["applications"].append(
            {
                "id": application.id,
                "child_name": application.child_name,
                "submitted_at": application.submitted_at,
            }
        )
    return list(lists.values())


def drop_unconfirmed(session: Session) -> None:
    session.execute(
        delete(Application).where(
            Application.state == "unconfirmed",
            Application.submitted_at < clock.now() - UNCONFIRMED_FOR,
        )
    )
