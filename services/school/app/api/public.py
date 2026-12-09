"""What a visitor without an account may do: see the courses and apply (FR-011)."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.summer import on_sale
from app.db import summer
from app.db.models import Application, Course, SummerCourse, shared
from common import clock, events
from common.api import Email, Language, Name, Text, Tx
from common.web import ApiError

router = APIRouter(prefix="/public")


class ApplicationIn(BaseModel):
    child_name: Name
    birth_date: date
    course_id: uuid.UUID
    preferred_times: Name
    experience: Text = ""
    contact_name: Name
    email: Email
    phone: str = Field("", max_length=40)
    language: Language = "cs"


@router.get("/courses")
def courses(session: Tx) -> list[dict[str, Any]]:
    return [
        {
            "id": c.id,
            "kind": c.kind,
            "instrument": c.instrument,
            "minutes": c.minutes,
            "name_cs": c.name_cs,
            "name_en": c.name_en,
        }
        for c in session.scalars(select(Course).order_by(Course.name_cs))
    ]


@router.post("/applications", status_code=202)
def apply(body: ApplicationIn, session: Tx) -> dict[str, bool]:
    """The answer says nothing about whether the address is already known."""
    if session.get(Course, body.course_id) is None or body.birth_date >= clock.today():
        raise ApiError(400, "invalid_input", fields=["course_id", "birth_date"])
    application = Application(**body.model_dump(), submitted_at=clock.now())
    session.add(application)
    session.flush()
    events.publish(
        session,
        shared,
        "application_submitted",
        {"application_id": application.id, "email": body.email, "language": body.language},
    )
    return {"accepted": True}


class SummerSignupIn(BaseModel):
    course_id: uuid.UUID
    contact_name: Name
    email: Email
    phone: str = Field("", max_length=40)
    language: Language = "cs"


@router.get("/summer")
def summer_courses(session: Tx) -> list[dict[str, Any]]:
    return on_sale(session)


@router.post("/summer/sign-up", status_code=202)
def summer_sign_up(body: SummerSignupIn, session: Tx) -> dict[str, bool]:
    """The answer says nothing about whether the address is already known."""
    course = session.get(SummerCourse, body.course_id)
    if course is None or course.state == "draft":
        raise ApiError(400, "invalid_input", fields=["course_id"])
    summer.sign_up(session, body.model_dump())
    return {"accepted": True}
