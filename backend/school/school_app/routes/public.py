"""What anyone on the website can see and do: the courses, and applying."""
from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from st_common import clock
from st_common.errors import AppError

from ..models import DURATIONS, INSTRUMENTS, Application, Family, GroupCourse
from .common import DB, Text

router = APIRouter()


class NewApplication(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    parent_name: str = Field(min_length=1, max_length=200)
    email: str = Field(max_length=200, pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
    phone: str = Field(min_length=5, max_length=50)
    language: str = Field("cs", pattern="^(cs|en)$")
    # The full name (first, space, last) must fit where 200 characters are kept.
    first_name: str = Field(min_length=1, max_length=99)
    last_name: str = Field(min_length=1, max_length=99)
    birth_date: date
    instrument: str | None = None
    duration: int | None = None
    group_course_id: str | None = None
    preferred_times: Text = ""
    experience: Text = ""

    @model_validator(mode="after")
    def one_course(self):
        if bool(self.instrument) == bool(self.group_course_id):
            raise ValueError("choose an instrument or a group")
        if self.instrument and (self.instrument not in INSTRUMENTS or self.duration not in DURATIONS):
            raise ValueError("unknown instrument or length")
        return self


def create_application(db: Session, body: NewApplication, family: Family | None = None) -> Application:
    if body.group_course_id:
        group = db.get(GroupCourse, body.group_course_id)
        if not group or not group.active:
            raise AppError("not_found", 404, what="course")
    if not date(1900, 1, 1) < body.birth_date < clock.today():
        raise AppError("bad_birth_date", 422)
    data = body.model_dump()
    data["email"] = data["email"].lower()
    if body.group_course_id:
        data["duration"] = None
    if family:
        data |= {"family_id": family.id, "email": family.email, "parent_name": family.parent_name,
                 "phone": family.phone or data["phone"], "language": family.language}
    app = Application(**data)
    db.add(app)
    db.flush()
    return app


@router.get("/public/courses")
def courses(db: Session = DB) -> dict:
    groups = db.scalars(select(GroupCourse).where(GroupCourse.active).order_by(GroupCourse.name_cs))
    return {"instruments": INSTRUMENTS, "durations": DURATIONS,
            "groups": [{"id": g.id, "name_cs": g.name_cs, "name_en": g.name_en, "kind": g.kind,
                        "duration": g.duration, "age_min": g.age_min, "age_max": g.age_max} for g in groups]}


@router.post("/public/applications")
def apply(body: NewApplication, db: Session = DB) -> dict:
    # A stranger must not be able to fill the office's list endlessly with one address.
    open_now = db.scalar(select(func.count()).select_from(Application).where(
        Application.email == body.email.lower(), Application.status == "new"))
    if open_now >= 10:
        raise AppError("too_many_applications", 429)
    create_application(db, body)
    return {"received": True}
