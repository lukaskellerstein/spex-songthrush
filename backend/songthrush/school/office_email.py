"""One email from the office to a group of parents. School knows who they are; messages
sends it."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from songthrush.common import auth, events
from songthrush.common.db import get_db
from songthrush.common.fields import MESSAGE_REQUESTED
from songthrush.school import leaving, planning
from songthrush.school.models import (
    Family,
    GroupCourse,
    Instrument,
    Place,
    SchoolYear,
    Staff,
    Student,
    WeeklyLesson,
)

router = APIRouter(prefix="/api/school", dependencies=[Depends(auth.require("office"))])

Subject = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\r\n]*$"),
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]


class OfficeEmail(BaseModel):
    audience: Literal["school", "teacher", "instrument", "group"]
    teacher_id: str | None = None
    course_id: int | None = None  # an instrument or a group course
    subject: Subject
    body: Text

    @model_validator(mode="after")
    def says_who(self) -> "OfficeEmail":
        if self.audience == "teacher" and self.teacher_id is None:
            raise ValueError("which teacher")
        if self.audience in ("instrument", "group") and self.course_id is None:
            raise ValueError("which course")
        return self


class Addressed(BaseModel):
    families: int  # before the parents' choices


def _students_of(db: Session, mail: OfficeEmail) -> set[int]:
    """The students with a place in the teacher's or course's lessons of terms not over."""
    if mail.audience == "teacher":
        teacher = db.get(Staff, mail.teacher_id)
        if teacher is None or teacher.role != "teacher":
            raise HTTPException(404, "not_found")
        wanted = WeeklyLesson.teacher_id == mail.teacher_id
    elif mail.audience == "instrument":
        if db.get(Instrument, mail.course_id) is None:
            raise HTTPException(404, "not_found")
        wanted = WeeklyLesson.instrument_id == mail.course_id
    else:
        if db.get(GroupCourse, mail.course_id) is None:
            raise HTTPException(404, "not_found")
        wanted = WeeklyLesson.group_id == mail.course_id
    today = planning.today()
    years = {y.year: y for y in db.scalars(select(SchoolYear))}
    running = [
        weekly.id
        for weekly in db.scalars(select(WeeklyLesson).where(wanted))
        if planning.term_span(years[weekly.year], weekly.term)[1] >= today
    ]
    return set(db.scalars(select(Place.student_id).where(Place.weekly_id.in_(running))))


@router.post("/office-emails", status_code=202)
def send(mail: OfficeEmail, db: Session = Depends(get_db)) -> Addressed:
    query = select(Family)
    if mail.audience != "school":
        students = _students_of(db, mail)
        families = select(Student.family_id).where(Student.id.in_(students))
        query = query.where(Family.id.in_(families))
    # One row for each family. One that left is written to until its last course ends.
    accounts = [f.account_id for f in db.scalars(query) if not leaving.ended(db, f)]
    for account_id in accounts:
        data = {"subject": mail.subject, "body": mail.body}
        events.publish(
            db, MESSAGE_REQUESTED, {"kind": "office", "account_id": account_id, "data": data}
        )
    db.commit()
    return Addressed(families=len(accounts))
