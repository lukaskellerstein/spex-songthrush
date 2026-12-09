"""Public application form and everything a signed-in parent does."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select

from st_common import auth, clock
from st_common.app import Db
from st_common.errors import ApiError, not_found

from . import joining, lessons, people, summer, views
from .models import (Application, Concert, Course, Enrolment, Family, FreeTime, Lesson, Participant, ProgramItem, Room,
                     Student, SummerCourse)

router = APIRouter(prefix="/api/school")
Parent = Depends(auth.parent)


class Child(BaseModel):
    child_name: str = Field(min_length=1, max_length=100)
    birth_date: date
    course_id: str
    duration: int | None = None
    preferred: str = Field("", max_length=1000)
    experience: str = Field("", max_length=1000)


class PublicApplication(Child):
    parent_name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    phone: str = Field(min_length=3, max_length=40)
    language: Literal["cs", "en"] = "cs"


@router.get("/public/courses")
def courses(s: Db):
    rows = s.scalars(select(Course).where(Course.active.is_(True)).order_by(Course.kind.desc(), Course.name_cs))
    return [views.row(c) for c in rows]


@router.post("/public/applications")
def apply_public(body: PublicApplication, s: Db):
    joining.apply(s, **body.model_dump())
    # The same answer whether or not the address is already known.
    return {"received": True}


class SummerChild(BaseModel):
    child_name: str = Field(min_length=1, max_length=100)
    birth_date: date


class PublicSummerBooking(SummerChild):
    parent_name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200)
    phone: str = Field(min_length=3, max_length=40)
    language: Literal["cs", "en"] = "cs"


@router.get("/public/summer")
def summer_courses(s: Db):
    rows = s.scalars(select(SummerCourse).where(SummerCourse.first_day > clock.today())
                     .order_by(SummerCourse.first_day))
    return [{"id": c.id, "first_day": c.first_day, "last_day": summer.last_day(c), "price": c.price,
             "status": c.status, "open": summer.is_open(c), "free": max(summer.free_places(s, c), 0)} for c in rows]


@router.post("/public/summer/{course_id}/bookings")
def book_summer(course_id: str, body: PublicSummerBooking, s: Db):
    return {"booking_id": summer.book(s, course_id, **body.model_dump()).id}


@router.post("/me/summer/{course_id}/bookings")
def book_summer_signed_in(course_id: str, body: SummerChild, s: Db, who=Parent):
    f = s.get(Family, who.family_id)
    if f is None:
        raise not_found()
    return {"booking_id": summer.book(s, course_id, family_id=f.id, parent_name=f.name, email=f.email, phone=f.phone,
                                      language=f.language, **body.model_dump()).id}


@router.get("/me")
def me(s: Db, who=Parent):
    family = s.get(Family, who.family_id)
    if family is None:
        raise not_found()
    students = list(s.scalars(select(Student).where(Student.family_id == family.id).order_by(Student.name)))
    ids = [x.id for x in students]
    enrolments = s.scalars(select(Enrolment).where(
        Enrolment.student_id.in_(ids), Enrolment.status.in_(("offered", "awaiting", "active", "ended"))))
    taken = s.execute(select(Participant, Lesson).join(Lesson, Lesson.id == Participant.lesson_id)
                      .where(Participant.student_id.in_(ids), Lesson.state != "removed")
                      .order_by(Lesson.date, Lesson.start))
    my_lessons = []
    for p, x in taken:
        if lessons.counted(s, p):
            my_lessons.append({**views.lesson(s, x, with_people=False), "participant_id": p.id,
                               "student_id": p.student_id, "mark": p.mark, "note": p.note})
    makeups = []
    for p, x, why in lessons.entitlements(s, family.id):
        times = [{**views.row(f), "room_name": s.get(Room, f.room_id).name}
                 for f in lessons.free_times_for(s, p, x)]
        makeups.append({"participant_id": p.id, "student_id": p.student_id, "why": why,
                        "lesson": views.lesson(s, x, with_people=False), "free_times": times})
    applications = [{**views.row(a), "course_cs": s.get(Course, a.course_id).name_cs,
                     "course_en": s.get(Course, a.course_id).name_en}
                    for a in s.scalars(select(Application).where(Application.student_id.in_(ids),
                                                                Application.status.in_(joining.OPEN)))]
    concerts = [{"title": c.title, "date": c.date, "start": c.start, "student_id": i.student_id, "piece": i.piece}
                for c, i in s.execute(select(Concert, ProgramItem).join(ProgramItem).where(
                    ProgramItem.student_id.in_(ids), Concert.date >= clock.today()))]
    return {"family": views.row(family), "students": [views.row(x) for x in students],
            "enrolments": [views.enrolment(s, e) for e in enrolments], "lessons": my_lessons,
            "makeups": makeups, "applications": applications, "concerts": concerts, "today": clock.today()}


class Contact(BaseModel):
    phone: str | None = Field(None, max_length=40)
    language: Literal["cs", "en"] | None = None


@router.patch("/me")
def change_contact(body: Contact, s: Db, who=Parent):
    people.update_family(s, who.family_id, **body.model_dump())
    return {}


class Consent(BaseModel):
    photo_consent: bool


def _student(s, who, student_id: str) -> Student:
    student = s.get(Student, student_id)
    if student is None or student.family_id != who.family_id:
        raise not_found()
    return student


@router.patch("/me/students/{student_id}")
def consent(student_id: str, body: Consent, s: Db, who=Parent):
    _student(s, who, student_id).photo_consent = body.photo_consent
    return {}


@router.post("/me/applications")
def apply_signed_in(body: Child, s: Db, who=Parent):
    family = s.get(Family, who.family_id)
    joining.apply(s, family_id=family.id, by_family=True, parent_name=family.name, email=family.email, phone=family.phone,
                  language=family.language, **body.model_dump())
    return {"received": True}


def _own_enrolment(s, who, enrolment_id: str) -> None:
    e = s.get(Enrolment, enrolment_id)
    if e is None:
        raise not_found()
    _student(s, who, e.student_id)


@router.post("/me/enrolments/{enrolment_id}/{action}")
def answer(enrolment_id: str, action: str, s: Db, who=Parent):
    actions = {"accept": joining.accept, "decline": joining.decline,
               "confirm": joining.confirm, "stop": joining.stop}
    if action not in actions:
        raise not_found()
    _own_enrolment(s, who, enrolment_id)
    actions[action](s, enrolment_id)
    return {}


@router.post("/me/lessons/{participant_id}/excuse")
def excuse(participant_id: str, s: Db, who=Parent):
    lessons.excuse(s, who.family_id, participant_id)
    return {}


class Booking(BaseModel):
    participant_id: str
    free_time_id: str


@router.post("/me/makeups")
def book(body: Booking, s: Db, who=Parent):
    lessons.book(s, who.family_id, body.participant_id, body.free_time_id)
    return {}


@router.get("/me/export")
def export(s: Db, who=Parent):
    return people.export(s, who.family_id)
