"""Families that left: when sign-in and messages stop.

A family stops once its leaving date has come and its last course has ended. A course of
a term that begins on or after the leaving date does not count, as for the invoices. An
application sent after the leaving date keeps the family reachable.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import events
from songthrush.common.fields import FAMILY_ACCESS
from songthrush.school import planning
from songthrush.school.models import Application, Family, Place, SchoolYear, Student, WeeklyLesson


def ended(db: Session, family: Family) -> bool:
    left, today = family.left_on, planning.today()
    if left is None or left > today:
        return False
    courses = (
        select(WeeklyLesson)
        .join(Place, Place.weekly_id == WeeklyLesson.id)
        .join(Student, Student.id == Place.student_id)
        .where(Student.family_id == family.id)
    )
    for weekly in db.scalars(courses):
        year = db.get(SchoolYear, weekly.year)
        assert year is not None
        first, last = planning.term_span(year, weekly.term)
        if first < left and last >= today:
            return False
    wishes = (
        select(Application)
        .join(Student, Student.id == Application.student_id)
        .where(Student.family_id == family.id, Application.status.in_(planning.OPEN))
    )
    return not any(planning.day_of(a.created_at) > left for a in db.scalars(wishes))


def sync(db: Session, family: Family) -> None:
    """Tell identity and messages when the family stops, or comes back. Callers commit."""
    db.flush()
    stopped = ended(db, family)
    if stopped == bool(family.stopped):
        return
    family.stopped = stopped
    events.publish(db, FAMILY_ACCESS, {"account_id": family.account_id, "stopped": stopped})


def sync_all(db: Session) -> None:
    """The job: a leaving date or the end of a course has come."""
    for family in db.scalars(select(Family).order_by(Family.id)):
        sync(db, family)
