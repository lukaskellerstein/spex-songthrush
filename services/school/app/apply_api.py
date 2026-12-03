"""The two public endpoints of the application form (A16)."""

import uuid

from fastapi import APIRouter, Depends, Request
from pydantic import model_validator
from sqlalchemy import func, select

from songthrush_common import clock
from songthrush_common.auth import public
from songthrush_common.db import SessionDep, advisory_xact_lock
from songthrush_common.errors import ApiError

from . import joining, rules
from .forms import Address, BirthDate, Contacts, Email, Language, PersonName, Phone, Wishes
from .models import ApplyAttempt, Course, Student

router = APIRouter()

Anyone = [Depends(public)]


class ApplyBody(Wishes):
    language: Language
    parent_name: PersonName
    email: Email
    phone: Phone
    address: Address = ""
    for_self: bool = False
    student_name: PersonName | None = None  # not for oneself
    birth_date: BirthDate
    photo_consent: bool = False

    @model_validator(mode="after")
    def _student(self):
        if not self.for_self and self.student_name is None:
            raise ValueError("the child's name is required")
        return self


def _invalid(field: str) -> ApiError:
    return ApiError(422, "invalid_request", "Invalid request", fields=[f"body.{field}"])


@router.get("/apply/options", dependencies=Anyone)
def apply_options(session: SessionDep):
    courses = session.scalars(
        select(Course).where(Course.kind == "group").order_by(Course.position)
    )
    return {
        "instruments": list(rules.INSTRUMENTS),
        "courses": [
            {
                "id": str(c.id),
                "name_cs": c.name_cs,
                "name_en": c.name_en,
                "minutes": c.minutes,
                "min_age": c.min_age,
                "max_age": c.max_age,
            }
            for c in courses
        ],
    }


def _count_attempt(session, address: str) -> None:
    """Refuse the address that already has its share; otherwise count this application."""
    advisory_xact_lock(session, f"school:apply:{address}")
    since = clock.now() - rules.APPLY_WINDOW
    count = session.scalar(
        select(func.count())
        .select_from(ApplyAttempt)
        .where(ApplyAttempt.address == address, ApplyAttempt.created_at > since)
    )
    if count >= rules.APPLIES_PER_ADDRESS:
        minutes = int(rules.APPLY_WINDOW.total_seconds() // 60)
        raise ApiError(429, "too_many_attempts", "Too many attempts", minutes=minutes)
    session.add(ApplyAttempt(address=address))


@router.post("/apply", status_code=201, dependencies=Anyone)
def apply(body: ApplyBody, request: Request, session: SessionDep):
    """The same answer for a new and a known email; a known family's data stays as it is."""
    if body.for_self and rules.age_on(body.birth_date, clock.today()) < rules.ADULT_AGE:
        raise _invalid("birth_date")
    if body.course_id is not None:
        joining.group_course(session, body.course_id)
    # Set (and overwritten) by the gateway.
    address = request.headers.get("X-Real-IP") or (request.client.host if request.client else "?")
    _count_attempt(session, address)

    joining.lock_email(session, body.email)
    # Held, so that an erasure cannot pass between finding it and adding a child to it.
    family = joining.family_by_email(session, body.email, lock=True)
    if family is None:
        contacts = Contacts(
            parent_name=body.parent_name,
            email=body.email,
            phone=body.phone,
            language=body.language,
            address=body.address,
        )
        family = joining.create_family(session, contacts)

    name = body.parent_name if body.for_self else body.student_name
    student = next(
        (
            s
            for s in joining.students_of(session, family.id)
            if rules.same_child(s.name, s.birth_date, name, body.birth_date)
        ),
        None,
    )
    if student is None:
        student = Student(
            id=uuid.uuid4(),
            family_id=family.id,
            name=name,
            birth_date=body.birth_date,
            adult_self=body.for_self,
            photo_consent=body.photo_consent,
        )
        session.add(student)
        session.flush()
    joining.add_application(session, student, body)
    return {"status": "received"}
